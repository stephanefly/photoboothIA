@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Preparer_local.cmd"
if errorlevel 1 goto failed
if not exist ".git" (
    echo Cette copie n'est pas geree par Git.
    echo Lancer d'abord Installer_depuis_GitHub.cmd apres creation du depot.
    goto failed
)
if not exist ".venv\Scripts\python.exe" (
    echo Lancer d'abord Installer_et_lancer.cmd pour preparer Python.
    goto failed
)
rem Ce bloc est lu avant Git pull pour supporter la mise a jour du lanceur lui-meme.
(
    ".venv\Scripts\python.exe" -m myselfieai.updater
    pause
    exit /b
)
:failed
pause
exit /b 1
