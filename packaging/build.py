"""Build everything:  python packaging/build.py [--no-electron]
1) frontend  2) backend (PyInstaller)  3) Electron installer (electron-builder)
Run on each target OS (PyInstaller/Electron don't cross-compile) — see .github/workflows/build.yml."""
import argparse, os, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
npm = "npm.cmd" if sys.platform == "win32" else "npm"

def run(cmd, cwd=ROOT):
    print("+", " ".join(map(str, cmd))); subprocess.run(cmd, cwd=cwd, check=True)

ap = argparse.ArgumentParser(); ap.add_argument("--no-electron", action="store_true"); ap.add_argument("--ffmpeg")
a = ap.parse_args()
def pick_ffmpeg():
    """A REAL ffmpeg binary to bundle (not a Chocolatey/Homebrew shim)."""
    if a.ffmpeg: return a.ffmpeg
    if os.environ.get("GTS_FFMPEG_BUNDLE"): return os.environ["GTS_FFMPEG_BUNDLE"]
    try:
        import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()      # static build shipped inside the pip package
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    if found and "chocolatey" in found.lower():
        sys.exit("The ffmpeg on PATH is a Chocolatey shim and cannot be bundled. Run: pip install imageio-ffmpeg (or pass --ffmpeg C:\\path\\ffmpeg.exe)")
    return found
ff = pick_ffmpeg()
if not ff: sys.exit("No ffmpeg found to bundle: pip install imageio-ffmpeg, or pass --ffmpeg")
os.environ["GTS_FFMPEG_BUNDLE"] = ff; print("bundling ffmpeg:", ff)
run([npm, "ci" if (ROOT / "frontend/package-lock.json").exists() else "install"], ROOT / "frontend")
run([npm, "run", "build"], ROOT / "frontend")
shutil.rmtree(ROOT / "packaging/build", ignore_errors=True)
run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(ROOT / "packaging/build"),
     "--workpath", str(ROOT / "packaging/work"), str(ROOT / "packaging/backend.spec")])
if not a.no_electron:
    run([npm, "ci" if (ROOT / "electron/package-lock.json").exists() else "install"], ROOT / "electron")
    run([npm, "run", "dist"], ROOT / "electron")
print("done. Installer(s) in dist-app/ ; bare backend in packaging/build/backend/")
