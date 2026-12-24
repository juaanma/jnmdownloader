"""Download queue: concurrent workers, live progress, pause/cancel/retry, history, tags, m3u8."""

import hashlib
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yt_dlp
from yt_dlp.utils import DownloadCancelled

from .. import config
from ..analysis import loudness
from ..storage.db import DB
from . import matcher, resolvers
from .naming import clean, render
from .tagger import write_tags

log = logging.getLogger(__name__)
Emit = Callable[[str, dict[str, Any]], None]

# status values the UI knows: queued searching downloading converting tagging done skipped review
#                             paused cancelled error retrying
FINAL = {"done", "skipped", "review", "cancelled", "error"}

_CODECS = {
    "mp3": (".mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
    "flac": (".flac", ["-c:a", "flac"]),
    "wav": (".wav", ["-c:a", "pcm_s16le"]),
    "aiff": (".aiff", ["-c:a", "pcm_s16be"]),
    "m4a": (".m4a", ["-c:a", "aac", "-b:a", "256k"]),
}
# "original": keep the codec as-is in a container mutagen can tag.
_ORIGINAL = {"opus": ".opus", "mp4a": ".m4a", "aac": ".m4a", "mp3": ".mp3", "flac": ".flac"}

_ERRORS = [  # (text in yt-dlp's error, message for the user, permanent = no point retrying)
    ("private video", "Video privado", True),
    ("video unavailable", "Video no disponible (eliminado o bloqueado)", True),
    ("has been removed", "El contenido fue eliminado", True),
    ("not available in your country", "Bloqueado en tu país", True),
    ("geo restrict", "Bloqueado en tu país", True),
    ("confirm your age", "Restringido por edad (YouTube pide iniciar sesión)", True),
    ("members-only", "Solo para miembros del canal", True),
    ("http error 404", "No encontrado (404)", True),
    ("playlist does not exist", "La playlist no existe o es privada", True),
    ("not a bot", "YouTube pide verificar que no sos un bot. En Ajustes → Descarga elegí el navegador "
     "donde tenés YouTube abierto («Cookies de YouTube») y reintentá", True),
    ("could not copy chrome cookie database", "No se pudieron leer las cookies: cerrá el navegador por completo y reintentá", True),
    ("failed to decrypt", "Ese navegador no deja leer sus cookies. Probá con Firefox", True),
    ("unsupported url", "Ese link no es de una plataforma soportada", True),
    ("http error 403", "Acceso denegado (403). Probá actualizar el motor de descarga", False),
    ("http error 429", "La plataforma limitó las descargas (429); reintentando más tarde", False),
    ("getaddrinfo", "Sin conexión a internet", False),
    ("timed out", "La conexión tardó demasiado", False),
    ("no se encontró ffmpeg", None, True),
]


def friendly(e: BaseException) -> tuple[str, bool]:
    """User-facing message and whether the error is permanent."""
    raw = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).removeprefix("ERROR: ").strip()
    raw = re.sub(r"^\[[\w:]+\]\s*[\w-]+:\s*", "", raw)  # "[youtube:tab] PLxyz: " prefix means nothing to a DJ
    low = raw.lower()
    for needle, msg, permanent in _ERRORS:
        if needle in low:
            return msg or raw, permanent
    return raw or type(e).__name__, False


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


_JUNK = re.compile(
    r"\s*[\(\[]\s*(official\s*)?(music\s*|lyric\s*)?(video|audio|visualizer|videoclip|lyrics?)(\s*video)?\s*[\)\]]"
    r"|\s*[\(\[]\s*(hd|hq|4k|official)\s*[\)\]]", re.I)


