"""Module du Hub : dictionnaire Æther (japonais, chinois, coréen, vietnamien, thaï).

Les sources ouvertes (JMdict, KANJIDIC2, RADKFILE, KanjiVG, CC-CEDICT, Wiktionnaire, Tatoeba) sont téléchargées une
fois dans `data/dict_lab/sources/`, puis transformées en base SQLite locale ; ensuite tout marche hors ligne. La page
`core/web/dict_app.html` affiche ; les agents passent par les mêmes outils (serveur MCP « aethertwin_dico »).

Commandes (`POST /modules/dict_lab/command/<commande>`, ou bus `module.dict_lab.cmd.<commande>`) :

    status       {}                                   base installée ? entrées par langue, installation en cours
    install      {}                                   télécharge ce qui manque puis construit la base (en fond)
    lookup       {"text", "lang"?, "limit"?}          mot, lecture, romaji, pinyin, ou sens en français/anglais
    analyze      {"sentence", "lang"?}                découpage d'une phrase et sens de chaque mot
    kanji        {"char"}                             fiche d'un kanji et tracés des traits (KanjiVG)
    radicals     {}                                   les clés de recherche (RADKFILE)
    by_radicals  {"keys"}                             kanji contenant toutes ces clés
    examples     {"text", "lang"?, "limit"?}          phrases Tatoeba
    handwriting  {"strokes"}                          kanji les plus proches d'un tracé à la main
    furigana     {"text"}                             lectures au-dessus des kanji d'un texte japonais
    traduire     {"text", "lang"?, "sens"?}           traduction AUTOMATIQUE (modèle local du Hub), marquée
                                                      comme telle : mot absent, ou sens anglais mis en français
    sources      {}                                   sources, licences, présence sur le disque
    tools {}  ·  tool {"name", "arguments"}           outils des agents (mêmes que le serveur MCP)
    hermes {}  ·  hermes_register {}                  serveur MCP « aethertwin_dico » chez Hermes
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from core.module_api import Event, Health, ModuleBase
from modules.dict_lab import agent, build, sources
from modules.dict_lab.dico import NoDatabase

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_NAME = "aethertwin_dico"
MCP_SCRIPT = REPO_ROOT / "modules" / "dict_lab" / "mcp_server.py"


class Installer:
    """Téléchargement des sources puis construction de la base, dans un fil à part (une seule à la fois)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.log: list[str] = []
        self.error = ""
        self.finished = 0.0

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self) -> dict[str, Any]:
        with self.lock:
            if self.running:
                return {"demarre": False, "message": "installation déjà en cours"}
            self.log, self.error, self.finished = [], "", 0.0
            self.thread = threading.Thread(target=self._run, name="dict_lab-install", daemon=True)
            self.thread.start()
        return {"demarre": True}

    def _say(self, line: str) -> None:
        self.log.append(line)
        del self.log[:-200]

    def _run(self) -> None:
        try:
            for source in sources.SOURCES:
                if not (sources.SOURCES_DIR / source.file).is_file():
                    self._say(f"téléchargement : {source.key}")
                    sources.download(source)
            self._say("construction de la base…")
            agent.release()
            report = build.build(log=self._say)
            self._say(f"terminé en {report.get('secondes', '?')} s")
        except Exception as exc:  # noqa: BLE001 — l'erreur est montrée dans la page
            self.error = f"{type(exc).__name__}: {exc}"
            self._say(f"erreur : {self.error}")
        finally:
            self.finished = time.time()

    def state(self) -> dict[str, Any]:
        return {"en_cours": self.running, "journal": self.log[-30:], "erreur": self.error}


class DictLabModule(ModuleBase):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.installer = Installer()

    def start(self) -> None:
        pass

    def stop(self) -> None:
        agent.release()

    def health(self) -> Health:
        if not build.DB_PATH.is_file():
            return Health(ok=True, detail="dictionnaires à installer")
        return Health(ok=True, detail="dictionnaires installés")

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
        except (ValueError, KeyError, TypeError, OSError, NoDatabase) as exc:
            reply = {"ok": False, "error": str(exc) or type(exc).__name__}
        self.publish(Event(f"module.{self.name}.result", {"request_id": payload.get("request_id"),
                                                           "command": command, **reply}, source=self.name))

    def status(self) -> dict[str, Any]:
        out: dict[str, Any] = {"installe": build.DB_PATH.is_file(), "installation": self.installer.state()}
        if out["installe"] and not self.installer.running:
            try:
                out.update(agent.dictionary().status())
            except NoDatabase:
                out["installe"] = False
        return out

    def _limit(self, value: Any, default: int, top: int) -> int:
        try:
            return max(1, min(top, int(value)))
        except (TypeError, ValueError):
            return default

    def run(self, command: str, p: dict[str, Any]) -> Any:
        """Exécute une commande (aussi appelée directement par les tests)."""
        if command == "status":
            return self.status()
        if command == "install":
            return self.installer.start()
        if command == "sources":
            return [{"cle": s.key, "fichier": s.file, "licence": s.licence, "credit": s.credit, "url": s.url,
                     "present": (sources.SOURCES_DIR / s.file).is_file()} for s in sources.SOURCES]
        if command == "tools":
            return agent.TOOL_SPECS
        if command == "tool":
            return agent.call_tool(str(p.get("name", "")), p.get("arguments") or {})
        if command in ("hermes", "hermes_register"):
            return self.hermes(register=command == "hermes_register")
        if command == "traduire":
            from modules.dict_lab import machine
            from modules.scantrad.hub_stages import hub_chat

            chat = hub_chat(str(self.config.get("hub_api") or ""), timeout_s=180)
            senses = p.get("sens")
            return machine.translate(str(p.get("text", "")), p.get("lang") or None, chat,
                                     list(senses) if isinstance(senses, list) else None,
                                     str(self.config.get("model", "")))
        if command in ("voix", "parler"):
            from modules.dict_lab import speech

            if command == "voix":
                voices = speech.all_voices()
                return {"voix": voices, "par_langue": speech.by_language(voices), "aide": speech.INSTALL_HINT}
            return speech.speak(str(p.get("text", "")), str(p.get("lang", "")), float(p.get("rate", 0.9) or 0.9))
        if self.installer.running:
            raise ValueError("installation des dictionnaires en cours : réessaie quand elle est finie")
        d = agent.dictionary()
        lang = p.get("lang") or None
        if command == "lookup":
            return d.lookup(str(p.get("text", "")), lang, self._limit(p.get("limit"), 20, 50))
        if command == "analyze":
            return d.analyze(str(p.get("sentence", "")), lang)
        if command == "kanji":
            return d.kanji(str(p.get("char", "")))
        if command == "radicals":
            return d.radicals()
        if command == "by_radicals":
            keys = p.get("keys")
            return d.by_radicals(list(keys) if isinstance(keys, list) else [])
        if command == "furigana":
            return d.furigana(str(p.get("text", "")))
        if command == "examples":
            return d.examples(str(p.get("text", "")), lang, self._limit(p.get("limit"), 10, 50))
        if command == "handwriting":
            return d.handwriting(p.get("strokes"), self._limit(p.get("limit"), 12, 30))
        raise ValueError(f"commande inconnue : {command!r}")
