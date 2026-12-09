"""NVIDIA CUDA runtime (cuBLAS + cuDNN) for GPU mode on Windows.

Not bundled in the installer (~1 GB). Fetched once, only on PCs that have an NVIDIA GPU, from the
official PyPI `nvidia-*-cu12` wheels into the app data folder, then added to the DLL search path."""
import io, json, os, sys, urllib.request, zipfile
from pathlib import Path
from .config import data_dir

PACKAGES = ["nvidia-cublas-cu12", "nvidia-cudnn-cu12"]
status = {"state": "idle", "msg": ""}


def libs_dir() -> Path:
    return data_dir() / "cuda"


def add_to_path():
    """Make previously downloaded DLLs loadable. Safe to call repeatedly."""
    d = libs_dir()
    if sys.platform != "win32" or not d.exists():
        return
    os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")
    try:
        os.add_dll_directory(str(d))
    except Exception:
        pass


def available() -> bool:
    """True if the CUDA libraries CTranslate2 needs can be loaded (always True off Windows)."""
    if sys.platform != "win32":
        return True
    import ctypes
    add_to_path()
    try:
        ctypes.WinDLL("cublas64_12.dll"); ctypes.WinDLL("cudnn64_9.dll")
        return True
    except OSError:
        return False


def _wheel_url(pkg: str) -> tuple[str, int]:
    """Newest release of `pkg` that ships a Windows wheel (the very latest sometimes doesn't)."""
    with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=30) as r:
        rel = json.load(r)["releases"]
    def key(v):
        return tuple(int(x) if x.isdigit() else 0 for x in v.split("."))
    for v in sorted(rel, key=key, reverse=True):
        for f in rel[v]:
            if f["filename"].endswith("win_amd64.whl") and not f.get("yanked"):
                return f["url"], f["size"]
    raise RuntimeError(f"No Windows wheel for {pkg}")


def download(log=print):
    """Download + unpack the DLLs. Raises on failure."""
    d = libs_dir(); d.mkdir(parents=True, exist_ok=True)
    status.update(state="downloading", msg="")
    try:
        for pkg in PACKAGES:
            url, size = _wheel_url(pkg)
            log(f"START cuda {pkg} (~{size // 1_000_000} MB)")
            buf, got, last = io.BytesIO(), 0, -1
            with urllib.request.urlopen(url, timeout=60) as r:
                while chunk := r.read(1 << 20):
                    buf.write(chunk); got += len(chunk)
                    pct = int(100 * got / max(1, size))
                    if pct // 10 != last // 10:
                        last = pct; log(f"PROGRESS cuda {pkg} {min(pct, 99)}% ({got // 1_000_000}/{size // 1_000_000} MB)")
            with zipfile.ZipFile(buf) as z:
                for n in z.namelist():
                    if n.lower().endswith(".dll"):
                        (d / Path(n).name).write_bytes(z.read(n))
        if not available():
            raise RuntimeError("downloaded, but the CUDA libraries still do not load")
        status.update(state="ready")
        log("OK cuda libraries installed")
    except Exception as e:
        status.update(state="error", msg=str(e)); raise
