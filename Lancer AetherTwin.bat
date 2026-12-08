@echo off
rem Lanceur AetherTwin (I&F Core) : double-clic, ou raccourci « AetherTwin » du bureau.
rem Il démarre le Hub et ouvre le tableau de bord dans sa propre fenêtre (icône AetherTwin) ; tout se pilote de là
rem (modules, WoW Assistant, overlay OBS, Professeur, connaissances, scantrad).
rem Si le Hub tourne déjà, il ouvre seulement la fenêtre du tableau de bord.
rem Cette console se lance réduite, dans sa propre fenêtre (conhost : jamais regroupée en onglet avec d'autres), et
rem se ferme d'elle-même quand le Hub s'arrête. Elle reste ouverte si l'utilisateur l'a choisi dans la fenêtre
rem « Arrêter le Hub » (code 3) ou si le Hub s'arrête sur une erreur, pour la lire.
if /i not "%~1"=="--reduit" (
  start "AetherTwin - Hub" /min conhost.exe "%ComSpec%" /c call "%~f0" --reduit
  exit /b
)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title AetherTwin (I^&F Core) - Hub

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Environnement Python introuvable : %PY%
  echo Installe-le une fois avec :  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
  pause
  exit /b 1
)
if not exist "config\local.yaml" (
  copy /y "config\local.example.yaml" "config\local.yaml" >nul
  echo config\local.yaml cree a partir de l'exemple.
)

echo Hub AetherTwin : tableau de bord sur http://127.0.0.1:5750/
echo Cette fenetre se ferme a l'arret du Hub, sauf si tu choisis de la garder (bouton "Arreter le Hub").
echo.
"%PY%" -m core.daemon --open
set "CODE=%ERRORLEVEL%"
if "%CODE%"=="3" (
  echo.
  echo Hub arrete. Ce terminal reste ouvert comme demande.
  pause
  exit /b 0
)
if not "%CODE%"=="0" (
  echo.
  echo Le Hub s'est arrete sur une erreur ^(voir ci-dessus^).
  pause
)
exit /b
