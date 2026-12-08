"""
WowDevSandbox : une session de jeu simulée complète (profil + faux dossier du jeu + addons + combat), partagée par
la fenêtre (app.py) et le serveur MCP (mcp_server.py).

    s = Session("retail-warrior")      # prépare le faux WoW, recopie les addons, connecte le personnage
    s.command("/ha")                   # commande tapée dans la discussion
    s.combat()                         # combat simulé (événements + journal de combat si activé)
    s.reload()                         # /reload : SavedVariables écrites, addons recopiés depuis le dépôt, reconnexion
    s.report()                         # addons chargés, erreurs Lua, API manquantes, événements vus
"""

from __future__ import annotations

from pathlib import Path

from modules.wow_dev_sandbox import profiles, world
from modules.wow_dev_sandbox.combat import Fight
from modules.wow_dev_sandbox.runtime import Runtime

GAME_SIZE = (1280, 720)


class Session:
    def __init__(self, profile_id: str, size=GAME_SIZE, measure=None, on_chat=None, addons=None, locale=None):
        profile = profiles.find_profile(profile_id)
        if profile is None:
            raise KeyError(f"profil inconnu : {profile_id} (voir la liste des profils)")
        if locale:  # langue du client simulé (frFR par défaut, enUS pour essayer les traductions des addons)
            profile = {**profile, "locale": locale}
        self.profile = profile
        self.version = profile["version"]
        self.size = size
        self.measure = measure
        self.on_chat = on_chat
        self.addons = addons
        self.chat_history: list[dict] = []
        self.fights: list[dict] = []
        world.prepare([self.version])
        self.rt: Runtime | None = None
        self._connect()

    # ------------------------------------------------------------------ cycle de vie
    def _chat(self, entry):
        self.chat_history.append(entry)
        del self.chat_history[:-3000]
        if self.on_chat:
            self.on_chat(entry)

    def _connect(self):
        self.rt = Runtime(
            self.profile,
            [world.addons_dir(self.version)],
            world.wtf_dir(self.version),
            account=world.ACCOUNT,
            size=self.size,
            wanted=self.addons,
            measure=self.measure,
            on_chat=self._chat,
        )
        self.rt.start()
        self.rt.run_for(0.5)

    def reload(self) -> dict:
        """Comme /reload en jeu : SavedVariables écrites, puis addons relus (recopiés depuis le dépôt)."""
        logging = bool(self.rt.lua.globals().LoggingCombat()) if self.rt else False
        written = self.rt.save_variables() if self.rt else []
        world.sync_addons(self.version)
        self._connect()
        if logging:  # le journal de combat survit au /reload, comme en jeu
            self.set_combat_logging(True)
        return {"sauvegardes_ecrites": written, "addons": self.rt.loaded}

    def tick(self, elapsed: float):
        self.rt.tick(elapsed)
        if self.rt.reload_requested:  # ReloadUI() appelé par un addon (/ha save, /reload…)
            self.rt.reload_requested = False
            self.reload()

    def close(self) -> list[str]:
        written = self.rt.save_variables() if self.rt else []
        self.rt = None
        return written

    # ------------------------------------------------------------------ actions
    def command(self, text: str, run_seconds: float = 0.5) -> list[dict]:
        before = len(self.chat_history)
        if text.strip().lower() in ("/reload", "/rl", "/reloadui"):
            self.reload()
        else:
            self.rt.command(text)
            self.rt.run_for(run_seconds)
            if self.rt.reload_requested:
                self.rt.reload_requested = False
                self.reload()
        return self.chat_history[before:]

    def combat(self, target: dict | None = None, force_log: bool = False, seconds: float = 60.0) -> dict:
        fight = Fight(self.rt, target, world.combat_log(self.version), force_log=force_log)
        result = fight.run(max_seconds=seconds)
        self.fights.append(result)
        return result

    def set_combat_logging(self, on: bool) -> bool:
        return bool(self.rt.lua.globals().LoggingCombat(bool(on)))

    def save(self) -> list[str]:
        return self.rt.save_variables()

    def report(self) -> dict:
        rt = self.rt
        return {
            "profil": self.profile["id"],
            "personnage": self.profile["label"],
            "version": self.version,
            "addons_charges": rt.loaded,
            "erreurs_lua": rt.errors[-30:],
            "nb_erreurs": len(rt.errors),
            "api_manquantes": dict(sorted(rt.missing.items(), key=lambda kv: -kv[1])[:40]),
            "evenements_vus": dict(sorted(rt.events_seen.items(), key=lambda kv: -kv[1])[:40]),
            "combats": self.fights[-5:],
            "dossier_du_jeu": str(world.version_dir(self.version)),
            "sauvegardes": str(rt.account_sv.parent),
        }

    def chat(self, last: int = 50) -> list[dict]:
        return self.chat_history[-last:]

    def saved_file(self, addon: str, per_character: bool = False) -> Path:
        base = self.rt.char_sv if per_character else self.rt.account_sv
        return base / f"{addon}.lua"


__all__ = ["Session", "GAME_SIZE"]
