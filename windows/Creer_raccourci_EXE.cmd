@echo off
setlocal EnableExtensions DisableDelayedExpansion
for %%P in ("%~dp0..") do set "MYSELFIEAI_EXE_DIR=%%~fP"
if not exist "%MYSELFIEAI_EXE_DIR%\MySelfieAI.exe" (
    echo Executable introuvable. Extraire le dossier complet avant de lancer ce script.
    exit /b 1
)
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $directory=$env:MYSELFIEAI_EXE_DIR; $desktop=[Environment]::GetFolderPath('Desktop'); $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path $desktop 'MySelfieAI (EXE).lnk')); $shortcut.TargetPath=Join-Path $directory 'MySelfieAI.exe'; $shortcut.IconLocation=$shortcut.TargetPath + ',0'; $shortcut.WorkingDirectory=$directory; $shortcut.Description='Photobooth MySelfieBooth'; $shortcut.Save()"
exit /b %errorlevel%
