@echo off
setlocal EnableExtensions DisableDelayedExpansion
if exist "%~dp0..\MySelfieAI.exe" if not exist "%~dp0..\main.py" (
    start "" "%~dp0..\MySelfieAI.exe" --setup
    exit /b 0
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Demarrer.ps1" -Setup
if errorlevel 1 pause
exit /b %ERRORLEVEL%
