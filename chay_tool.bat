@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Tool video AI affiliate
if not exist ".venv\Scripts\python.exe" (
    echo Chua co moi truong .venv. Dang tao va cai thu vien, vui long cho vai phut...
    python -m venv .venv || goto :loi
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :loi
)
rem API video local: chua chay thi bat ngam. May khong co thu muc nay thi bo qua.
call :cong_api && goto :mo_tool
if not exist "%~dp0..\local-video-api\start_server.bat" goto :mo_tool
echo Dang bat API video local (cong 18610)...
start "muse2api" /min "%~dp0..\local-video-api\start_server.bat"
for /l %%i in (1,1,20) do (
    call :cong_api && goto :mo_tool
    ping -n 2 127.0.0.1 >nul
)
echo API video local chua san sang, van mo tool. Kiem tra cua so muse2api.

:mo_tool
rem Cho san pham duoc chon tren dien thoai (App Video AI). Thieu khoa trong .env thi cua so nay tu dong.
start "Cho chon tren dien thoai" /min ".venv\Scripts\python.exe" cho_chon.py
echo Dang mo tool... Trinh duyet se tu mo trang http://127.0.0.1:7860
echo Dong cua so nay de tat tool.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto :loi
goto :eof

:cong_api
netstat -ano -p TCP | findstr /r /c:":18610 .*LISTENING" >nul
exit /b %errorlevel%

:loi
echo.
echo Co loi khi chay tool. Xem chi tiet trong thu muc logs\ hoac chup man hinh nay gui nguoi ho tro.
pause
