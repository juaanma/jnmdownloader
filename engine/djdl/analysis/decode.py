"""Read audio through ffmpeg/ffprobe: works for every format (mp3, m4a, opus, aiff, flac, wav…)."""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from .. import config

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def probe(path: Path) -> dict[str, Any]:
    """Codec, bitrate, sample rate, channels, duration and size."""
    ffprobe = config.find_tool("ffprobe")
    if not ffprobe:
        raise RuntimeError("No se encontró ffprobe (viene junto con ffmpeg).")
    out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries",
                          "stream=codec_name,sample_rate,channels,bit_rate:format=duration,bit_rate,format_name",
                          "-of", "json", str(path)],
                         capture_output=True, check=True, creationflags=NO_WINDOW, timeout=60)
    data = json.loads(out.stdout)
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    bitrate = int(stream.get("bit_rate") or fmt.get("bit_rate") or 0)
    return {"codec": stream.get("codec_name") or "", "sample_rate": int(stream.get("sample_rate") or 0),
            "channels": int(stream.get("channels") or 0), "bitrate": round(bitrate / 1000),
            "duration": float(fmt.get("duration") or 0), "size": path.stat().st_size,
            "format": path.suffix.lstrip(".").upper()}


def pcm(path: Path, sr: int | None = None, start: float = 0, seconds: float | None = None) -> np.ndarray:
    """Mono float32 samples, resampled to `sr` (None keeps the file's own rate)."""
    cmd = [config.ffmpeg(), "-v", "error", "-nostdin"]
    if start:
        cmd += ["-ss", f"{start:.2f}"]
    cmd += ["-i", str(path)]
    if seconds:
        cmd += ["-t", f"{seconds:.2f}"]
    cmd += ["-vn", "-ac", "1", *(["-ar", str(sr)] if sr else []), "-f", "f32le", "pipe:1"]
    out = subprocess.run(cmd, capture_output=True, check=True, creationflags=NO_WINDOW, timeout=600)
    return np.frombuffer(out.stdout, dtype=np.float32)