def tags_from_info(info: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    """Tags from the platform's info; known metadata (Spotify) wins over guesses."""
    title = info.get("track") or ""
    names = info.get("artists") or []
    # YouTube Music sometimes lists partial duplicates: ['Kevin MacLeod', 'Kevin']
    names = [n for i, n in enumerate(names) if not any(n.lower() in o.lower() for j, o in enumerate(names) if j != i
                                                        and (len(o) > len(n) or (len(o) == len(n) and j < i)))]
    artist = info.get("artist") or ", ".join(names)
    if not title:
        title = _JUNK.sub("", info.get("title") or "").strip()
        if not artist and " - " in title:
            artist, title = (s.strip() for s in title.split(" - ", 1))
    if not artist:
        artist = re.sub(r"\s*-\s*Topic$", "", info.get("uploader") or info.get("channel") or "")
    year = info.get("release_year") or (info.get("release_date") or info.get("upload_date") or "")[:4]
    fields = {
        "title": title, "artist": artist, "album": info.get("album"),
        "albumartist": info.get("album_artist"), "date": str(year or ""),
        "genre": (info.get("genres") or [None])[0], "source": info.get("webpage_url"),
        "comment": f"Fuente: {info.get('webpage_url')}",
    }
    fields.update({k: v for k, v in meta.items() if v not in (None, "")})
    return fields


def fetch_cover(url: str | None) -> bytes | None:
    """Download the artwork and crop it to a centered square JPEG (YouTube thumbnails are 16:9)."""
    if not url:
        return None
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            raw = r.read()
        out = subprocess.run(
            [config.ffmpeg(), "-v", "error", "-i", "pipe:0", "-vf", "crop='min(iw,ih)':'min(iw,ih)'",
             "-frames:v", "1", "-f", "image2", "-c:v", "mjpeg", "-q:v", "2", "pipe:1"],
            input=raw, capture_output=True, timeout=60, creationflags=_NO_WINDOW)
        return out.stdout or None
    except Exception as e:  # a missing cover must never fail the download
        log.warning("Carátula no disponible (%s): %s", url, e)
        return None


_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass
class Batch:
    id: str
    title: str
    kind: str
    base: Path
    cfg: dict[str, Any]
    jobs: list["Job"] = field(default_factory=list)
    notified: bool = False


@dataclass
class Job:
    id: str
    index: int
    entry: dict[str, Any]
    batch: Batch
    status: str = "queued"
    progress: float = 0.0
    speed: float | None = None
    error: str | None = None
    path: str | None = None
    score: float | None = None
    candidates: list[dict[str, Any]] = field(default_factory=list)
    tried: set[str] = field(default_factory=set)  # candidate URLs already attempted
    stop: str | None = None  # "pause" or "cancel", requested by the user

    def public(self) -> dict[str, Any]:
        e = self.entry
        return {"id": self.id, "batch": self.batch.id, "batch_title": self.batch.title, "index": self.index,
                "title": e.get("meta", {}).get("title") or e["title"], "artist": e.get("meta", {}).get("artist") or e["artist"],
                "thumbnail": e.get("thumbnail"), "status": self.status, "progress": self.progress, "speed": self.speed,
                "error": self.error, "path": self.path, "score": self.score, "candidates": self.candidates}


class Manager:
    """Owns every job of the session. All public methods return fast; work runs in threads."""

    def __init__(self, emit: Emit, db: DB, analyze: Callable[[str], Any] | None = None):
        self.emit, self.db, self.analyze = emit, db, analyze
        self.jobs: dict[str, Job] = {}
        self._workers = config.load()["workers"]
        self.pool = ThreadPoolExecutor(self._workers)
        self._file_lock = threading.Lock()

    # ---------- public API (called from RPC) ----------

    def enqueue(self, inputs: list[str], format: str | None = None, folder: str | None = None) -> dict[str, int]:
        lines = [l.strip() for l in inputs if l.strip() and not l.strip().startswith("#")]
        threading.Thread(target=self._resolve_all, args=(lines, format, folder), daemon=True).start()
        return {"accepted": len(lines)}

    def pause(self, id: str) -> None:
        self._stop(id, "pause")

    def cancel(self, id: str) -> None:
        self._stop(id, "cancel")

    def retry(self, id: str) -> None:
        """Resume a paused job or retry a failed/cancelled one (partial downloads are reused)."""
        job = self.jobs[id]
        if job.status in ("paused", "error", "cancelled", "review"):
            self._submit(job)

    def choose(self, id: str, url: str) -> None:
        """Download a candidate picked by the user in the review screen."""
        job = self.jobs[id]
        job.entry["url"] = url
        job.entry.pop("query", None)
        job.score = next((c["score"] for c in job.candidates if c["url"] == url), None)
        self._submit(job)

    def all_jobs(self) -> list[dict[str, Any]]:
        return [j.public() for j in self.jobs.values()]

    def clear_finished(self) -> None:
        for id in [i for i, j in self.jobs.items() if j.status in ("done", "skipped", "cancelled")]:
            del self.jobs[id]

    # ---------- internals ----------

    def _update(self, job: Job, **changes: Any) -> None:
        for k, v in changes.items():
            setattr(job, k, v)
        self.emit("job", job.public())

    def _stop(self, id: str, how: str) -> None:
        job = self.jobs[id]
        if job.status in FINAL - {"review"}:
            return
        job.stop = how
        if job.status in ("queued", "paused", "review", "retrying"):
            self._update(job, status="paused" if how == "pause" else "cancelled")
            if how == "cancel":
                self._cleanup_tmp(job)
                self._batch_check(job.batch)

    def _submit(self, job: Job) -> None:
        workers = config.load()["workers"]
        if workers != self._workers:  # settings changed: new pool, running jobs finish in the old one
            self._workers, self.pool = workers, ThreadPoolExecutor(workers)
        job.stop, job.error, job.batch.notified = None, None, False
        self._update(job, status="queued", progress=0.0, speed=None)
        self.pool.submit(self._run, job)

    def _resolve_all(self, lines: list[str], fmt: str | None, folder: str | None) -> None:
        for text in lines:
            try:
                r = resolvers.resolve(text)
            except Exception as e:
                log.exception("No se pudo leer %s", text)
                self.emit("enqueue-error", {"input": text, "message": friendly(e)[0]})
                continue
            cfg = config.load()
            cfg["format"] = fmt or cfg["format"]
            batch = Batch(uuid.uuid4().hex[:12], r["title"], r["kind"], Path(folder or cfg["output_dir"]), cfg)
            self.emit("batch", {"id": batch.id, "title": batch.title, "kind": batch.kind, "count": len(r["entries"]),
                                "platform": r["platform"]})
            for i, entry in enumerate(r["entries"], 1):
                job = Job(uuid.uuid4().hex[:12], i, entry, batch)
                batch.jobs.append(job)
                self.jobs[job.id] = job
                self._submit(job)
            if not r["entries"]:
                self.emit("enqueue-error", {"input": text, "message": "No se encontraron temas en ese link"})

    def _tmp_key(self, job: Job) -> str:
        # stable per source, so an interrupted .part resumes when the same link is queued again
        return hashlib.sha1(job.entry["source_id"].encode()).hexdigest()[:16]

    def _cleanup_tmp(self, job: Job) -> None:
        for f in (config.data_dir() / "tmp").glob(self._tmp_key(job) + ".*"):
            f.unlink(missing_ok=True)

    def _run(self, job: Job) -> None:
        try:
            for attempt in range(4):
                if job.stop:
                    raise DownloadCancelled()
                try:
                    self._process(job)
                    return
                except DownloadCancelled:
                    raise
                except Exception as e:
                    msg, permanent = friendly(e)
                    log.warning("Job %s intento %d: %s", job.entry["source_id"], attempt + 1, e)
                    # bot check / cookie errors block every video, so another candidate would fail the same way
                    session = "bot" in msg or "cookies" in msg
                    if permanent and job.entry.get("query") and not session:  # matched video unusable: next candidate
                        self._update(job, status="searching", error=f"{msg}: probando otro candidato")
                        continue
                    if permanent or attempt == 3:
                        self._update(job, status="error", error=msg, speed=None)
                        return
                    wait = 60 if "429" in str(e) else 2 ** attempt * 3  # exponential backoff
                    self._update(job, status="retrying", error=f"{msg}. Reintento {attempt + 2}/4 en {wait} s",
                                 speed=None)
                    for _ in range(wait * 10):
                        if job.stop:
                            raise DownloadCancelled()
                        time.sleep(0.1)
            # only reached when every attempt went to "next candidate"
            self._update(job, status="review", error="Los mejores candidatos no se pudieron descargar: elegí otro",
                         speed=None)
        except DownloadCancelled:
            if job.stop == "cancel":
                self._cleanup_tmp(job)
            self._update(job, status="paused" if job.stop == "pause" else "cancelled", speed=None)
        except Exception as e:  # never let one track kill the worker or the batch
            log.exception("Error inesperado")
            self._update(job, status="error", error=friendly(e)[0], speed=None)
        finally:
            self._batch_check(job.batch)

    def _process(self, job: Job) -> None:
        cfg, e = job.batch.cfg, job.entry
        previous = self.db.downloaded(e["source_id"])
        if previous:
            self._update(job, status="skipped", progress=1.0, path=previous, error="Ya descargado antes")
            return

        if e.get("query") or not e.get("url"):
            if not job.candidates:
                self._update(job, status="searching")
                job.candidates = matcher.match(e, cfg["match_threshold"])["candidates"][:5]
            # best candidate above the threshold not tried yet (a previous one may be age-restricted, private…)
            nxt = next((c for c in job.candidates if c["score"] >= cfg["match_threshold"] and c["url"] not in job.tried),
                       None)
            if not nxt:
                if not job.tried:
                    self._log_not_found(job)
                self._update(job, status="review", error="Coincidencia dudosa: revisá los candidatos" if not job.tried
                             else "Los mejores candidatos no se pudieron descargar: elegí otro")
                return
            job.tried.add(nxt["url"])
            e["url"], job.score = nxt["url"], nxt["score"]

        tmp = config.data_dir() / "tmp"
        tmp.mkdir(exist_ok=True)
        last_emit = [0.0]

        def hook(d: dict[str, Any]) -> None:
            if job.stop:
                raise DownloadCancelled()
            if d["status"] == "downloading" and time.monotonic() - last_emit[0] > 0.3:
                last_emit[0] = time.monotonic()
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                self._update(job, progress=(d.get("downloaded_bytes") or 0) / total if total else 0.0,
                             speed=d.get("speed"))

        opts = resolvers.ydl_opts(format="bestaudio/best", noplaylist=True, progress_hooks=[hook], retries=10,
                                  fragment_retries=10, continuedl=True,
                                  outtmpl=str(tmp / f"{self._tmp_key(job)}.%(ext)s"))
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(e["url"], download=False)
            fields = tags_from_info(info, e.get("meta", {}))
            if not e.get("thumbnail") or e.get("meta"):
                e["thumbnail"] = e.get("thumbnail") or resolvers._best_thumb(info)
            fmt = cfg["format"]
            codec = (info.get("acodec") or "").split(".")[0]
            ext = _CODECS[fmt][0] if fmt in _CODECS else _ORIGINAL.get(codec, ".flac")
            name = render(cfg["filename_template"], artist=fields.get("artist"), title=fields.get("title"),
                          version=fields.get("version"), album=fields.get("album"), year=fields.get("date"),
                          track=fields.get("tracknumber"))
            target = self._folder(job.batch, fields) / (name + ext)
            if target.exists():
                self.db.add_download(e["source_id"], str(target), sha256(target))
                self._update(job, status="skipped", progress=1.0, path=str(target), error="Ya existía en la carpeta")
                return
            self._update(job, status="downloading", progress=0.0)
            info = ydl.process_ie_result(info, download=True)
        src = Path(info["requested_downloads"][0]["filepath"])

        self._update(job, status="converting", progress=1.0, speed=None)
        out = tmp / f"{self._tmp_key(job)}.out{ext}"
        args = _CODECS[fmt][1] if fmt in _CODECS else (["-c:a", "copy"] if codec in _ORIGINAL else ["-c:a", "flac"])
        if fmt == "m4a" and codec in ("mp4a", "aac"):
            args = ["-c:a", "copy"]  # already AAC: re-encoding would only lose quality
        subprocess.run([config.ffmpeg(), "-y", "-v", "error", "-i", str(src), "-vn", "-map", "0:a:0",
                        "-map_metadata", "-1", *args, str(out)],
                       check=True, capture_output=True, creationflags=_NO_WINDOW)

        self._update(job, status="tagging")
        tag_fields = dict(fields)
        if fields.get("version"):  # DJ software shows the title: "Song (Extended Mix)"
            tag_fields["title"] = f"{fields['title']} ({fields['version']})"
        write_tags(out, tag_fields, fetch_cover(e.get("thumbnail")))

        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(out), str(target))
        src.unlink(missing_ok=True)
        if self.analyze:
            self._update(job, status="analyzing", path=str(target))
            try:
                self.analyze(str(target))  # also writes BPM/key/Camelot into the tags
            except Exception as err:  # the file is fine even if analysis fails
                log.warning("Análisis falló para %s: %s", target, err)
        if cfg["normalize"]:
            loudness.normalize(target, cfg["normalize_target_lufs"])
        self.db.add_download(e["source_id"], str(target), sha256(target))
        self._update(job, status="done", path=str(target), error=None)

    def _folder(self, batch: Batch, fields: dict[str, Any]) -> Path:
        org = batch.cfg["organize"]
        if org == "playlist" and batch.kind in ("playlist", "album", "channel"):
            return batch.base / clean(batch.title or "Playlist")
        if org == "artist":
            return batch.base / clean(fields.get("albumartist") or fields.get("artist") or "Desconocido")
        if org == "genre":
            return batch.base / clean(fields.get("genre") or "Sin género")
        return batch.base

    def _log_not_found(self, job: Job) -> None:
        """Append to no_encontrados.txt the track and its 3 best candidates, for manual review."""
        e = job.entry
        lines = [f"{e.get('meta', {}).get('artist') or e['artist']} - {e.get('meta', {}).get('title') or e['title']}"
                 f"  [{e['source_id']}]"]
        lines += [f"    {c['score']:5.1f}  {c['title']} ({c['channel']})  {c['url']}" for c in job.candidates[:3]]
        lines.append(f"    {'(sin candidatos)' if not job.candidates else ''}".rstrip())
        with self._file_lock:
            job.batch.base.mkdir(parents=True, exist_ok=True)
            with open(job.batch.base / "no_encontrados.txt", "a", encoding="utf-8") as f:
                f.write("\n".join(l for l in lines if l) + "\n\n")

    def _batch_check(self, batch: Batch) -> None:
        """When every job of a batch is finished: write the .m3u8 and tell the UI (notification)."""
        with self._file_lock:
            if batch.notified or any(j.status not in FINAL for j in batch.jobs):
                return
            batch.notified = True
        ok = [j for j in batch.jobs if j.path and j.status in ("done", "skipped")]
        m3u8 = None
        if batch.cfg["write_m3u8"] and batch.kind in ("playlist", "album", "channel") and ok:
            folder = batch.base / clean(batch.title) if batch.cfg["organize"] == "playlist" else batch.base
            folder.mkdir(parents=True, exist_ok=True)
            m3u8 = folder / (clean(batch.title or "playlist") + ".m3u8")
            lines = ["#EXTM3U"]
            for j in sorted(ok, key=lambda j: j.index):
                pub = j.public()
                try:
                    rel = os.path.relpath(j.path, folder)
                except ValueError:  # file on another drive (C: vs D:): only an absolute path works
                    rel = j.path
                lines += [f"#EXTINF:{int(j.entry.get('duration') or -1)},{pub['artist']} - {pub['title']}", rel]
            m3u8.write_text("\n".join(lines) + "\n", encoding="utf-8")
        counts: dict[str, int] = {}
        for j in batch.jobs:
            counts[j.status] = counts.get(j.status, 0) + 1
        self.emit("batch-done", {"id": batch.id, "title": batch.title, "counts": counts,
                                 "m3u8": str(m3u8) if m3u8 else None})
