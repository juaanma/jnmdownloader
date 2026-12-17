"""Spotify METADATA only, through the official Web API (Client Credentials). No audio, no DRM.

Credentials: SPOTIPY_CLIENT_ID / SPOTIPY_CLIENT_SECRET in a .env file (the app's data folder,
or engine/.env while developing). Never in the code. Without them, links are read from Spotify's
public embed page (names, artists, durations, cover), so the app works with zero setup.
"""

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

import spotipy
from dotenv import load_dotenv
from spotipy.oauth2 import SpotifyClientCredentials

from .. import config

_VERSION = re.compile(r"\b(mix|edit|remix|version|vip|dub|rework|bootleg|remaster(ed)?|live|instrumental|acapella)\b", re.I)


def env_file() -> Path:
    return config.data_dir() / ".env"


def client() -> spotipy.Spotify:
    load_dotenv(Path(__file__).parents[2] / ".env")  # engine/.env (development)
    load_dotenv(env_file(), override=True)
    cid, secret = os.environ.get("SPOTIPY_CLIENT_ID"), os.environ.get("SPOTIPY_CLIENT_SECRET")
    if not cid or not secret:
        raise RuntimeError("Faltan las credenciales de Spotify: cargalas en Configuración.")
    # 429 is NOT retried here: Spotify can answer "retry after 23 h" and spotipy would silently sleep that long
    return spotipy.Spotify(auth_manager=SpotifyClientCredentials(cid, secret), requests_timeout=20, retries=3,
                           status_forcelist=(500, 502, 503, 504))


def rate_limit_message(e: spotipy.SpotifyException) -> str:
    wait = int((e.headers or {}).get("Retry-After") or 0)
    when = f"{wait // 3600} h {wait % 3600 // 60} min" if wait >= 3600 else f"{max(1, wait // 60)} min"
    return (f"Spotify limitó temporalmente los pedidos de tu app (demasiados en poco tiempo). "
            f"Probá de nuevo en {when}. Mientras tanto podés usar links de YouTube o búsquedas «Artista - Título».")


def save_credentials(client_id: str, client_secret: str) -> None:
    """Store the keys in the user's private .env (outside the project, never committed)."""
    env_file().write_text(f"SPOTIPY_CLIENT_ID={client_id.strip()}\nSPOTIPY_CLIENT_SECRET={client_secret.strip()}\n",
                          encoding="utf-8")
    os.environ.pop("SPOTIPY_CLIENT_ID", None)
    os.environ.pop("SPOTIPY_CLIENT_SECRET", None)


def test_connection() -> dict[str, Any]:
    try:
        client().search("daft punk", limit=1, type="track")
        return {"ok": True, "message": "Conexión con Spotify correcta"}
    except spotipy.SpotifyException as e:
        if e.http_status == 429:
            return {"ok": False, "message": rate_limit_message(e)}
        return {"ok": False, "message": "Credenciales inválidas" if e.http_status in (400, 401) else str(e)}
    except Exception as e:
        return {"ok": False, "message": str(e)}


def split_version(name: str) -> tuple[str, str]:
    """'Song - Extended Mix' -> ('Song', 'Extended Mix'). Names without a version are left whole."""
    if " - " in name:
        head, tail = name.rsplit(" - ", 1)
        if _VERSION.search(tail):
            return head.strip(), tail.strip()
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", name)
    if m and _VERSION.search(m.group(2)):
        return m.group(1).strip(), m.group(2).strip()
    return name.strip(), ""


def _entry(t: dict[str, Any], album: dict[str, Any] | None, labels: dict[str, str], genres: dict[str, str]) -> dict[str, Any]:
    album = album or t.get("album") or {}
    title, version = split_version(t["name"])
    artists = [a["name"] for a in t.get("artists") or []]
    images = album.get("images") or []
    meta = {
        "title": title, "version": version, "artist": ", ".join(artists),
        "albumartist": (album.get("artists") or [{}])[0].get("name") or (artists[0] if artists else ""),
        "album": album.get("name"), "tracknumber": t.get("track_number"),
        "date": (album.get("release_date") or "")[:4], "isrc": (t.get("external_ids") or {}).get("isrc"),
        "label": labels.get(album.get("id") or ""),
        "genre": genres.get(((t.get("artists") or [{}])[0]).get("id") or ""),
        "source": (t.get("external_urls") or {}).get("spotify"),
    }
    return {"source_id": f"spotify:{t['id']}", "url": None, "title": t["name"], "artist": meta["artist"],
            "duration": (t.get("duration_ms") or 0) / 1000 or None,
            "thumbnail": max(images, key=lambda i: i.get("width") or 0)["url"] if images else None,
            "meta": meta, "query": f"{meta['artist']} {t['name']}"}


def _all(sp: spotipy.Spotify, page: dict[str, Any]) -> list[dict[str, Any]]:
    """Follow 'next' links: playlists of any size, not just the first 100."""
    items = list(page["items"])
    while page.get("next"):
        page = sp.next(page)
        items += page["items"]
    return items


def _enrich(sp: spotipy.Spotify, tracks: list[dict[str, Any]]) -> tuple[dict[str, str], dict[str, str]]:
    """Label per album and genre per artist, in batches (Spotify only has genres on artists)."""
    album_ids = list({t["album"]["id"] for t in tracks if (t.get("album") or {}).get("id")})
    artist_ids = list({t["artists"][0]["id"] for t in tracks if t.get("artists") and t["artists"][0].get("id")})
    labels, genres = {}, {}
    try:
        for i in range(0, len(album_ids), 20):
            for a in sp.albums(album_ids[i:i + 20])["albums"]:
                if a and a.get("label"):
                    labels[a["id"]] = a["label"]
        for i in range(0, len(artist_ids), 50):
            for a in sp.artists(artist_ids[i:i + 50])["artists"]:
                if a and a.get("genres"):
                    genres[a["id"]] = a["genres"][0].title()
    except spotipy.SpotifyException:
        pass  # label/genre are nice to have; never block the download for them
    return labels, genres


