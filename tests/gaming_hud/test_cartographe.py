"""Cartographe : traceur GPS, cartes générées, position fermée en instance, repères appris (Lua réel, jeu simulé)."""
from __future__ import annotations

import re

from tests.gaming_hud.test_addon_modules import CARTO_DIR, CARTO_TOC, load_addon, lupa, toc_files  # noqa: F401

# Faux jeu : une carte (37) dont 1 % = 10 m, une autre (38), une instance sans carte mais avec UnitPosition.
GAME = r"""
POS = { map = 37, x = 0.50, y = 0.50 }
WORLD_POS = nil
C_Map = {
  GetBestMapForUnit = function() return POS and POS.map or MAP_ONLY end,
  GetPlayerMapPosition = function(map) if POS and POS.map == map then return { x = POS.x, y = POS.y } end end,
  GetMapInfo = function(id) return { name = ({ [37] = "Forêt d'Elwynn", [38] = "Bois de la Pénombre",
                                                [13] = "Royaumes de l'Est" })[id] or ("Carte " .. id) } end,
  GetWorldPosFromMapPos = function(map, v)
    if map == 13 then return 0, { x = (1 - v.y) * 10000, y = (1 - v.x) * 10000 } end   -- continent : 1 % = 100 m
    return 0, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 }
  end,
}
UnitPosition = function() if WORLD_POS then return WORLD_POS.y, WORLD_POS.x, 0, WORLD_POS.inst end end
GetInstanceInfo = function() if INSTANCE ~= "none" then return "Mines de la Mort", INSTANCE, 1, "", 5, 0, false, 36 end
                             return "Royaumes de l'Est", "none", 0, "", 0, 0, false, 0 end
GetCursorPosition = function() return CURSOR_X or 0, CURSOR_Y or 0 end
UNITS.npc = { name = "Thor", npc = true }
CanMerchantRepair = function() return REPAIR end
C_Spell = { GetSpellName = function(id) return SPELLNAMES[id] end }
SPELLNAMES = {}
GetLootSlotInfo = function(i) return "icone", LOOT_NAME, 1 end
"""


def load(flavor: str = "classic", extra: str = ""):
    lua, g, ns = load_addon(flavor, GAME + extra, carto=True)
    return lua, g, ns, g.CartographeNS


def say(g) -> str:
    return "\n".join(str(v) for v in g.LOGS.values())


def move(lua, g, x, y, ticks=1, mapid=37):
    lua.execute(f"POS = {{ map = {mapid}, x = {x}, y = {y} }}")
    g.RUN_TICKERS(ticks)


def test_toc_depends_on_hermes_and_lists_its_files() -> None:
    text = CARTO_TOC.read_text(encoding="utf-8")
    assert "## Dependencies: HermesAssistant" in text and "## SavedVariables: CartographeDB" in text
    interfaces = {int(v) for v in re.search(r"## Interface:\s*(.+)", text).group(1).split(",")}
    assert {11509, 20506, 50504, 120107, 16001} <= interfaces
    for name in toc_files(CARTO_TOC):
        assert (CARTO_DIR / name).is_file(), name
    assert (CARTO_DIR / "Media" / "icon.tga").is_file()


