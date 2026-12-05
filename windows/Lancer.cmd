@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Preparer_local.cmd"
if errorlevel 1 (
    pause
    exit /b 1
)
if not exist ".venv\Scripts\pythonw.exe" goto install
".venv\Scripts\python.exe" -c "from PySide6.QtWidgets import QApplication; import PIL,cv2,keyring,yaml" >nul 2>&1
if errorlevel 1 goto install
start "" ".venv\Scripts\pythonw.exe" "%CD%\main.py"
exit /b 0
:install
call "%~dp0Installer_et_lancer.cmd"
exit /b %ERRORLEVEL%
