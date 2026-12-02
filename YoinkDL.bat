@echo off
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0yoinkdl.py"
    exit /b 0
)

where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%~dp0yoinkdl.py"
    exit /b 0
)

echo Python (pythonw) not found in PATH. Please install Python 3.10+.
pause
