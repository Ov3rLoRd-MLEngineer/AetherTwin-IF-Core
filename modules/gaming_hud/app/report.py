"""
Brouillon de signalement « Signaler un problème » : versions de l'appli, des addons et du jeu, rien de personnel.

Le brouillon est copié dans le presse-papier et le formulaire des Issues GitHub est ouvert dans le navigateur :
le joueur relit, complète et envoie lui-même. Rien n'est envoyé par l'appli. Le brouillon ne contient ni chemin
de dossier (qui peut contenir le nom de la session Windows), ni nom de personnage, de royaume ou de compte.
"""

import os
import platform
import sys

import gameversion
from snapcache import version_label

ISSUES_URL = "https://github.com/Ov3rLoRd-MLEngineer/AetherTwin-IF-Core/issues/new/choose"
ADDONS = ("HermesAssistant", "AetherQuest", "Orihime", "Cartographe", "Artisan")
HERE = os.path.dirname(os.path.abspath(__file__))


def toc_version(addon_dir, name):
    """« ## Version: » du fichier .toc de l'addon, ou "" s'il est absent."""
    try:
        with open(os.path.join(addon_dir, name, name + ".toc"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.lower().startswith("## version:"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return ""


def app_version():
    """Version de l'appli : celle de l'addon HermesAssistant livré avec elle."""
    return toc_version(os.path.join(HERE, "..", "addon"), "HermesAssistant") or "?"


def game_lines(roots):
    """Une ligne par version du jeu : nom lisible, build, versions des addons installés."""
    lines = []
    for root in roots:
        game_dir = os.path.dirname(os.path.dirname(os.path.normpath(root)))
        label = version_label(os.path.basename(game_dir).lower()) or "?"
        build = gameversion.build_info(game_dir).get("version", "?")
        addons = ", ".join(f"{a} {toc_version(root, a) or 'absent'}" for a in ADDONS)
        lines.append(f"- {label} {build} : {addons}")
    return lines


def draft(roots, language="fr"):
    """Texte du brouillon (Markdown simple), à relire par le joueur avant envoi."""
    lines = [
        f"WoW Assistant {app_version()}",
        f"Windows {platform.release()} ({platform.version()}), Python {sys.version.split()[0]}, langue : {language}",
        "Versions du jeu trouvées :",
    ]
    lines += game_lines(roots) or ["- aucune (dossier du jeu non choisi)"]
    return "\n".join(lines)
