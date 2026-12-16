"""Filter, sort and export analyzed tracks to TXT, CSV (Excel in Spanish) and JSON."""

import csv
import io
import json
from collections import Counter
from datetime import datetime
from typing import Any

from ..analysis import keys, quality

LABELS = {
    "artist": "Artista", "title": "Título", "version": "Versión", "album": "Álbum", "label": "Sello", "year": "Año",
    "genre": "Género", "bpm": "BPM", "key": "Key", "camelot": "Camelot", "energy": "Energía", "lufs": "LUFS",
    "true_peak": "Pico (dBTP)", "duration": "Duración", "format": "Formato", "quality": "Calidad", "isrc": "ISRC",
    "source": "Fuente", "path": "Archivo",
}
SORTS = ("playlist", "bpm", "camelot", "energy", "artist")


def mmss(seconds: float | None) -> str:
    s = int(round(seconds or 0))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _camelot_key(code: str | None) -> tuple[int, str]:
    return (int(code[:-1]), code[-1]) if code else (99, "")


def select(tracks: list[dict[str, Any]], sort: str = "playlist", bpm_min: float | None = None,
           bpm_max: float | None = None, keys_in: list[str] | None = None, compatible_with: str | None = None,
           min_quality: str | None = None) -> list[dict[str, Any]]:
    """Filters (BPM range, Camelot codes or harmonic neighbours, minimum quality) then sort."""
    wanted = {k.upper() for k in keys_in or []} | set(keys.compatible(compatible_with) if compatible_with else [])
    out = [t for t in tracks
           if (bpm_min is None or (t.get("bpm") or 0) >= bpm_min)
           and (bpm_max is None or (t.get("bpm") or 0) <= bpm_max)
           and (not wanted or (t.get("camelot") or "").upper() in wanted)
           and (not min_quality or quality.rank(t.get("quality", "")) >= quality.rank(min_quality))]
    if sort == "bpm":
        out.sort(key=lambda t: t.get("bpm") or 0)
    elif sort == "camelot":
        out.sort(key=lambda t: (_camelot_key(t.get("camelot")), t.get("bpm") or 0))
    elif sort == "energy":
        out.sort(key=lambda t: (t.get("energy") or 0, t.get("bpm") or 0))
    elif sort == "artist":
        out.sort(key=lambda t: ((t.get("artist") or "").lower(), (t.get("title") or "").lower()))
    return out


def value(t: dict[str, Any], field: str) -> str:
    """Human text for one field (shared by TXT and CSV)."""
    v = t.get(field)
    if field == "key":
        return f"{t['key']} ({t['camelot']})" if t.get("key") else ""
    if field == "bpm":
        return f"{v:.1f}" if v else ""
    if field == "energy":
        return f"{v}/10" if v else ""
    if field == "lufs":
        return f"{v} LUFS" if v is not None else ""
    if field == "duration":
        return mmss(v)
    if field == "format":
        sr = f" / {t['sample_rate'] / 1000:g} kHz" if t.get("sample_rate") else ""
        br = f" {t['bitrate']} kbps" if t.get("bitrate") else ""
        return f"{t.get('format', '')}{br}{sr}"
    if field == "quality":
        return f"{v} ({t['quality_note']})" if v and t.get("quality_note") else (v or "")
    return "" if v is None else str(v)


def summary(tracks: list[dict[str, Any]]) -> dict[str, Any]:
    bpms = [t["bpm"] for t in tracks if t.get("bpm")]
    return {
        "count": len(tracks), "duration": sum(t.get("duration") or 0 for t in tracks),
        "bpm_min": min(bpms) if bpms else None, "bpm_max": max(bpms) if bpms else None,
        "keys": Counter(t["camelot"] for t in tracks if t.get("camelot")).most_common(),
        "quality": Counter(t.get("quality") or "Desconocida" for t in tracks).most_common(),
    }


def to_txt(tracks: list[dict[str, Any]], fields: list[str], source: str = "") -> str:
    s = summary(tracks)
    line, thin = "=" * 60, "-" * 60
    out = [line, "DECKR - Exportación de biblioteca", f"Origen:   {source}" if source else "",
           f"Fecha:    {datetime.now():%d/%m/%Y %H:%M}",
           f"Temas:    {s['count']}        Duración total: {mmss(s['duration'])}",
           f"BPM:      {s['bpm_min']:.1f} - {s['bpm_max']:.1f}" if s["bpm_min"] else "BPM:      -",
           "Keys:     " + (", ".join(f"{k} x{n}" for k, n in sorted(s["keys"], key=lambda kn: _camelot_key(kn[0])))
                           or "-"),
           "Calidad:  " + " · ".join(f"{q} {n}" for q, n in s["quality"])]
    out = [l for l in out if l]
    pairs = [("album", "label"), ("year", "genre"), ("bpm", "key"), ("energy", "lufs"), ("duration", "format")]
    singles = ["quality", "isrc", "source", "path"]
    names = {"album": "Álbum:", "label": "Sello:", "year": "Año:", "genre": "Género:", "bpm": "BPM:", "key": "Key:",
             "energy": "Energía:", "lufs": "Loudness:", "duration": "Duración:", "format": "Formato:",
             "quality": "Calidad:", "isrc": "ISRC:", "source": "Fuente:", "path": "Archivo:"}
    for i, t in enumerate(tracks, 1):
        title = t.get("title") or t.get("filename") or ""
        if t.get("version") and t["version"].lower() not in title.lower():
            title += f" ({t['version']})"
        head = f"{t['artist']} - {title}" if t.get("artist") and "artist" in fields else title
        out += [line, f"#{i:03d}  {head}", thin]
        for a, b in pairs:
            left = f"{names[a]:<12}{value(t, a) or '-'}" if a in fields else ""
            right = f"{names[b]:<10}{value(t, b) or '-'}" if b in fields else ""
            if left and right:
                out.append(f"{left[:26]:<27}{right}")  # long values are cut so the columns stay aligned
            elif left or right:
                out.append(left or f"{names[b]:<12}{value(t, b) or '-'}")
        out += [f"{names[f]:<12}{value(t, f)}" for f in singles if f in fields and value(t, f)]
    out.append(line)
    return "\n".join(out) + "\n"


def to_csv(tracks: list[dict[str, Any]], fields: list[str]) -> str:
    """';' separator and decimal comma: Excel in Spanish opens it right with a double click.
    Write the result with encoding 'utf-8-sig' (BOM) so accents show correctly."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow([LABELS.get(f, f) for f in fields])
    for t in tracks:
        row = []
        for f in fields:
            v = t.get(f)
            if f == "key":
                row.append(t.get("key", ""))
            elif f == "duration":
                row.append(mmss(v))
            elif f == "format":
                row.append(value(t, f))
            elif isinstance(v, float):
                row.append(f"{v:g}".replace(".", ","))
            else:
                row.append("" if v is None else v)
        w.writerow(row)
    return buf.getvalue()


def to_json(tracks: list[dict[str, Any]], fields: list[str]) -> str:
    return json.dumps([{f: t.get(f) for f in fields} for t in tracks], ensure_ascii=False, indent=2)


def render(fmt: str, tracks: list[dict[str, Any]], fields: list[str], source: str = "") -> str:
    if fmt == "txt":
        return to_txt(tracks, fields, source)
    if fmt == "csv":
        return to_csv(tracks, fields)
    if fmt == "json":
        return to_json(tracks, fields)
    raise ValueError(f"Formato de exportación desconocido: {fmt}")
