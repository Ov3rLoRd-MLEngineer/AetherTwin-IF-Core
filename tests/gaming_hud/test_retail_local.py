"""Retail sans Battle.net (06/12) : vue 3D locale (transmogrification, personnalisation retenue au barbier, mention
en bas du cadre tant qu'elle manque), arbre de talents moderne, glyphes MoP et runes Season of Discovery."""
from __future__ import annotations

import pygame
import pytest


# --------------------------------------------------------------------------------------------- export de l'addon
def test_talent_export_keeps_tree_glyphs_and_runes() -> None:
    from game_connection import _normalize_talents

    raw = {"points": 3, "nodes": [],
           "tree": {"heroID": 41, "subs": [{"id": 41, "name": "Givrefeu", "active": True}, "x"],
                    "nodes": [{"id": 1, "x": 100, "y": 200, "rank": 1, "max": 1, "entries": [{"id": 9}],
                               "edges": [2, "faux"]}, {"x": 5}, "pas un nœud"]},
           "glyphs": [{"socket": 1, "type": 1, "spellID": 56368}, 7],
           "runes": [{"slot": 5, "runes": [{"id": 1, "engraved": True}, None]}, "x"]}
    t = _normalize_talents(raw)
    assert t["tree"]["heroID"] == 41 and [s.get("id") for s in t["tree"]["subs"]] == [41, None]
    assert [n["id"] for n in t["tree"]["nodes"]] == [1] and t["tree"]["nodes"][0]["edges"] == [2]
    assert t["glyphs"] == [{"socket": 1, "type": 1, "spellID": 56368}, {}]     # entrées illisibles : vides
    assert t["runes"][0]["slot"] == 5 and t["runes"][0]["runes"] == [{"id": 1, "engraved": True}, {}]
    empty = _normalize_talents({})
    assert empty["tree"] == {"nodes": [], "heroID": 0, "subs": [], "currency": [], "gates": []}
    assert empty["glyphs"] == [] and empty["runes"] == []


def test_customization_only_counts_for_the_same_race_and_sex() -> None:
    from character import Character

    c = Character()
    c.race_file, c.sex = "BloodElf", 3
    assert c.customization_options() == []
    c.customization = {"raceFile": "BloodElf", "sex": 3, "options": [{"optionId": 1, "choiceId": 2}, "x"]}
    assert c.customization_options() == [{"optionId": 1, "choiceId": 2}]
    c.race_file = "Orc"                                  # changement de race : la personnalisation ne vaut plus
    assert c.customization_options() == []


# --------------------------------------------------------------------------------------------- description 3D
class _Table:
    def __init__(self, rows):
        self._rows = {r["ID"]: r for r in rows}

    def row(self, key):
        return self._rows.get(key)

    def rows(self):
        return list(self._rows.values())

    def ids(self):
        return list(self._rows)


class _Assets:
    """Tables minimales : une race, deux objets, une apparence transmogrifiée."""
    def __init__(self):
        self.tables = {
            "ChrRaces": _Table([{"ID": 10, "ClientFileString": "BloodElf"}]),
            "ChrRaceXChrModel": _Table([{"ID": 1, "ChrRacesID": 10}]),
            "Item": _Table([{"ID": 100, "InventoryType": 1}, {"ID": 200, "InventoryType": 3}]),
            "ItemModifiedAppearance": _Table([{"ID": 1000, "ItemID": 100, "ItemAppearanceID": 50},
                                              {"ID": 2000, "ItemID": 200, "ItemAppearanceID": 60},
                                              {"ID": 3000, "ItemID": 999, "ItemAppearanceID": 70}]),
            "ItemAppearance": _Table([{"ID": 50, "ItemDisplayInfoID": 5}, {"ID": 60, "ItemDisplayInfoID": 6},
                                      {"ID": 70, "ItemDisplayInfoID": 7}]),
        }

    def table(self, name):
        return self.tables[name]

    def rows_by(self, name, field):
        out = {}
        for r in self.tables[name].rows():
            out.setdefault(r.get(field), []).append(r)
        return out


def test_local_model_uses_transmog_hides_slots_and_keeps_customization() -> None:
    from aetherwow3d import snapshot

    assets = _Assets()
    model = snapshot.describe(assets, "BloodElf", 3, {
        1: {"id": 100, "appearance": 3000},             # tête transmogrifiée : apparence 3000 -> display 7
        3: {"id": 200, "hiddenVisual": True},            # épaules masquées : absentes du modèle
    }, options=[{"optionId": 4, "choiceId": 8}, {"optionId": 0, "choiceId": 1}])
    assert model["items"] == [[1, 7]]
    assert model["options"] == [{"optionId": 4, "choiceId": 8}] and model["gender"] == 1


# --------------------------------------------------------------------------------------------- mention du barbier
def _texts(app, monkeypatch):
    seen = []
    real = app.text

    def spy(text, *args, **kwargs):
        seen.append(text)
        return real(text, *args, **kwargs)
    monkeypatch.setattr(app, "text", spy)
    return seen


