@echo off
rem Appeler apres Preparer_local.cmd ; MSB_PYTHON est retourne au lanceur.
set "MSB_PYTHON="
if not exist ".venv\Scripts\python.exe" goto installed
".venv\Scripts\python.exe" -c "import sys,struct; assert sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8" >nul 2>&1
if errorlevel 1 (
    echo L environnement .venv est incompatible. Le renommer puis relancer l installation.
    exit /b 1
)
set "MSB_PYTHON=%CD%\.venv\Scripts\python.exe"
exit /b 0
:installed
if not exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" goto launcher
"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -c "import sys,struct; assert sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8" >nul 2>&1
if errorlevel 1 goto launcher
set "MSB_PYTHON=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
exit /b 0
:launcher
for /f "delims=" %%P in ('py -3.12 -c "import sys,struct; assert struct.calcsize('P') == 8; print(sys.executable)" 2^>nul') do set "MSB_PYTHON=%%P"
if defined MSB_PYTHON exit /b 0
if defined MSB_PYTHON_TRIED goto missing
where winget >nul 2>&1
if errorlevel 1 goto missing
echo Installation de Python 3.12 x64 via le gestionnaire Windows...
winget install --id Python.Python.3.12 --exact --source winget --architecture x64 --scope user --silent --accept-source-agreements --accept-package-agreements --disable-interactivity
if errorlevel 1 goto missing
set "MSB_PYTHON_TRIED=1"
goto installed
:missing
echo Python 3.12 x64 introuvable. Installer Python depuis https://www.python.org/downloads/windows/
echo Puis relancer windows\Installer_et_lancer.cmd. Aucun environnement existant n a ete supprime.
exit /b 1
