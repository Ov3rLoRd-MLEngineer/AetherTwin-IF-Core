"""
WowDevSandbox : faux dossier d'installation du jeu, pour que WoW Assistant se croie branché sur un vrai WoW.

    data/wow_dev_sandbox/world/World of Warcraft/
        .build.info                 copie de celui du jeu installé (versions, numéros de build)
        Data/                       jonction vers les fichiers du jeu installé (icônes, modèles 3D : lecture seule)
        _retail_/ _classic_/ …      une version simulée par version installée :
            Interface/AddOns/       COPIES des addons du dépôt (rafraîchies à chaque démarrage et /reload)
            WTF/Account/SANDBOX/    SavedVariables écrites par le bac à sable, au format du jeu
            Logs/WoWCombatLog.txt   journal de combat simulé
            Fonts/                  jonction vers les polices du jeu (si présentes)

Rien n'est jamais écrit dans le vrai dossier du jeu : les jonctions ne servent qu'à lire. WoW Assistant est lancé
avec WOW_ASSISTANT_GAME_PATH (dossier de version simulé) et WOW_ASSISTANT_SANDBOX (son propre état, réglages
compris : voir config.py et settings.py de WoW Assistant).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from modules.wow_dev_sandbox.profiles import DATA_DIR, REPO_ROOT, VERSIONS, game_root

WORLD = DATA_DIR / "world" / "World of Warcraft"
ASSISTANT_STATE = DATA_DIR / "assistant"
ADDON_SOURCE = REPO_ROOT / "modules" / "gaming_hud" / "addon"
ASSISTANT_DIR = REPO_ROOT / "modules" / "gaming_hud" / "app"
ACCOUNT = "SANDBOX"


def _link(link: Path, target: Path) -> bool:
    """Jonction (Windows, sans droits d'administrateur) ou lien symbolique vers un dossier existant."""
    if link.exists() or not target.is_dir():
        return link.exists()
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        done = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],  # noqa: S603, S607
            capture_output=True,
            check=False,
        )
        return done.returncode == 0
    link.symlink_to(target, target_is_directory=True)
    return True


def version_dir(folder: str) -> Path:
    return WORLD / folder


def wtf_dir(folder: str) -> Path:
    return version_dir(folder) / "WTF"


def addons_dir(folder: str) -> Path:
    return version_dir(folder) / "Interface" / "AddOns"


def combat_log(folder: str) -> Path:
    return version_dir(folder) / "Logs" / "WoWCombatLog.txt"


def sync_addons(folder: str, source: Path = ADDON_SOURCE) -> list[str]:
    """Recopie les addons du dépôt dans la version simulée (le dépôt reste la source : on y modifie, puis /reload)."""
    target = addons_dir(folder)
    target.mkdir(parents=True, exist_ok=True)
    names = []
    for addon in sorted(source.iterdir()) if source.is_dir() else []:
        if not (addon / f"{addon.name}.toc").is_file():
            continue
        dest = target / addon.name
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        elif dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(addon, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        names.append(addon.name)
    return names


def prepare(folders=None, root: Path | None = None) -> dict:
    """Crée (ou complète) le faux dossier du jeu pour les versions demandées (toutes celles installées par défaut)."""
    root = root or game_root()
    if root is None:
        raise FileNotFoundError("aucune installation du jeu trouvée (variable WDS_GAME_ROOT pour la donner)")
    folders = [f for f in (folders or VERSIONS) if (root / f).is_dir()]
    WORLD.mkdir(parents=True, exist_ok=True)
    build = root / ".build.info"
    if build.is_file():
        shutil.copyfile(build, WORLD / ".build.info")
    linked = _link(WORLD / "Data", root / "Data")
    for folder in folders:
        for sub in ("WTF/Account/" + ACCOUNT + "/SavedVariables", "Logs", "Interface/AddOns", "Screenshots"):
            (version_dir(folder) / sub).mkdir(parents=True, exist_ok=True)
        _link(version_dir(folder) / "Fonts", root / folder / "Fonts")
        sync_addons(folder)
    ASSISTANT_STATE.mkdir(parents=True, exist_ok=True)
    return {"world": str(WORLD), "versions": folders, "data_linked": linked}


def assistant_env(folder: str) -> dict:
    env = dict(os.environ)
    env["WOW_ASSISTANT_GAME_PATH"] = str(version_dir(folder))
    env["WOW_ASSISTANT_SANDBOX"] = str(ASSISTANT_STATE)
    return env


def launch_assistant(folder: str) -> subprocess.Popen:
    """Lance WoW Assistant branché sur la version simulée (fenêtre titrée « bac à sable »)."""
    prepare([folder])
    return subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=str(ASSISTANT_DIR),  # noqa: S603 — chemins fixes
        env=assistant_env(folder),
    )


__all__ = [
    "WORLD",
    "ACCOUNT",
    "prepare",
    "sync_addons",
    "version_dir",
    "wtf_dir",
    "addons_dir",
    "combat_log",
    "assistant_env",
    "launch_assistant",
]