def test_recording_draws_one_segment_per_place_and_splits_on_jumps() -> None:
    lua, g, ns, c = load()
    g.SlashCmdList.CARTOGRAPHE("rec Ma balade")
    trace = g.CartographeDB.traces[1]
    assert trace.name == "Ma balade" and g.CartographeDB.recording == 1
    for i in range(1, 6):
        move(lua, g, 0.50 + i * 0.01, 0.50)
    move(lua, g, 0.55, 0.50)                                   # pas bougé : rien d'ajouté
    seg = trace.segments[1]
    assert seg.key == "m37" and seg.space == "map" and len(seg.pts) == 12
    assert list(seg.pts.values())[:4] == [50.0, 50.0, 51.0, 50.0]
    move(lua, g, 0.90, 0.90)                                   # téléportation : nouveau segment
    move(lua, g, 0.20, 0.20, mapid=38)                         # autre carte : nouveau segment
    assert [trace.segments[i].key for i in (1, 2, 3)] == ["m37", "m37", "m38"]
    g.FIRE("ENCOUNTER_START", 1, "Gardien")
    g.FIRE("ENCOUNTER_END", 1, "Gardien", 1, 5, 1)
    g.SlashCmdList.CARTOGRAPHE("note Porte secrète")
    assert [trace.marks[i].kind for i in (1, 2, 3)] == ["boss", "victoire", "note"]
    assert trace.marks[3].text == "Porte secrète" and trace.marks[3].key == "m38"
    g.SlashCmdList.CARTOGRAPHE("stop")
    assert g.CartographeDB.recording is None and "Trajet n° 1" in say(g)
    n = len(g.TICKERS)
    move(lua, g, 0.30, 0.30, mapid=38)                         # arrêté : plus rien n'est noté
    assert len(trace.segments[3].pts) == 2 and len(g.TICKERS) == n


def test_instance_without_position_is_reported_and_world_position_is_used_when_given() -> None:
    lua, g, ns, c = load()
    lua.execute("POS = nil INSTANCE = 'party'")
    g.SlashCmdList.CARTOGRAPHE("rec Donjon")
    g.RUN_TICKERS(3)
    trace = g.CartographeDB.traces[1]
    assert len(trace.segments) == 0 and trace.closed["Mines de la Mort"] == 4   # rien inventé
    assert "ferme la position" in say(g)
    g.SlashCmdList.CARTOGRAPHE("diag")
    assert "fermée par le jeu" in say(g) and "Dans une instance (party" in say(g)
    # là où le jeu donne la position du monde (mètres), le Cartographe dessine sa propre carte de l'instance
    lua.execute("WORLD_POS = { x = -120, y = 340, inst = 36 }")
    g.RUN_TICKERS(1)
    lua.execute("WORLD_POS = { x = -110, y = 352, inst = 36 }")
    g.RUN_TICKERS(1)
    seg = trace.segments[1]
    assert seg.key == "w36" and seg.space == "world" and seg.zone == "Mines de la Mort"
    assert list(seg.pts.values()) == [-120.0, 340.0, -110.0, 352.0]
    g.SlashCmdList.CARTOGRAPHE("stop")
    places = c.MapView.Places()
    assert places[1].key == "w36" and places[1].points == 2


def test_map_window_fits_every_point_inside_the_canvas_and_follows_the_player() -> None:
    lua, g, ns, c = load()
    g.SlashCmdList.CARTOGRAPHE("rec")
    for i in range(30):
        move(lua, g, 0.40 + i * 0.005, 0.40 + (i % 5) * 0.004)
    g.SlashCmdList.CARTOGRAPHE("stop")
    p = c.MapView.Places()[1]
    at, _scale = c.MapView.Fit(p, 600, 400, 1, 0, 0)
    pts = list(p.segs[1].pts.values())
    for i in range(0, len(pts), 2):
        x, y = at(pts[i], pts[i + 1])
        assert 0 <= x <= 600 and 0 <= y <= 400
    assert c.MapView.Project("world", 10, 20) == (-10, -20)    # nord en haut, ouest à gauche
    g.SlashCmdList.CARTOGRAPHE("carte")
    frame = g.CartographeMapFrame
    assert frame.shown and c.MapView.drawn == 29
    assert "Forêt d'Elwynn" in frame.place.text and "1 trajets, 31 positions" in frame.info.text
    g.SlashCmdList.CARTOGRAPHE("trajets oublier 1")
    assert len(g.CartographeDB.traces) == 0 and "Aucune carte" in frame.place.text


def test_exploration_fills_a_grid_without_a_trace() -> None:
    lua, g, ns, c = load()
    g.SlashCmdList.CARTOGRAPHE("exploration on")
    for x in (0.50, 0.505, 0.53):
        move(lua, g, x, 0.50)
    cells = g.CartographeDB.explored.classic.m37.cells
    assert sorted(cells.keys()) == ["25:25", "26:25"]           # 50 et 50,5 % : même case de 2 %
    assert c.MapView.Places()[1].cells is not None


