"""Read and write tags + embedded cover for MP3, AIFF, WAV, FLAC, M4A and Opus.

Field names (all optional): title, artist, albumartist, album, tracknumber, date, genre,
label, isrc, bpm, key, comment.  Key goes to the standard field (TKEY / INITIALKEY), which
Rekordbox, Serato, Traktor and VirtualDJ all read.
"""

import base64
from pathlib import Path
from typing import Any

from mutagen import File as MutagenFile
from mutagen.aiff import AIFF
from mutagen.flac import FLAC, Picture
from mutagen.id3 import (APIC, COMM, ID3, TALB, TBPM, TCON, TDRC, TIT2, TKEY, TPE1, TPE2, TPUB, TRCK, TSRC,
                         ID3NoHeaderError)
from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm
from mutagen.oggopus import OggOpus
from mutagen.wave import WAVE

_ID3 = {"title": TIT2, "artist": TPE1, "albumartist": TPE2, "album": TALB, "tracknumber": TRCK, "date": TDRC,
        "genre": TCON, "label": TPUB, "isrc": TSRC, "bpm": TBPM, "key": TKEY}
_VORBIS = {"title": "TITLE", "artist": "ARTIST", "albumartist": "ALBUMARTIST", "album": "ALBUM",
           "tracknumber": "TRACKNUMBER", "date": "DATE", "genre": "GENRE", "label": "LABEL", "isrc": "ISRC",
           "bpm": "BPM", "key": "INITIALKEY", "comment": "COMMENT"}
_MP4 = {"title": "\xa9nam", "artist": "\xa9ART", "albumartist": "aART", "album": "\xa9alb", "date": "\xa9day",
        "genre": "\xa9gen", "comment": "\xa9cmt"}
_MP4_FREE = {"label": "LABEL", "isrc": "ISRC", "key": "initialkey"}
_FREE = "----:com.apple.iTunes:"


def _cover_picture(cover: bytes) -> Picture:
    pic = Picture()
    pic.type, pic.mime, pic.data = 3, "image/jpeg", cover
    return pic


def _write_id3(tags: ID3, fields: dict[str, Any], cover: bytes | None) -> None:
    for name, frame in _ID3.items():
        if fields.get(name) not in (None, ""):
            value = str(round(float(fields[name]))) if name == "bpm" else str(fields[name])
            tags.setall(frame.__name__, [frame(encoding=3, text=value)])
    if fields.get("comment"):
        tags.setall("COMM", [COMM(encoding=3, lang="eng", desc="", text=str(fields["comment"]))])
    if cover:
        tags.setall("APIC", [APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=cover)])


def write_tags(path: Path | str, fields: dict[str, Any], cover: bytes | None = None) -> None:
    """Merge the given fields into the file's tags (other existing tags are kept)."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".mp3":
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        _write_id3(tags, fields, cover)
        tags.save(path, v2_version=3)  # ID3v2.3: the version every DJ software reads
    elif ext in (".aiff", ".aif", ".wav"):
        audio = AIFF(path) if ext != ".wav" else WAVE(path)
        if audio.tags is None:
            audio.add_tags()
        _write_id3(audio.tags, fields, cover)
        audio.save(v2_version=3)
    elif ext in (".flac", ".opus", ".ogg"):
        audio = FLAC(path) if ext == ".flac" else OggOpus(path)
        for name, key in _VORBIS.items():
            if fields.get(name) not in (None, ""):
                audio[key] = str(round(float(fields[name]))) if name == "bpm" else str(fields[name])
        if cover and isinstance(audio, FLAC):
            audio.clear_pictures()
            audio.add_picture(_cover_picture(cover))
        elif cover:
            audio["METADATA_BLOCK_PICTURE"] = base64.b64encode(_cover_picture(cover).write()).decode()
        audio.save()
    elif ext in (".m4a", ".mp4", ".aac"):
        audio = MP4(path)
        if audio.tags is None:
            audio.add_tags()
        for name, key in _MP4.items():
            if fields.get(name) not in (None, ""):
                audio.tags[key] = [str(fields[name])]
        for name, key in _MP4_FREE.items():
            if fields.get(name) not in (None, ""):
                audio.tags[_FREE + key] = [MP4FreeForm(str(fields[name]).encode())]
        if fields.get("tracknumber"):
            audio.tags["trkn"] = [(int(str(fields["tracknumber"]).split("/")[0]), 0)]
        if fields.get("bpm"):
            audio.tags["tmpo"] = [round(float(fields["bpm"]))]
        if cover:
            audio.tags["covr"] = [MP4Cover(cover, MP4Cover.FORMAT_JPEG)]
        audio.save()
    else:
        raise ValueError(f"Formato no soportado para tags: {ext}")


def read_tags(path: Path | str) -> dict[str, Any]:
    """Common fields as plain strings (empty when missing). Never raises on odd files."""
    try:
        audio = MutagenFile(path, easy=False)
    except Exception:
        return {}
    if audio is None or audio.tags is None:
        return {}
    tags, out = audio.tags, {}
    if isinstance(tags, ID3):
        for name, frame in _ID3.items():
            if frame.__name__ in tags:
                out[name] = str(tags[frame.__name__].text[0])
        comm = tags.getall("COMM")
        if comm:
            out["comment"] = str(comm[0].text[0]) if comm[0].text else ""
    elif isinstance(audio, MP4):
        for name, key in _MP4.items():
            if key in tags:
                out[name] = str(tags[key][0])
        for name, key in _MP4_FREE.items():
            if _FREE + key in tags:
                out[name] = bytes(tags[_FREE + key][0]).decode(errors="replace")
        if "tmpo" in tags:
            out["bpm"] = str(tags["tmpo"][0])
        if "trkn" in tags:
            out["tracknumber"] = str(tags["trkn"][0][0])
    else:  # Vorbis comments (FLAC / Opus / Ogg)
        for name, key in _VORBIS.items():
            if key in tags:
                out[name] = str(tags[key][0])
        if "KEY" in tags and "key" not in out:
            out["key"] = str(tags["KEY"][0])
    return out


def read_cover(path: Path | str) -> bytes | None:
    """Embedded cover image bytes, if any."""
    try:
        audio = MutagenFile(path)
    except Exception:
        return None
    if audio is None or audio.tags is None:
        return None
    if isinstance(audio.tags, ID3):
        apic = audio.tags.getall("APIC")
        return apic[0].data if apic else None
    if isinstance(audio, MP4):
        covr = audio.tags.get("covr")
        return bytes(covr[0]) if covr else None
    if isinstance(audio, FLAC):
        return audio.pictures[0].data if audio.pictures else None
    block = audio.tags.get("METADATA_BLOCK_PICTURE")
    return Picture(base64.b64decode(block[0])).data if block else None
