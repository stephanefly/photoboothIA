@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Preparer_local.cmd"
if errorlevel 1 goto failed
echo Installation de MySelfieAI - Python 3.12 64 bits requis.
call "%~dp0Preparer_Python.cmd"
if errorlevel 1 goto failed
if exist ".venv\Scripts\python.exe" goto dependencies
"%MSB_PYTHON%" -m venv .venv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from PySide6.QtWidgets import QApplication; import PIL,cv2,keyring,yaml"
if errorlevel 1 goto failed
set "MYSELFIEAI_PROJECT=%CD%"
powershell -NoProfile -Command "$project=$env:MYSELFIEAI_PROJECT; $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'MySelfieAI.lnk')); $shortcut.TargetPath=Join-Path $PSHOME 'powershell.exe'; $shortcut.Arguments='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File '+([string][char]34)+(Join-Path $project 'windows\Demarrer.ps1')+([string][char]34); $shortcut.WorkingDirectory=$project; $shortcut.WindowStyle=7; $shortcut.Description='Photobooth MySelfieBooth'; $shortcut.Save()"
if errorlevel 1 goto failed
echo Installation terminee. Raccourci MySelfieAI cree sur le bureau.
if exist ".git" (
    powershell -NoProfile -Command "$project=$env:MYSELFIEAI_PROJECT; $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Mettre a jour MySelfieAI.lnk')); $shortcut.TargetPath=Join-Path $project 'windows\Mettre_a_jour.cmd'; $shortcut.WorkingDirectory=$project; $shortcut.Description='Mise a jour GitHub sans compilation'; $shortcut.Save()"
    if errorlevel 1 goto failed
    echo Raccourci Mettre a jour MySelfieAI cree sur le bureau.
)
if /I "%~1"=="--setup" (
    start "" ".venv\Scripts\pythonw.exe" "%CD%\main.py" --setup
) else (
    start "" ".venv\Scripts\pythonw.exe" "%CD%\main.py"
)
exit /b 0
:failed
echo.
echo Installation interrompue. Consulter l'erreur ci-dessus.
echo Ne pas lancer en administrateur pour contourner cette erreur.
pause
exit /b 1
