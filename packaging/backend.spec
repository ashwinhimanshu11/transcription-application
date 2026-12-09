# PyInstaller spec — builds the backend as a folder: packaging/build/backend/gts-backend[.exe]
import sys, shutil, os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent
datas = [(str(ROOT / "backend/app/languages.yaml"), "app")]
datas += collect_data_files("faster_whisper")          # silero VAD onnx model
datas += collect_data_files("certifi")                 # CA bundle: HTTPS model download inside the frozen app
if (ROOT / "frontend/dist").is_dir():
    datas += [(str(ROOT / "frontend/dist"), "frontend_dist")]
binaries = collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("onnxruntime")
ff = os.environ.get("GTS_FFMPEG_BUNDLE") or shutil.which("ffmpeg")
if ff:
    binaries.append((ff, "bin"))
hidden = collect_submodules("huggingface_hub") + collect_submodules("uvicorn") + collect_submodules("app") + ["multipart", "sse_starlette"]

a = Analysis([str(ROOT / "packaging/run_backend.py")], pathex=[str(ROOT / "backend")], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "matplotlib", "PyQt5", "torch"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="gts-backend", console=True)
coll = COLLECT(exe, a.binaries, a.datas, name="backend")
