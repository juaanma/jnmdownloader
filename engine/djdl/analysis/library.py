"""Analyze tracks (new downloads or music you already have) in parallel processes, with a cache."""

import hashlib
import logging
import os
import subprocess
import threading
from concurrent.futures import Future, ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .. import config
from ..core import tagger
from ..storage.db import DB
from . import bpm, decode, key, keys, loudness, quality

log = logging.getLogger(__name__)
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".mp4", ".flac", ".wav", ".aiff", ".aif", ".opus", ".ogg"}


def energy(y: np.ndarray, sr: int, lufs: float | None) -> int:
    """1-10 estimate from loudness, rhythmic density and brightness (not a perceptual model)."""
    import librosa

    env = librosa.onset.onset_strength(y=y, sr=sr)
    onsets_per_s = len(librosa.onset.onset_detect(onset_envelope=env, sr=sr)) / max(1.0, len(y) / sr)
    centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
    loud = np.clip(((lufs if lufs is not None else -14) + 20) / 14, 0, 1)  # -20 LUFS -> 0, -6 -> 1
    dens = np.clip((onsets_per_s - 1) / 5, 0, 1)
    bright = np.clip((centroid - 1000) / 3000, 0, 1)
    return int(round(1 + 9 * (0.5 * loud + 0.3 * dens + 0.2 * bright)))


def _cover_thumb(path: Path) -> str | None:
    """Small JPEG of the embedded cover for the library table (cached by path)."""
    data = tagger.read_cover(path)
    if not data:
        return None
    dest = config.data_dir() / "covers" / (hashlib.sha1(str(path).encode()).hexdigest()[:20] + ".jpg")
    dest.parent.mkdir(exist_ok=True)
    out = subprocess.run([config.ffmpeg(), "-v", "error", "-i", "pipe:0", "-vf", "scale=160:-2", "-frames:v", "1",
                          "-f", "image2", "-c:v", "mjpeg", "-q:v", "4", "-y", str(dest)],
                         input=data, capture_output=True, creationflags=decode.NO_WINDOW, timeout=60)
    return str(dest) if out.returncode == 0 and dest.exists() else None


def analyze_file(path: str, bpm_min: float = 70, bpm_max: float = 180) -> dict[str, Any]:
    """Every number the app shows for one track. Runs in a worker process."""
    p = Path(path)
    info = decode.probe(p)
    dur = info["duration"]
    sr = 22050
    # BPM/key/energy on up to 3 minutes from the middle of the track: the intro/outro mislead them
    start = max(0.0, dur / 2 - 90) if dur > 200 else 0.0
    y = decode.pcm(p, sr, start, 180)
    if y.size < sr * 5:
        raise ValueError("Audio demasiado corto o ilegible")
    loud = loudness.measure(p)
    segments = [decode.pcm(p, None, max(0.0, dur * f - 4), 8) for f in (0.25, 0.5, 0.75)]
    cutoff, sharp = quality.cutoff_hz(segments, info["sample_rate"])
    level, note = quality.classify(info["codec"], info["bitrate"], info["sample_rate"], cutoff, sharp)
    tags = tagger.read_tags(p)
    artist, title = tags.get("artist", ""), tags.get("title", "")
    if not title:
        artist, _, title = p.stem.partition(" - ") if " - " in p.stem else ("", "", p.stem)
    comment = tags.get("comment", "")
    source = tags.get("source") or (comment.split("Fuente:", 1)[1].strip().split()[0] if "Fuente:" in comment else "")
    return {
        "path": str(p), "filename": p.name, "artist": artist, "title": title, "album": tags.get("album", ""),
        "label": tags.get("label", ""), "year": (tags.get("date") or "")[:4], "genre": tags.get("genre", ""),
        "isrc": tags.get("isrc", ""), "source": source, "tag_bpm": tags.get("bpm", ""), "tag_key": tags.get("key", ""),
        "bpm": bpm.detect(y, sr, bpm_min, bpm_max), **key.detect(y, sr), "energy": energy(y, sr, loud["lufs"]),
        **loud, **info, "quality": level, "quality_note": note, "cutoff_hz": round(cutoff) if cutoff else None,
        "cover": _cover_thumb(p),
    }


def write_analysis_tags(data: dict[str, Any], with_comment: bool) -> None:
    """BPM + key (TKEY 'Am') always; the Camelot/source comment only on our own downloads."""
    fields: dict[str, Any] = {"bpm": data["bpm"], "key": data["key_short"]}
    if with_comment:
        fields["comment"] = f"{data['camelot']} | Energía {data['energy']}" + (
            f" | Fuente: {data['source']}" if data.get("source") else "")
    tagger.write_tags(data["path"], fields)