def test_barber_hint_shows_on_retail_until_the_customization_is_known(app, monkeypatch) -> None:
    import features

    c = app.test_ctx.character
    c.race_file, c.sex, c.customization = "BloodElf", 3, {}
    monkeypatch.setattr(features, "current_folder", lambda: "_retail_")
    monkeypatch.setattr(app, "engine3d_active", lambda: True)
    monkeypatch.setattr(app, "view3d_enabled", lambda: True)
    seen = _texts(app, monkeypatch)
    app.barber_hint(c, (10, 10, 218, 400))
    assert "barbier" in " ".join(seen)

    seen.clear()                                         # réglé : la mention disparaît
    c.customization = {"raceFile": "BloodElf", "sex": 3, "options": [{"optionId": 1, "choiceId": 2}]}
    app.barber_hint(c, (10, 10, 218, 400))
    assert seen == []

    c.customization = {}                                 # autre version que Retail : jamais
    monkeypatch.setattr(features, "current_folder", lambda: "_classic_era_")
    app.barber_hint(c, (10, 10, 218, 400))
    assert seen == []


def test_retail_3d_stays_local_without_a_battle_net_key(app, monkeypatch) -> None:
    import features
    from aetherwow3d import snapshot

    c = app.test_ctx.character
    c.realm, c.race_file, c.sex = "Royaume", "BloodElf", 3
    c.customization = {"raceFile": "BloodElf", "sex": 3, "options": [{"optionId": 1, "choiceId": 2}]}
    c.equipment = {1: {"id": 100, "appearance": 3000}}
    monkeypatch.setattr(features, "current_folder", lambda: "_retail_")

    class Engine:
        cache_dir = ""

        def assets(self, folder):
            return folder

    calls = {}
    app.engine3d = Engine()
    monkeypatch.setattr("aetherwow3d.view.community_data_ready", lambda d: True)
    monkeypatch.setattr(snapshot, "describe", lambda assets, race, sex, equipment, caption="", options=None:
                        calls.update(assets=assets, equipment=equipment, options=options) or {"kind": "character"})
    if app.media is not None:
        monkeypatch.setattr(app.media, "available", lambda: True)
    import model3d
    monkeypatch.setattr(model3d, "character_model", lambda *a: pytest.fail("Battle.net appelé"))
    assert app.character_3d(c) == {"kind": "character"}
    assert calls["assets"] == "_retail_" and calls["options"] == [{"optionId": 1, "choiceId": 2}]
    assert calls["equipment"][1]["appearance"] == 3000


# --------------------------------------------------------------------------------------------- talents
def _node(i, x, y, rank=0, sub=0, kind=0, edges=(), entries=None):
    return {"id": i, "x": x, "y": y, "rank": rank, "max": 1, "type": kind, "sub": sub, "active": 0,
            "edges": list(edges), "entries": entries or [{"id": i * 10, "spellID": 0, "icon": 0, "name": f"N{i}"}]}


def _retail_tree():
    nodes = [_node(1, 1000, 1000, 1, edges=[2]), _node(2, 1600, 1600, 1), _node(3, 2200, 1000),
             _node(4, 9000, 1000, 1, edges=[5]), _node(5, 9600, 1600, 0, kind=2,
                                                        entries=[{"id": 51, "name": "A"}, {"id": 52, "name": "B"}]),
             _node(6, 5000, 1000, 1, sub=41), _node(7, 5000, 1600, 0, sub=39), _node(8, 5000, 400, 0, kind=3)]
    return {"nodes": nodes, "heroID": 41, "subs": [{"id": 41, "name": "Givrefeu", "active": True},
                                                    {"id": 39, "name": "Solfurie", "active": False}]}


def test_retail_tree_splits_class_hero_and_spec() -> None:
    import tabs_talents as tt

    class_nodes, hero, spec, name = tt.split_trait_tree(_retail_tree())
    assert [n["id"] for n in class_nodes] == [1, 2, 3]
    assert [n["id"] for n in spec] == [4, 5]
    assert [n["id"] for n in hero] == [6] and name == "Givrefeu"     # seul le sous-arbre actif
    assert tt.trait_points(class_nodes) == 2 and tt.trait_points([dict(_node(9, 0, 0, 1), free=True)]) == 0
    tip = tt._trait_tip(None, _retail_tree()["nodes"][4])
    assert [r[0] for r in tip["rows"]][:3] == ["Nœud à choix", "A", "B"]


def test_retail_mop_and_sod_talent_views_draw(app, monkeypatch) -> None:
    import features
    import tabs_talents as tt

    ctx = app.test_ctx
    app.state["talent_view"] = "talents"
    ctx.data.talents = dict(ctx.data.talents, tree=_retail_tree())
    monkeypatch.setattr(features, "current_folder", lambda: "_retail_")
    app._buttons, app._tips = [], []
    app.screen.cut.clear()
    tt.draw_talents_tab(app, ctx, (20, 60, 1560, 760))
    assert app.screen.cut == []
    assert len(app._tips) == 6                            # un survol par nœud dessiné (3 classe, 1 héros, 2 spé)

    glyphs = [{"socket": 1, "enabled": True, "type": 1, "spellID": 5, "name": "Glyphe", "icon": 0},
              {"socket": 2, "enabled": False, "type": 2, "spellID": 0}]
    tt.draw_glyphs(app, pygame.Rect(30, 400, 230, 300), glyphs)
    runes = [{"slot": 5, "runes": [{"id": 1, "name": "Rune", "known": True, "engraved": True}, {"id": 2}]}]
    app._tips = []
    tt.draw_runes(app, pygame.Rect(20, 700, 1560, 78), runes)
    assert len(app._tips) == 1
    rows = tt._rune_tip(runes[0], "Torse")["rows"]
    assert [r[2] for r in rows] == ["Runes", "gravée", "à trouver"]
