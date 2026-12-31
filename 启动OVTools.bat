@echo off
chcp 65001 >nul
cd /d "%~dp0.."

rem 命令行模式保留控制台，桌面模式使用 pythonw 独立启动。
for %%A in (%*) do if /i "%%~A"=="--cli" goto console

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m app_tools %*
    exit /b 0
)
for /f "delims=" %%P in ('where python.exe 2^>nul') do (
    if exist "%%~dpPpythonw.exe" (
        start "" "%%~dpPpythonw.exe" -m app_tools %*
        exit /b 0
    )
    goto console
)

:console
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m app_tools %*
) else (
    python -m app_tools %*
)
if errorlevel 1 pause
