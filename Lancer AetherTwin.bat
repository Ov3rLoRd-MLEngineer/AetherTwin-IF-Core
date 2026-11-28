@echo off
rem Lanceur AetherTwin (I&F Core) : double-clic, ou raccourci « AetherTwin » du bureau.
rem Il démarre le Hub et ouvre le tableau de bord dans sa propre fenêtre (icône AetherTwin) ; tout se pilote de là
rem (modules, WoW Assistant, overlay OBS, Professeur, connaissances, scantrad).
rem Si le Hub tourne déjà, il ouvre seulement la fenêtre du tableau de bord.
rem Cette console se lance réduite et se ferme d'elle-même quand le Hub s'arrête (bouton « Arrêter le Hub » ou
rem fermeture de sa fenêtre). Elle reste ouverte seulement si le Hub s'arrête sur une erreur, pour la lire.
if /i not "%~1"=="--reduit" (
  start "AetherTwin - Hub" /min "%ComSpec%" /c ""%~f0" --reduit"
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
echo Cette fenetre se ferme seule a l'arret du Hub (bouton "Arreter le Hub" ou fermeture de sa fenetre).
echo.
"%PY%" -m core.daemon --open
if errorlevel 1 (
  echo.
  echo Le Hub s'est arrete sur une erreur ^(voir ci-dessus^).
  pause
)
exit /b
