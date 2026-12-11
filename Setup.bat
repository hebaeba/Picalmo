@echo off
setlocal
cd /d "%~dp0"
set "VENV_PY=.venv\Scripts\python.exe"
set "CHECK=import sys,struct,sysconfig,tkinter; assert sys.version_info[:2] in ((3,12),(3,13),(3,14)); assert struct.calcsize('P')==8; assert not sysconfig.get_config_var('Py_GIL_DISABLED')"
if exist "%VENV_PY%" goto validate

call :try_python py -3.14
if not errorlevel 1 goto validate
if exist "%VENV_PY%" goto venv_failed
call :try_python py -3.13
if not errorlevel 1 goto validate
if exist "%VENV_PY%" goto venv_failed
call :try_python py -3.12
if not errorlevel 1 goto validate
if exist "%VENV_PY%" goto venv_failed
call :try_python python
if not errorlevel 1 goto validate
if exist "%VENV_PY%" goto venv_failed
echo ERROR: Python 3.12, 3.13 or 3.14 standard 64-bit with Tcl/Tk is required.
echo Check: py -0p  or  python --version
echo https://www.python.org/downloads/windows/
exit /b 1

:validate
"%VENV_PY%" -c "%CHECK%" || goto venv_failed
"%VENV_PY%" -c "import sys; print('Using Python:',sys.version); print(sys.executable)" || exit /b 1
echo [1/4] Updating pip...
"%VENV_PY%" -m pip install --upgrade pip || exit /b 1
echo [2/4] Installing application libraries...
"%VENV_PY%" -m pip install --only-binary=:all: -r requirements.txt || exit /b 1
echo [3/4] Installing PyInstaller...
"%VENV_PY%" -m pip install --only-binary=:all: "pyinstaller>=6.15,<7" || exit /b 1
"%VENV_PY%" -c "import tkinter, PIL, cv2, numpy, tkinterdnd2, PyInstaller; print('Library import check: OK')" || exit /b 1
echo [4/4] Preparing FFmpeg...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_ffmpeg.ps1" || exit /b 1
exit /b 0

:try_python
%* -c "%CHECK%" >nul 2>nul
if errorlevel 1 exit /b 1
%* -m venv .venv
exit /b %errorlevel%

:venv_failed
echo ERROR: The existing .venv is incomplete or incompatible.
echo Rename .venv to .venv-old and rerun Build-exe.bat or Run-source.bat.
exit /b 1
