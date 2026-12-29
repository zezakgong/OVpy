@echo off
chcp 65001 >nul
cd /d "%~dp0.."

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m app_tools %*
    exit /b 0
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m app_tools %*
    if errorlevel 1 pause
    exit /b %errorlevel%
)

python -m app_tools %*
if errorlevel 1 pause
