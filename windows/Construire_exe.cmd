@echo off
rem Lanceur Windows range dans windows/ ; Preparer_local place le travail a la racine.
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Preparer_local.cmd"
if errorlevel 1 goto failed
call "%~dp0Preparer_Python.cmd"
if errorlevel 1 goto failed
if not exist ".venv\Scripts\python.exe" (
    "%MSB_PYTHON%" -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onedir --name MySelfieAI --collect-submodules keyring.backends --hidden-import keyring.backends.Windows main.py
if errorlevel 1 goto failed
xcopy /E /I /Y "local_manga" "dist\MySelfieAI\local_manga" /EXCLUDE:local_manga\build_exclude.txt >nul
if errorlevel 1 goto failed
if not exist "dist\MySelfieAI\windows" mkdir "dist\MySelfieAI\windows"
if errorlevel 1 goto failed
copy /Y "windows\Installer_IA_locale.cmd" "dist\MySelfieAI\windows\Installer_IA_locale.cmd" >nul
if errorlevel 1 goto failed
copy /Y "windows\Aide_materiel.cmd" "dist\MySelfieAI\windows\Aide_materiel.cmd" >nul
if errorlevel 1 goto failed
copy /Y "windows\Configurer.cmd" "dist\MySelfieAI\windows\Configurer.cmd" >nul
if errorlevel 1 goto failed
copy /Y "MATERIEL.md" "dist\MySelfieAI\MATERIEL.md" >nul
if errorlevel 1 goto failed
echo.
echo Application construite : dist\MySelfieAI\MySelfieAI.exe
echo Conserver tout le dossier dist\MySelfieAI, pas uniquement le fichier exe.
set "MYSELFIEAI_PROJECT=%CD%"
powershell -NoProfile -Command "$project=$env:MYSELFIEAI_PROJECT; $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'MySelfieAI.lnk')); $shortcut.TargetPath=Join-Path $project 'dist\MySelfieAI\MySelfieAI.exe'; $shortcut.WorkingDirectory=Join-Path $project 'dist\MySelfieAI'; $shortcut.Description='Photobooth MySelfieBooth'; $shortcut.Save()"
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Construction interrompue. Consulter l'erreur ci-dessus.
pause
exit /b 1