_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)


def _embed(kind: str, id: str) -> dict[str, Any]:
    """The entity JSON inside open.spotify.com/embed/<kind>/<id> (public, no login)."""
    req = urllib.request.Request(f"https://open.spotify.com/embed/{kind}/{id}", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read().decode("utf-8")
        return json.loads(_NEXT_DATA.search(html).group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except Exception as e:
        raise RuntimeError("No se pudo leer el link de Spotify. Revisá que sea público, o cargá tus credenciales "
                           "de Spotify en Configuración.") from e


def resolve_public(kind: str, id: str) -> dict[str, Any]:
    """Same result as resolve() from the embed page, shaped like Web API tracks so _entry() is reused.
    shortcut: Spotify caps the embed at 100 tracks per playlist and gives no ISRC/label/genre; credentials lift both."""
    e = _embed(kind, id)
    images = [{"url": i["url"], "width": i.get("maxWidth")} for i in (e.get("visualIdentity") or {}).get("image") or []]
    if kind == "track":
        artists = [a["name"] for a in e.get("artists") or []]
        album = {"images": images, "release_date": (e.get("releaseDate") or {}).get("isoString") or ""}
        rows = [(e["id"], e["title"], artists, e.get("duration"), None)]
        owner = ", ".join(artists)
    else:
        # only an album's tracks share its cover and name; a playlist's come from many albums
        album = {"name": e["title"], "images": images, "artists": [{"name": e.get("subtitle") or ""}]} if kind == "album" else {}
        rows = [(t["uri"].rsplit(":", 1)[-1], t["title"], (t.get("subtitle") or "").split(",\xa0"), t.get("duration"), n)
                for n, t in enumerate(e.get("trackList") or [], 1) if t.get("entityType", "track") == "track"]
        owner = e["title"] if kind == "artist" else e.get("subtitle") or ""
    tracks = [{"id": tid, "name": name, "artists": [{"name": a.strip()} for a in artists if a.strip()],
               "duration_ms": ms, "track_number": n if kind == "album" else None,
               "external_urls": {"spotify": f"https://open.spotify.com/track/{tid}"}} for tid, name, artists, ms, n in rows]
    thumb = max(images, key=lambda i: i.get("width") or 0)["url"] if images else None
    return {"platform": "spotify", "kind": kind, "id": id, "title": e["title"] + (" - Top" if kind == "artist" else ""),
            "uploader": owner, "thumbnail": thumb, "entries": [_entry(t, album, {}, {}) for t in tracks]}


def resolve(kind: str, id: str, enrich: bool = True) -> dict[str, Any]:
    """Tracks behind a Spotify link. enrich=False skips label/genre lookups (preview: fewer API calls)."""
    try:
        sp = client()
    except RuntimeError:  # no credentials: zero-setup path
        return resolve_public(kind, id)
    try:
        if kind == "track":
            t = sp.track(id)
            tracks, title, owner, images = [t], t["name"], ", ".join(a["name"] for a in t["artists"]), t["album"]["images"]
        elif kind == "album":
            album = sp.album(id)
            ids = [t["id"] for t in _all(sp, album["tracks"]) if t.get("id")]
            tracks = [t for i in range(0, len(ids), 50) for t in sp.tracks(ids[i:i + 50])["tracks"] if t]
            title, owner, images = album["name"], ", ".join(a["name"] for a in album["artists"]), album["images"]
        elif kind == "playlist":
            pl = sp.playlist(id, fields="name,images,owner(display_name)")
            items = _all(sp, sp.playlist_items(id, additional_types=("track",)))
            tracks = [it.get("track") or it.get("item") for it in items]
            tracks = [t for t in tracks if t and t.get("id") and t.get("type", "track") == "track" and not t.get("is_local")]
            title, owner, images = pl["name"], (pl.get("owner") or {}).get("display_name") or "", pl.get("images")
        elif kind == "artist":
            artist = sp.artist(id)
            tracks = sp.artist_top_tracks(id)["tracks"]
            title, owner, images = f"{artist['name']} - Top", artist["name"], artist.get("images")
        else:
            raise ValueError(f"Tipo de link de Spotify no soportado: {kind}")
    except spotipy.SpotifyException as e:
        if e.http_status in (404, 429):  # rate limited, or an editorial playlist the API hides: the embed still works
            try:
                return resolve_public(kind, id)
            except RuntimeError:
                pass  # keep the API's more precise message below
        if e.http_status == 429:
            raise RuntimeError(rate_limit_message(e)) from e
        if e.http_status == 404 and kind == "playlist":
            raise RuntimeError("Spotify no deja leer esta playlist (las playlists editoriales o generadas por "
                               "Spotify están bloqueadas para apps nuevas). Copiá los temas a una playlist tuya.") from e
        if e.http_status in (400, 401):
            raise RuntimeError("Credenciales de Spotify inválidas: revisalas en Configuración.") from e
        raise
    labels, genres = _enrich(sp, tracks) if enrich else ({}, {})
    entries = [_entry(t, None, labels, genres) for t in tracks]
    thumb = max(images, key=lambda i: i.get("width") or 0)["url"] if images else None
    return {"platform": "spotify", "kind": kind, "id": id, "title": title, "uploader": owner,
            "thumbnail": thumb, "entries": entries}
