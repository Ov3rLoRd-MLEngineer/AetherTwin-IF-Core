"""Détection des fenêtres (déclencheurs `windows` des manifestes) et interface générée à la volée (`widget_schema`) :
validation du schéma, module réel dans un processus séparé qui envoie son interface, activation par une fenêtre."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

from core import widget_schema
from core.daemon import Daemon
from core.hardware import windows_watch
from core.hardware.gpu_monitor import GpuMonitor, UnknownBackend
from core.llm_router import LlmError, LlmRouter

LECTEUR = '''
from core.module_api import Health, ModuleBase


class Lecteur(ModuleBase):
    def start(self):
        pass

    def stop(self):
        pass

    def health(self):
        return Health(ok=True)

    def handle_event(self, event):
        pass

    def widget_schema(self):
        return {"title": "Lecteur", "sections": [{"title": "Page", "widgets": [
            {"type": "text", "text": "Chapitre 3"},
            {"type": "gauge", "label": "Lu", "value": 12, "max": 40, "unit": "pages"},
            {"type": "button", "label": "Traduire", "command": "traduire"}]}]}
'''


def ollama_stopped(method: str, url: str, body: dict | None, timeout_s: float) -> dict:
    raise LlmError("Ollama arrêté pour le test")


def make_module(root: Path) -> Path:
    folder = root / "lecteur"
    folder.mkdir(parents=True)
    (folder / "__init__.py").write_text("", encoding="utf-8")
    (folder / "main.py").write_text(LECTEUR, encoding="utf-8")
    manifest = {"name": "lecteur", "version": "0.0.1", "description": "Lecteur de test",
                "entry": "lecteur.main:Lecteur", "vram_min_gb": 0, "vram_comfort_gb": 0,
                "triggers": {"windows": ["Lecteur Manga"]}}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


class Titles:
    def __init__(self) -> None:
        self.titles: list[str] | None = ["Explorateur de fichiers"]

    def __call__(self) -> list[str] | None:
        return None if self.titles is None else list(self.titles)


def wait_for(predicate, timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


# --------------------------------------------------------------------------- schéma
def test_schema_is_validated_and_bounded() -> None:
    schema = widget_schema.validate({"title": "  Mon   module ", "inconnu": 1, "sections": [{"title": "A", "widgets": [
        {"type": "text", "text": "x" * 1000},
        {"type": "gauge", "label": "VRAM", "value": 150, "max": 100, "unit": "%"},
        {"type": "list", "items": [str(i) for i in range(40)]},
        {"type": "button", "label": "Go", "command": "refresh", "payload": {"on": True}, "notify": 1}]}]})
    text, gauge, items, button = schema["sections"][0]["widgets"]
    assert schema["title"] == "Mon module" and len(text["text"]) == widget_schema.MAX_TEXT
    assert gauge["value"] == 100                                   # borné au maximum
    assert len(items["items"]) == widget_schema.MAX_ITEMS and items["more"] == 10
    assert button == {"type": "button", "label": "Go", "command": "refresh", "payload": {"on": True}, "notify": True}
    assert widget_schema.is_empty(widget_schema.validate({"title": "vide"}))


@pytest.mark.parametrize("bad", [
    [], {"sections": {}}, {"sections": [{"widgets": [{"type": "video"}]}]},
    {"sections": [{"widgets": [{"type": "button", "command": "../stop"}]}]},
    {"sections": [{"widgets": [{"type": "button", "command": "stop"}]}]},   # arrêter le module : pas depuis un bouton
    {"sections": [{"widgets": [{"type": "gauge", "value": float("nan")}]}]},
    {"sections": [{"widgets": [{"type": "gauge", "value": 1, "max": 0}]}]},
])
def test_bad_schemas_are_refused(bad) -> None:
    with pytest.raises(widget_schema.WidgetSchemaError):
        widget_schema.validate(bad)


# --------------------------------------------------------------------------- fenêtres
def test_patterns_match_titles_ignoring_case() -> None:
    titles = ["World of Warcraft", "Sans titre - Bloc-notes"]
    assert windows_watch.matching(["world of warcraft", "OBS", " "], titles) == ["world of warcraft"]


@pytest.mark.skipif(sys.platform != "win32", reason="fenêtres de Windows")
def test_real_windows_are_listed() -> None:
    titles = windows_watch.window_titles()
    assert isinstance(titles, list) and all(isinstance(t, str) and t.strip() for t in titles)


@pytest.mark.skipif(sys.platform == "win32", reason="hors de Windows seulement")
def test_without_windows_the_watch_is_degraded() -> None:
    assert windows_watch.window_titles() is None and windows_watch.foreground_process() is None


def test_a_window_activates_its_module_which_sends_its_interface(tmp_path: Path) -> None:
    titles = Titles()
    daemon = Daemon(make_module(tmp_path / "modules"), monitor=GpuMonitor(UnknownBackend()),
                    process_names=lambda: {"explorer.exe"}, llm=LlmRouter(transport=ollama_stopped),
                    window_titles=titles, foreground=lambda: "MangaReader.exe")
    topics: list[tuple[str, dict]] = []
    daemon.bus.subscribe("*", lambda e: topics.append((e.topic, e.payload)))
    daemon.start()
    try:
        daemon.tick()
        assert not daemon.modules["lecteur"].active
        titles.titles = ["Lecteur Manga — One-shot privé.cbz", "Explorateur de fichiers"]
        daemon.tick()
        module = daemon.modules["lecteur"]
        assert module.active and module.auto and module.triggered_by == ["fenêtre « Lecteur Manga »"]
        matched = [p for t, p in topics if t == "trigger.matched"]
        assert matched == [{"module": "lecteur", "by": ["fenêtre « Lecteur Manga »"]}]
        assert "privé" not in json.dumps(topics, ensure_ascii=False)     # le titre ne sort jamais
        assert daemon.status()["foreground"] == "MangaReader.exe"
        assert wait_for(lambda: "lecteur" in daemon.widgets), "interface non reçue"
        widgets = daemon.widgets["lecteur"]["sections"][0]["widgets"]
        assert [w["type"] for w in widgets] == ["text", "gauge", "button"] and widgets[1]["value"] == 12
        assert daemon.modules_status()[0]["has_widgets"] is True

        titles.titles = None                      # énumération en échec : on ne désactive pas à l'aveugle
        daemon.tick()
        assert module.active and daemon.status()["degraded"]["window_watch"] is True
        titles.titles = ["Explorateur de fichiers"]
        daemon.tick()                             # fenêtre fermée : module arrêté, interface retirée
        assert not module.active and "lecteur" not in daemon.widgets and module.triggered_by == []
    finally:
        daemon.stop()


# --------------------------------------------------------------------------- WoW Assistant
def test_wow_assistant_interface_uses_the_filtered_state() -> None:
    from modules.gaming_hud.module import GamingHudModule

    hud = GamingHudModule.__new__(GamingHudModule)
    hud.showcase = False
    hud.last_state = {"state": {"character": {"name": "Lyra", "level": 80, "class": "Mage", "zone": "Dornogal",
                                              "xp": 30, "xpMax": 120}}, "omitted": [], "context": ""}
    schema = widget_schema.validate(hud.widget_schema())
    jeu, diffusion = schema["sections"]
    assert jeu["widgets"][0]["text"].startswith("Lyra, niveau 80 Mage")
    assert jeu["widgets"][2] == {"type": "gauge", "label": "Expérience", "value": 25.0, "max": 100.0, "unit": "%"}
    toggle = diffusion["widgets"][1]
    assert toggle["command"] == "showcase" and toggle["payload"] == {"on": True} and toggle["notify"]
    hud.last_state = {"state": {}, "context": "", "error": "jeu introuvable"}
    assert widget_schema.validate(hud.widget_schema())["sections"][0]["widgets"][0]["text"] == "jeu introuvable"
