"""Module du Hub : l'Ubuntu locale (WSL) mise à disposition des agents (serveur MCP « aethertwin_linux »).

Commandes (`POST /modules/linux_wsl/command/<commande>`, ou bus `module.linux_wsl.cmd.<commande>`) :

    status   {}                       état de WSL et de la distribution
    journal  {"limit"?}               dernières actions des agents (commandes, écritures)
    tools {}  ·  tool {"name", "arguments"}   outils des agents (mêmes que le serveur MCP)
    hermes {}  ·  hermes_register {}  serveur MCP « aethertwin_linux » chez Hermes

Le Hub n'exécute pas de commande Linux de lui-même : ce sont les agents qui s'en servent (MCP ou `tool`).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core.module_api import Event, Health, ModuleBase
from modules.linux_wsl import agent

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_NAME = "aethertwin_linux"
MCP_SCRIPT = REPO_ROOT / "modules" / "linux_wsl" / "mcp_server.py"


class LinuxWslModule(ModuleBase):
    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def health(self) -> Health:
        w = agent.wsl()
        if not w.exe:
            return Health(ok=False, detail="WSL absent")
        return Health(ok=True, detail=f"distribution « {w.distro} »")

    def hermes(self, register: bool = False) -> dict[str, Any]:
        from modules.dev_launcher import hermes_link
        from modules.genesis_lab.sources import hermes_exe

        exe = hermes_exe()
        result: dict[str, Any] = {}
        if register:
            result = hermes_link.register_server(exe, MCP_NAME, ["-I", str(MCP_SCRIPT)])
        config = hermes_link.hermes_home() / "config.yaml"
        text = config.read_text(encoding="utf-8", errors="replace") if config.is_file() else ""
        return {**result, "installe": bool(exe), "branche": hermes_link.registered(text, MCP_NAME), "nom": MCP_NAME}

    def handle_event(self, event: Event) -> None:
        prefix = f"module.{self.name}.cmd."
        if not event.topic.startswith(prefix):
            return
        command, payload = event.topic[len(prefix):], event.payload
        try:
            reply = {"ok": True, "result": self.run(command, payload)}
        except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
            reply = {"ok": False, "error": str(exc) or type(exc).__name__}
        self.publish(Event(f"module.{self.name}.result", {"request_id": payload.get("request_id"),
                                                           "command": command, **reply}, source=self.name))

    def run(self, command: str, p: dict[str, Any]) -> Any:
        """Exécute une commande (aussi appelée directement par les tests)."""
        if command == "status":
            return agent.wsl().status()
        if command == "journal":
            return {"entries": agent.wsl().recent(int(p.get("limit") or 30)), "journal": "data/linux_wsl/journal.jsonl"}
        if command == "tools":
            return {"tools": agent.TOOL_SPECS, "mcp": MCP_NAME}
        if command == "tool":
            return agent.call_tool(str(p.get("name", "")), dict(p.get("arguments") or {}))
        if command == "hermes":
            return self.hermes()
        if command == "hermes_register":
            return self.hermes(register=True)
        raise ValueError(f"commande inconnue : {command}")
