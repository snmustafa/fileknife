@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title FileKnife - Build exe

if not exist ".venv\Scripts\python.exe" (
  echo  Run install.bat first.
  pause
  exit /b 1
)
set "VPY=%~dp0.venv\Scripts\python.exe"

echo  Installing / updating PyInstaller...
"%VPY%" -m pip install -q -U pyinstaller
if errorlevel 1 (
  echo  [ERROR] Could not install PyInstaller. Check your internet connection.
  pause
  exit /b 1
)

echo  Building the exe (this can take a few minutes)...
if exist "dist\FileKnife" rmdir /s /q "dist\FileKnife"
"%VPY%" -m PyInstaller --noconfirm --log-level WARN fileknife.spec
if errorlevel 1 (
  echo  [ERROR] Build failed.
  pause
  exit /b 1
)

echo  Creating the zip...
if exist "dist\FileKnife-windows.zip" del "dist\FileKnife-windows.zip"
powershell -NoProfile -Command "Compress-Archive -Path dist\FileKnife -DestinationPath dist\FileKnife-windows.zip"

echo.
echo  Done:  dist\FileKnife\FileKnife.exe
echo  For GitHub Releases:  dist\FileKnife-windows.zip
explorer "dist\FileKnife"
pause
