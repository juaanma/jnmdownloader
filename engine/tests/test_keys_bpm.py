import numpy as np
import pytest

from djdl.analysis import bpm, key, keys


@pytest.mark.parametrize("pc,minor,code", [
    (0, False, "8B"), (9, True, "8A"), (7, False, "9B"), (4, True, "9A"), (5, False, "7B"), (2, True, "7A"),
    (6, False, "2B"), (3, True, "2A"), (8, True, "1A"), (11, False, "1B"), (1, True, "12A"), (4, False, "12B"),
])
def test_camelot_wheel(pc, minor, code):
    assert keys.camelot(pc, minor) == code
    assert keys.from_camelot(code) == (pc, minor)


@pytest.mark.parametrize("text,expected", [
    ("Am", "8A"), ("A minor", "8A"), ("A min", "8A"), ("8A", "8A"), ("08A", "8A"), ("C", "8B"), ("Cmaj", "8B"),
    ("G#m", "1A"), ("Abm", "1A"), ("Ebm", "2A"), ("F#", "2B"), ("Db", "3B"), ("Bbm", "3A"), ("12b", "12B"),
])
def test_parse_any_key_format(text, expected):
    assert keys.camelot(*keys.parse(text)) == expected


def test_parse_garbage():
    assert keys.parse("hello") is None
    assert keys.parse("") is None


def test_names():
    assert keys.name(9, True) == "A minor"
    assert keys.short(9, True) == "Am"
    assert keys.short(3, False) == "Eb"


def test_compatible():
    assert set(keys.compatible("8A")) == {"8A", "9A", "7A", "8B"}
    assert set(keys.compatible("12B")) == {"12B", "1B", "11B", "12A"}
    assert set(keys.compatible("1A")) == {"1A", "2A", "12A", "1B"}


@pytest.mark.parametrize("raw,expected", [(64, 128), (128, 128), (256, 128), (87, 87), (45, 90), (200, 100)])
def test_bpm_half_double_correction(raw, expected):
    assert bpm.fold(raw, 70, 180) == expected


def test_bpm_snap():
    assert bpm.snap(127.93) == 128.0
    assert bpm.snap(127.5) == 127.5


def test_key_from_a_minor_chroma():
    # A minor triad + scale weights
    chroma = np.zeros(12)
    for pc, w in {9: 1.0, 0: 0.8, 4: 0.8, 2: 0.3, 11: 0.3, 5: 0.3, 7: 0.3}.items():
        chroma[pc] = w
    pc, minor, _ = key.from_chroma(chroma)
    assert keys.camelot(pc, minor) == "8A"
