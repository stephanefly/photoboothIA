@echo off
setlocal EnableExtensions DisableDelayedExpansion
echo MySelfieAI - Canon EOS 550D et DNP DS620, Windows 11.
echo.
echo 1. Canon : obtenir le SDK officiel via le portail developpeur Europe.
echo    Extraire les DLL Windows x64 du meme SDK dans un dossier local.
echo    Dans Camera, indiquer ce dossier puis Tester le Canon.
echo 2. DNP : installer le pilote DS620 Windows 11 depuis le site officiel.
echo    Choisir 4x6 dans le pilote, puis Actualiser dans Impression.
echo.
echo Ce fichier ouvre les sites fabricants. Il n installe aucun pilote.
if not defined LOCALAPPDATA goto sites
if not exist "%LOCALAPPDATA%\MySelfieAI\canon_sdk" mkdir "%LOCALAPPDATA%\MySelfieAI\canon_sdk"
if exist "%LOCALAPPDATA%\MySelfieAI\canon_sdk" start "" "%LOCALAPPDATA%\MySelfieAI\canon_sdk"
:sites
start "" "https://developers.canon-europe.com/"
start "" "https://dnpphoto.eu/fr/telechargements/"
echo.
echo Consulter MATERIEL.md pour la procedure et les limites de validation.
pause
exit /b 0
