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

set "STAGE_DIST=%~dp0build\_stage_dist"
if exist "%STAGE_DIST%" rmdir /S /Q "%STAGE_DIST%" 2>nul

echo Building YoinkDL v11.4.1 (Edge WebView2 + modular core + yoinkdl_host.exe) into staging folder...
"%PY%" -m PyInstaller --noconfirm --clean --distpath "%STAGE_DIST%" YoinkDL.spec
set "BUILD_ERR=%errorlevel%"
if not %BUILD_ERR%==0 (
    echo.
    echo Build failed. Check the output above.
    if /I not "%~1"=="--no-pause" pause
    exit /b %BUILD_ERR%
)

if not exist "%~dp0dist\YoinkDL" mkdir "%~dp0dist\YoinkDL"

echo Updating dist\YoinkDL\ without touching external binaries, FFmpeg shared DLLs (av*.dll/sw*.dll/postproc*.dll), or user config...
copy /Y "%STAGE_DIST%\YoinkDL\YoinkDL.exe" "%~dp0dist\YoinkDL\YoinkDL.exe" >nul
if errorlevel 1 (
    echo ERROR: Could not overwrite dist\YoinkDL\YoinkDL.exe - close YoinkDL first.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)
copy /Y "%STAGE_DIST%\YoinkDL\yoinkdl_host.exe" "%~dp0dist\YoinkDL\yoinkdl_host.exe" >nul
if errorlevel 1 (
    echo ERROR: Could not overwrite dist\YoinkDL\yoinkdl_host.exe.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

robocopy "%STAGE_DIST%\YoinkDL\_internal" "%~dp0dist\YoinkDL\_internal" /MIR /NFL /NDL /NJH /NJS /NC /NS /R:2 /W:1 >nul
if errorlevel 8 (
    echo ERROR: robocopy failed while updating dist\YoinkDL\_internal.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

rmdir /S /Q "%STAGE_DIST%" 2>nul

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
