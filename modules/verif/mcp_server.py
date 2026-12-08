"""Serveur MCP (stdio) des réponses vérifiées : chercher, compter, citer, API Python et Lua réellement disponibles.

    .venv\\Scripts\\python.exe -m modules.verif.mcp_server
    .venv\\Scripts\\python.exe -I modules\\verif\\mcp_server.py      (forme déclarée chez Hermes)

Aucune écoute réseau, lecture seule.
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):  # lancé comme script : la racine du dépôt remplace le dossier du script
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from core.mcp_stdio import ToolServer  # noqa: E402
from modules.verif.agent import TOOL_SPECS, call_tool  # noqa: E402

SERVER = ToolServer(
    {"name": "aethertwin-verif", "version": "0.1.0"},
    "Outils pour répondre juste au lieu d'estimer : verif_count pour tout compte, verif_grep pour trouver et citer "
    "(fichier:ligne), verif_python_api et verif_lua_api avant d'écrire du code avec une fonction (si elle n'y est "
    "pas, ne l'invente pas), verif_edge_values pour les cas limites. Cite toujours la source rendue par l'outil.",
    TOOL_SPECS,
    call_tool,
)

if __name__ == "__main__":
    SERVER.main()
