"""Bugs found in real use (2026-12-16)."""

from pathlib import Path

import pytest
import spotipy

from djdl.core import downloader, spotify
from djdl.storage.db import DB


class _Limited:
    def __getattr__(self, name):
        def call(*a, **k):
            raise spotipy.SpotifyException(429, -1, "rate limited", headers={"Retry-After": "83163"})
        return call


def test_spotify_rate_limit_fails_fast_with_clear_message(monkeypatch):
    """Spotify said 'retry after 23 h': the app hung on 'Leyendo link' instead of telling the user."""
    monkeypatch.setattr(spotify, "client", lambda: _Limited())
    with pytest.raises(RuntimeError, match="23 h 6 min"):
        spotify.resolve("playlist", "abc")


def test_spotify_client_does_not_retry_429(monkeypatch):
    monkeypatch.setenv("SPOTIPY_CLIENT_ID", "x")
    monkeypatch.setenv("SPOTIPY_CLIENT_SECRET", "y")
    assert 429 not in spotify.client().status_forcelist


class _AgeRestricted:
    """Fake YoutubeDL: every video needs age confirmation."""
    calls: list[str] = []

    def __init__(self, opts):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        _AgeRestricted.calls.append(url)
        raise Exception("ERROR: [youtube] x: Sign in to confirm your age")


def test_unusable_match_tries_next_candidate_then_review(tmp_path, monkeypatch):
    """An age-restricted match ended in 'error'; it must try the next good candidate."""
    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", _AgeRestricted)
    m = downloader.Manager(lambda *a: None, DB(tmp_path / "db.sqlite"))
    batch = downloader.Batch("b", "Lista", "playlist", tmp_path, {**downloader.config.load(), "match_threshold": 75})
    job = downloader.Job("j", 1, {"source_id": "spotify:1", "title": "Song", "artist": "A", "query": "A Song",
                                  "url": None, "meta": {}}, batch)
    job.candidates = [{"url": "u1", "score": 95}, {"url": "u2", "score": 80}, {"url": "u3", "score": 40}]
    batch.jobs.append(job)
    m._run(job)
    assert _AgeRestricted.calls == ["u1", "u2"]  # u3 is below the threshold: never auto-downloaded
    assert job.status == "review"


def test_m3u8_with_files_on_another_drive(tmp_path, monkeypatch):
    """Cancelling crashed with 'path is on mount C:, start on mount D:' while writing the .m3u8."""
    def relpath(*a):
        raise ValueError("path is on mount 'C:', start on mount 'D:'")
    monkeypatch.setattr(downloader.os.path, "relpath", relpath)
    m = downloader.Manager(lambda *a: None, DB(tmp_path / "db.sqlite"))
    batch = downloader.Batch("b", "Lista", "playlist", tmp_path, downloader.config.load())
    job = downloader.Job("j", 1, {"source_id": "x", "title": "T", "artist": "A", "meta": {}}, batch,
                         status="done", path="C:\\Musica\\A - T.mp3")
    batch.jobs.append(job)
    m._batch_check(batch)
    m3u = Path(tmp_path) / "Lista" / "Lista.m3u8"
    assert "C:\\Musica\\A - T.mp3" in m3u.read_text("utf-8")
