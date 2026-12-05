@echo off
cd /d "%~dp0"

set "PYW=pythonw"
if exist "%~dp0.venv\Scripts\pythonw.exe" set "PYW=%~dp0.venv\Scripts\pythonw.exe"

"%PYW%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
if errorlevel 1 goto :no_python

start "" "%PYW%" "%~dp0yoinkdl.py"
exit /b 0

:no_python
echo Python 3.12+ (pythonw) not found. Please install Python 3.12 or newer.
pause
exit /b 1
