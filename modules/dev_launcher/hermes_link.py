"""Lien avec Hermes Agent : pont MCP déclaré chez Hermes, questions posées à Hermes.

Déclaré une fois chez Hermes (`hermes mcp add`, son `config.yaml` sauvegardé avant en `.bak` horodaté), le pont
sert quel que soit le moyen de parler à Hermes : application, `hermes.exe`, WoW Assistant… Rien n'est modifié chez
Hermes sans un clic sur « Brancher sur Hermes ».
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from modules.dev_launcher.launch import BRIDGE

MCP_NAME = "aethertwin_dev"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def hermes_home() -> Path:
    env = os.environ.get("HERMES_HOME")
    if env:
        return Path(env)
    local = Path(os.environ.get("LOCALAPPDATA") or "") / "hermes"
    if os.environ.get("LOCALAPPDATA") and local.is_dir():
        return local
    return Path.home() / ".hermes"


def registered(config_text: str, name: str = MCP_NAME) -> bool:
    """Le serveur figure-t-il dans la section `mcp_servers` de config.yaml ? (lecture texte, sans YAML)."""
    inside = False
    for line in config_text.splitlines():
        if re.match(r"^mcp_servers\s*:", line):
            inside = True
            continue
        if inside and line and not line[0].isspace() and not line.lstrip().startswith("#"):
            inside = False
        if inside and re.match(rf"^\s+{re.escape(name)}\s*:", line):
            return True
    return False


def state(exe: str) -> dict[str, Any]:
    config = hermes_home() / "config.yaml"
    try:
        text = config.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    return {"installe": bool(exe), "pont": registered(text), "config": config.is_file()}


def backup(path: Path) -> str:
    if path.is_file():
        dest = path.with_name(f"{path.name}.aethertwin-{time.strftime('%Y%m%d-%H%M%S')}.bak")
        shutil.copy2(path, dest)
        return str(dest)
    return ""


def register(exe: str, runner: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    """Déclare le pont chez Hermes avec sa propre commande, config.yaml sauvegardé avant."""
    return register_server(exe, MCP_NAME, ["-I", str(BRIDGE), "hermes"], runner)


def register_server(exe: str, name: str, args: list[str],
                    runner: Callable[..., Any] = subprocess.run, command: str = "") -> dict[str, Any]:
    """Déclare un serveur MCP stdio (lancé par le Python du Hub) chez Hermes, config.yaml sauvegardé avant.
    Sert aussi à d'autres modules (ex. la calculatrice `calc_cas`)."""
    if not exe:
        raise ValueError("Hermes Agent introuvable sur ce PC")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", name):
        raise ValueError(f"nom de serveur MCP invalide : {name!r}")
    config = hermes_home() / "config.yaml"
    if registered(config.read_text(encoding="utf-8", errors="replace") if config.is_file() else "", name):
        return {"pont": True, "deja": True, "sauvegarde": "", **rules()}
    saved = backup(config)
    python = command or sys.executable  # par défaut le Python du Hub ; sinon un programme externe (ex. ArtCraft)
    if not command and python.lower().endswith("pythonw.exe"):
        python = python[:-5] + ".exe"
    result = runner([exe, "mcp", "add", name, "--command", python, "--args", *args],
                    input="y\n", capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=300, creationflags=NO_WINDOW)
    ok = registered(config.read_text(encoding="utf-8", errors="replace") if config.is_file() else "", name)
    if not ok:
        tail = ((result.stdout or "") + (result.stderr or "")).strip().splitlines()[-3:]
        raise ValueError("échec de « hermes mcp add » : " + " / ".join(tail))
    return {"pont": True, "deja": False, "sauvegarde": saved, **rules()}


def server_command(config_text: str, name: str) -> str:
    """Programme lancé pour ce serveur (ligne `command:` de sa section dans config.yaml), ou ""."""
    inside = section = False
    for line in config_text.splitlines():
        if re.match(r"^mcp_servers\s*:", line):
            inside = True
            continue
        if inside and line and not line[0].isspace() and not line.lstrip().startswith("#"):
            inside = False
        if not inside:
            continue
        head = re.match(r"^(\s+)([A-Za-z0-9_]+)\s*:\s*$", line)
        if head and len(head.group(1)) <= 2:
            section = head.group(2) == name
            continue
        found = re.match(r"^\s+command\s*:\s*(.+?)\s*$", line)
        if section and found:
            return found.group(1).strip("'\"")
    return ""


def refresh_server(exe: str, name: str, args: list[str],
                   runner: Callable[..., Any] = subprocess.run, command: str = "") -> dict[str, Any]:
    """Serveur déjà déclaré dont le programme a changé de place (ex. mise à jour d'ArtCraft dans un dossier
    portant la nouvelle version) : retiré puis redéclaré avec le bon chemin. Rien n'est fait s'il est à jour
    ou s'il n'a jamais été déclaré (le branchement reste un choix de l'utilisateur)."""
    config = hermes_home() / "config.yaml"
    text = config.read_text(encoding="utf-8", errors="replace") if config.is_file() else ""
    if not registered(text, name):
        return {"branche": False, "mis_a_jour": False}
    current = server_command(text, name)
    if not command or os.path.normcase(current) == os.path.normcase(command):
        return {"branche": True, "mis_a_jour": False}
    if not exe:
        raise ValueError("Hermes Agent introuvable sur ce PC")
    saved = backup(config)
    runner([exe, "mcp", "remove", name], input="y\n", capture_output=True, text=True, encoding="utf-8",
           errors="replace", timeout=120, creationflags=NO_WINDOW)
    after = config.read_text(encoding="utf-8", errors="replace") if config.is_file() else ""
    if registered(after, name):
        raise ValueError(f"échec de « hermes mcp remove {name} »")
    result = register_server(exe, name, args, runner, command=command)
    return {**result, "branche": True, "mis_a_jour": True, "ancien": current, "sauvegarde": saved}


def rules() -> dict[str, Any]:
    """Met à jour les consignes permanentes des outils dans SOUL.md (voir `hermes_rules`) ; jamais bloquant."""
    from modules.dev_launcher import hermes_rules

    try:
        return {"consignes": hermes_rules.install(hermes_home())}
    except OSError as exc:
        return {"consignes": {"regles": False, "erreur": str(exc)}}
