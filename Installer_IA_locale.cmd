@echo off
setlocal EnableExtensions DisableDelayedExpansion
if exist "%~dp0main.py" (
    call "%~dp0Preparer_local.cmd"
    if errorlevel 1 goto failed
) else (
    cd /d "%~dp0"
)
echo Installation optionnelle du moteur local AMD - Python 3.10 64 bits.
echo L environnement principal MySelfieAI reste separe.
py -3.10 -c "import struct; assert struct.calcsize('P') == 8"
if errorlevel 1 goto python_missing
if not exist ".venv-local\Scripts\python.exe" (
    py -3.10 -m venv .venv-local
    if errorlevel 1 goto failed
)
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
echo Termine. Ouvrir MySelfieAI, Parametres, Manga / IA, Fournisseur Local.
pause
exit /b 0
:python_missing
echo Installer Python 3.10 64 bits avec le lanceur py depuis python.org.
echo Cette version cohabite avec le Python 3.12 du logiciel principal.
pause
exit /b 1
:failed
echo Installation interrompue. Conserver le message affiche ci-dessus.
echo Verifier le pilote AMD compatible RX580 si le test DirectML echoue.
pause
exit /b 1
