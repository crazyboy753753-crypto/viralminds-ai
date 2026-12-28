@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title VIRALMIND AI

rem -- agar server pehle se chal raha hai to sirf browser kholo
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri http://localhost:8000/health -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 (
  start "" http://localhost:8000
  exit /b 0
)

rem -- python dhoondo
set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" ( where python >nul 2>nul && set PY=python )
if "%PY%"=="" (
  echo.
  echo   Python nahi mila.
  echo   Python install karo: https://www.python.org/downloads/
  echo   Install karte waqt "Add Python to PATH" tick karna.
  echo.
  start "" https://www.python.org/downloads/
  pause
  exit /b 1
)

echo.
echo   VIRALMIND AI start ho raha hai... (30-60 second lag sakte hain)
echo   Is window ko band mat karo.
echo.

%PY% -m pip install -r requirements.txt --quiet

start "" /min cmd /c "timeout /t 6 >nul & start http://localhost:8000"

%PY% -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1

echo.
echo   Server band ho gaya. Dobara chalane ke liye START_HERE.bat par double-click karo.
pause
