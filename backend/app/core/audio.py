import subprocess
import numpy as np
from .config import find_ffmpeg

SR = 16000


def decode(path: str) -> np.ndarray:
    """Decode any audio to mono float32 @16kHz via ffmpeg."""
    cmd = [find_ffmpeg(), "-v", "error", "-nostdin", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    kwargs = {}
    import sys
    if sys.platform == "win32":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    p = subprocess.run(cmd, capture_output=True, **kwargs)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg could not decode the file: " + p.stderr.decode(errors="replace")[:300])
    audio = np.frombuffer(p.stdout, dtype=np.float32)
    if audio.size == 0:
        raise RuntimeError("Decoded audio is empty")
    return audio


def to_peaks_wav(path: str, out_path: str):
    """Make a browser-friendly 16-bit mono WAV copy (for waveform + playback of m4a/mp3 anywhere)."""
    cmd = [find_ffmpeg(), "-v", "error", "-y", "-nostdin", "-i", path, "-vn", "-ac", "1", "-ar", "22050", out_path]
    subprocess.run(cmd, check=True, capture_output=True)
