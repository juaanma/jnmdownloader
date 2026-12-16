"""User settings, data folder and external tools (ffmpeg, JS runtime) location."""

import os
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

DEFAULTS_FILE = Path(__file__).with_name("config.yaml")


def app_dir() -> Path:
    """Folder of the running app: next to the exe when frozen (bundled ffmpeg/deno live there)."""
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent


def data_dir() -> Path:
    """Per-user folder for config, database, logs and temporary downloads."""
    if os.environ.get("DJDL_HOME"):
        d = Path(os.environ["DJDL_HOME"])
    elif sys.platform == "win32":
        d = Path(os.environ.get("APPDATA", Path.home())) / "Deckr"
    elif sys.platform == "darwin":
        d = Path.home() / "Library" / "Application Support" / "Deckr"
    else:
        d = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Deckr"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _user_file() -> Path:
    return data_dir() / "config.yaml"


def load() -> dict[str, Any]:
    """Defaults merged with the user's saved changes."""
    cfg = yaml.safe_load(DEFAULTS_FILE.read_text("utf-8"))
    if _user_file().exists():
        cfg.update(yaml.safe_load(_user_file().read_text("utf-8")) or {})
    cfg["output_dir"] = cfg["output_dir"] or str(Path.home() / "Music" / "Deckr")
    return cfg


def save(changes: dict[str, Any]) -> dict[str, Any]:
    """Store only the keys the user changed; unknown keys are rejected."""
    defaults = yaml.safe_load(DEFAULTS_FILE.read_text("utf-8"))
    unknown = set(changes) - set(defaults)
    if unknown:
        raise ValueError(f"Opciones desconocidas: {', '.join(sorted(unknown))}")
    user = yaml.safe_load(_user_file().read_text("utf-8")) or {} if _user_file().exists() else {}
    user.update(changes)
    _user_file().write_text(yaml.safe_dump(user, allow_unicode=True), "utf-8")
    return load()


def find_tool(name: str) -> str | None:
    """A bundled copy next to the app wins over the one on PATH."""
    exe = name + (".exe" if sys.platform == "win32" else "")
    bundled = app_dir() / exe
    return str(bundled) if bundled.exists() else shutil.which(name)


def ffmpeg() -> str:
    path = find_tool("ffmpeg")
    if not path:
        raise RuntimeError(
            "No se encontró ffmpeg. Instalalo con: winget install Gyan.FFmpeg (Windows) "
            "o brew install ffmpeg (macOS), y reiniciá la app."
        )
    return path


def js_runtimes() -> dict[str, dict[str, str | None]]:
    """yt-dlp needs a JS runtime for YouTube: bundled deno, else deno/node from PATH."""
    return {name: {"path": find_tool(name)} for name in ("deno", "node") if find_tool(name)}
