@echo off
rem Lance WoW Assistant avec Python 3.11, depuis le dossier de ce fichier.
rem Ce terminal se lance réduit dans la barre des tâches, dans sa propre fenêtre (conhost), et se ferme avec
rem l'appli ; il reste ouvert si le joueur décoche « Fermer aussi le terminal » en quittant (code 3) ou sur erreur.
if /i not "%~1"=="--reduit" (
  start "WoW Assistant" /min conhost.exe "%ComSpec%" /c call "%~f0" --reduit
  exit /b
)
title WoW Assistant
cd /d "%~dp0"
set "AETHERTWIN_WOW_CONSOLE=1"

py -3.11 --version >nul 2>nul
if errorlevel 1 (
    echo [ERREUR] Python 3.11 est introuvable ^(commande : py -3.11^).
    pause
    exit /b 1
)

py -3.11 -c "import pygame, PIL" >nul 2>nul
if errorlevel 1 (
    echo Installation des dependances pour Python 3.11...
    py -3.11 -m pip install -r requirements.txt
)

py -3.11 main.py
set "CODE=%ERRORLEVEL%"
if "%CODE%"=="3" (
    echo.
    echo WoW Assistant ferme. Ce terminal reste ouvert comme demande.
    pause
    exit /b 0
)
if not "%CODE%"=="0" (
    echo.
    echo WoW Assistant s'est arrete avec une erreur ^(voir ci-dessus^).
    pause
)
