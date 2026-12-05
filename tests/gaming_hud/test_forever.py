"""Version WoW Forever : fonctions absentes cachées (Mythique+, Chambre forte, logis, Raidbots), Questie lu par
l'addon, et Hermes prévenu de la variante."""
import json
import os
from pathlib import Path


def test_features_by_flavor(tmp_path) -> None:
    import features
    forever, retail = str(tmp_path / "_forever_"), str(tmp_path / "_retail_")
    assert features.flavor(forever) == "forever" and features.label(forever) == "WoW Forever"
    assert not features.has("mythicplus", forever) and not features.has("housing", forever)
    assert features.has("mythicplus", retail) and features.coach_note(retail) == ""
    assert "Mythique+" in features.coach_note(forever)


def test_forever_hides_absent_features(app, tmp_path, monkeypatch) -> None:
    from config import WoWConfig
    monkeypatch.setattr(WoWConfig, "WOW_PATH", str(tmp_path / "_forever_"))
    shots = os.environ.get("AETHERTWIN_SHOTS")
    clicked = []
    monkeypatch.setattr(app, "copy_simc_profile", lambda: clicked.append(1))
    for tab in ("Personnage", "Instances et Chambre", "Collections du bataillon"):
        app.active_tab = app.TABS.index(tab)
        app.state["collection"] = "decor"
        for _ in range(2):
            app.screen.cut.clear()
            app.draw(app.test_ctx)
        assert app.screen.cut == []
        if shots:
            import pygame
            Path(shots).mkdir(parents=True, exist_ok=True)
            pygame.image.save(app.screen, os.path.join(shots, f"forever_{app.active_tab}.png"))
    assert app.state["collection"] != "decor"                   # pas de logis sur Forever
    app.active_tab = 0
    app.draw(app.test_ctx)
    assert not any("Raidbots" in str(getattr(t, "get", lambda k, d=None: d)("rows", "")) for _r, t in app._tips)


def test_hermes_is_told_the_flavor(tmp_path) -> None:
    import hermes_mcp
    folder = tmp_path / "_forever_"
    folder.mkdir()

    class Game:
        def snapshot(self):
            return {"character": {"name": "Sakura"}, "quests": {"questie": "12.9.0", "list": [
                {"title": "Loups", "id": 10, "status": "complete",
                 "questie": {"finisher": "Marshal Dughan", "required": 5}}]}}

        def source(self):
            return "test"

        def _game_path(self):
            return str(folder)

    status = json.loads(hermes_mcp.call_tool(Game(), "wow_status", {})["content"][0]["text"])
    assert "WoW Forever" in status["variante"]
    quests = json.loads(hermes_mcp.call_tool(Game(), "wow_quests", {})["content"][0]["text"])
    assert "Questie 12.9.0" in quests["questie"]
    assert quests["liste"][0]["questie"] == {"à_rendre_à": "Marshal Dughan", "niveau_requis": 5}


def test_displayed_character_version_drives_tabs(app, monkeypatch) -> None:
    """Demande d'Ov3rLoRd (05/12) : l'appli suit la version lancée et n'active que ce qui y sert (logis : Retail
    seulement ; ni hauts faits ni collections sur Classic Era / TBC ; « Instances » sans Chambre hors Retail)."""
    import features
    monkeypatch.setitem(features._current, "folder", "_anniversary_")
    assert features.flavor() == "tbc" and features.label() == "TBC Anniversary"
    assert not features.has("housing") and not features.tab_available("Hauts Faits")
    hidden = {app.TABS.index("Hauts Faits"), app.TABS.index("Collections du bataillon")}
    app.active_tab = app.TABS.index("Hauts Faits")
    app.draw(app.test_ctx)
    shown = [tab for _rect, tab in app._tab_rects]
    assert not hidden & set(shown) and app.active_tab == shown[0]
    assert features.tab_title("Instances et Chambre") == "Instances"
    app.move_tab(shown[0], 1)                                  # déplacer un onglet ignore les onglets cachés
    assert app.visible_tabs()[1] == shown[0]

    monkeypatch.setitem(features._current, "folder", "_classic_")
    assert features.flavor() == "mists" and features.tab_available("Hauts Faits")
    assert features.tab_title("Collections du bataillon") == "Collections" and "MoP Classic" in features.coach_note()
    monkeypatch.setitem(features._current, "folder", "_retail_")
    assert features.has("housing") and features.tab_title("Instances et Chambre") == "Instances et Chambre"
