@echo off
rem Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
cd /d "%~dp0"
title Peggy
if "%~1"=="run" goto run
if not exist ".venv\Scripts\python.exe" goto nosetup
if /i "%~1"=="--text" goto text
fc /b requirements.txt .installed.txt >nul 2>&1
if not errorlevel 1 goto launch
echo Updating Peggy. This only happens after a change...
set "UV_CACHE_DIR=%~dp0.cache"
set "UV_LINK_MODE=copy"
".setup\Scripts\uv.exe" pip install --python ".venv\Scripts\python.exe" -r requirements.txt
if errorlevel 1 goto failed
rmdir /s /q ".cache" >nul 2>&1
copy /y requirements.txt .installed.txt >nul

:launch
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0
rem -----------------------
if errorlevel 1 pause
exit

:text
".venv\Scripts\python.exe" main.py --text
pause
exit /b 0

:nosetup
echo Run setup.bat first.
pause
exit /b 1

:failed
echo The update didn't finish. Check your internet and try again.
pause
exit /b 1
