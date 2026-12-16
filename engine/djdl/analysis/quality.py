"""Real quality from the spectrum: lossy encoders cut the highs, so a "320 kbps" MP3 that stops
at 16 kHz was made from a low-quality source (transcode)."""

import numpy as np

LOSSLESS = {"flac", "alac", "wavpack", "ape", "tta"}
LEVELS = ["Sospechoso", "Baja", "Media", "Alta", "Lossless"]  # worst -> best, for filters


def cutoff_hz(segments: list[np.ndarray], sr: int) -> tuple[float | None, bool]:
    """(highest frequency with real content, whether it ends in a brick-wall edge). None for silence.
    Lossy encoders leave a sharp edge (20+ dB within 500 Hz); real lossless audio fades out gently.
    Segments are measured separately: joining them would add clicks with energy up to Nyquist."""
    n = 4096
    frames = [np.lib.stride_tricks.sliding_window_view(y, n)[:: n // 2] for y in segments if len(y) >= n * 4]
    if not frames:
        return None, False
    # median, not mean: a single click (e.g. where a segment starts) must not look like high-frequency content
    power = np.median(np.abs(np.fft.rfft(np.concatenate(frames) * np.hanning(n), axis=1)) ** 2, axis=0)
    db = 10 * np.log10(power + 1e-20)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    mid = db[(freqs >= 1000) & (freqs <= 5000)]
    if mid.size == 0 or np.median(mid) < -100:
        return None, False
    smooth = np.convolve(np.pad(db, 7, mode="edge"), np.ones(15) / 15, mode="valid")  # zero-padding = fake 0 dB
    k = max(1, int(round(500 / (sr / n))))  # bins in 500 Hz
    drops = smooth[:-k] - smooth[k:]
    level = float(np.median(mid))
    # the edge must start from real content, not from encoder residue far below it
    edges = np.nonzero((drops > 20) & (freqs[:-k] > 2000) & (smooth[:-k] > level - 45))[0]
    if edges.size:
        return float(freqs[edges[-1] + 1]), True
    floor = float(np.median(smooth[freqs > freqs[-1] - 1000]))  # what is left just below Nyquist
    above = np.nonzero(smooth > floor + 10)[0]
    return float(freqs[above[-1]] if above.size else freqs[-1]), False


def classify(codec: str, bitrate_kbps: int, sample_rate: int, cutoff: float | None,
             sharp: bool = False) -> tuple[str, str]:
    """(level, explanation). Level is one of LEVELS, plus 'Desconocida' for silence."""
    if cutoff is None:
        return "Desconocida", "sin contenido suficiente para medir"
    khz = f"corte ~{cutoff / 1000:.1f} kHz"
    lossless = codec in LOSSLESS or codec.startswith("pcm_")
    nyquist = sample_rate / 2 if sample_rate else 22050
    if lossless:
        if not sharp or cutoff >= nyquist * 0.95:
            return "Lossless", khz if sharp else "espectro completo"
        return "Sospechoso", f"{khz}: archivo sin pérdida hecho desde un MP3/AAC (transcodificación)"
    if bitrate_kbps >= 256 and cutoff < 17500:
        return "Sospechoso", f"{khz}: {bitrate_kbps} kbps declarados, pero el audio es de menor calidad (transcodificación)"
    if cutoff >= 19500:
        return "Alta", khz
    if cutoff >= 16000:
        return "Media", khz
    return "Baja", khz


def rank(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else -1
