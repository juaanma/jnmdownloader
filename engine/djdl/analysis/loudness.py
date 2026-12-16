"""Integrated loudness (LUFS) and true peak (dBTP) with ffmpeg's EBU R128 meter, plus normalization."""

import re
import subprocess
from pathlib import Path

from .. import config
from .decode import NO_WINDOW


def measure(path: Path) -> dict[str, float | None]:
    out = subprocess.run([config.ffmpeg(), "-v", "info", "-nostdin", "-i", str(path), "-vn",
                          "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, creationflags=NO_WINDOW, timeout=600)
    text = out.stderr.decode(errors="replace")
    summary = text[text.rfind("Summary:"):]
    lufs = re.search(r"I:\s*(-?[\d.]+|-inf)\s*LUFS", summary)
    peak = re.search(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS", summary)

    def num(m: re.Match[str] | None) -> float | None:
        return None if not m or "inf" in m.group(1) else round(float(m.group(1)), 1)

    return {"lufs": num(lufs), "true_peak": num(peak)}


def normalize(path: Path, target_lufs: float = -9.0) -> Path:
    """Write a normalized COPY next to the original ('… (norm -9 LUFS).ext'). The original is never touched."""
    dest = path.with_name(f"{path.stem} (norm {target_lufs:g} LUFS){path.suffix}")
    codec = {".mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], ".flac": ["-c:a", "flac"],
             ".wav": ["-c:a", "pcm_s16le"], ".aiff": ["-c:a", "pcm_s16be"], ".aif": ["-c:a", "pcm_s16be"],
             ".m4a": ["-c:a", "aac", "-b:a", "256k"], ".opus": ["-c:a", "libopus", "-b:a", "192k"]}
    subprocess.run([config.ffmpeg(), "-y", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0",
                    "-map_metadata", "0", "-af", f"loudnorm=I={target_lufs}:TP=-1.0:LRA=11",
                    *codec.get(path.suffix.lower(), ["-c:a", "flac"]), str(dest)],
                   check=True, capture_output=True, creationflags=NO_WINDOW, timeout=1200)
    return dest
