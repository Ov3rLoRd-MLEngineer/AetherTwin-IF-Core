"""Module du Hub : le navigateur d'AetherTwin (onglet Outils → Navigateur).

La fenêtre (Tauri si compilée, sinon pywebview) est `modules/browser/app.py` ; ce module la lance et donne à la page
du Hub ce qu'il faut pour s'en servir. Commandes (`POST /modules/browser/command/<commande>`) :

    status       {}                       fenêtre compilée ?, nombre de favoris, de flux, de visites ; Hermes
    open         {"target"?}              ouvre la fenêtre : rien (page par défaut), « accueil », une adresse http(s)
    history      {"query"?, "limit"?}     dernières visites (titre, adresse, date), gardées sur ce PC
    bookmarks    {}                       favoris importés
    hermes {}  ·  hermes_register {}      serveur MCP « aethertwin_navigateur » chez Hermes
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core.module_api import Event, Health, ModuleBase
from modules.browser import agent, web
from modules.browser.app import TAURI_EXE

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_NAME = "aethertwin_navigateur"
MCP_SCRIPT = REPO_ROOT / "modules" / "browser" / "mcp_server.py"
SITE = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(/\S*)?", re.I)


def _target(value: Any) -> str:
    """Seulement : vide, « accueil » ou une adresse http(s) vérifiée (jamais un fichier ni une commande)."""
    target = str(value or "").strip()
    if target in ("", "accueil"):
        return target
    if SITE.fullmatch(target):            # « wowhead.com/item=1 » : un nom de site, rien d'autre
        target = "https://" + target
    return web.check_url(target)


class BrowserModule(ModuleBase):
    def __init__(self, *args: Any, ctx: agent.Context | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.ctx = ctx or agent.Context(agent.DATA)

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def health(self) -> Health:
        detail = "fenêtre à onglets prête" if TAURI_EXE.is_file() else "fenêtre simple (pywebview)"
        return Health(ok=True, detail=detail)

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

    def status(self) -> dict[str, Any]:
        return {"tauri": TAURI_EXE.is_file(), "favoris": len(self.ctx.bookmarks.all()),
                "flux": len(self.ctx.feeds.all()),
                "visites": len(agent.history(self.ctx.data, limit=200))}

    def run(self, command: str, p: dict[str, Any]) -> Any:
        if command == "status":
            return self.status()
        if command == "open":
            target = _target(p.get("target"))
            self.ctx.launcher(target)
            return {"ouvert": target or "page par défaut"}
        if command == "history":
            return agent.history(self.ctx.data, str(p.get("query") or ""), int(p.get("limit") or 30))
        if command == "bookmarks":
            return self.ctx.bookmarks.all()
        if command == "hermes":
            return self.hermes()
        if command == "hermes_register":
            return self.hermes(register=True)
        raise ValueError(f"commande inconnue : {command!r}")

    def handle_event(self, event: Event) -> None:
        prefix = f"module.{self.name}.cmd."
        if not event.topic.startswith(prefix):
            return
        command, payload = event.topic[len(prefix):], event.payload
        try:
            reply = {"ok": True, "result": self.run(command, payload)}
        except (ValueError, KeyError, TypeError, OSError, web.WebError) as exc:
            reply = {"ok": False, "error": str(exc) or type(exc).__name__}
        self.publish(Event(f"module.{self.name}.result", {"request_id": payload.get("request_id"),
                                                           "command": command, **reply}, source=self.name))
