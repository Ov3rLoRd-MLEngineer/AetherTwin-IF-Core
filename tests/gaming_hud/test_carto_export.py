"""Cartes du Cartographe lues par WoW Assistant : SVG cadrés, repères, cases explorées, aucun nom de personnage."""

from __future__ import annotations

from pathlib import Path

import carto_export

SAVED = """
CartographeDB = {
 ["version"] = 1,
 ["traces"] = {
  {
   ["name"] = "Mines",
   ["flavor"] = "classic",
   ["char"] = "Lyra - Mirage Raceway",
   ["segments"] = {
    { ["key"] = "w36", ["space"] = "world", ["zone"] = "Mines de la Mort",
      ["pts"] = { -120, 340, -110, 352, -90, 360 } },
    { ["key"] = "m37", ["space"] = "map", ["zone"] = "Forêt d'Elwynn", ["pts"] = { 50, 50 } },
   },
   ["marks"] = {
    { ["key"] = "w36", ["kind"] = "victoire", ["text"] = "Rhahk'Zor vaincu", ["x"] = -110, ["y"] = 352 },
    { ["kind"] = "note", ["text"] = "sans position" },
   },
  },
 },
 ["explored"] = { ["classic"] = { ["m37"] = { ["space"] = "map", ["zone"] = "Forêt d'Elwynn",
                                             ["cells"] = { ["25:25"] = 1, ["26:25"] = 1 } } } },
}
"""


def game(tmp_path: Path) -> Path:
    root = tmp_path / "World of Warcraft" / "_classic_era_"
    sv = root / "WTF" / "Account" / "COMPTE" / "SavedVariables"
    sv.mkdir(parents=True)
    (sv / "Cartographe.lua").write_text(SAVED, encoding="utf-8")
    return root


def test_places_group_segments_marks_and_explored_cells(tmp_path: Path) -> None:
    found = carto_export.collect([str(game(tmp_path))])
    keys = {key: place for _, key, place in found}
    mine = keys["w36"]
    assert mine["space"] == "world" and mine["zone"] == "Mines de la Mort" and len(mine["segs"][0][1]) == 3
    assert [m["text"] for m in mine["marks"]] == ["Rhahk'Zor vaincu"]       # le repère sans position est ignoré
    assert keys["m37"]["segs"] == [] and sorted(keys["m37"]["cells"]) == [(25, 25), (26, 25)]   # 1 point : pas de trait


def test_svg_keeps_every_point_inside_and_writes_no_character_name(tmp_path: Path) -> None:
    folder, count = carto_export.write([str(game(tmp_path))], out_dir=str(tmp_path / "out"))
    assert count == 2
    files = sorted(p.name for p in Path(folder).iterdir())
    assert "index.html" in files and any("Mines_de_la_Mort_w36" in f for f in files)
    for f in Path(folder).iterdir():
        text = f.read_text(encoding="utf-8")
        assert "Lyra" not in text and "Mirage" not in text and "COMPTE" not in text
    drawing = next(Path(folder).glob("*w36.svg")).read_text(encoding="utf-8")
    assert "<polyline" in drawing and "Rhahk&#x27;Zor vaincu" in drawing
    points = drawing.split('points="')[1].split('"')[0].split()
    for p in points:
        x, y = (float(v) for v in p.split(","))
        assert 0 <= x <= carto_export.WIDTH and 0 <= y <= carto_export.HEIGHT
    assert carto_export.summary(0).startswith("Aucune carte")