def audio_files(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            out += sorted(f for f in p.rglob("*") if f.suffix.lower() in AUDIO_EXT and f.is_file())
        elif p.suffix.lower() in (".m3u", ".m3u8"):
            out += playlist_files(p)
        elif p.suffix.lower() in AUDIO_EXT and p.exists():
            out.append(p)
    return list(dict.fromkeys(out))


def playlist_files(m3u: Path) -> list[Path]:
    """Files of an .m3u/.m3u8 in order (relative paths resolved from the playlist's folder)."""
    files = []
    for line in m3u.read_text("utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            f = Path(line) if Path(line).is_absolute() else m3u.parent / line
            if f.exists():
                files.append(f.resolve())
    return files


class Library:
    """Analysis cache + process pool. Results are pushed to the UI as 'track' events."""

    def __init__(self, emit: Callable[[str, dict[str, Any]], None], db: DB):
        self.emit, self.db = emit, db
        self._pool: ProcessPoolExecutor | None = None
        self._lock = threading.Lock()

    def _executor(self) -> ProcessPoolExecutor:
        with self._lock:
            if self._pool is None:
                self._pool = ProcessPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1)))
            return self._pool

    def _submit(self, path: Path) -> Future:
        cfg = config.load()
        return self._executor().submit(analyze_file, str(path), cfg["bpm_min"], cfg["bpm_max"])

    def _finish(self, data: dict[str, Any], write: bool, with_comment: bool) -> dict[str, Any]:
        if write:
            try:
                write_analysis_tags(data, with_comment)
            except Exception as e:  # read-only file, odd format: keep the analysis anyway
                log.warning("No se pudieron escribir tags en %s: %s", data["path"], e)
        self.db.store_analysis(Path(data["path"]), data)  # after writing: the cache keys on mtime
        self.emit("track", data)
        return data

    def analyze_one(self, path: str, write: bool = True, with_comment: bool = True) -> dict[str, Any]:
        """Blocking: used by the downloader right after a track is saved."""
        return self._finish(self._submit(Path(path)).result(), write, with_comment)

    def ensure(self, paths: list[str], write: bool | None = None, force: bool = False) -> list[dict[str, Any]]:
        """Analyze what is missing or changed and return every track, in input order (blocking)."""
        files = audio_files(paths)
        write = config.load()["write_analysis_tags"] if write is None else write
        results: dict[Path, dict[str, Any]] = {}
        todo: dict[Future, Path] = {}
        for f in files:
            cached = None if force else self.db.cached_analysis(f)
            if cached:
                results[f] = cached
            else:
                todo[self._submit(f)] = f
        done, total = len(results), len(files)
        self.emit("analysis-progress", {"done": done, "total": total, "current": None})
        for fut in as_completed(todo):
            f = todo[fut]
            try:
                results[f] = self._finish(fut.result(), write, False)
            except Exception as e:  # one broken file never stops the rest
                log.warning("No se pudo analizar %s: %s", f, e)
                self.emit("analysis-error", {"path": str(f), "message": str(e)})
            done += 1
            self.emit("analysis-progress", {"done": done, "total": total, "current": str(f)})
        return [results[f] for f in files if f in results]

    def analyze(self, paths: list[str], write: bool | None = None, force: bool = False) -> dict[str, int]:
        """Non-blocking version for the UI."""
        threading.Thread(target=self.ensure, args=(paths, write, force), daemon=True).start()
        return {"accepted": len(paths)}

    def tracks(self) -> list[dict[str, Any]]:
        return [d for d in self.db.all_analysis() if Path(d["path"]).exists()]

    def edit_tags(self, path: str, fields: dict[str, Any]) -> dict[str, Any]:
        """Edit tags from the library and refresh the cached row without re-analyzing."""
        allowed = {"title", "artist", "album", "albumartist", "genre", "label", "date", "isrc", "comment", "bpm", "key"}
        parsed = keys.parse(fields.get("key"))
        if fields.get("key") and not parsed:
            raise ValueError(f"No entiendo la tonalidad «{fields['key']}». Usá por ejemplo Am, F#m, Eb u 8A.")
        to_write = {k: v for k, v in fields.items() if k in allowed}
        if parsed:
            to_write["key"] = keys.short(*parsed)  # TKEY in the standard form every DJ program reads
        tagger.write_tags(path, to_write)
        data = next((d for d in self.db.all_analysis() if d["path"] == path), None)
        if data is None:
            return self.analyze_one(path, write=False)
        data.update({k: v for k, v in fields.items() if k in ("title", "artist", "album", "genre", "label", "isrc")})
        if "date" in fields:
            data["year"] = str(fields["date"])[:4]
        if fields.get("bpm"):
            data["bpm"] = float(fields["bpm"])
        if parsed:
            data.update(key=keys.name(*parsed), key_short=keys.short(*parsed), camelot=keys.camelot(*parsed))
        self.db.store_analysis(Path(path), data)
        self.emit("track", data)
        return data
