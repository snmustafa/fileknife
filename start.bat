@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title FileKnife - http://localhost:8000

rem ---- Find Python ----
set "PY="
where py >nul 2>&1 && py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  where python >nul 2>&1 && python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo  [ERROR] Python was not found.
  echo  Install Python 3.12: https://www.python.org/downloads/windows/
  echo  Tick "Add python.exe to PATH" during setup.
  echo.
  start "" "https://www.python.org/downloads/windows/"
  pause
  exit /b 1
)

rem ---- Virtual environment ----
rem A .venv copied from another computer does not work (it points to the old Python); recreate it if broken.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
  if errorlevel 1 (
    echo  The virtual environment does not work on this computer ^(it may have been copied^).
    echo  Recreating it...
    rmdir /s /q ".venv"
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo  First run: creating the virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo  [ERROR] Could not create the virtual environment.
    pause
    exit /b 1
  )
)
set "VPY=%~dp0.venv\Scripts\python.exe"

rem ---- Install / update packages (instant when nothing changed) ----
"%VPY%" "%~dp0setup_deps.py"
if errorlevel 2 (
  pause
  exit /b 1
)

rem ---- Run the panel (loop for Settings > Restart) ----
:loop
"%VPY%" -m app
if "%errorlevel%"=="3" (
  set "ARAC_NO_BROWSER=1"
  echo  Restarting the panel...
  goto loop
)
echo.
echo  The panel has stopped.
pause
