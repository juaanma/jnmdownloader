"""Tags, analysis and quality on real files generated with ffmpeg."""

import subprocess

import pytest

from conftest import make_audio, needs_ffmpeg
from djdl.analysis import quality
from djdl.analysis.library import analyze_file
from djdl.core.resolvers import detect
from djdl.core.tagger import read_cover, read_tags, write_tags

pytestmark = needs_ffmpeg

FORMATS = {
    "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], "flac": ["-c:a", "flac"], "wav": ["-c:a", "pcm_s16le"],
    "aiff": ["-c:a", "pcm_s16be"], "m4a": ["-c:a", "aac", "-b:a", "256k"], "opus": ["-c:a", "libopus"],
}


@pytest.fixture(scope="module")
def cover():
    out = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1",
                          "-f", "image2", "-c:v", "mjpeg", "pipe:1"], capture_output=True, check=True)
    return out.stdout


@pytest.mark.parametrize("ext", FORMATS)
def test_tags_roundtrip_every_format(tmp_path, cover, ext):
    f = make_audio(tmp_path / f"t.{ext}", seconds=2, codec=FORMATS[ext])
    fields = {"title": "Song (Extended Mix)", "artist": "Artist", "album": "Album", "albumartist": "Artist",
              "tracknumber": 3, "date": "2024", "genre": "Tech House", "label": "Label Rec", "isrc": "USABC2400001",
              "bpm": 128.0, "key": "Am", "comment": "8A | Fuente: https://x"}
    write_tags(f, fields, cover)
    tags = read_tags(f)
    for k in ("title", "artist", "album", "genre", "label", "isrc", "key"):
        assert tags.get(k) == fields[k], (ext, k, tags)
    assert tags["bpm"] == "128"
    assert read_cover(f) == cover


def test_analysis_on_synthetic_track(tmp_path):
    f = make_audio(tmp_path / "t.flac", seconds=40, bpm=128, codec=["-c:a", "flac"])
    r = analyze_file(str(f))
    assert abs(r["bpm"] - 128) <= 1
    assert r["camelot"] in ("8A", "8B")  # A-minor pad; relative major is acceptable for a synthetic pad
    assert 1 <= r["energy"] <= 10
    assert r["lufs"] is not None and -40 < r["lufs"] < 0
    assert r["quality"] == "Lossless"


def test_fake_320_detected_as_transcode(tmp_path):
    low = make_audio(tmp_path / "low.mp3", seconds=30, codec=["-c:a", "libmp3lame", "-b:a", "48k"])
    f = tmp_path / "fake320.mp3"  # what bad download sites do: re-encode a low-quality MP3 as "320"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(low), "-c:a", "libmp3lame", "-b:a", "320k", str(f)], check=True)
    r = analyze_file(str(f))
    assert r["quality"] == "Sospechoso", r["quality_note"]
    assert r["cutoff_hz"] < 17000


def test_quality_classification():
    assert quality.classify("mp3", 320, 44100, 20000)[0] == "Alta"
    assert quality.classify("mp3", 320, 44100, 16000)[0] == "Sospechoso"
    assert quality.classify("mp3", 192, 44100, 16500)[0] == "Media"
    assert quality.classify("mp3", 128, 44100, 15000)[0] == "Baja"
    assert quality.classify("flac", 900, 44100, 21500)[0] == "Lossless"
    assert quality.classify("flac", 900, 44100, 21000, sharp=False)[0] == "Lossless"  # gentle natural roll-off
    assert quality.classify("flac", 900, 44100, 16000, sharp=True)[0] == "Sospechoso"
    assert quality.classify("pcm_s16be", 1536, 48000, 20000, sharp=True)[0] == "Sospechoso"  # AIFF from opus


def test_lossless_from_lossy_source_is_flagged(tmp_path):
    lossy = make_audio(tmp_path / "src.opus", seconds=30, sr=48000, codec=["-c:a", "libopus", "-b:a", "96k"])
    f = tmp_path / "fake.aiff"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(lossy), "-c:a", "pcm_s16be", str(f)], check=True)
    assert analyze_file(str(f))["quality"] == "Sospechoso"


@pytest.mark.parametrize("text,platform,kind", [
    ("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=x", "spotify", "playlist"),
    ("https://open.spotify.com/intl-es/track/4uLU6hMCjMI75M1A2tKUQC", "spotify", "track"),
    ("spotify:album:1DFixLWuPkv3KT3TnV35m3", "spotify", "album"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube", "track"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123", "youtube", "track"),
    ("https://youtube.com/playlist?list=PL123", "youtube", "playlist"),
    ("https://youtu.be/dQw4w9WgXcQ", "youtube", "track"),
    ("https://www.youtube.com/@artist", "youtube", "channel"),
    ("https://music.youtube.com/watch?v=abc", "youtube_music", "track"),
    ("https://music.youtube.com/playlist?list=OLAK5uy", "youtube_music", "playlist"),
    ("https://soundcloud.com/artist/track", "soundcloud", "track"),
    ("https://soundcloud.com/artist/sets/my-set", "soundcloud", "playlist"),
    ("Fisher - Losing It", "search", "track"),
])
def test_detect(text, platform, kind):
    d = detect(text)
    assert (d["platform"], d["kind"]) == (platform, kind)
