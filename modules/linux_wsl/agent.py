"""Ubuntu (WSL) comme outil des agents locaux : bus du Hub et serveur MCP `aethertwin_linux`.

Les outils ne lèvent jamais : erreur → {"ok": False, "error": …}.
"""
from __future__ import annotations

import subprocess
from typing import Any

from modules.linux_wsl.wsl import DEFAULT_TIMEOUT, MAX_TIMEOUT, WORKDIR, Wsl


def _spec(name: str, description: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props, "required": required}}}


TOOL_SPECS: list[dict[str, Any]] = [
    _spec("linux_status", "État de l'Ubuntu locale (WSL) du PC : version, utilisateur, processeurs, mémoire, place "
          "libre, Python et git disponibles. À appeler avant un premier usage.", {}, []),
    _spec("linux_run", "Lance une commande bash dans l'Ubuntu locale (WSL), avec l'utilisateur normal (jamais root ; "
          "sudo échoue faute de mot de passe). Pour compiler, tester sous Linux, lancer des outils Linux. Dossier de "
          f"travail par défaut : {WORKDIR}. Durée bornée ({DEFAULT_TIMEOUT} s par défaut, {MAX_TIMEOUT} s au plus), "
          "sorties tronquées au-delà de 20 000 caractères, pas d'entrée clavier. Les disques de Windows sont visibles "
          "sous /mnt/c… : ne les modifie que si l'utilisateur l'a demandé. Chaque commande est notée dans le journal "
          "du Hub.",
          {"command": {"type": "string", "description": "Commande bash (plusieurs lignes acceptées)."},
           "cwd": {"type": "string", "description": f"Dossier Linux (« ~ » accepté). Défaut : {WORKDIR}."},
           "timeout": {"type": "number", "description": f"Secondes, {MAX_TIMEOUT} au plus."}},
          ["command"]),
    _spec("linux_read_file", "Lit un fichier texte de l'Ubuntu locale (jusqu'à 1 Mo).",
          {"path": {"type": "string", "description": "Chemin Linux (« ~/… » accepté)."},
           "max_bytes": {"type": "integer", "description": "Octets lus au plus (200 000 par défaut)."}},
          ["path"]),
    _spec("linux_write_file", "Écrit (ou complète) un fichier texte dans le dossier personnel de l'Ubuntu locale ; "
          "les dossiers manquants sont créés. Refusé hors du dossier personnel.",
          {"path": {"type": "string", "description": f"Chemin Linux sous ~ (ex. « {WORKDIR}/script.py »)."},
           "content": {"type": "string"},
           "append": {"type": "boolean", "description": "Ajouter à la fin au lieu de remplacer."}},
          ["path", "content"]),
]

_WSL: Wsl | None = None


def wsl() -> Wsl:
    global _WSL
    if _WSL is None:
        _WSL = Wsl()
    return _WSL


def call_tool(name: str, arguments: dict[str, Any] | None = None, backend: Wsl | None = None) -> dict[str, Any]:
    args = arguments or {}
    w = backend or wsl()
    try:
        if name == "linux_status":
            return {"ok": True, **w.status()}
        if name == "linux_run":
            result = w.run(str(args.get("command", "")), str(args.get("cwd") or WORKDIR),
                           float(args.get("timeout") or DEFAULT_TIMEOUT))
            return {"ok": result["exit_code"] == 0, **result,
                    **({"error": f"code de sortie {result['exit_code']}"} if result["exit_code"] != 0 else {})}
        if name == "linux_read_file":
            return {"ok": True, **w.read_file(str(args.get("path", "")), int(args.get("max_bytes") or 200_000))}
        if name == "linux_write_file":
            return {"ok": True, **w.write_file(str(args.get("path", "")), str(args.get("content", "")),
                                               bool(args.get("append")))}
        return {"ok": False, "error": f"outil inconnu : {name}"}
    except (ValueError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc) or type(exc).__name__}
