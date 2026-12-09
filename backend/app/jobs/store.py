"""Project storage (JSON per clip, atomic writes) and a single-worker job queue."""
import json, os, threading, time, queue, traceback
from pathlib import Path
from ..core.config import data_dir
from ..core.schema import Project
from ..core import pipeline

_io = threading.Lock()


def projects_dir() -> Path:
    p = data_dir() / "projects"; p.mkdir(exist_ok=True); return p


def save(p: Project):
    p.updated = time.time()
    path = projects_dir() / f"{p.id}.json"
    tmp = path.with_suffix(".tmp")
    with _io:
        tmp.write_text(p.model_dump_json(indent=1), encoding="utf-8")
        os.replace(tmp, path)          # atomic: autosave can never leave a half-written file


def load(pid: str) -> Project:
    path = projects_dir() / f"{pid}.json"
    if not path.exists():
        raise KeyError(pid)
    return Project.model_validate_json(path.read_text(encoding="utf-8"))


def list_all() -> list[Project]:
    out = []
    for f in projects_dir().glob("*.json"):
        try: out.append(Project.model_validate_json(f.read_text(encoding="utf-8")))
        except Exception: pass
    return sorted(out, key=lambda p: p.updated, reverse=True)


def delete(pid: str):
    (projects_dir() / f"{pid}.json").unlink(missing_ok=True)


class Queue:
    def __init__(self):
        self.q: "queue.Queue[str]" = queue.Queue()
        self.progress: dict[str, dict] = {}     # pid -> {fraction, message}
        self.cancel: set[str] = set()
        self.listeners: list = []
        self.current = None
        threading.Thread(target=self._worker, daemon=True).start()
        for p in list_all():                     # resume what was waiting when the app closed
            if p.status == "queued":
                self.enqueue(p.id)
            elif p.status == "running":          # the app died mid-job (often: out of memory). Don't loop on it.
                p.status = "error"
                p.error = ("The app stopped unexpectedly while processing this clip — most likely it ran out of memory. "
                           "Choose a smaller model (Small or Medium) and press Re-run.")
                save(p)

    def emit(self, pid, **kw):
        ev = {"id": pid, **kw}
        for l in list(self.listeners):
            try: l(ev)
            except Exception: pass

    def enqueue(self, pid: str):
        p = load(pid); p.status = "queued"; p.error = None; save(p)
        self.progress[pid] = {"fraction": 0.0, "message": "Queued"}
        self.cancel.discard(pid)
        self.q.put(pid)
        self.emit(pid, status="queued", **self.progress[pid])

    def request_cancel(self, pid):
        self.cancel.add(pid)

    def _worker(self):
        while True:
            pid = self.q.get()
            try:
                p = load(pid)
            except KeyError:
                continue
            if pid in self.cancel:
                p.status = "new"; save(p); self.emit(pid, status="new", fraction=0, message="Cancelled"); continue
            self.current = pid
            p.status = "running"; save(p)

            def prog(fr, msg, pid=pid):
                self.progress[pid] = {"fraction": fr, "message": msg}
                self.emit(pid, status="running", fraction=fr, message=msg)
            try:
                p = pipeline.process(p, prog, should_cancel=lambda: pid in self.cancel)
                save(p); self.emit(pid, status="done", fraction=1.0, message="Done")
            except Exception as e:
                traceback.print_exc()
                p = load(pid); p.status = "error"; p.error = str(e); save(p)
                self.emit(pid, status="error", fraction=0, message=str(e))
            finally:
                self.current = None
