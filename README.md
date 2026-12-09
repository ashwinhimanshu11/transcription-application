# GTS Transcriber

Local, private audio → clean timed transcripts (English, Hindi, Gujarati; more via config) for the Hindi dubbing workflow.
**All speech processing runs on this computer. No audio or text is sent anywhere** (the only network use is the one-time model download).

## What's here
| Path | What |
|---|---|
| `backend/app/core` | Pipeline library: decode → VAD → classify → Whisper → filters → sentences → manual-transcript merge |
| `backend/app/exporters` | TXT / DOCX / CSV / SRT / JSON (pure functions) |
| `backend/app/api`, `jobs` | FastAPI server, background queue (one worker), JSON project store with atomic autosave |
| `backend/app/languages.yaml` | **Language registry** — add a language by adding a line here, no code change |
| `frontend/` | React + TypeScript review UI (wavesurfer.js) |
| `electron/` | Desktop shell: starts the backend as a sidecar and opens a window |
| `cli/gts_transcribe.py` | Command-line interface to the same pipeline |
| `packaging/` | PyInstaller spec, build script, launchers, Dockerfile |
| `tests/` | Unit tests + real-model integration tests; `make_samples.py` creates synthetic clips |

## Run from source (developers)
```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r backend/requirements.txt
(cd frontend && npm install && npm run build)
cd backend && ../.venv/bin/python -m app.main --open-browser          # browser mode, http://127.0.0.1:8765
cd electron && npm install && npm start                                # Electron window (dev: uses ../.venv)
python -m cli.gts_transcribe samples/x.wav --model small --language hi  # CLI (from project root)
.venv/bin/python -m pytest tests -m "not slow"   # fast;   without -m: also real-model tests (needs 'small' model)
```
Frontend dev with hot reload: `cd frontend && npm run dev` (proxies `/api` to port 8765).

## Architecture notes
* The backend binds to **127.0.0.1 only** and prints `{"event":"ready","port":N}`; Electron reads that line, so the same backend runs as a browser-mode app, a Docker service, or an Electron sidecar.
* Data (projects, models, caches) live in the OS app-data folder (`GTS_DATA_DIR` to override; `GTS_MODELS_DIR` for models; `GTS_FFMPEG` for a custom ffmpeg).
* Existing HuggingFace-cached `Systran/faster-whisper-*` models are reused automatically.
* Word lists are segmented at pauses and **each segment is transcribed separately** (padded 250 ms) — never one pass over silence. Passages use word timestamps grouped into sentences by punctuation + pauses. Hallucination filter: junk-phrase list, repetition, compression ratio, avg log-prob, no-speech prob, peak level.
* Manual-transcript merge never edits human text: tags `<NOISE>…</NOISE>`, `<pause>`, `{correction}` are atomic tokens; after regrouping the token sequence and spacing are verified identical and the UI shows the result.

## Packaging recommendation
**Electron installer with a PyInstaller-built backend inside** (`python packaging/build.py`). One installer per OS (Windows `.exe`, macOS `.dmg`, Linux AppImage); users double-click, no Python/Docker needed. Must be built on each OS (use `.github/workflows/build.yml`). Docker (`packaging/Dockerfile`) is for a shared Linux server only: Docker Desktop is heavy for a non-technical team and has no GPU on Mac.
Models are **not** bundled (large-v3 ≈ 3 GB); they download once on first launch with a progress bar, or copy a `models/<name>/` folder into the data dir for offline machines.
