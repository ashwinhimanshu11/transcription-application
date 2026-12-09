# Building the Windows installer

The installer must be built **on Windows** (PyInstaller does not cross-compile). Two ways:

**A. On a Windows PC** (needs Python 3.12 and Node 22: `winget install Python.Python.3.12 OpenJS.NodeJS.LTS`)
```
packaging\build-windows.bat
```
Result: `dist-app\GTS-Transcriber-Setup-1.0.0.exe`.

**B. GitHub Actions**: push the project to GitHub and run the *build* workflow (Actions tab, *Run workflow*). It builds on a Windows runner, then **silently installs the result with `/MODELS=base` and fails if the model was not downloaded or the installed backend does not start**. Download the installer from the run's artifacts.

How the install-time download works: `electron/build/installer.nsh` adds the Speech models page; after copying files it runs `resources\backend\gts-backend.exe --download-models <list>`, which downloads into `%APPDATA%\GTSTranscriber\models` and prints `PROGRESS` lines into the installer log. Failure is non-fatal.

Notes: ffmpeg is bundled from the `imageio-ffmpeg` package (a GPL build; fine for internal use, check licensing before external distribution). The installer is unsigned until you buy a code-signing certificate.
