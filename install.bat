@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title FileKnife - Setup

echo.
echo  ==========================================================
echo     FileKnife - desktop app setup
echo  ==========================================================
echo.

rem ---- Find Python ----
set "PY="
where py >nul 2>&1 && py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  where python >nul 2>&1 && python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo  [ERROR] Python was not found.
  echo  Install Python 3.12: https://www.python.org/downloads/windows/
  echo  Tick "Add python.exe to PATH" during setup, then run this file again.
  start "" "https://www.python.org/downloads/windows/"
  pause
  exit /b 1
)

rem ---- Virtual environment (recreate if it was copied from another computer) ----
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
  if errorlevel 1 (
    echo  The old virtual environment does not work on this computer, recreating it...
    rmdir /s /q ".venv"
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo  Creating the virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo  [ERROR] Could not create the virtual environment.
    pause
    exit /b 1
  )
)
set "VPY=%~dp0.venv\Scripts\python.exe"

rem ---- Packages ----
"%VPY%" "%~dp0setup_deps.py"
if errorlevel 2 (
  pause
  exit /b 1
)

rem ---- Desktop integration ----
echo.
echo  In File Explorer, hold Shift and click a file to open the FileKnife conversion panel.
echo  This starts automatically with Windows.
echo.
set "MENU="
set /p ANSWER=" Also add 'Convert with FileKnife' to the right-click menu? (Y/N) [N]: "
if /i "%ANSWER%"=="Y" set "MENU=--context-menu"
"%VPY%" -m app.install install %MENU%
if errorlevel 1 (
  echo  [WARNING] Shortcuts or Shift + click could not be set up. The panel still works.
)

echo.
echo  Setup complete. Open the app with the "FileKnife" icon on your desktop.
echo  Starting the app now...
start "" "%~dp0.venv\Scripts\pythonw.exe" -m app.desktop
timeout /t 4 >nul
exit /b 0
