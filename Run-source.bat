@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "ffmpeg\ffmpeg.exe" goto setup
if not exist "ffmpeg\ffprobe.exe" goto setup
if not exist "ffmpeg\ffplay.exe" goto setup
".venv\Scripts\python.exe" -c "import PIL, cv2, numpy, tkinterdnd2" >nul 2>nul
if errorlevel 1 goto setup
goto run
:setup
call Setup.bat
if errorlevel 1 goto fail
:run
".venv\Scripts\python.exe" Picalmo.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or launch failed. See SetupGuide.html.
pause
exit /b 1
