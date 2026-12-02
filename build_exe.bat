@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY=%~dp0.venv\Scripts\python.exe"
)

"%PY%" -m PyInstaller --version >nul 2>&1
if not %errorlevel%==0 (
    echo PyInstaller is not installed.
    echo Run: pip install pyinstaller
    pause
    exit /b 1
)

if not exist "%~dp0_portable_bins" mkdir "%~dp0_portable_bins"
for %%F in (yt-dlp.exe ffmpeg.exe ffprobe.exe ffplay.exe deno.exe config.json history.json yoinkdl_native_host.json) do (
    if exist "%~dp0dist\YoinkDL\%%F" move /Y "%~dp0dist\YoinkDL\%%F" "%~dp0_portable_bins\%%F" >nul
)

echo Building YoinkDL v8.3 (YoinkDL.exe + yoinkdl_host.exe) from YoinkDL.spec...
"%PY%" -m PyInstaller --noconfirm --clean YoinkDL.spec
set "BUILD_ERR=%errorlevel%"

for %%F in (yt-dlp.exe ffmpeg.exe ffprobe.exe ffplay.exe deno.exe config.json history.json yoinkdl_native_host.json) do (
    if exist "%~dp0_portable_bins\%%F" move /Y "%~dp0_portable_bins\%%F" "%~dp0dist\YoinkDL\%%F" >nul
)
rmdir /S /Q "%~dp0_portable_bins" 2>nul

if %BUILD_ERR%==0 (
    if exist "%~dp0browser_extension" (
        if exist "%~dp0dist\YoinkDL\browser_extension" rmdir /S /Q "%~dp0dist\YoinkDL\browser_extension"
        xcopy "%~dp0browser_extension" "%~dp0dist\YoinkDL\browser_extension\" /E /I /Y >nul
    )
    if exist "%~dp0ЯК_ВСТАНОВИТИ_ПЛАГІН.txt" (
        copy /Y "%~dp0ЯК_ВСТАНОВИТИ_ПЛАГІН.txt" "%~dp0dist\YoinkDL\ЯК_ВСТАНОВИТИ_ПЛАГІН.txt" >nul
    )
    echo.
    echo Packaging release archives (YoinkDL_Update.zip + YoinkDL_Portable.zip)...
    "%PY%" "%~dp0pack_releases.py"
    echo.
    echo Build complete! Output folder: %~dp0dist\YoinkDL\
) else (
    echo.
    echo Build failed. Check the output above.
)
pause
