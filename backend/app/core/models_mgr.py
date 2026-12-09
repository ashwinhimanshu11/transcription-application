"""Whisper model discovery + one-time download with progress."""
import os, threading, time
from pathlib import Path
from .config import models_dir

MODELS = {
    "large-v3": {"repo": "Systran/faster-whisper-large-v3", "label": "Large v3 (best accuracy, slow on CPU)", "approx_mb": 3000, "ram_mb": 4200},
    "medium": {"repo": "Systran/faster-whisper-medium", "label": "Medium (good accuracy)", "approx_mb": 1500, "ram_mb": 2200},
    "small": {"repo": "Systran/faster-whisper-small", "label": "Small (fast, for slow CPUs)", "approx_mb": 480, "ram_mb": 800},
    "base": {"repo": "Systran/faster-whisper-base", "label": "Base (fastest, lowest accuracy)", "approx_mb": 150, "ram_mb": 350},
}
_REQUIRED = ("model.bin", "config.json", "tokenizer.json")
_progress: dict[str, dict] = {}


def _complete(p: Path) -> bool:
    return p.is_dir() and all((p / f).exists() for f in _REQUIRED)


def local_path(name: str):
    """Path of an installed model or None. Checks our dir first, then the shared HF cache."""
    if name not in MODELS:
        raise KeyError(name)
    p = models_dir() / name
    if _complete(p):
        return p
    # shared HuggingFace cache (scan directly: newer huggingface_hub rejects "incomplete" snapshots
    # that merely lack README/.gitattributes)
    hub = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub")
    snaps = hub / ("models--" + MODELS[name]["repo"].replace("/", "--")) / "snapshots"
    if snaps.is_dir():
        for d in sorted(snaps.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if _complete(d):
                return d
    return None


def status():
    out = []
    for n, m in MODELS.items():
        out.append({"name": n, "label": m["label"], "approx_mb": m["approx_mb"], "ram_mb": m["ram_mb"],
                    "installed": local_path(n) is not None, "download": _progress.get(n)})
    return out


def download(name: str):
    """Blocking download; progress visible via status(). Safe to call from a thread."""
    from huggingface_hub import snapshot_download, HfApi
    if name in _progress and _progress[name]["state"] == "downloading":
        return
    target = models_dir() / name
    st = {"state": "downloading", "done": 0, "total": MODELS[name]["approx_mb"] * 1e6, "error": None}
    _progress[name] = st
    try:
        try:
            info = HfApi().model_info(MODELS[name]["repo"], files_metadata=True)
            st["total"] = sum((s.size or 0) for s in info.siblings) or st["total"]
        except Exception:
            pass
        stop = threading.Event()

        def poll():
            while not stop.is_set():
                size = 0
                for root, _, files in os.walk(target):
                    for f in files:
                        try: size += os.path.getsize(os.path.join(root, f))
                        except OSError: pass
                st["done"] = size
                time.sleep(0.5)
        threading.Thread(target=poll, daemon=True).start()
        try:
            snapshot_download(MODELS[name]["repo"], local_dir=str(target))
        finally:
            stop.set()
        st["done"] = st["total"]; st["state"] = "done"
    except Exception as e:
        st["state"] = "error"; st["error"] = str(e)
        raise


def memory():
    """Free/total RAM in MB (what the OS can hand out without killing something)."""
    import psutil
    vm = psutil.virtual_memory()
    return {"available_mb": int(vm.available / 1e6), "total_mb": int(vm.total / 1e6)}


def best_fit() -> str | None:
    """Largest installed model that fits in currently free RAM (None if nothing fits)."""
    avail = memory()["available_mb"]
    ok = [m for m in MODELS if local_path(m) and MODELS[m]["ram_mb"] <= avail]
    return ok[0] if ok else None   # MODELS is ordered large -> small
