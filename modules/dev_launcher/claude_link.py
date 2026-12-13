"""Serveurs MCP de Claude Code, portée utilisateur (`~/.claude.json`, clé `mcpServers`).

Lecture seule du fichier ; les changements passent par la commande officielle `claude mcp` (Claude Code réécrit
lui-même ce fichier, on n'y écrit donc jamais directement). Les serveurs sont en stdio : Claude Code les lance à
chaque session, rien n'écoute sur le réseau.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def config_path() -> Path:
    return Path.home() / ".claude.json"


def servers(path: Path | None = None) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads((path or config_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    found = data.get("mcpServers") if isinstance(data, dict) else None
    return found if isinstance(found, dict) else {}


def same(spec: dict[str, Any], command: str, args: list[str]) -> bool:
    return os.path.normcase(str(spec.get("command", ""))) == os.path.normcase(command) \
        and [os.path.normcase(str(a)) for a in spec.get("args") or []] == [os.path.normcase(str(a)) for a in args]


def set_server(name: str, command: str, args: list[str], runner: Callable[..., Any] = subprocess.run,
               claude: str | None = None, path: Path | None = None) -> str:
    """Déclare (ou corrige) un serveur stdio chez Claude Code. Renvoie "deja", "ajoute" ou "corrige"."""
    current = servers(path).get(name)
    if current is not None and same(current, command, args):
        return "deja"
    exe = claude or shutil.which("claude")
    if not exe:
        raise ValueError("Claude Code introuvable (commande claude)")
    kw = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": 60,
          "creationflags": NO_WINDOW}
    if current is not None:
        runner([exe, "mcp", "remove", "--scope", "user", name], **kw)
    spec = json.dumps({"type": "stdio", "command": command, "args": args, "env": {}})
    out = runner([exe, "mcp", "add-json", "--scope", "user", name, spec], **kw)
    if getattr(out, "returncode", 0):
        raise ValueError(f"échec de « claude mcp add-json {name} » : {(out.stderr or out.stdout or '').strip()[-200:]}")
    return "corrige" if current is not None else "ajoute"
