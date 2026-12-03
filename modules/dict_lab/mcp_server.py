"""Serveur MCP (stdio) du dictionnaire, pour Hermes Agent ou tout client MCP. Aucune écoute réseau.

    .venv\\Scripts\\python.exe -m modules.dict_lab.mcp_server
    .venv\\Scripts\\python.exe -I modules\\dict_lab\\mcp_server.py      (forme déclarée chez Hermes)
"""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):  # lancé comme script : la racine du dépôt remplace le dossier du script
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from core.mcp_stdio import ToolServer  # noqa: E402
from modules.dict_lab.agent import TOOL_SPECS, call_tool  # noqa: E402

SERVER = ToolServer(
    {"name": "aethertwin-dico", "version": "0.1.0"},
    "Dictionnaire local d'AetherTwin (japonais, chinois, coréen, vietnamien, thaï) : JMdict, CC-CEDICT, "
    "Wiktionnaire, KANJIDIC2, Tatoeba. Cherche un mot ici avant d'en donner le sens ou la lecture ; si l'outil "
    "répond `trouve: false`, dis que tu ne sais pas au lieu d'inventer. Cite la source donnée.",
    TOOL_SPECS, call_tool)

if __name__ == "__main__":
    SERVER.main()
