"""Tempo detection with half/double correction."""

import numpy as np


def fold(bpm: float, lo: float = 70, hi: float = 180) -> float:
    """Bring a tempo into the reference range: 64 -> 128 (half), 256 -> 128 (double)."""
    if bpm <= 0:
        return 0.0
    while bpm < lo:
        bpm *= 2
    while bpm > hi:
        bpm /= 2
    return bpm


def snap(bpm: float) -> float:
    """Electronic music is almost always on an integer BPM: snap when very close, else keep 0.1."""
    return float(round(bpm)) if abs(bpm - round(bpm)) < 0.2 else round(bpm, 1)


def detect(y: np.ndarray, sr: int, lo: float = 70, hi: float = 180) -> float:
    """BPM from mono samples. Beat times are fitted with a line: precise to ~0.1 BPM."""
    import librosa

    env = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, beats = librosa.beat.beat_track(onset_envelope=env, sr=sr, start_bpm=124, units="time")
    tempo = float(np.atleast_1d(tempo)[0])
    if len(beats) > 16:
        idx = np.arange(len(beats))
        interval = np.polyfit(idx, beats, 1)[0]  # seconds per beat, robust to frame quantisation
        precise = 60.0 / interval
        if abs(precise - tempo) / tempo < 0.04:  # trust the fit only if it agrees with the tracker
            tempo = precise
    return snap(fold(tempo, lo, hi))
