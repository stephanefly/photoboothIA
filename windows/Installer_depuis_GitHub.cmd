@echo off
setlocal EnableExtensions DisableDelayedExpansion
echo Fermer MySelfieAI avant cette premiere installation GitHub.
if not defined LOCALAPPDATA goto failed
if "%LOCALAPPDATA:~0,2%"=="\\" goto failed
if not defined USERPROFILE goto failed
if "%USERPROFILE:~0,2%"=="\\" goto failed
where git >nul 2>nul
if errorlevel 1 (
    echo Installer Git pour Windows depuis https://git-scm.com/downloads/win
    echo Puis relancer ce fichier. Python 3.12 64 bits reste necessaire.
    goto failed
)
set "MSB_GIT_PARENT=%USERPROFILE%\PycharmProjects"
set "MSB_GIT_APP=%MSB_GIT_PARENT%\photoboothIA"
if not exist "%MSB_GIT_PARENT%" mkdir "%MSB_GIT_PARENT%"
if errorlevel 1 goto failed
echo Dossier du projet : "%MSB_GIT_APP%"
if exist "%MSB_GIT_APP%\.git" (
    echo Une copie Git existe deja. Utiliser Mettre a jour MySelfieAI sur le bureau.
    goto failed
)
if exist "%MSB_GIT_APP%" (
    echo Le dossier cible existe sans depot Git. Installation arretee sans ecraser son contenu.
    goto failed
)
git clone --branch main --single-branch "https://github.com/stephanefly/photoboothIA.git" "%MSB_GIT_APP%"
if errorlevel 1 (
    echo Impossible de cloner le depot. Verifier son existence et la connexion GitHub.
    echo Une copie incomplete peut rester a examiner dans "%MSB_GIT_APP%".
    goto failed
)
call "%MSB_GIT_APP%\windows\Installer_et_lancer.cmd"
exit /b %ERRORLEVEL%
:failed
echo Installation GitHub interrompue. Aucun ancien dossier ni fichier client n'a ete supprime.
pause
exit /b 1
