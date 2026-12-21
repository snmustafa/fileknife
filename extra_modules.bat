@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title FileKnife - Extra modules
if not exist ".venv\Scripts\python.exe" (
  echo  Run start.bat once first.
  pause
  exit /b 1
)
set "VPY=%~dp0.venv\Scripts\python.exe"
echo.
echo  ===== Optional AI modules (internet required) =====
echo   1) Background removal (rembg, ~200 MB)
echo   2) Speech to text (faster-whisper, ~300 MB + model)
echo   3) Offline translation (Argos Translate, ~1-2 GB)
echo   4) High quality PNG -^> SVG vectorizing (vtracer, small)
echo   5) All of the above
echo   6) Reinstall / repair all packages
echo   0) Exit
echo.
set /p CHOICE=" Your choice: "
if "%CHOICE%"=="1" "%VPY%" -m pip install -U "rembg[cpu]"
if "%CHOICE%"=="2" "%VPY%" -m pip install -U faster-whisper
if "%CHOICE%"=="3" "%VPY%" -m pip install -U argostranslate
if "%CHOICE%"=="4" "%VPY%" -m pip install -U vtracer
if "%CHOICE%"=="5" "%VPY%" -m pip install -U "rembg[cpu]" faster-whisper argostranslate vtracer
if "%CHOICE%"=="6" "%VPY%" "%~dp0setup_deps.py" --force
echo.
echo  Done. If the panel is open, use Settings ^> Restart.
pause
