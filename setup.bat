@echo off
rem Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
setlocal
cd /d "%~dp0"
title Peggy setup
echo Setting up Peggy. This downloads about 5 GB, so use good internet.
echo.

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1 && set "PY=py -3"
if defined PY goto havepy
python -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1 && set "PY=python"
if defined PY goto havepy
echo Python is missing. Get it from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" if you see it, then run this file again.
goto fail

:havepy
echo [1/4] Preparing Python...
rem Peggy gets her own Python 3.13 in this folder. Yours isn't changed.
set "UV_PYTHON_INSTALL_DIR=%~dp0.python"
set "UV_CACHE_DIR=%~dp0.cache"
set "UV_LINK_MODE=copy"
if not exist ".setup\Scripts\python.exe" %PY% -m venv .setup
if errorlevel 1 goto fail
".setup\Scripts\python.exe" -m pip install -q --disable-pip-version-check uv
if errorlevel 1 goto fail
if exist ".venv\Scripts\python.exe" goto packages
".setup\Scripts\uv.exe" venv --managed-python --python 3.13 .venv
if errorlevel 1 goto fail

:packages
".setup\Scripts\uv.exe" pip install --python ".venv\Scripts\python.exe" -r requirements.txt
if errorlevel 1 goto fail
rmdir /s /q ".cache" >nul 2>&1
copy /y requirements.txt .installed.txt >nul

set "PEGGY_OWNER="
set /p "PEGGY_OWNER=What should Peggy call you? "
".venv\Scripts\python.exe" -c "import os; from peggy import config; config.set_owner(os.environ.get('PEGGY_OWNER', ''))"

echo [2/4] Downloading the speech model...
".venv\Scripts\python.exe" -c "from peggy import config; from peggy.ears import Ears; Ears(config.load()['speech'])"
if errorlevel 1 goto fail

echo [3/4] Checking Ollama, which runs the AI model...
rem On another drive, keep the AI model in this folder, unless Ollama is already set up.
if /i "%~d0"=="%SystemDrive%" goto findollama
if defined OLLAMA_MODELS goto findollama
if exist "%USERPROFILE%\.ollama\models\manifests" goto findollama
set "OLLAMA_MODELS=%~dp0models\ollama"
if not exist "%OLLAMA_MODELS%" mkdir "%OLLAMA_MODELS%"
setx OLLAMA_MODELS "%OLLAMA_MODELS%" >nul

:findollama
set "OLLAMA=ollama"
where ollama >nul 2>&1 && goto haveollama
set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if exist "%OLLAMA%" goto haveollama
winget install --id Ollama.Ollama -e
if exist "%OLLAMA%" goto haveollama
echo Ollama is missing. Get it from https://ollama.com/download then run this file again.
goto fail

:haveollama
echo [4/4] Starting the AI engine. This can take a minute...
".venv\Scripts\python.exe" -m peggy.server
if errorlevel 1 goto fail

echo Downloading the AI model, about 2 GB...
"%OLLAMA%" pull qwen2.5:3b
if not errorlevel 1 goto finished
echo The download was interrupted. Run this file again and it will carry on.
goto fail

:finished
echo.
echo Done. Double-click start.bat to meet Peggy.
pause
exit /b 0

:fail
echo.
echo Setup stopped. The messages above say why.
pause
exit /b 1
