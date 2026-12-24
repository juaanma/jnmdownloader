"""Detect what a link (or text) is and list the tracks behind it.

Every track becomes an "entry": {source_id, url, title, artist, duration, thumbnail, meta}
`meta` holds known tags (from Spotify) and `query` marks entries that still need matching.
"""

import copy
import logging
import re
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import yt_dlp

from .. import config

log = logging.getLogger(__name__)


def detect(text: str) -> dict[str, str]:
    """Platform + kind of an input line, without network access."""
    text = text.strip()
    m = re.search(r"(?:open\.spotify\.com/(?:intl-\w+/)?|spotify:)(track|album|playlist|artist)[/:]([A-Za-z0-9]+)", text)
    if m:
        return {"platform": "spotify", "kind": m.group(1), "id": m.group(2)}
    if not re.match(r"https?://", text):
        return {"platform": "search", "kind": "track", "id": text}
    url = urlparse(text)
    host = url.netloc.lower().removeprefix("www.").removeprefix("m.")
    if host in ("youtube.com", "music.youtube.com", "youtu.be"):
        platform = "youtube_music" if host == "music.youtube.com" else "youtube"
        query = parse_qs(url.query)
        if url.path == "/playlist" or ("list" in query and "v" not in query and host != "youtu.be"):
            kind = "playlist"
        elif re.match(r"^/(@|channel/|c/|user/)", url.path):
            kind = "channel"
        elif url.path.startswith("/browse/"):
            kind = "album"
        else:
            kind = "track"
        return {"platform": platform, "kind": kind, "id": text}
    if host.endswith("soundcloud.com"):
        return {"platform": "soundcloud", "kind": "playlist" if "/sets/" in url.path else "track", "id": text}
    return {"platform": "other", "kind": "track", "id": text}


def ydl_opts(**extra: Any) -> dict[str, Any]:
    """Base yt-dlp options shared by preview, search and download."""
    browser = config.load().get("cookies_browser")
    if browser and not _cookies_readable(browser):
        browser = ""
    return {"quiet": True, "no_warnings": True, "noprogress": True, "js_runtimes": config.js_runtimes(),
            "ffmpeg_location": config.find_tool("ffmpeg"),
            **({"cookiesfrombrowser": (browser,)} if browser else {}), **extra}


_cookie_check: dict[str, tuple[bool, float]] = {}


def _cookies_readable(browser: str) -> bool:
    """Unreadable cookies (Chrome/Edge open) made every download fail: then go on without them.
    Checked again after a minute, in case the browser was closed."""
    ok, at = _cookie_check.get(browser, (False, 0.0))
    if time.monotonic() - at > 60:
        try:
            yt_dlp.cookies.extract_cookies_from_browser(browser)
            ok = True
        except Exception as e:
            log.warning("No se pudieron leer las cookies de %s, se sigue sin cookies: %s", browser, e)
            ok = False
        _cookie_check[browser] = (ok, time.monotonic())
    return ok


def _best_thumb(info: dict[str, Any]) -> str | None:
    thumbs = [t for t in info.get("thumbnails") or [] if t.get("url")]
    if thumbs:
        return max(thumbs, key=lambda t: (t.get("width") or 0) * (t.get("height") or 0))["url"]
    return info.get("thumbnail")


def _entry(info: dict[str, Any]) -> dict[str, Any]:
    extractor = (info.get("ie_key") or info.get("extractor_key") or "web").lower()
    if extractor.startswith("youtube"):
        extractor = "youtube"
    url = info.get("webpage_url") or info.get("url")
    if extractor == "youtube" and info.get("id"):
        url = f"https://www.youtube.com/watch?v={info['id']}"
    return {
        "source_id": f"{extractor}:{info.get('id') or url}",
        "url": url,
        "title": info.get("track") or info.get("title") or "",
        "artist": info.get("artist") or (info.get("artists") or [None])[0] or info.get("uploader") or info.get("channel") or "",
        "duration": info.get("duration"),
        "thumbnail": _best_thumb(info),
        "meta": {},
    }


_cache: dict[tuple[bool, str], tuple[float, dict[str, Any]]] = {}


def resolve(text: str, enrich: bool = True) -> dict[str, Any]:
    """List the tracks behind an input. Cached 10 min so a link is not read again and again
    (Spotify blocks apps that make too many requests). enrich=False: lighter read, for previews."""
    for key in ((True, text), (False, text))[: 1 if enrich else 2]:  # a full read also serves a preview
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < 600:
            return copy.deepcopy(hit[1])
    result = _resolve(text, enrich)
    _cache[(enrich, text)] = (time.monotonic(), result)
    return copy.deepcopy(result)


def _resolve(text: str, enrich: bool) -> dict[str, Any]:
    """Full pagination: big playlists are not cut."""
    kind = detect(text)
    if kind["platform"] == "spotify":
        from . import spotify
        return spotify.resolve(kind["kind"], kind["id"], enrich)
    if kind["platform"] == "search":
        title = text.strip()
        entry = {"source_id": f"search:{title.lower()}", "url": None, "title": title, "artist": "",
                 "duration": None, "thumbnail": None, "meta": {}, "query": title}
        return {**kind, "title": title, "uploader": "", "thumbnail": None, "entries": [entry]}

    url = text.strip()
    if kind["kind"] == "channel" and not re.search(r"/(videos|streams|shorts|releases|playlists)/?$", url):
        url = url.rstrip("/") + "/videos"
    with yt_dlp.YoutubeDL(ydl_opts(extract_flat="in_playlist", noplaylist=kind["kind"] == "track")) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") in ("playlist", "multi_video"):
        entries = [_entry(e) for e in info.get("entries") or [] if e and e.get("_type") != "playlist"]
        kind["kind"] = "playlist" if kind["kind"] == "track" else kind["kind"]
        return {**kind, "title": info.get("title") or "", "uploader": info.get("uploader") or info.get("channel") or "",
                "thumbnail": _best_thumb(info) or next((e["thumbnail"] for e in entries if e["thumbnail"]), None),
                "entries": entries}
    entry = _entry(info)
    return {**kind, "title": entry["title"], "uploader": entry["artist"], "thumbnail": entry["thumbnail"],
            "entries": [entry]}


def preview(text: str) -> dict[str, Any]:
    """What the UI shows before confirming: cover, name, number of tracks (no full track list)."""
    r = resolve(text.strip(), enrich=False)
    return {k: r[k] for k in ("platform", "kind", "title", "uploader", "thumbnail")} | {
        "count": len(r["entries"]),
        "duration": sum(e["duration"] or 0 for e in r["entries"]),
    }
