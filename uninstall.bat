@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title FileKnife - Uninstall
if not exist ".venv\Scripts\python.exe" (
  echo  No installation found.
  pause
  exit /b 0
)
echo  Removing the Shift + click listener, right-click menu, Send To entry and shortcuts...
"%~dp0.venv\Scripts\python.exe" -m app.install uninstall
echo.
echo  To remove FileKnife completely, delete this folder.
pause
