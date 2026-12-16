import csv
import io
import json

from djdl import export

TRACKS = [
    {"artist": "B Artist", "title": "Two", "album": "Al", "label": "Lab", "year": "2024", "genre": "House", "bpm": 124.0,
     "key": "A minor", "camelot": "8A", "energy": 6, "lufs": -8.2, "true_peak": -0.5, "duration": 372, "format": "MP3",
     "bitrate": 320, "sample_rate": 44100, "quality": "Media", "quality_note": "corte ~16.0 kHz", "isrc": "X1",
     "source": "https://s", "path": "C:\\M\\two.mp3"},
    {"artist": "A Artist", "title": "One", "bpm": 128.0, "key": "E minor", "camelot": "9A", "energy": 8, "lufs": -7.0,
     "duration": 300, "format": "FLAC", "quality": "Lossless", "path": "C:\\M\\one.flac"},
    {"artist": "C Artist", "title": "Three", "bpm": 132.0, "key": "D major", "camelot": "10B", "energy": 4,
     "lufs": -9.0, "duration": 200, "format": "MP3", "quality": "Sospechoso", "path": "C:\\M\\three.mp3"},
]
FIELDS = ["artist", "title", "album", "label", "year", "genre", "bpm", "key", "energy", "lufs", "duration", "format",
          "quality", "isrc", "source", "path"]


def test_sorts():
    assert [t["title"] for t in export.select(TRACKS, "bpm")] == ["Two", "One", "Three"]
    assert [t["title"] for t in export.select(TRACKS, "camelot")] == ["Two", "One", "Three"]
    assert [t["title"] for t in export.select(TRACKS, "energy")] == ["Three", "Two", "One"]
    assert [t["title"] for t in export.select(TRACKS, "artist")] == ["One", "Two", "Three"]
    assert [t["title"] for t in export.select(TRACKS, "playlist")] == ["Two", "One", "Three"]


def test_filters():
    assert [t["title"] for t in export.select(TRACKS, bpm_min=125, bpm_max=130)] == ["One"]
    assert [t["title"] for t in export.select(TRACKS, compatible_with="8A")] == ["Two", "One"]
    assert [t["title"] for t in export.select(TRACKS, keys_in=["10b"])] == ["Three"]
    assert [t["title"] for t in export.select(TRACKS, min_quality="Media")] == ["Two", "One"]


def test_txt_block():
    txt = export.to_txt(TRACKS, FIELDS, "C:\\M")
    assert "#001  B Artist - Two" in txt
    assert "Key:      A minor (8A)" in txt
    assert "Energía:    6/10" in txt
    assert "Loudness: -8.2 LUFS" in txt
    assert "Formato:  MP3 320 kbps / 44.1 kHz" in txt
    assert "Duración:   6:12" in txt
    assert "Calidad:    Media (corte ~16.0 kHz)" in txt
    assert "Temas:    3" in txt
    assert "BPM:      124.0 - 132.0" in txt
    assert "Sospechoso 1" in txt


def test_txt_respects_fields():
    txt = export.to_txt(TRACKS, ["artist", "title", "bpm"], "")
    assert "BPM:" in txt and "Archivo:" not in txt and "Key:" not in txt


def test_csv_excel_spanish():
    text = export.to_csv(TRACKS, ["artist", "bpm", "lufs", "duration"])
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert rows[0] == ["Artista", "BPM", "LUFS", "Duración"]
    assert rows[1] == ["B Artist", "124", "-8,2", "6:12"]


def test_json():
    data = json.loads(export.to_json(TRACKS, ["title", "bpm"]))
    assert data[0] == {"title": "Two", "bpm": 124.0}

