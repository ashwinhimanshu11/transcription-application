# GTS Transcriber — team install guide

Everything runs on your computer. Your audio and transcripts never leave it.

## Windows
1. Double-click **GTS-Transcriber-Setup-1.0.0.exe**. If Windows SmartScreen warns, click *More info → Run anyway* (the app is not code-signed yet).
2. Choose the install folder, then the **Speech models** page: *Small* and *Medium* are ticked by default (*Large v3* is best but needs ~4 GB free memory and is slow without a GPU).
3. Click Install and **keep the window open while the models download** (needs internet; Small+Medium is about 2 GB). The log shows `PROGRESS ...%` lines. If the download fails, the app still installs and offers the download on first start.
4. Open **GTS Transcriber** from the Start menu or desktop shortcut. After this, everything runs offline.

IT / silent install: `Setup.exe /S /MODELS=small,medium` (or `/MODELS=auto` to pick by RAM, or `/SKIPMODELS`). Add `/D=C:\Path` last to choose the folder. Models go to `%APPDATA%\GTSTranscriber\models` and are kept when the app is uninstalled.

## Mac
1. Open **GTS-Transcriber.dmg**, drag the app to *Applications*.
2. First launch: right-click the app → **Open** → **Open** (needed once because the app is not notarized yet).
3. Choose and download a model as above.

## Using it
1. **Add audio** → pick files or a whole folder. Set the language and clip type per clip (or leave Auto) — don't trust document headings.
2. Clips queue up on the left with progress bars. Large-v3 on a CPU can take several minutes per clip; keep working in the meantime.
3. Click a finished clip to review: yellow rows = uncertain, red = unclear. Tick **Uncertain only** to go through them fast.
4. **Pair transcripts** (optional): upload the human DOCX/TXT; the app suggests matches by duration. Human wording and `<NOISE>`, `<pause>`, `{…}` tags are kept exactly.
5. **Export…** → format (TXT, DOCX, CSV, SRT, JSON), timestamp format, layout. “Save next to audio file” never overwrites without asking.

Keys: Space play/pause · ↑/↓ prev/next · Enter edit · R replay · S split · M merge · A add · Del delete · Ctrl+Z / Ctrl+Shift+Z undo/redo.
Work is autosaved (look for “✓ Saved”).

## Troubleshooting
* *“Model not downloaded”* → Models button → Download.
* *Slow* → pick the Small model for the clip (top bar → Model → Re-run).
* Your data lives in `%APPDATA%\GTSTranscriber` (Windows) or `~/Library/Application Support/GTSTranscriber` (Mac).
