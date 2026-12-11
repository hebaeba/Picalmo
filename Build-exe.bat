@echo off
setlocal
cd /d "%~dp0"
call Setup.bat
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --icon Picalmo.ico --name Picalmo --add-data "album_pdf_browser.js;." --add-data "album_pdf_browser.en.js;." --collect-submodules fontTools.ttLib.tables --collect-all tkinterdnd2 Picalmo.py
if errorlevel 1 goto fail
for %%F in (Picalmo-Manual.en.pdf README.en.md Album.en.html ImageEditing.en.html Slideshow.en.html Picalmo.png Picalmo-Manual.pdf Album.html Slideshow.html ImageEditing.html SetupGuide.html) do (
    copy /Y "%%F" "dist\Picalmo\%%F" >nul || goto fail
)
xcopy "guide_images\*" "dist\Picalmo\guide_images\" /E /I /Y >nul || goto fail
copy /Y README.md "dist\Picalmo\README.md" >nul || goto fail
copy /Y LICENSE.txt "dist\Picalmo\LICENSE.txt" >nul || goto fail
xcopy "ffmpeg\*" "dist\Picalmo\ffmpeg\" /E /I /Y >nul || goto fail
mkdir "dist\Picalmo\projects" 2>nul
mkdir "dist\Picalmo\output" 2>nul
if not exist "dist\Picalmo\Picalmo.exe" goto fail
echo.
".venv\Scripts\python.exe" release_files.py || goto fail
echo SUCCESS: dist\Picalmo\Picalmo.exe
echo Keep the whole dist\Picalmo folder together.
pause
exit /b 0
:fail
echo.
echo Build failed. Review the messages above; see SetupGuide.html.
pause
exit /b 1
