"""JSON-RPC over stdin/stdout: one JSON object per line, used by the desktop app.

Request:  {"id": 1, "method": "ping", "params": {}}
Response: {"id": 1, "result": ...}  or  {"id": 1, "error": {"code": ..., "message": ...}}
Event:    {"event": "job", "data": {...}}   (progress pushed by the engine at any time)
Each request runs in its own thread, so a slow one (preview of a 500-track playlist) never blocks
the others (pause, cancel…).
"""

import json
import logging
import subprocess
import sys
import threading
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Callable

from . import __version__, config

log = logging.getLogger("djdl")
_out_lock = threading.Lock()


def _write(obj: dict[str, Any]) -> None:
    with _out_lock:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
        sys.stdout.flush()


def emit(event: str, data: dict[str, Any]) -> None:
    _write({"event": event, "data": data})


class Engine:
    """Lazily builds the heavy parts (DB, download manager, analyzer) on first use."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._manager = self._library = None

    def _parts(self):
        with self._lock:
            if self._manager is None:
                from .analysis.library import Library
                from .core.downloader import Manager
                from .storage.db import DB
                db = DB(config.data_dir() / "deckr.db")
                self._library = Library(emit, db)
                self._manager = Manager(emit, db, analyze=self._library.analyze_one)
            return self._manager, self._library

    @property
    def manager(self):
        return self._parts()[0]

    @property
    def library(self):
        return self._parts()[1]


engine = Engine()


def ping() -> dict[str, Any]:
    """Health check: engine version and whether ffmpeg / a JS runtime were found."""
    runtimes = config.js_runtimes()
    return {"engine": "djdl", "version": __version__, "python": sys.version.split()[0],
            "ffmpeg": bool(config.find_tool("ffmpeg")), "js_runtime": next(iter(runtimes), None),
            "ytdlp": _ytdlp_version()}


def _ytdlp_version() -> str:
    from yt_dlp.version import __version__ as v
    return v


def preview(text: str) -> dict[str, Any]:
    from .core.resolvers import preview as p
    return p(text)


def detect(text: str) -> dict[str, str]:
    from .core.resolvers import detect as d
    return d(text)


def stream_url(url: str) -> dict[str, str]:
    """Direct audio URL so the UI can pre-listen to a candidate."""
    import yt_dlp
    from .core.resolvers import ydl_opts
    with yt_dlp.YoutubeDL(ydl_opts(format="bestaudio[ext=m4a]/bestaudio", noplaylist=True)) as ydl:
        return {"url": ydl.extract_info(url, download=False)["url"]}


def read_lines(path: str) -> list[str]:
    """Lines of a dropped .txt (one link or search per line)."""
    text = Path(path).read_text("utf-8-sig", errors="replace")
    return [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]


def export_tracks(sources: list[str] | None, sort: str, filters: dict[str, Any]) -> list[dict[str, Any]]:
    from . import export
    tracks = engine.library.ensure(sources) if sources else engine.library.tracks()
    return export.select(tracks, sort=sort, **filters)


def export_preview(sources: list[str] | None = None, format: str = "txt", sort: str = "playlist",
                   filters: dict[str, Any] | None = None, fields: list[str] | None = None) -> dict[str, Any]:
    from . import export
    tracks = export_tracks(sources, sort, filters or {})
    text = export.render(format, tracks, fields or config.load()["export_fields"], ", ".join(sources or ["Biblioteca"]))
    limit = 300_000
    return {"count": len(tracks), "text": text[:limit], "truncated": len(text) > limit}


def export_save(dest: str, sources: list[str] | None = None, format: str = "txt", sort: str = "playlist",
                filters: dict[str, Any] | None = None, fields: list[str] | None = None) -> dict[str, Any]:
    from . import export
    tracks = export_tracks(sources, sort, filters or {})
    text = export.render(format, tracks, fields or config.load()["export_fields"], ", ".join(sources or ["Biblioteca"]))
    # BOM for CSV (Excel) and TXT (Windows Notepad); plain UTF-8 for JSON
    Path(dest).write_text(text, encoding="utf-8" if format == "json" else "utf-8-sig", newline="")
    return {"path": dest, "count": len(tracks)}


def spotify_save(client_id: str, client_secret: str) -> dict[str, Any]:
    from .core import spotify
    spotify.save_credentials(client_id, client_secret)
    return spotify.test_connection()


def spotify_test() -> dict[str, Any]:
    from .core import spotify
    return spotify.test_connection()


def spotify_status() -> dict[str, bool]:
    from .core import spotify
    try:
        spotify.client()
        return {"configured": True}
    except RuntimeError:
        return {"configured": False}


def ai_list(text: str = "", image: str | None = None) -> list[str]:
    from .core import ai
    return ai.make_list(text, image)


def ai_save(key: str) -> dict[str, Any]:
    from .core import ai
    ai.save_key(key)
    return ai.test_connection()


def ai_test() -> dict[str, Any]:
    from .core import ai
    return ai.test_connection()


def ai_status() -> dict[str, bool]:
    from .core import ai
    try:
        ai.client()
        return {"configured": True}
    except RuntimeError:
        return {"configured": False}


YTDLP_ZIP = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"


def update_ytdlp() -> dict[str, Any]:
    """yt-dlp breaks when YouTube changes: update it without reinstalling the app."""
    if getattr(sys, "frozen", False):
        dest = config.data_dir() / "yt-dlp.pyz"
        tmp = dest.with_suffix(".tmp")
        with urllib.request.urlopen(YTDLP_ZIP, timeout=120) as r:
            tmp.write_bytes(r.read())
        tmp.replace(dest)  # loaded at the next start (see __main__)
        return {"ok": True, "message": "Motor de descarga actualizado. Reiniciá Deckr para usarlo."}
    out = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"],
                         capture_output=True, text=True, timeout=600)
    if out.returncode:
        return {"ok": False, "message": out.stderr[-500:]}
    return {"ok": True, "message": "Motor de descarga actualizado. Reiniciá Deckr para usarlo."}


def normalize(path: str) -> dict[str, str]:
    from .analysis.loudness import normalize as n
    return {"path": str(n(Path(path), config.load()["normalize_target_lufs"]))}


METHODS: dict[str, Callable[..., Any]] = {
    "ping": ping, "detect": detect, "preview": preview, "stream_url": stream_url, "read_lines": read_lines,
    "enqueue": lambda inputs, format=None, folder=None: engine.manager.enqueue(inputs, format, folder),
    "jobs": lambda: engine.manager.all_jobs(),
    "job_pause": lambda id: engine.manager.pause(id),
    "job_cancel": lambda id: engine.manager.cancel(id),
    "job_retry": lambda id: engine.manager.retry(id),
    "job_choose": lambda id, url: engine.manager.choose(id, url),
    "jobs_clear": lambda: engine.manager.clear_finished(),
    "library": lambda: engine.library.tracks(),
    "analyze": lambda paths, write_tags=None, force=False: engine.library.analyze(paths, write_tags, force),
    "edit_tags": lambda path, fields: engine.library.edit_tags(path, fields),
    "forget": lambda paths: [engine.library.db.forget_analysis(p) for p in paths] and None,
    "normalize": normalize,
    "export_preview": export_preview, "export_save": export_save,
    "get_config": config.load, "set_config": lambda changes: config.save(changes),
    "spotify_save": spotify_save, "spotify_test": spotify_test, "spotify_status": spotify_status,
    "ai_list": ai_list, "ai_save": ai_save, "ai_status": ai_status, "ai_test": ai_test,
    "update_ytdlp": update_ytdlp,
}


def handle(line: str) -> dict[str, Any]:
    """Run one request line and return the response object. Never raises."""
    try:
        req = json.loads(line.lstrip("﻿"))  # some shells (PowerShell 5.1) prepend a BOM
    except json.JSONDecodeError as e:
        return {"id": None, "error": {"code": -32700, "message": f"JSON inválido: {e}"}}
    req_id = req.get("id")
    fn = METHODS.get(req.get("method"))
    if fn is None:
        return {"id": req_id, "error": {"code": -32601, "message": f"Método desconocido: {req.get('method')}"}}
    try:
        return {"id": req_id, "result": fn(**req.get("params", {}))}
    except Exception as e:  # one failing request must not kill the engine
        log.exception("Fallo en %s", req.get("method"))
        from .core.downloader import friendly
        return {"id": req_id, "error": {"code": -32000, "message": friendly(e)[0]}}


def setup_logging() -> None:
    logs = config.data_dir() / "logs"
    logs.mkdir(exist_ok=True)
    handler = RotatingFileHandler(logs / "djdl.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def serve() -> None:
    """Read requests from stdin until it closes (the app exited)."""
    setup_logging()
    # Import the heavy modules here, once: yt-dlp imported from several request threads at once deadlocks.
    # Requests sent meanwhile simply wait in the pipe.
    engine._parts()
    _ytdlp_version()
    from .core import matcher, spotify  # noqa: F401
    log.info("Motor iniciado v%s", __version__)
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    threads = []
    for line in sys.stdin:
        if line.strip():
            t = threading.Thread(target=lambda l=line: _write(handle(l)), daemon=True)
            t.start()
            threads.append(t)
            threads = [t for t in threads if t.is_alive()]
    for t in threads:  # stdin closed: answer what is pending, then exit
        t.join(timeout=5)
