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
    monkeypatch.setattr(spotify, "_embed", lambda *a: (_ for _ in ()).throw(RuntimeError("offline")))
    with pytest.raises(RuntimeError, match="23 h 6 min"):
        spotify.resolve("playlist", "abc")


_ALBUM = {"title": "Random Access Memories", "subtitle": "Daft Punk",
          "visualIdentity": {"image": [{"url": "small", "maxWidth": 64}, {"url": "big", "maxWidth": 640}]},
          "trackList": [{"uri": "spotify:track:aaa", "title": "Get Lucky (Radio Edit)", "entityType": "track",
                         "subtitle": "Daft Punk,\xa0Pharrell Williams,\xa0Nile Rodgers", "duration": 248000}]}


def test_spotify_without_credentials_reads_public_page(monkeypatch):
    """Other people install the app and have no Spotify keys: links must still work."""
    monkeypatch.setattr(spotify, "_embed", lambda kind, id: _ALBUM)
    r = spotify.resolve("album", "x")
    (e,) = r["entries"]
    assert r["title"] == "Random Access Memories" and r["thumbnail"] == "big"
    assert e["source_id"] == "spotify:aaa" and e["duration"] == 248 and e["thumbnail"] == "big"
    assert e["artist"] == "Daft Punk, Pharrell Williams, Nile Rodgers"
    assert (e["meta"]["title"], e["meta"]["version"], e["meta"]["album"], e["meta"]["tracknumber"]) == \
        ("Get Lucky", "Radio Edit", "Random Access Memories", 1)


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



def test_bot_check_does_not_try_other_candidates(tmp_path, monkeypatch):
    """'Not a bot' blocks every video: trying each candidate only made the error take minutes."""
    class Bot(_AgeRestricted):
        def extract_info(self, url, download=False):
            _AgeRestricted.calls.append(url)
            raise Exception("ERROR: [youtube] x: Sign in to confirm you're not a bot. Use --cookies-from-browser")
    _AgeRestricted.calls = []
    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", Bot)
    m = downloader.Manager(lambda *a: None, DB(tmp_path / "db.sqlite"))
    batch = downloader.Batch("b", "Lista", "playlist", tmp_path, {**downloader.config.load(), "match_threshold": 75})
    job = downloader.Job("j", 1, {"source_id": "spotify:1", "title": "Song", "artist": "A", "query": "A Song",
                                  "url": None, "meta": {}}, batch)
    job.candidates = [{"url": "u1", "score": 95}, {"url": "u2", "score": 80}]
    batch.jobs.append(job)
    m._run(job)
    assert _AgeRestricted.calls == ["u1"]
    assert job.status == "error" and "Cookies de YouTube" in job.error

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


def test_unreadable_cookies_do_not_block_downloads(monkeypatch):
    """With Edge open, 'Could not copy Chrome cookie database' made every download fail."""
    from djdl.core import resolvers
    def locked(browser):
        raise Exception("Could not copy Chrome cookie database")
    monkeypatch.setattr(resolvers.yt_dlp.cookies, "extract_cookies_from_browser", locked)
    monkeypatch.setattr(resolvers.config, "load", lambda: {"cookies_browser": "edge"})
    resolvers._cookie_check.clear()
    assert "cookiesfrombrowser" not in resolvers.ydl_opts()
