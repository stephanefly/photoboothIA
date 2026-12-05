@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Preparer_local.cmd"
if errorlevel 1 goto failed
echo Installation de MySelfieAI - Python 3.12 64 bits requis.
if exist ".venv\Scripts\python.exe" goto dependencies
py -3.12 -c "import struct; assert struct.calcsize('P') == 8"
if errorlevel 1 goto python_missing
py -3.12 -m venv .venv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
set "MYSELFIEAI_PROJECT=%CD%"
powershell -NoProfile -Command "$project=$env:MYSELFIEAI_PROJECT; $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'MySelfieAI.lnk')); $shortcut.TargetPath=Join-Path $project '.venv\Scripts\pythonw.exe'; $shortcut.Arguments=([string][char]34)+(Join-Path $project 'main.py')+([string][char]34); $shortcut.WorkingDirectory=$project; $shortcut.Description='Photobooth MySelfieBooth'; $shortcut.Save()"
if errorlevel 1 goto failed
echo Installation terminee. Raccourci MySelfieAI cree sur le bureau.
if exist ".git" (
    powershell -NoProfile -Command "$project=$env:MYSELFIEAI_PROJECT; $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Mettre a jour MySelfieAI.lnk')); $shortcut.TargetPath=Join-Path $project 'windows\Mettre_a_jour.cmd'; $shortcut.WorkingDirectory=$project; $shortcut.Description='Mise a jour GitHub sans compilation'; $shortcut.Save()"
    if errorlevel 1 goto failed
    echo Raccourci Mettre a jour MySelfieAI cree sur le bureau.
)
start "" ".venv\Scripts\pythonw.exe" "%CD%\main.py"
exit /b 0
:python_missing
echo Python 3.12 64 bits avec le lanceur py est introuvable.
echo Installer cette version depuis python.org puis relancer.
pause
exit /b 1
:failed
echo.
echo Installation interrompue. Consulter l'erreur ci-dessus.
echo Ne pas lancer en administrateur pour contourner cette erreur.
pause
exit /b 1
