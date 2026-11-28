"""Serveur MCP (stdio) de l'Ubuntu locale (WSL), pour Hermes Agent ou tout client MCP. Aucune écoute réseau.

    .venv\\Scripts\\python.exe -m modules.linux_wsl.mcp_server
    .venv\\Scripts\\python.exe -I modules\\linux_wsl\\mcp_server.py      (forme déclarée chez Hermes)
"""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):  # lancé comme script : la racine du dépôt remplace le dossier du script
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from core.mcp_stdio import ToolServer  # noqa: E402
from modules.linux_wsl.agent import TOOL_SPECS, call_tool  # noqa: E402

SERVER = ToolServer(
    {"name": "aethertwin-linux", "version": "0.1.0"},
    "Ubuntu locale (WSL) du PC d'AetherTwin : lancer des commandes Linux, lire et écrire des fichiers dans le dossier "
    "personnel. Utilisateur normal, jamais root ; chaque commande est notée dans le journal du Hub. Commence par "
    "linux_status.",
    TOOL_SPECS, call_tool)

if __name__ == "__main__":
    SERVER.main()
