@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Preparer_local.cmd"
if errorlevel 1 (
    pause
    exit /b 1
)
if not exist ".venv\Scripts\pythonw.exe" (
    echo Lancer d'abord windows\Installer_et_lancer.cmd
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "%CD%\main.py"
exit /b 0
