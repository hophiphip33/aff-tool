@echo off
setlocal
title muse2api - http://127.0.0.1:18610
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Run: python -m venv .venv
    echo         then: .venv\Scripts\python.exe -m pip install -e ".[dev]"
    pause
    exit /b 1
)
if not exist ".env" (
    echo [ERROR] .env not found. Copy .env.example to .env and fill it in.
    pause
    exit /b 1
)
set PYTHONUTF8=1
echo API:       http://127.0.0.1:18610
echo Dashboard: http://127.0.0.1:18610/dashboard
echo Press Ctrl+C to stop.
echo.
".venv\Scripts\python.exe" -m muse2api
echo.
echo Server stopped (exit code %errorlevel%).
pause
