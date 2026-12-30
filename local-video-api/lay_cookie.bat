@echo off
setlocal
chcp 65001 >nul
title Nap tai khoan Muse
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo [LOI] May nay chua cai server local-video-api ^(thieu .venv^).
    pause
    exit /b 1
)
"%PY%" -c "import playwright" >nul 2>&1
if errorlevel 1 (
    echo Lan dau chay: dang cai Playwright...
    "%PY%" -m pip install playwright
    if errorlevel 1 (
        echo [LOI] Khong cai duoc Playwright. Kiem tra mang roi thu lai.
        pause
        exit /b 1
    )
)
"%PY%" "%~dp0lay_cookie.py" %*
echo.
pause
