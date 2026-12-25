@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Tool video AI affiliate
if not exist ".venv\Scripts\python.exe" (
    echo Chua co moi truong .venv. Dang tao va cai thu vien, vui long cho vai phut...
    python -m venv .venv || goto :loi
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :loi
)
echo Dang mo tool... Trinh duyet se tu mo trang http://127.0.0.1:7860
echo Dong cua so nay de tat tool.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto :loi
goto :eof

:loi
echo.
echo Co loi khi chay tool. Xem chi tiet trong thu muc logs\ hoac chup man hinh nay gui nguoi ho tro.
pause
