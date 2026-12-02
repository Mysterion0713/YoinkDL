@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY=%~dp0.venv\Scripts\python.exe"
)

"%PY%" -m PyInstaller --version >nul 2>&1
if not %errorlevel%==0 (
    echo PyInstaller is not installed.
    echo Run: pip install pyinstaller
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

if not exist "%~dp0_portable_bins" mkdir "%~dp0_portable_bins"
for %%F in (yt-dlp.exe gallery-dl.exe ffmpeg.exe ffprobe.exe ffplay.exe deno.exe config.json history.json yoinkdl_native_host.json) do (
    if exist "%~dp0dist\YoinkDL\%%F" move /Y "%~dp0dist\YoinkDL\%%F" "%~dp0_portable_bins\%%F" >nul
)

echo Building YoinkDL v9.0 (YoinkDL.exe + yoinkdl_host.exe) from YoinkDL.spec...
"%PY%" -m PyInstaller --noconfirm --clean YoinkDL.spec
set "BUILD_ERR=%errorlevel%"

for %%F in (yt-dlp.exe gallery-dl.exe ffmpeg.exe ffprobe.exe ffplay.exe deno.exe config.json history.json yoinkdl_native_host.json) do (
    if exist "%~dp0_portable_bins\%%F" move /Y "%~dp0_portable_bins\%%F" "%~dp0dist\YoinkDL\%%F" >nul
)
rmdir /S /Q "%~dp0_portable_bins" 2>nul

if not %BUILD_ERR%==0 (
    echo.
    echo Build failed. Check the output above.
    if /I not "%~1"=="--no-pause" pause
    exit /b %BUILD_ERR%
)

echo.
echo Syncing extension assets and packaging release archives...
"%PY%" "%~dp0pack_releases.py"
set "PACK_ERR=%errorlevel%"
if not %PACK_ERR%==0 (
    if /I not "%~1"=="--no-pause" pause
    exit /b %PACK_ERR%
)

echo.
echo Build complete! Output folder: %~dp0dist\YoinkDL\
if /I not "%~1"=="--no-pause" pause
exit /b 0
