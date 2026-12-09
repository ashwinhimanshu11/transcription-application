@echo off
REM Browser-mode launcher (no Electron): double-click to start the app and open it in your browser.
cd /d "%~dp0"
start "" backend\gts-backend.exe --port 8765 --open-browser
