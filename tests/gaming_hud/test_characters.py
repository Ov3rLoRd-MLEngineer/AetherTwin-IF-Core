"""Personnages déjà vus (demande d'Ov3rLoRd, 04/12) : choisir un personnage déjà scanné et l'afficher quand le jeu est
fermé. L'addon ne garde que le dernier personnage de chaque version du jeu ; l'appli les mémorise tous."""
from __future__ import annotations

import os
from pathlib import Path

import pygame


def shot(ui, name: str) -> None:
    folder = os.environ.get("AETHERTWIN_SHOTS")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        pygame.image.save(ui.screen, str(Path(folder) / f"{name}.png"))


def saved(name: str, level: int, class_file: str) -> str:
    return f"""
HermesAssistantCharDB = {{
["characterData"] = {{ ["name"] = "{name}", ["realm"] = "Hyjal", ["level"] = {level}, ["class"] = "Druide",
  ["classFile"] = "{class_file}", ["specialization"] = "Equilibre", }},
["inventory"] = {{ ["items"] = {{ {{ ["id"] = 2589, ["name"] = "Étoffe de lin", ["count"] = 20, }}, }}, }},
}}
"""


def game(tmp_path: Path) -> Path:
    for i, (version, name, level) in enumerate((("_retail_", "Inoue", 12), ("_classic_era_", "Dready", 60),
                                                ("_anniversary_", "Fuma", 70))):
        folder = tmp_path / version / "WTF" / "Account" / "COMPTE" / "SavedVariables"
        folder.mkdir(parents=True)
        path = folder / "HermesAssistant.lua"
        path.write_text(saved(name, level, "DRUID"), encoding="utf-8")
        os.utime(path, (1_700_000_000 + i * 100, 1_700_000_000 + i * 100))
    return tmp_path / "_retail_"


def test_every_game_version_gives_its_last_character(tmp_path: Path) -> None:
    from game_connection import GameConnection

    conn = GameConnection(str(game(tmp_path)))
    found = {version: snap["character"]["name"] for version, snap in conn.read_all()}
    assert found == {"_retail_": "Inoue", "_classic_era_": "Dready", "_anniversary_": "Fuma"}
    assert conn.refresh() and conn.snapshot["character"]["name"] == "Fuma"      # le plus récent reste le joué


def test_library_keeps_each_character_and_never_goes_back_in_time(tmp_path: Path) -> None:
    from snapcache import CharacterLibrary, version_label

    lib = CharacterLibrary(str(tmp_path / "persos"))
    assert lib.entries() == []
    new = {"character": {"name": "Dready", "realm": "Hyjal", "level": 60, "classFile": "DRUID"}, "fileTime": 200}
    old = {"character": {"name": "Dready", "realm": "Hyjal", "level": 59}, "fileTime": 100}
    key = lib.save(new, "_classic_era_")
    assert lib.save(old, "_classic_era_") == key and lib.load(key)["character"]["level"] == 60
    lib.save({"character": {"name": "Dready", "realm": "Hyjal", "level": 1}, "fileTime": 300}, "_retail_")
    assert lib.save({"character": {}}, "_retail_") is None
    entries = lib.entries()
    assert [(e["name"], e["level"], e["version"]) for e in entries] == [("Dready", 1, "_retail_"),
                                                                         ("Dready", 60, "_classic_era_")]
    assert version_label("_classic_era_") == "Classic Era" and version_label("_anniversary_") == "TBC"
    assert version_label("_xptr_") == "Xptr" and version_label("") == ""


def test_characters_window_lists_and_loads_a_character(app, tmp_path: Path) -> None:
    from snapcache import CharacterLibrary

    lib = CharacterLibrary(str(tmp_path / "persos"))
    for version, name, level, cls in (("_classic_era_", "Dready", 60, "DRUID"), ("_retail_", "Inoue", 12, "MONK"),
                                      ("_anniversary_", "Fuma", 70, "ROGUE")):
        lib.save({"character": {"name": name, "realm": "Hyjal", "level": level, "class": "Classe",
                                "classFile": cls, "specialization": "Spé"}, "fileTime": 1_700_000_000 + level},
                 version)
    loaded = []
    app.actions.update(characters=lib.entries, load_character=loaded.append, character_key=lambda: "")
    app._buttons = []
    app.draw(app.test_ctx)
    header = [fn for rect, fn in app._buttons if rect.y == 10 and rect.w == 130]
    assert header, "bouton Personnages absent"
    app.open_characters()
    app._buttons = []
    app.screen.cut.clear()
    app.draw(app.test_ctx)
    assert app.screen.cut == []
    shot(app, "personnages")
    rows = [(rect, fn) for rect, fn in app._buttons if rect.h == 46]
    assert len(rows) == 3
    rows[0][1]()                                                        # le plus récent : Fuma (niveau 70)
    assert loaded and loaded[0].endswith("Fuma") and app.modal is None
