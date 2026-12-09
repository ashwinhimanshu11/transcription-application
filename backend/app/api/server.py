import asyncio, json, os, shutil, sys, threading, time, zipfile, io
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import FileResponse, StreamingResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from urllib.parse import quote

from ..core import models_mgr, languages, manual as manual_mod, audio as audio_mod, transcribe as T
from ..core.config import data_dir, RESOURCE_DIR
from ..core.schema import Project, Segment, new_id
from ..core.timestamps import FORMATS
from ..jobs import store
from .. import exporters

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".mp4", ".wma"}
app = FastAPI(title="GTS Transcriber")
Q: Optional[store.Queue] = None


@app.on_event("startup")
def _start():
    global Q
    Q = store.Queue()


def _get(pid) -> Project:
    try: return store.load(pid)
    except KeyError: raise HTTPException(404, "Unknown project")


def _summary(p: Project):
    d = p.model_dump(exclude={"segments"})
    d["segment_count"] = len(p.segments)
    d["uncertain_count"] = sum(1 for s in p.segments if "uncertain" in s.flags or "unclear" in s.flags)
    d["progress"] = (Q.progress.get(p.id) if Q else None)
    return d


@app.get("/api/health")
def health():
    dev, ct = T.device_info()
    return {"ok": True, "device": dev, "compute_type": ct, "data_dir": str(data_dir())}


@app.get("/api/config")
def config():
    return {"languages": list(languages.registry().values()), "models": models_mgr.status(),
            "timestamp_formats": list(FORMATS), "export_formats": list(exporters.EXT),
            "export_defaults": exporters.DEFAULT_OPTS, "device": T.device_info()[0], "gpu_setup": cuda_libs.status,
            "memory": models_mgr.memory(), "best_fit": models_mgr.best_fit()}


@app.get("/api/models")
def models():
    return models_mgr.status()


@app.post("/api/models/{name}/download")
def model_download(name: str):
    if name not in models_mgr.MODELS: raise HTTPException(404)
    threading.Thread(target=lambda: _safe(models_mgr.download, name), daemon=True).start()
    return {"started": True}


def _safe(fn, *a):
    try: fn(*a)
    except Exception: pass


class AddPaths(BaseModel):
    paths: list[str]
    language: str = "auto"
    clip_type: str = "auto"
    model: str = "large-v3"
    start: bool = True


def _create(path: str, o: AddPaths) -> Project:
    p = Project(audio_path=str(Path(path).resolve()), name=Path(path).name, language=o.language,
                clip_type=o.clip_type, model=o.model)
    store.save(p)
    threading.Thread(target=lambda: _safe(_warm, p), daemon=True).start()   # pre-build waveform cache
    if o.start: Q.enqueue(p.id)
    return p


@app.post("/api/projects/paths")
def add_paths(o: AddPaths):
    out = []
    for raw in o.paths:
        pth = Path(raw)
        files = sorted(f for f in pth.rglob("*") if f.suffix.lower() in AUDIO_EXT) if pth.is_dir() else [pth]
        for f in files:
            if not f.exists(): raise HTTPException(400, f"File not found: {f}")
            out.append(_summary(_create(str(f), o)))
    return out


@app.post("/api/projects/upload")
async def upload(files: list[UploadFile] = File(...), language: str = Form("auto"), clip_type: str = Form("auto"),
                 model: str = Form("large-v3"), start: bool = Form(True)):
    up = data_dir() / "uploads"; up.mkdir(exist_ok=True)
    out = []
    for f in files:
        dest = up / f"{new_id()}_{Path(f.filename).name}"
        with open(dest, "wb") as fh: shutil.copyfileobj(f.file, fh)
        o = AddPaths(paths=[], language=language, clip_type=clip_type, model=model, start=start)
        p = _create(str(dest), o); p.name = Path(f.filename).name; store.save(p)
        out.append(_summary(p))
    return out


@app.get("/api/projects")
def projects():
    return [_summary(p) for p in store.list_all()]


@app.get("/api/projects/{pid}")
def project(pid: str):
    return _get(pid).model_dump()


