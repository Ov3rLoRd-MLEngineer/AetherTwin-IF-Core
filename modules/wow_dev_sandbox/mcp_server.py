"""Serveur MCP (stdio, JSON-RPC ligne par ligne) : les outils de WowDevSandbox (bac à sable des addons)
pour Hermes Agent ou tout client MCP.

    .venv\\Scripts\\python.exe -m modules.wow_dev_sandbox.mcp_server
    .venv\\Scripts\\python.exe -I modules\\wow_dev_sandbox\\mcp_server.py      (forme déclarée chez Hermes)

Aucune écoute réseau. Le faux dossier du jeu et les captures sont dans `data/wow_dev_sandbox` (hors du dépôt).
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any, TextIO

if __package__ in (None, ""):  # lancé comme script : la racine du dépôt remplace le dossier du script
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from modules.wow_dev_sandbox.agent import TOOL_SPECS, Bench, call_tool  # noqa: E402

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "aethertwin-wow-dev-sandbox", "version": "0.1.0"}
INSTRUCTIONS = (
    "WowDevSandbox : bac à sable des addons d'AetherTwin (HermesAssistant, Aether Quest, Orihime) "
    "dans une API du jeu SIMULÉE, sans lancer WoW. Commence par wds_profiles puis wds_start ; après une "
    "modification d'un addon, wds_reload. wds_report liste erreurs Lua et API manquantes. Rapporte "
    "toujours les résultats comme simulés : un essai en jeu reste nécessaire."
)


def tool_list() -> list[dict[str, Any]]:
    return [
        {
            "name": s["function"]["name"],
            "description": s["function"]["description"],
            "inputSchema": s["function"]["parameters"],
        }
        for s in TOOL_SPECS
    ]


def handle(bench: Bench, message: Any) -> dict[str, Any] | None:
    if not isinstance(message, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Requête invalide"}}
    method, mid, params = message.get("method"), message.get("id"), message.get("params") or {}
    if mid is None:
        return None

    def ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        wanted = params.get("protocolVersion")
        return ok(
            {
                "protocolVersion": wanted if wanted in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": INSTRUCTIONS,
            }
        )
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tool_list()})
    if method == "tools/call":
        result = call_tool(bench, str(params.get("name")), params.get("arguments") or {})
        return ok(
            {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "structuredContent": result,
                "isError": not result.get("ok", False),
            }
        )
    if method in ("resources/list", "prompts/list"):
        return ok({method.split("/")[0]: []})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Méthode inconnue : {method}"}}


def serve(stdin: TextIO, stdout: TextIO, bench: Bench) -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply: Any = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON illisible"}}
        else:
            if isinstance(message, list):
                reply = [r for r in (handle(bench, m) for m in message) if r is not None] or None
            else:
                reply = handle(bench, message)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()


def main() -> None:
    protocol_out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n", line_buffering=True)
    sys.stdout = sys.stderr  # le protocole passe par la sortie standard : tout autre affichage va sur stderr
    serve(io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8"), protocol_out, Bench())


if __name__ == "__main__":
    main()