def test_landmarks_are_learned_merged_and_sent_to_the_gps() -> None:
    lua, g, ns, c = load(extra="""
Enum = Enum or {}
Enum.FlightPathState = { Current = 0, Reachable = 1, Unreachable = 2 }
C_TaxiMap = { GetAllTaxiNodes = function(map) return {
  { name = "Comté-du-Lac", position = { x = 0.30, y = 0.60 }, state = 1 },
  { name = "Hurlevent", position = { x = 0.42, y = 0.70 }, state = 0 },
  { name = "Pas encore découvert", position = { x = 0.9, y = 0.1 }, state = 2 } } end }
""")
    lua.execute("REPAIR = true")
    g.FIRE("MERCHANT_SHOW")
    move(lua, g, 0.505, 0.505)
    g.FIRE("MERCHANT_SHOW")                                     # 0,5 % plus loin : le même marchand
    book = g.CartographeDB.landmarks.classic
    kinds = [book[i].kind for i in range(1, len(book) + 1)]
    assert kinds == ["marchand", "reparation"] and book[1].n == 2 and book[1].name == "Thor"
    g.FIRE("TAXIMAP_OPENED")
    vols = [book[i].name for i in range(1, len(book) + 1) if book[i].kind == "vol"]
    assert vols == ["Comté-du-Lac", "Hurlevent"]                # l'inaccessible n'est pas noté
    # récolte : le nom du sort vient du jeu, ce qui est ramassé aussi
    lua.execute("SPELLNAMES[1234] = 'Cueillette des herbes' LOOT_NAME = 'Pacifique'")
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "c", 1234)
    g.FIRE("LOOT_OPENED")
    assert book[len(book)].kind == "herbe" and book[len(book)].name == "Pacifique"
    g.FIRE("LOOT_OPENED")                                       # un butin ordinaire : rien
    assert book[len(book)].kind == "herbe" and len(book) == 5
    g.SlashCmdList.CARTOGRAPHE("vol")
    head = g.HermesAssistantDB.waypoints[1]
    assert head.title == "Maître de vol — Hurlevent" and head.map == 37
    g.SlashCmdList.CARTOGRAPHE("reperes herbe")
    assert "Pacifique" in say(g)


def test_world_map_shows_coordinates_and_landmark_pins() -> None:
    lua, g, ns, c = load(extra="""
WorldMapFrame = NEWOBJ("Frame")
WorldMapFrame.ScrollContainer = NEWOBJ("Frame")
WorldMapFrame.ScrollContainer.Child = NEWOBJ("Frame")
WorldMapFrame.GetMapID = function() return 37 end
WorldMapFrame.ScrollContainer.GetNormalizedCursorPosition = function() return 0.25, 0.75 end
""")
    g.FIRE("MERCHANT_SHOW")
    g.WorldMapFrame.shown = True
    assert c.WorldMap.Refresh() == 1
    assert c.WorldMap.Text() == "Vous : 50.0, 50.0     Curseur : 25.0, 75.0"


def test_loads_on_every_version_and_minimap_menu_builds() -> None:
    for flavor in ("classic", "tbc", "mists", "retail"):
        lua, g, ns, c = load(flavor)
        assert g.SlashCmdList.CARTOGRAPHE and c.UI.Menu()[1][1] == "Nos cartes"
        g.SlashCmdList.CARTOGRAPHE("")
        assert "Traceur" in say(g)


