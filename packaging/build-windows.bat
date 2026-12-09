@echo off
REM Build the Windows installer ON A WINDOWS PC.  Needs once:  Python 3.12 and Node 22 (winget install Python.Python.3.12 OpenJS.NodeJS.LTS)
REM Result: dist-app\GTS-Transcriber-Setup-<version>.exe
setlocal
cd /d "%~dp0\.."
if not exist .venv ( py -3.12 -m venv .venv || goto :fail )
call .venv\Scripts\activate.bat || goto :fail
python -m pip install --upgrade pip || goto :fail
pip install -r backend\requirements.txt -r backend\requirements-build.txt || goto :fail
python packaging\build.py || goto :fail
echo.
echo DONE. Installer is in dist-app\
dir /b dist-app\*.exe
exit /b 0
:fail
echo.
echo BUILD FAILED - scroll up for the first error.
exit /b 1
