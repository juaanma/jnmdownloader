import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never touch the user's real config, database or .env."""
    monkeypatch.setenv("DJDL_HOME", str(tmp_path / "home"))
    for var in ("SPOTIPY_CLIENT_ID", "SPOTIPY_CLIENT_SECRET"):
        monkeypatch.delenv(var, raising=False)


needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg no instalado")


def make_audio(path: Path, seconds: float = 20, bpm: float = 128, sr: int = 44100,
               codec: list[str] | None = None) -> Path:
    """Synthetic track: A-minor chord pad + kick on every beat, encoded by ffmpeg."""
    t = np.arange(int(seconds * sr)) / sr
    pad = sum(np.sin(2 * np.pi * f * t) for f in (220.0, 261.63, 329.63, 440.0)) * 0.08
    kick = np.zeros_like(t)
    beat = 60 / bpm
    env = np.exp(-np.arange(int(0.15 * sr)) / (0.03 * sr))
    for start in np.arange(0, seconds, beat):
        i = int(start * sr)
        seg = env[: len(t) - i]
        kick[i:i + len(seg)] += np.sin(2 * np.pi * 55 * np.arange(len(seg)) / sr) * seg * 0.8
    noise = np.random.default_rng(0).normal(0, 0.02, len(t))  # broadband content up to Nyquist
    y = np.clip(pad + kick + noise, -1, 1).astype(np.float32)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
                    *(codec or []), str(path)], input=y.tobytes(), check=True)
    return path
