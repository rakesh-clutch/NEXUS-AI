@echo off
setlocal
cd /d "%~dp0" || exit /b 1
title NEXUS 5 - Local studio
if exist "%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe" set "PATH=%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin;%PATH%"
if not exist "venv\Scripts\python.exe" (
  echo Python environment missing. See README.md.
  pause
  exit /b 1
)
set "STREAMLIT_BROWSER_GATHER_USAGE_STATS=false"
"venv\Scripts\python.exe" -B launch_nexus5.py %1
if errorlevel 1 (
  echo NEXUS could not start. Read the message above.
  if /i not "%~1"=="--check" pause
  exit /b 1
)

