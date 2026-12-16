"""Key detection: chromagram + Krumhansl-Schmuckler key profiles (24 keys)."""

import numpy as np

from . import keys

# Krumhansl-Kessler probe-tone profiles (index 0 = tonic)
_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def from_chroma(chroma: np.ndarray) -> tuple[int, bool, float]:
    """(pitch class, is_minor, confidence 0-1) for a 12-bin pitch-class distribution."""
    best = (0, False, -2.0)
    second = -2.0
    for pc in range(12):
        for minor, profile in ((False, _MAJOR), (True, _MINOR)):
            r = float(np.corrcoef(chroma, np.roll(profile, pc))[0, 1])
            if r > best[2]:
                second, best = best[2], (pc, minor, r)
            elif r > second:
                second = r
    return best[0], best[1], max(0.0, min(1.0, (best[2] - second) * 5))


def detect(y: np.ndarray, sr: int) -> dict[str, object]:
    import librosa

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=4096).sum(axis=1)
    pc, minor, conf = from_chroma(chroma)
    return {"key": keys.name(pc, minor), "key_short": keys.short(pc, minor), "camelot": keys.camelot(pc, minor),
            "key_confidence": round(conf, 2)}
