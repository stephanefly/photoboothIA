@echo off
setlocal EnableExtensions DisableDelayedExpansion
for %%I in ("%~dp0..") do set "MSB_LOCAL_ROOT=%%~fI"
if exist "%MSB_LOCAL_ROOT%\main.py" (
    call "%~dp0Preparer_local.cmd"
    if errorlevel 1 goto failed
) else (
    cd /d "%MSB_LOCAL_ROOT%"
    if errorlevel 1 goto failed
)
echo Installation optionnelle du moteur local AMD - Python 3.10 a 3.12 64 bits.
echo L environnement principal MySelfieAI reste separe.
if exist ".venv-local\Scripts\python.exe" goto dependencies
rem Utiliser d abord le Python du logiciel, meme si le lanceur py est absent.
if not exist ".venv\Scripts\python.exe" goto find_launcher
".venv\Scripts\python.exe" -c "import sys, struct; assert (3,10) <= sys.version_info[:2] <= (3,12) and struct.calcsize('P') == 8" >nul 2>&1
if errorlevel 1 goto find_launcher
echo Creation du moteur avec le Python deja installe pour MySelfieAI.
".venv\Scripts\python.exe" -m venv .venv-local
if errorlevel 1 goto failed
goto dependencies
:find_launcher
rem Les roues officielles torch-directml existent pour ces trois versions.
for %%V in (3.12 3.11 3.10) do (
    py -%%V -c "import struct; assert struct.calcsize('P') == 8" >nul 2>&1
    if not errorlevel 1 (
        echo Creation du moteur avec Python %%V.
        py -%%V -m venv .venv-local
        if errorlevel 1 goto failed
        goto dependencies
    )
)
goto python_missing
:dependencies
".venv-local\Scripts\python.exe" -c "import sys, struct; assert (3,10) <= sys.version_info[:2] <= (3,12) and struct.calcsize('P') == 8; print('Python moteur local :', sys.version.split()[0])"
if errorlevel 1 goto incompatible_environment
".venv-local\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
".venv-local\Scripts\python.exe" -m pip install -r local_manga\requirements.txt
if errorlevel 1 goto failed
".venv-local\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
".venv-local\Scripts\python.exe" local_manga\worker.py --check
if errorlevel 1 goto failed
if not exist "local_manga\modele\installation_complete.txt" (
    ".venv-local\Scripts\python.exe" local_manga\worker.py --download
    if errorlevel 1 goto failed
)
echo Termine. Moteur pret pour les profils existants ai_provider=local.
echo Le panneau Parametres IA de cette version configure uniquement OpenAI.
pause
exit /b 0
:python_missing
echo Aucun Python compatible trouve : installer Python 3.12 64 bits avec le lanceur py.
echo Ou lancer windows\Installer_et_lancer.cmd pour preparer le Python du logiciel.
pause
exit /b 1
:incompatible_environment
echo L environnement .venv-local utilise un Python incompatible.
echo Renommer ce dossier .venv-local puis relancer cet installateur.
pause
exit /b 1
:failed
echo Installation interrompue. Conserver le message affiche ci-dessus.
echo Verifier le pilote AMD compatible RX580 si le test DirectML echoue.
pause
exit /b 1
