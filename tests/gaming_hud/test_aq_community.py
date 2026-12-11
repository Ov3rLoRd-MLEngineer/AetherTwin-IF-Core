"""Base communautaire d'Aether Quest : contributions fusionnées, liste blanche revérifiée, paquet à part."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from tests.gaming_hud.test_addon_modules import load_addon, lupa  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("aq_community", ROOT / "scripts" / "aq_community.py")
aqc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aqc)


def contribution(tmp_path: Path, name: str, quests: dict, flavor: str = "classic") -> Path:
    data = {"format": "aetherquest-contribution/1", "license": "Apache-2.0", "app": "test",
            "games": {flavor: {"version": "Classic", "quests": quests}}}
    path = tmp_path / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def where(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(aqc, "STORE", tmp_path / "store")
    monkeypatch.setattr(aqc, "LUA_OUT", tmp_path / "Communaute.lua")
    return tmp_path


def test_contributions_are_merged_counted_once_and_rechecked(where: Path) -> None:
    a = contribution(where, "a.json", {
        "101": {"t": "La forêt", "lvl": 5, "giver": {"map": 37, "x": 48.2, "y": 41.9, "name": "Marshal"},
                "obj": {"1": {"text": "Loups tués", "spots": [{"map": 37, "x": 40, "y": 60}]}}},
        "102": {"t": "|cffffd100Coloré|r", "pack": True},            # marquée « paquet » : refusée
        "abc": {"t": "pas un numéro"}})
    b = contribution(where, "b.json", {
        "101": {"t": "Autre titre", "ender": {"map": 37, "x": 50, "y": 50},
                "obj": {"1": {"spots": [{"map": 37, "x": 41, "y": 61}]}}, "secret": "rien"}})
    assert aqc.add([a, b]) == {"classic": (1, 1)}
    assert aqc.add([a]) == {}                                       # le même fichier n'est compté qu'une fois
    q = aqc.load_store("classic")["quests"]["101"]
    assert q["t"] == "La forêt" and q["seen"] == 2 and q["ender"]["x"] == 50 and "secret" not in q
    assert len(q["obj"]["1"]["spots"]) == 2
    bad = where / "bad.json"
    bad.write_text(json.dumps({"format": "aetherquest-contribution/1", "license": "GPL-3.0", "games": {}}))
    with pytest.raises(aqc.Refus):
        aqc.add([bad])


def test_built_pack_loads_in_aether_quest_as_a_separate_cited_source(where: Path) -> None:
    aqc.add([contribution(where, "a.json", {"101": {"t": "La forêt", "lvl": 5,
                                                     "giver": {"map": 37, "x": 48.2, "y": 41.9}}})])
    path, counts = aqc.build(min_seen=1)
    assert counts["classic"] == 1 and counts["tbc"] == 0
    assert aqc.build(min_seen=2)[1]["classic"] == 0                 # vue une seule fois : écartée avec --min 2
    aqc.build(min_seen=1)
    lua, g, ns = load_addon("classic")
    lua.execute(path.read_text(encoding="utf-8"))
    q = ns.Quests.Get(101)
    assert q.t == "La forêt" and q.giver.x == 48.2
    assert ns.QuestData.FromPack(q)                                  # jamais recopiée dans la base apprise
    credits = [c.name for c in ns.QuestData.Credits("classic").values()]
    assert "Communauté Aether Quest" in credits


def test_shipped_pack_is_valid_lua() -> None:
    lua, g, ns = load_addon("retail")                                # Communaute.lua est dans le .toc d'Aether Quest
    assert ns.QuestData is not None
