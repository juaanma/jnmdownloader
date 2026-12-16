"""Find the right YouTube audio for a track known only by its metadata (Spotify or a text search).

Score 0-100 per candidate = title similarity (45) + artist similarity (30) + duration (20)
+ bonuses (official/Topic, ISRC hit) - penalties (unwanted versions, wrong mix name).
Candidates more than 5 s off the original duration are discarded.
"""

import logging
import re
from typing import Any

import yt_dlp
from rapidfuzz import fuzz
from rapidfuzz.utils import default_process

from . import resolvers

log = logging.getLogger(__name__)

# Versions a DJ does not want unless the original title asks for them.
UNWANTED = ["live", "cover", "remix", "sped up", "slowed", "nightcore", "karaoke", "8d", "reaction", "reverb",
            "bass boosted", "acoustic", "instrumental", "tutorial", "lyrics video", "1 hour", "loop"]
# Mix names that must match exactly: Extended vs Radio Edit is a different track for a DJ.
# ("Original Mix" / "Remaster" are left out: they name the default version, YouTube often omits them.)
MIX_WORDS = ["extended", "radio edit", "radio mix", "club mix", "vip", "dub", "edit", "remix",
             "instrumental", "acapella", "rework", "bootleg"]


def _norm(s: str) -> str:
    return default_process(s or "")


def _has(word: str, text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text) is not None


def target_from(entry: dict[str, Any]) -> dict[str, Any]:
    """What we are looking for, from Spotify metadata or from 'Artist - Title' text."""
    meta = entry.get("meta") or {}
    title, artist = meta.get("title") or entry.get("title") or "", meta.get("artist") or entry.get("artist") or ""
    if not meta and " - " in title and not artist:
        artist, title = (s.strip() for s in title.split(" - ", 1))
    version = meta.get("version") or ""
    return {"title": title, "artist": artist, "version": version, "duration": entry.get("duration"),
            "isrc": meta.get("isrc"), "full": f"{title} {version}".strip()}


def score(target: dict[str, Any], cand: dict[str, Any]) -> float | None:
    """0-100, or None when the duration rules the candidate out."""
    t_full, c_title = _norm(target["full"]), _norm(cand["title"])
    c_all = _norm(f"{cand['title']} {cand['channel']}")
    if target["duration"] and cand.get("duration"):
        diff = abs(target["duration"] - cand["duration"])
        if diff > 5:
            return None
        dur = 20.0 if diff <= 2 else 20.0 * (1 - (diff - 2) / 3)
    else:
        dur = 10.0  # unknown: neutral

    title = fuzz.token_set_ratio(t_full, c_title) * 0.45
    artists = [a for a in re.split(r",|&| feat\.? | ft\.? | x ", target["artist"].lower()) if a.strip()] or [""]
    artist_ratio = max(fuzz.partial_ratio(_norm(a), c_all) for a in artists) if target["artist"] else 50.0
    artist = artist_ratio * 0.30

    s = title + artist + dur
    if target["artist"] and artist_ratio < 60:  # same title by someone else is usually another song
        s -= 20
    channel = cand["channel"].lower()
    if channel.endswith(" - topic") or "official audio" in cand["title"].lower() or cand.get("source") == "ytmusic":
        s += 5
    if cand.get("isrc_hit"):
        s += 15
    for word in UNWANTED:
        if _has(word, c_title) and not _has(word, t_full):
            s -= 30
    for word in MIX_WORDS:
        if _has(word, t_full) and not _has(word, c_title):
            s -= 20
        elif _has(word, c_title) and not _has(word, t_full) and word not in UNWANTED:
            s -= 15
    return max(0.0, min(100.0, round(s, 1)))


def _ytmusic(query: str, isrc_hit: bool = False) -> list[dict[str, Any]]:
    from ytmusicapi import YTMusic
    try:
        results = YTMusic().search(query, filter="songs", limit=10)
    except Exception as e:
        log.warning("YouTube Music no respondió: %s", e)
        return []
    return [{"url": f"https://music.youtube.com/watch?v={r['videoId']}", "title": r.get("title") or "",
             "channel": ", ".join(a["name"] for a in r.get("artists") or []),
             "duration": r.get("duration_seconds"), "source": "ytmusic", "isrc_hit": isrc_hit,
             "thumbnail": (r.get("thumbnails") or [{}])[-1].get("url")}
            for r in results if r.get("videoId")]


def _youtube(query: str) -> list[dict[str, Any]]:
    with yt_dlp.YoutubeDL(resolvers.ydl_opts(extract_flat="in_playlist")) as ydl:
        info = ydl.extract_info(f"ytsearch8:{query}", download=False)
    return [{"url": f"https://www.youtube.com/watch?v={e['id']}", "title": e.get("title") or "",
             "channel": e.get("channel") or e.get("uploader") or "", "duration": e.get("duration"),
             "source": "youtube", "thumbnail": (e.get("thumbnails") or [{}])[-1].get("url")}
            for e in info.get("entries") or [] if e and e.get("id")]


def rank(target: dict[str, Any], candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scored candidates, best first, duplicates (same video) merged."""
    seen: dict[str, dict[str, Any]] = {}
    for c in candidates:
        vid = c["url"].split("v=")[-1]
        s = score(target, c)
        if s is not None and (vid not in seen or s > seen[vid]["score"]):
            seen[vid] = {**c, "score": s}
    return sorted(seen.values(), key=lambda c: -c["score"])


def match(entry: dict[str, Any], threshold: float) -> dict[str, Any]:
    """Best candidate above the threshold (or None) and the ranked list for manual review."""
    target = target_from(entry)
    query = f"{target['artist']} {target['full']}".strip()
    cands = _ytmusic(target["isrc"], isrc_hit=True)[:1] if target["isrc"] else []  # only the top hit is the ISRC
    cands += _ytmusic(query)
    ranked = rank(target, cands)
    if not ranked or ranked[0]["score"] < threshold:  # YouTube as backup
        try:
            ranked = rank(target, cands + _youtube(query))
        except Exception as e:
            log.warning("Búsqueda en YouTube falló: %s", e)
    best = ranked[0] if ranked and ranked[0]["score"] >= threshold else None
    return {"best": best, "candidates": ranked[:10]}
