"""Musical key <-> Camelot wheel, and parsing of whatever key format a tag contains."""

import re

SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Names DJs expect: flats for majors (Db, Eb, Ab, Bb), sharps for most minors (C#m, F#m, G#m)
MAJOR_NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MINOR_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B"]
_FLAT = {"Db": 1, "Eb": 3, "Gb": 6, "Ab": 8, "Bb": 10, "Cb": 11, "Fb": 4, "E#": 5, "B#": 0}


def camelot(pc: int, minor: bool) -> str:
    """Pitch class (C=0) + mode -> Camelot code. C major = 8B, A minor = 8A."""
    major_pc = (pc + 3) % 12 if minor else pc  # a minor key sits on its relative major's number
    return f"{(major_pc * 7 + 7) % 12 + 1}{'A' if minor else 'B'}"


def from_camelot(code: str) -> tuple[int, bool]:
    n, letter = int(code[:-1]), code[-1].upper()
    major_pc = ((n - 8) * 7) % 12
    minor = letter == "A"
    return ((major_pc - 3) % 12 if minor else major_pc), minor


def name(pc: int, minor: bool) -> str:
    """'A minor', 'Eb major'."""
    return f"{(MINOR_NAMES if minor else MAJOR_NAMES)[pc]} {'minor' if minor else 'major'}"


def short(pc: int, minor: bool) -> str:
    """Tag format every DJ program reads in TKEY: 'Am', 'Eb'."""
    return (MINOR_NAMES if minor else MAJOR_NAMES)[pc] + ("m" if minor else "")


def parse(text: str | None) -> tuple[int, bool] | None:
    """Understands 'Am', 'A minor', 'A min', 'G#m', 'Abm', '8A', '08A', 'Ebmaj'. None if unknown."""
    if not text:
        return None
    t = text.strip()
    m = re.fullmatch(r"0?(1[0-2]|[1-9])\s*([ABab])", t)
    if m:
        return from_camelot(m.group(1) + m.group(2))
    m = re.fullmatch(r"([A-Ga-g])\s*([#♯b♭]?)\s*(m|min|minor|maj|major|moll|dur)?", t, re.I)
    if not m:
        return None
    note = m.group(1).upper() + m.group(2).replace("♯", "#").replace("♭", "b")
    pc = SHARP.index(note) if note in SHARP else _FLAT.get(note)
    if pc is None:
        return None
    mode = (m.group(3) or "").lower()
    # 'm' alone means minor; check the raw case so 'M' (major in some tools) is respected
    minor = mode in ("min", "minor", "moll") or (mode == "m" and m.group(3) == "m")
    return pc, minor


def compatible(code: str) -> list[str]:
    """Harmonic mixing neighbours: same code, ±1 on the wheel, and the relative major/minor."""
    n, letter = int(code[:-1]), code[-1].upper()
    other = "B" if letter == "A" else "A"
    return [code.upper(), f"{n % 12 + 1}{letter}", f"{(n - 2) % 12 + 1}{letter}", f"{n}{other}"]
