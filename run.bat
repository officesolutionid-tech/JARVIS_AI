@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PORT=8787
if not "%~1"=="" set PORT=%~1
echo.
echo   JARVIS AI - asisten pribadi lokal
echo   Membuka http://127.0.0.1:%PORT%/
echo.
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 server.py --host 127.0.0.1 --port %PORT% --open
) else (
  python server.py --host 127.0.0.1 --port %PORT% --open
)
pause