class ProjectUpdate(BaseModel):
    segments: Optional[list[Segment]] = None
    language: Optional[str] = None
    clip_type: Optional[str] = None
    model: Optional[str] = None
    glossary: Optional[list[str]] = None
    detected_type: Optional[str] = None


@app.put("/api/projects/{pid}")
def update(pid: str, u: ProjectUpdate):
    p = _get(pid)
    for k, v in u.model_dump(exclude_none=True).items():
        if k == "segments": p.segments = [Segment(**s) for s in v]
        else: setattr(p, k, v)
    store.save(p)
    return {"saved": p.updated}


@app.post("/api/projects/{pid}/run")
def run(pid: str):
    _get(pid); Q.enqueue(pid); return {"queued": True}


@app.post("/api/projects/{pid}/cancel")
def cancel(pid: str):
    Q.request_cancel(pid); return {"ok": True}


@app.delete("/api/projects/{pid}")
def delete(pid: str):
    store.delete(pid); return {"ok": True}


_warm_locks: dict[str, threading.Lock] = {}


def _cache_paths(pid: str):
    cache = data_dir() / "cache"; cache.mkdir(exist_ok=True)
    return cache / f"{pid}.wav", cache / f"{pid}.peaks.json"


def _warm(p: Project):
    """Build the playable WAV and the waveform peaks once; cached so the UI opens instantly."""
    import numpy as np
    wav, pk = _cache_paths(p.id)
    lock = _warm_locks.setdefault(p.id, threading.Lock())
    with lock:
        if not wav.exists():
            audio_mod.to_peaks_wav(p.audio_path, str(wav))
        if not pk.exists():
            a = audio_mod.decode(p.audio_path)
            dur = len(a) / audio_mod.SR
            n = int(min(max(dur * 100, 200), 40000))          # ~100 buckets/s, capped
            per = max(1, len(a) // n); n = len(a) // per
            b = a[: n * per].reshape(n, per)
            hi, lo = b.max(axis=1), b.min(axis=1)
            m = float(max(np.abs(hi).max(), np.abs(lo).max(), 1e-6))
            inter = np.empty(n * 2, dtype=np.float32); inter[0::2] = hi / m; inter[1::2] = lo / m
            pk.write_text(json.dumps({"duration": dur, "peaks": [round(float(x), 3) for x in inter]}))


@app.get("/api/projects/{pid}/peaks")
def peaks(pid: str):
    p = _get(pid); _warm(p)
    return FileResponse(_cache_paths(pid)[1], media_type="application/json")


@app.get("/api/projects/{pid}/audio")
def audio(pid: str):
    """Browser-friendly WAV (decoded once, cached) so mp3/m4a play anywhere. Range-capable."""
    p = _get(pid); _warm(p)
    return FileResponse(_cache_paths(pid)[0], media_type="audio/wav")


@app.post("/api/projects/{pid}/glossary")
async def glossary(pid: str, file: UploadFile = File(...)):
    p = _get(pid)
    txt = (await file.read()).decode("utf-8-sig", errors="replace")
    p.glossary = [w.strip() for w in txt.replace(",", "\n").splitlines() if w.strip()]
    store.save(p); return {"count": len(p.glossary)}


# ---- manual transcripts & pairing ----
def _manuals_dir() -> Path:
    d = data_dir() / "manuals"; d.mkdir(exist_ok=True); return d


@app.post("/api/manuals")
async def add_manual(files: list[UploadFile] = File(...)):
    out = []
    for f in files:
        mid = new_id(); dest = _manuals_dir() / f"{mid}_{Path(f.filename).name}"
        dest.write_bytes(await f.read())
        try: rows = manual_mod.parse_manual(str(dest))
        except Exception as e: raise HTTPException(400, f"Cannot read {f.filename}: {e}")
        out.append({"id": mid, "name": f.filename, "path": str(dest), "rows": len(rows),
                    "duration": manual_mod.duration_hint(rows) or 0.0})
        (_manuals_dir() / f"{mid}.json").write_text(json.dumps(out[-1]), encoding="utf-8")
    return out


@app.get("/api/manuals")
def manuals():
    return [json.loads(f.read_text(encoding="utf-8")) for f in _manuals_dir().glob("*.json")]


@app.get("/api/pairing/suggest")
def suggest():
    aud = [{"id": p.id, "duration": p.duration, "name": p.name} for p in store.list_all()
           if p.duration and not p.manual_transcript_path]
    return manual_mod.suggest_pairs(aud, manuals())


class Pair(BaseModel):
    manual_id: Optional[str] = None     # None = unpair
    rerun: bool = True


@app.post("/api/projects/{pid}/pair")
def pair(pid: str, b: Pair):
    p = _get(pid)
    if b.manual_id:
        m = next((m for m in manuals() if m["id"] == b.manual_id), None)
        if not m: raise HTTPException(404, "Unknown manual transcript")
        p.manual_transcript_path = m["path"]
    else:
        p.manual_transcript_path = None; p.manual_report = None
    store.save(p)
    if b.rerun: Q.enqueue(pid)
    return {"ok": True}


# ---- export ----
class ExportOpts(BaseModel):
    kind: str = "txt"
    timestamp_format: str = "HH:MM:SS:mmm"
    layout: str = "start_end"
    wordlist_mode: str = "per_word"
    passage_mode: str = "sentence"
    mark_uncertain: bool = True
    overwrite: bool = False


MIME = {"txt": "text/plain", "csv": "text/csv", "srt": "application/x-subrip", "json": "application/json",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def _opts(o: ExportOpts):
    return o.model_dump(exclude={"kind", "overwrite"})


def _check(o: ExportOpts):
    if o.kind not in exporters.EXT: raise HTTPException(400, "Unknown export format")
    if o.timestamp_format not in FORMATS: raise HTTPException(400, "Unknown timestamp format")


@app.post("/api/projects/{pid}/export")
def export(pid: str, o: ExportOpts):
    _check(o); p = _get(pid)
    data = exporters.render(o.kind, p, _opts(o))
    fn = Path(p.name).stem + exporters.EXT[o.kind]
    return Response(data, media_type=MIME[o.kind],
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fn)}"})


@app.post("/api/projects/{pid}/export-next-to-audio")
def export_next(pid: str, o: ExportOpts):
    _check(o); p = _get(pid)
    try: path, st = exporters.save_next_to_audio(p, o.kind, _opts(o), o.overwrite)
    except OSError as e: raise HTTPException(400, f"Could not write beside the audio: {e}")
    return {"path": path, "status": st}      # status 'exists' => UI asks before overwrite


class BatchExport(ExportOpts):
    ids: list[str]


@app.post("/api/export-zip")
def export_zip(o: BatchExport):
    _check(o)
    buf = io.BytesIO(); used = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for pid in o.ids:
            p = _get(pid); fn = Path(p.name).stem + exporters.EXT[o.kind]
            while fn in used: fn = Path(fn).stem + "_" + new_id()[:4] + exporters.EXT[o.kind]
            used.add(fn); z.writestr(fn, exporters.render(o.kind, p, _opts(o)))
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": "attachment; filename=transcripts.zip"})


# ---- progress events ----
@app.get("/api/events")
async def events():
    loop = asyncio.get_event_loop(); q: asyncio.Queue = asyncio.Queue()
    def push(ev): loop.call_soon_threadsafe(q.put_nowait, ev)
    Q.listeners.append(push)

    async def gen():
        try:
            yield "retry: 2000\n\n"
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), 15)
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            Q.listeners.remove(push)
    return StreamingResponse(gen(), media_type="text/event-stream")


# ---- static frontend (built UI) ----
def _frontend_dir():
    for p in (RESOURCE_DIR / "frontend_dist", RESOURCE_DIR / "frontend" / "dist"):
        if p.is_dir(): return p
    return None


_fd = _frontend_dir()
if _fd:
    app.mount("/", StaticFiles(directory=str(_fd), html=True), name="ui")