# --------------------------------------------------------------------------- coffre des personnages (Hermes)
def test_vault_counts_every_character_and_shows_it_in_item_tooltips() -> None:
    lua, g, ns = load_addon("classic")
    v = ns.Vault
    linen = lua.eval("{ capacity = 16, items = { { id = 2589, count = 12, name = 'Étoffe de lin' } } }")
    v.SaveBags(linen)                                            # Lyra : 12 dans ses sacs
    tip = g.GameTooltip
    v.AddOwners(tip, 2589)
    assert len(tip.lines) == 0                                   # seulement mes sacs : rien à ajouter
    lua.execute("UNITS.player = { name = 'Brok', level = 30, class = 'Guerrier', classFile = 'WARRIOR',"
                " faction = 'Horde' }")
    lua.execute("HermesAssistantCharDB = { characterBank = { tabs = { { name = 'Banque', items = {"
                " { id = 2589, count = 40, name = 'Étoffe de lin' } } } } } }")
    ns.A.ScanCharacterBank(ns.A)                                 # le jeu ne lit rien ici, la banque enregistrée suffit
    owners, total = v.Owners(2589)
    assert total == 52 and owners[1].who.startswith("Brok") and owners[1].bank == 40
    v.AddOwners(tip, 2589)
    line = tip.lines[1]
    assert "Coffre" in line and "(52)" in line and "Lyra|r 12 sacs" in line and "Brok|r 40 banque" in line
    g.SlashCmdList.HERMESASSISTANT("coffre lin")
    assert any("Étoffe de lin (52)" in str(x) for x in g.LOGS.values())
    g.SlashCmdList.HERMESASSISTANT("coffre oublier Lyra")
    assert v.Owners(2589)[1] == 40


# --------------------------------------------------------------------------- mêmes mots dans tous les addons
def test_common_words_lead_to_the_same_command_in_every_addon() -> None:
    lua, g, ns = load_addon("retail", GAME, ori=True, carto=True)
    chat = ns.Chat
    for key in ("ha", "aq", "ori", "carto"):
        for word in ("icon", "icone", "icône", "ICON"):
            assert chat.Canonical(key, word) == "icone", (key, word)
        for word in ("help", "?", "aide"):
            assert chat.Canonical(key, word) == "aide", (key, word)
    for key in ("aq", "ori"):
        for word in ("window", "fenêtre", "fenetre"):
            assert chat.Canonical(key, word) == "fenetre"
    assert chat.Canonical("carto", "window") == "carte" and chat.Canonical("carto", "enregistrer") == "rec"
    assert chat.Canonical("ha", "debug") == "diag" and chat.Canonical("ha", "sync") == "save"
    assert chat.Canonical("ha", "compteur") == "meter" and chat.Canonical("ori", "timeline") == "frise"
    g.SlashCmdList.CARTOGRAPHE("icon")                         # « icon » cache l'icône, comme « icone »
    assert g.CartographeDB.settings.minimap.hidden is True
    for slash in ("HERMESASSISTANT", "AETHERQUEST", "ORIHIME", "CARTOGRAPHE"):
        g.SlashCmdList[slash]("help")
    assert not any("inconnue" in str(x).lower() for x in g.LOGS.values())


def test_english_client_sees_no_french_sentence() -> None:
    from tests.gaming_hud.test_addon_modules import TIMELINE
    english = "GetLocale = function() return 'enUS' end"
    lua, g, ns = load_addon("retail", GAME + TIMELINE + english, ori=True, carto=True)
    lua.execute("C_Map.GetMapInfo = function() return { name = 'Elwynn Forest' } end")   # noms donnés par le jeu
    carto = g.SlashCmdList.CARTOGRAPHE
    for cmd in ("", "aide tout", "rec Test", "note Porte", "stop", "trajets", "diag", "exploration on", "coord",
                "reperes", "reperes carte", "vol", "trajets oublier 9", "zzz"):
        carto(cmd)
    lua.execute("POS = nil INSTANCE = 'party' GetInstanceInfo = function() return 'Deadmines', 'party', 1, '', 5, 0,"
                " false, 36 end")
    carto("rec Donjon")
    g.RUN_TICKERS(2)
    carto("diag")
    carto("stop")
    g.SlashCmdList.ORIHIME("frise")
    g.SlashCmdList.ORIHIME("aide frise")
    for cmd in ("coffre", "coffre lin", "coffre off", "aide coffre"):
        g.SlashCmdList.HERMESASSISTANT(cmd)
    text = "\n".join(str(v) for v in g.LOGS.values())
    leftovers = [line for line in text.splitlines()
                 if re.search(r"[éèêàùçô«»]|\b(trajet|repère|vous|pour|aucun)\b", line, re.I)]
    assert leftovers == []
