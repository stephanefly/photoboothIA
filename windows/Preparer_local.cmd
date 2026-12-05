@echo off
rem Appeler depuis un lanceur qui utilise setlocal. Ne jamais utiliser le NAS comme dossier de travail.
rem Calculer la racine sans cd : compatible avec les chemins UNC du NAS.
for %%I in ("%~dp0..") do set "MSB_SOURCE=%%~fI\"
if not defined LOCALAPPDATA goto profile_error
if "%LOCALAPPDATA:~0,2%"=="\\" goto profile_error
set "MSB_APP_ROOT=%LOCALAPPDATA%\MySelfieAI\application"
if not exist "%MSB_SOURCE%main.py" goto source_error
if not exist "%MSB_SOURCE%requirements.txt" goto source_error
if not exist "%MSB_SOURCE%myselfieai\app.py" goto source_error
rem Une copie Git locale reste dans son depot : ne pas la recopier hors de Git.
if exist "%MSB_SOURCE%.git" goto source_git
rem Eviter qu'un ancien ZIP remplace le code de la copie Git deja installee.
if defined USERPROFILE (
    if exist "%USERPROFILE%\PycharmProjects\photoboothIA\.git" (
        set "MSB_APP_ROOT=%USERPROFILE%\PycharmProjects\photoboothIA"
        goto ready
    )
)
rem Compatibilite avec une eventuelle premiere installation Git dans AppData.
if exist "%LOCALAPPDATA%\MySelfieAI\github\.git" (
    set "MSB_APP_ROOT=%LOCALAPPDATA%\MySelfieAI\github"
    goto ready
)
if /I "%MSB_SOURCE%"=="%MSB_APP_ROOT%\" goto ready
echo Copie du logiciel sur ce PC :
echo "%MSB_APP_ROOT%"
rem Pas de /MIR ni de /PURGE : aucune suppression dans la destination.
robocopy "%MSB_SOURCE%." "%MSB_APP_ROOT%" main.py requirements*.txt README.md VERIFICATION.md MATERIEL.md /R:1 /W:1 /COPY:DAT /NP /NFL /NDL /NJH /NJS
if errorlevel 8 goto copy_error
for %%D in (myselfieai tests tools exemples windows local_manga) do (
    if exist "%MSB_SOURCE%%%D\" (
        robocopy "%MSB_SOURCE%%%D" "%MSB_APP_ROOT%\%%D" /E /R:1 /W:1 /COPY:DAT /XJ /XD __pycache__ .pytest_cache .venv .venv-local modele cache_telechargement sessions photos /NP /NFL /NDL /NJH /NJS
        if errorlevel 8 goto copy_error
    )
)
:ready
cd /d "%MSB_APP_ROOT%"
if errorlevel 1 goto directory_error
exit /b 0
:source_git
if "%MSB_SOURCE:~0,2%"=="\\" (
    echo Utiliser un clone Git local au PC, pas un depot partage sur le NAS.
    exit /b 1
)
cd /d "%MSB_SOURCE%"
if errorlevel 1 goto directory_error
set "MSB_APP_ROOT=%CD%"
exit /b 0
:profile_error
echo ERREUR : le profil Windows local est introuvable ou redirige vers le reseau.
echo Copier le logiciel dans un dossier local et verifier LOCALAPPDATA.
exit /b 1
:source_error
echo ERREUR : archive incomplete. Extraire tout le dossier MySelfieAI avant de lancer.
exit /b 1
:copy_error
echo ERREUR : copie locale impossible. Verifier l'acces au NAS et l'espace disque.
exit /b 1
:directory_error
echo ERREUR : impossible d'ouvrir le dossier local. Installation arretee.
exit /b 1
