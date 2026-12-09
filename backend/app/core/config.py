"""Paths and settings. Everything user-specific lives under the data dir (override with GTS_DATA_DIR)."""
import os, sys, shutil
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR.parent.parent))  # project root in dev; bundle dir when frozen


def data_dir() -> Path:
    env = os.environ.get("GTS_DATA_DIR")
    if env:
        p = Path(env)
    elif sys.platform == "win32":
        p = Path(os.environ.get("APPDATA", Path.home())) / "GTSTranscriber"
    elif sys.platform == "darwin":
        p = Path.home() / "Library/Application Support/GTSTranscriber"
    else:
        p = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "GTSTranscriber"
    p.mkdir(parents=True, exist_ok=True)
    return p


def models_dir() -> Path:
    """Model folder. Default: our own dir; falls back to existing HF cache if models already there."""
    env = os.environ.get("GTS_MODELS_DIR")
    p = Path(env) if env else data_dir() / "models"
    p.mkdir(parents=True, exist_ok=True)
    return p


def find_ffmpeg() -> str:
    env = os.environ.get("GTS_FFMPEG")
    if env and Path(env).exists():
        return env
    exe = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    for cand in (RESOURCE_DIR / "bin" / exe, RESOURCE_DIR / exe):
        if cand.exists():
            return str(cand)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("ffmpeg not found. Install it or set GTS_FFMPEG.")


def languages_file() -> Path:
    for p in (APP_DIR / "languages.yaml", RESOURCE_DIR / "app" / "languages.yaml"):
        if p.exists():
            return p
    raise RuntimeError("languages.yaml missing")
