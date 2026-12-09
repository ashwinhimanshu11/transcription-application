"""Entry point: `python -m app.main` — binds 127.0.0.1 only; prints the port as JSON line for a sidecar parent."""
import argparse, json, os, socket, sys, webbrowser, threading
os.environ.setdefault('HF_HUB_DISABLE_SYMLINKS_WARNING', '1'); os.environ.setdefault('HF_HUB_DISABLE_PROGRESS_BARS', '1')
import uvicorn


def free_port(preferred: int):
    for port in (preferred, 0):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", port)); p = s.getsockname()[1]; s.close(); return p
        except OSError:
            s.close()
    raise RuntimeError("no free port")


def download_models(spec: str) -> int:
    """Installer mode: download models, printing one parseable line per step so a setup program can show it.
    spec: comma list (e.g. "small,medium") or "auto" (pick by this computer's RAM). Returns 0 only if all succeeded."""
    import time
    from .core import models_mgr as mm
    names = recommend() if spec == "auto" else [n.strip() for n in spec.split(",") if n.strip()]
    bad = [n for n in names if n not in mm.MODELS]
    if bad:
        print(f"ERROR unknown model(s): {', '.join(bad)}", flush=True); return 2
    failed = 0
    for n in names:
        if mm.local_path(n):
            print(f"OK {n} already installed", flush=True); continue
        print(f"START {n} (~{mm.MODELS[n]['approx_mb']} MB)", flush=True)
        err = []
        def run():
            try: mm.download(n)
            except Exception as e: err.append(str(e))
        t = threading.Thread(target=run, daemon=True); t.start()
        last = -1
        while t.is_alive():
            st = mm._progress.get(n) or {}
            pct = int(100 * st.get("done", 0) / max(1, st.get("total", 1)))
            if pct // 5 != last // 5:
                last = pct; print(f"PROGRESS {n} {min(pct, 99)}% ({st.get('done', 0) / 1e6:.0f}/{st.get('total', 0) / 1e6:.0f} MB)", flush=True)
            time.sleep(1)
        if err or not mm.local_path(n):
            failed += 1; print(f"FAILED {n}: {err[0] if err else 'incomplete download'}", flush=True)
        else:
            print(f"OK {n} installed", flush=True)
    try:   # GPU PCs: fetch CUDA runtime now so the first clip doesn't wait. Never fails the install.
        from .core import transcribe as T, cuda_libs
        if T.device_info()[0] == "cuda" and not cuda_libs.available():
            cuda_libs.download(lambda m: print(m, flush=True))
    except Exception as e:
        print(f"NOTE GPU libraries not installed ({e}); will retry on first use, CPU meanwhile", flush=True)
    return 1 if failed else 0


def recommend() -> list[str]:
    """Models to fetch by default: always 'small' (works anywhere); add bigger ones the machine can really run."""
    from .core import models_mgr as mm
    total = mm.memory()["total_mb"]
    out = ["small"]
    if total >= 7000: out.append("medium")
    if total >= 14000: out.insert(0, "large-v3")
    return out


def main():
    try:
        from .core import cuda_libs; cuda_libs.add_to_path()
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open-browser", action="store_true")
    ap.add_argument("--download-models", metavar="LIST", help='installer mode: "small,medium" or "auto"; then exit')
    ap.add_argument("--recommend-models", action="store_true", help="print recommended models for this computer; then exit")
    a = ap.parse_args()
    if a.recommend_models:
        print(",".join(recommend())); return
    if a.download_models:
        sys.exit(download_models(a.download_models))
    port = free_port(a.port)
    from .api.server import app
    print(json.dumps({"event": "ready", "port": port}), flush=True)   # parent (Electron) reads this
    if a.open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
