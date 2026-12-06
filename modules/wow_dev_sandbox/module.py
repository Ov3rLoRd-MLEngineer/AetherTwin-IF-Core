"""Module du Hub : WowDevSandbox, bac à sable des addons d'AetherTwin et de WoW Assistant (outil de développement).

Commandes (`POST /modules/wow_dev_sandbox/command/<commande>`, ou bus `module.wow_dev_sandbox.cmd.<commande>`) :

    status            {}                       jeu installé trouvé ? versions, profils déjà construits
    prepare           {"versions"?}            crée / complète le faux dossier du jeu (data/wow_dev_sandbox/world)
    profiles          {"version"?}             profils simulés (toutes les classes, niveau max)
    tools {}  ·  tool {"name", "arguments"}    outils des agents (`agent.py`, mêmes que le serveur MCP)
    hermes {}  ·  hermes_register {}           serveur MCP « aethertwin_wowsandbox » chez Hermes Agent

La fenêtre (`app.py`) s'ouvre depuis les outils d'AetherTwin. Tout est SIMULÉ.
"""

from __future__ import annotations

from typing import Any

from core.module_api import Event, Health, ModuleBase
from modules.wow_dev_sandbox import agent, profiles, world

MCP_NAME = "aethertwin_wowsandbox"
MCP_SCRIPT = profiles.REPO_ROOT / "modules" / "wow_dev_sandbox" / "mcp_server.py"


class WowDevSandboxModule(ModuleBase):
    def start(self) -> None:
        self.bench = agent.Bench()

    def stop(self) -> None:
        if getattr(self, "bench", None) and self.bench.session is not None:
            self.bench.session.close()

    def health(self) -> Health:
        root = profiles.game_root()
        if root is None:
            return Health(ok=True, degraded=True, detail="jeu introuvable : profils impossibles (WDS_GAME_ROOT)")
        return Health(ok=True, detail=f"{len(profiles.installed_versions(root))} version(s) du jeu")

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
        command, payload = event.topic[len(prefix) :], event.payload
        try:
            reply = {"ok": True, "result": self.run(command, payload)}
        except (ValueError, KeyError, TypeError, RuntimeError, OSError) as exc:
            reply = {"ok": False, "error": str(exc) or type(exc).__name__}
        self.publish(
            Event(
                f"module.{self.name}.result",
                {"request_id": payload.get("request_id"), "command": command, **reply},
                source=self.name,
            )
        )

    def run(self, command: str, payload: dict[str, Any]) -> Any:
        """Exécute une commande (aussi appelée directement par les tests)."""
        if command == "status":
            root = profiles.game_root()
            built = sorted(p.stem for p in profiles.PROFILE_DIR.glob("*.json")) if profiles.PROFILE_DIR.is_dir() else []
            return {
                "jeu": str(root) if root else "",
                "versions": profiles.installed_versions(root) if root else [],
                "profils_construits": built,
                "monde": str(world.WORLD),
                "simule": True,
            }
        if command == "prepare":
            return world.prepare(payload.get("versions") or None)
        if command == "profiles":
            return agent.call_tool(self.bench, "wds_profiles", {"version": payload.get("version")})
        if command in ("hermes", "hermes_register"):
            return self.hermes(register=command == "hermes_register")
        if command == "tools":
            return agent.TOOL_SPECS
        if command == "tool":
            return agent.call_tool(self.bench, str(payload.get("name", "")), payload.get("arguments"))
        raise ValueError(f"commande inconnue : {command!r}")
