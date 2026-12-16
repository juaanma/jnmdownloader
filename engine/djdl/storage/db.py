"""SQLite: download history (to never download twice) and analysis cache."""

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS downloads (
    source_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    created TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS downloads_sha ON downloads(sha256);
CREATE TABLE IF NOT EXISTS analysis (
    path TEXT PRIMARY KEY,
    mtime REAL NOT NULL,
    size INTEGER NOT NULL,
    data TEXT NOT NULL
);
"""


class DB:
    """Thread-safe wrapper: download workers and the analyzer share one connection."""

    def __init__(self, path: Path | str):
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_SCHEMA)

    def downloaded(self, source_id: str) -> str | None:
        """Path of a previous download of this source, if the file still exists."""
        with self._lock:
            row = self._conn.execute("SELECT path FROM downloads WHERE source_id=?", (source_id,)).fetchone()
        return row[0] if row and Path(row[0]).exists() else None

    def add_download(self, source_id: str, path: str, sha256: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO downloads(source_id, path, sha256) VALUES (?,?,?)",
                               (source_id, path, sha256))

    def cached_analysis(self, path: Path) -> dict[str, Any] | None:
        """Cached result, only if the file did not change since it was analyzed."""
        st = path.stat()
        with self._lock:
            row = self._conn.execute("SELECT mtime, size, data FROM analysis WHERE path=?", (str(path),)).fetchone()
        return json.loads(row[2]) if row and row[0] == st.st_mtime and row[1] == st.st_size else None

    def store_analysis(self, path: Path, data: dict[str, Any]) -> None:
        st = path.stat()
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO analysis(path, mtime, size, data) VALUES (?,?,?,?)",
                               (str(path), st.st_mtime, st.st_size, json.dumps(data, ensure_ascii=False)))

    def all_analysis(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT data FROM analysis").fetchall()
        return [json.loads(r[0]) for r in rows]

    def forget_analysis(self, path: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM analysis WHERE path=?", (path,))
