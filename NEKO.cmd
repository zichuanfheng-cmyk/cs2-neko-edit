@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv-neko\Scripts\python.exe" goto verify
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv-neko
) else (
    python -m venv .venv-neko
)
if errorlevel 1 goto failed
:verify
".venv-neko\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3,10); import tkinter" || goto failed
".venv-neko\Scripts\python.exe" -c "import av, numpy, imageio_ffmpeg" >nul 2>&1
if not errorlevel 1 goto ready
echo Installing local dependencies in .venv-neko ...
".venv-neko\Scripts\python.exe" -m pip install --only-binary=:all: -r "skills\cs2-neko-edit\requirements.txt"
if errorlevel 1 goto failed
:ready
".venv-neko\Scripts\python.exe" "start.py"
if not errorlevel 1 exit /b 0
:failed
echo Please check Python 3.10+, tkinter and pip. See README.md for manual setup.
pause
exit /b 1
