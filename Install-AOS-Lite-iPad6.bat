@echo off
title AOS Lite - Easy Installer for iPad 6
if /I "%~1"=="--cli" goto :cli
where python >nul 2>&1
if %errorlevel%==0 (
  python -c "import tkinter" >nul 2>&1
  if %errorlevel%==0 (
    start "" pythonw "%~dp0install-ipad6-gui.py"
    exit /b 0
  )
)
:cli
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-ipad6-windows.ps1"
pause
