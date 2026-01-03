@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set PORT=%1
if "%PORT%"=="" set PORT=5173

where py >nul 2>&1
if %errorlevel% equ 0 (
  set PYBIN=py
) else (
  where python >nul 2>&1
  if %errorlevel% equ 0 (
    set PYBIN=python
  ) else (
    echo Python not found. Please install Python.
    pause
    exit /b 1
  )
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PYBIN% -m venv ".venv"
)

if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment creation failed
  pause
  exit /b 1
)

echo Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
if exist "requirements.txt" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

echo Starting server: http://127.0.0.1:%PORT%/
start "" "http://127.0.0.1:%PORT%/" >nul 2>&1
".venv\Scripts\python.exe" app.py
pause
