"""Speech-region detection: Silero VAD (shipped with faster-whisper) with an energy fallback."""
import numpy as np
from .audio import SR


def detect_regions(audio: np.ndarray, min_silence_ms=400, min_speech_ms=120, threshold=0.45, pad_ms=0):
    """Return [(start, end)] seconds of speech."""
    try:
        from faster_whisper.vad import get_speech_timestamps, VadOptions
        opts = VadOptions(threshold=threshold, min_silence_duration_ms=min_silence_ms,
                          min_speech_duration_ms=min_speech_ms, speech_pad_ms=pad_ms)
        ts = get_speech_timestamps(audio, opts)
        regs = [(t["start"] / SR, t["end"] / SR) for t in ts]
        if regs:
            return regs
    except Exception:
        pass
    return energy_regions(audio, min_silence_ms, min_speech_ms)


def energy_regions(audio, min_silence_ms=400, min_speech_ms=120):
    hop = int(0.01 * SR)
    n = len(audio) // hop
    if n == 0:
        return []
    frames = audio[: n * hop].reshape(n, hop)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9)
    thr = max(db.max() - 35, -60)
    active = db > thr
    regs, start = [], None
    for i, a in enumerate(active):
        if a and start is None:
            start = i
        elif not a and start is not None:
            regs.append([start * 0.01, i * 0.01]); start = None
    if start is not None:
        regs.append([start * 0.01, n * 0.01])
    merged = []
    for r in regs:
        if merged and r[0] - merged[-1][1] < min_silence_ms / 1000:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [(a, b) for a, b in merged if (b - a) * 1000 >= min_speech_ms]


def peak_db(audio: np.ndarray, start: float, end: float) -> float:
    seg = audio[int(start * SR): int(end * SR)]
    if seg.size == 0:
        return -120.0
    return float(20 * np.log10(np.abs(seg).max() + 1e-9))
