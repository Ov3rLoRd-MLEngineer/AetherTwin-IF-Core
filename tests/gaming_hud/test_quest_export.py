"""Données de quêtes des joueurs : fichier anonymisé, liste blanche, rien d'un paquet GPL, rien n'est envoyé."""

from __future__ import annotations

import json
from pathlib import Path

import quest_export

SAVED = """
AetherQuestDB = {
 ["migrated"] = 1,
 ["settings"] = {["plan"] = true},
 ["guideDrafts"] = {["Mon parcours"] = {["steps"] = {}}},
 ["questdb"] = {
  ["retail"] = {
   ["quests"] = {
    [101] = {
     ["t"] = "|cffffd100La forêt d'Elwynn|r",
     ["lvl"] = 5,
     ["secret"] = "Aeliana-Hyjal",
     ["giver"] = {["map"] = 37, ["x"] = 42.1234, ["y"] = 65.98, ["npc"] = 197, ["name"] = "Maréchal McBride"},
     ["ender"] = {["map"] = 37, ["x"] = 41.0, ["y"] = 66.0, ["name"] = "Aeliana"},
     ["obj"] = {
      {["text"] = "Kobolds tués : 0/10", ["mob"] = "Kobold", ["spots"] = {{["map"] = 37, ["x"] = 40.04, ["y"] = 70.0}}},
     },
    },
    [102] = {["pack"] = true, ["t"] = "Venue d'un paquet GPL"},
    [103] = {["t"] = "Aide Aeliana à Hyjal"},
   },
  },
 },
}
"""


def _game(tmp_path: Path, saved: str = SAVED) -> Path:
    game = tmp_path / "Joueur Secret" / "World of Warcraft" / "_retail_"
    sv = game / "WTF" / "Account" / "COMPTE123" / "SavedVariables"
    sv.mkdir(parents=True)
    (sv / "AetherQuest.lua").write_text(saved, encoding="utf-8")
    (game / "WTF" / "Account" / "COMPTE123" / "Hyjal" / "Aeliana").mkdir(parents=True)
    (game / "Interface" / "AddOns").mkdir(parents=True)
    (game.parent / ".build.info").write_text(
        "Branch!STRING:0|Active!DEC:1|Version!STRING:0|Product!STRING:0\neu|1|12.1.5.70961|wow\n", encoding="utf-8"
    )
    return game


def test_export_keeps_only_whitelisted_game_data(tmp_path: Path) -> None:
    data = quest_export.build([str(_game(tmp_path))], "2.0.0")
    assert data["format"] == quest_export.FORMAT and data["license"] == "Apache-2.0" and data["app"] == "2.0.0"
    retail = data["games"]["retail"]
    assert retail["version"] == "Retail" and retail["patch"] == "12.1.5"
    assert sorted(retail["quests"]) == ["101"]  # 102 vient d'un paquet, 103 cite le personnage
    q = retail["quests"]["101"]
    assert q["t"] == "La forêt d'Elwynn" and q["lvl"] == 5 and "secret" not in q
    assert q["giver"] == {"map": 37, "x": 42.1, "y": 66.0, "npc": 197, "name": "Maréchal McBride"}
    assert q["ender"] == {"map": 37, "x": 41.0, "y": 66.0}  # nom du personnage retiré
    assert q["obj"]["1"]["spots"] == [{"map": 37, "x": 40.0, "y": 70.0}]
    text = json.dumps(data, ensure_ascii=False)
    for private in ("Aeliana", "Hyjal", "COMPTE123", "Joueur Secret", "Mon parcours", "paquet", str(tmp_path)):
        assert private not in text


def test_write_creates_a_file_and_summary(tmp_path: Path) -> None:
    path, data = quest_export.write([str(_game(tmp_path))], out_dir=str(tmp_path / "out"))
    assert Path(path).parent == tmp_path / "out" and json.loads(Path(path).read_text(encoding="utf-8")) == data
    assert quest_export.summary(data) == "1 quête(s) (Retail 1)"


def test_nothing_learned_or_broken_file(tmp_path: Path) -> None:
    assert quest_export.summary(quest_export.build([])) == "0 quête(s)"
    game = _game(tmp_path, "AetherQuestDB = {")
    assert quest_export.build([str(game)])["games"] == {}


def test_two_accounts_are_merged(tmp_path: Path) -> None:
    game = _game(tmp_path)
    other = game / "WTF" / "Account" / "AUTRE" / "SavedVariables"
    other.mkdir(parents=True)
    (other / "AetherQuest.lua").write_text(SAVED.replace("40.04", "55.5").replace('["lvl"] = 5,', ""), encoding="utf-8")
    q = quest_export.build([str(game)])["games"]["retail"]["quests"]["101"]
    assert q["lvl"] == 5
    assert sorted(s["x"] for s in q["obj"]["1"]["spots"]) == [40.0, 55.5]


def test_button_writes_the_file(app, tmp_path: Path, monkeypatch) -> None:
    from config import WoWConfig

    game = _game(tmp_path)
    monkeypatch.setattr(WoWConfig, "WOW_PATH", str(game))
    monkeypatch.setattr(quest_export, "EXPORT_DIR", str(tmp_path / "exports"))
    monkeypatch.setattr("os.startfile", lambda p: None, raising=False)
    written = []
    real = quest_export.write
    monkeypatch.setattr(
        quest_export, "write", lambda d, **k: written.append(real(d, out_dir=str(tmp_path / "x"), **k)) or written[-1]
    )
    app.open_settings("game")
    app.draw(app.test_ctx)
    app._export_quests()
    assert app.modal["quests_msg"] == ("1 quête(s) (Retail 1) : relis le fichier avant de l'envoyer.", True)
    assert written and Path(written[0][0]).is_file()
    app.screen.cut.clear()
    app.draw(app.test_ctx)
    assert app.screen.cut == []
