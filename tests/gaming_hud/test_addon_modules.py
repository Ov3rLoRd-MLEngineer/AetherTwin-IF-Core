"""Addons HermesAssistant 2.0 et Aether Quest : tous les fichiers des .toc chargés ensemble (Aether Quest après
Hermes, dont il partage l'espace de noms), sur chaque version du jeu visée (Classic Era/Hardcore, TBC Anniversary,
MoP Classic, Retail, WoW Forever), contre de fausses API. Carnet des rencontres, GPS, hôtel des ventes, compteur de
dégâts, quêtes, planificateur et parcours exécutés pour de vrai dans Lua (lupa).
Le vrai essai en jeu reste à faire par le joueur (liste dans modules/gaming_hud/addon/README.md)."""
from __future__ import annotations

import math
import re
import struct
from pathlib import Path

import pytest

lupa = pytest.importorskip("lupa")

ADDON_DIR = Path(__file__).resolve().parents[2] / "modules" / "gaming_hud" / "addon" / "HermesAssistant"
TOC = ADDON_DIR / "HermesAssistant.toc"
AQ_DIR = ADDON_DIR.parent / "AetherQuest"
AQ_TOC = AQ_DIR / "AetherQuest.toc"
ORI_DIR = ADDON_DIR.parent / "Orihime"
ORI_TOC = ORI_DIR / "Orihime.toc"
CARTO_DIR = ADDON_DIR.parent / "Cartographe"
CARTO_TOC = CARTO_DIR / "Cartographe.toc"
ART_DIR = ADDON_DIR.parent / "Artisan"
ART_TOC = ART_DIR / "Artisan.toc"
LOAD = "local f, e = load(...) if f then return f, '' end return false, e"

# --------------------------------------------------------------------------- faux jeu
FAKE = r"""
TIMERS, TICKERS, FRAMES, LOGS, ALERTS = {}, {}, {}, {}, {}
NOW = 1700000000
time = function() return NOW end
date = os.date
GetTime = function() return NOW end
GetLocale = function() return "frFR" end
wipe = function(t) for k in pairs(t) do t[k] = nil end return t end
strtrim = function(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
print = function(...) local t = { ... } LOGS[#LOGS + 1] = table.concat(t, " ", #t > 1 and 2 or 1) end
hooksecurefunc = function(name, fn) HOOKS = HOOKS or {} HOOKS[name] = fn end
InCombatLockdown = function() return false end
UNKNOWNOBJECT = "Inconnu"
UISpecialFrames = {}
SlashCmdList = {}
RAID_CLASS_COLORS = { MAGE = { r = 0.25, g = 0.78, b = 0.92, colorStr = "ff3fc7eb" },
                      WARRIOR = { r = 0.78, g = 0.61, b = 0.43, colorStr = "ffc79c6e" },
                      PRIEST = { r = 1, g = 1, b = 1, colorStr = "ffffffff" } }
C_Timer = {
  After = function(_, fn) TIMERS[#TIMERS + 1] = fn end,
  NewTicker = function(_, fn) local t = { fn = fn } t.Cancel = function() t.cancelled = true end
                               TICKERS[#TICKERS + 1] = t return t end,
}
function RUN_TIMERS()
  local n = 0
  while #TIMERS > 0 and n < 200 do local fn = table.remove(TIMERS, 1) fn() n = n + 1 end
end
function RUN_TICKERS(max)
  for _ = 1, max or 200 do
    local any = false
    for _, t in ipairs(TICKERS) do if not t.cancelled then any = true t.fn() end end
    if not any then return end
  end
end

local methods = {}
function methods:RegisterEvent(e) self.events[e] = true end
function methods:UnregisterEvent(e) self.events[e] = nil end
function methods:SetScript(k, fn) self.scripts[k] = fn end
function methods:GetScript(k) return self.scripts[k] end
function methods:HookScript(k, fn) self.hooks[k] = fn end
function methods:Show() self.shown = true if self.scripts.OnShow then self.scripts.OnShow(self) end end
function methods:Hide() self.shown = false end
function methods:SetShown(v) if v then self:Show() else self:Hide() end end
function methods:IsShown() return self.shown end
function methods:SetText(t) self.text = t end
function methods:GetText() return self.text or "" end
function methods:GetWidth() return 140 end
function methods:GetHeight() return 100 end
function methods:GetCenter() return 0, 0 end
function methods:GetEffectiveScale() return 1 end
function methods:IsMouseOver() return false end
function methods:GetPoint() return "CENTER", nil, "CENTER", 0, 0 end
function methods:GetVerticalScroll() return 0 end
function methods:SetRotation(r) self.rotation = r end
function methods:SetValue(v) self.value = v end
function methods:CreateTexture() return NEWOBJ("Texture") end
function methods:CreateLine() return NEWOBJ("Line") end
function methods:SetTexture(t)
  if self.kind ~= "Texture" then error("SetTexture appelé sur un " .. self.kind) end   -- comme en jeu
  self.texture = t
end
function methods:SetDesaturated(v) self.desaturated = v end
function methods:SetVertexColor(r, g, b, a) self.vertex = { r, g, b, a } end
function methods:CreateFontString() return NEWOBJ("FontString") end
function methods:AddLine(t) self.lines[#self.lines + 1] = t end
function methods:AddDoubleLine(a, b) self.lines[#self.lines + 1] = a .. " " .. b end
local meta = { __index = function(_, k) return methods[k] or function() end end }
function NEWOBJ(kind, name)
  local o = setmetatable({ kind = kind, events = {}, scripts = {}, hooks = {}, shown = false, lines = {} }, meta)
  if name then _G[name] = o end
  return o
end
CreateFrame = function(kind, name) local f = NEWOBJ(kind, name) FRAMES[#FRAMES + 1] = f return f end
UIParent, Minimap = NEWOBJ("Frame"), NEWOBJ("Frame")
GameTooltip, ItemRefTooltip = NEWOBJ("GameTooltip"), NEWOBJ("GameTooltip")
function FIRE(event, ...)
  for _, f in ipairs(FRAMES) do
    if f.events[event] and f.scripts.OnEvent then f.scripts.OnEvent(f, event, ...) end
  end
end

-- unités
UNITS = {
  player = { name = "Lyra", level = 60, class = "Mage", classFile = "MAGE", race = "Humaine", faction = "Alliance",
             guid = "Player-1-AAA" },
}
local function U(unit) return UNITS[unit] end
UnitExists = function(u) return U(u) ~= nil end
UnitIsPlayer = function(u) return U(u) ~= nil and not U(u).npc end
UnitIsUnit = function(a, b) return U(a) ~= nil and U(a) == U(b) end
UnitName = function(u) local x = U(u) if x then return x.name, x.realm end end
UnitLevel = function(u) return U(u) and U(u).level end
UnitClass = function(u) local x = U(u) if x then return x.class, x.classFile end end
UnitRace = function(u) return U(u) and U(u).race end
UnitFactionGroup = function(u) return U(u) and U(u).faction end
UnitGUID = function(u) return U(u) and U(u).guid end
GetGuildInfo = function(u) local x = U(u) if x and x.guild then return x.guild, x.rank end end
GetRealmName = function() return "Mirage Raceway" end
GetRealZoneText = function() return ZONE or "Orgrimmar" end
INSTANCE = "none"
IsInInstance = function() return INSTANCE ~= "none", INSTANCE end
IsInRaid = function() return false end
IsInGroup = function() return UNITS.party1 ~= nil end
"""

FLAVORS = {
    "classic": dict(project=2, interface=11509, damage_meter=False, menu=False, retail_ah=False),
    "tbc": dict(project=5, interface=20506, damage_meter=False, menu=False, retail_ah=False),
    "mists": dict(project=19, interface=50504, damage_meter=True, menu=True, retail_ah=False),
    "retail": dict(project=1, interface=120105, damage_meter=True, menu=True, retail_ah=True),
    "forever": dict(project=1, interface=16001, damage_meter=True, menu=True, retail_ah=False),
}


def flavor_globals(project: int, interface: int, damage_meter: bool, menu: bool, retail_ah: bool) -> str:
    lua = [f"""
WOW_PROJECT_MAINLINE, WOW_PROJECT_CLASSIC, WOW_PROJECT_BURNING_CRUSADE_CLASSIC, WOW_PROJECT_MISTS_CLASSIC = 1, 2, 5, 19
WOW_PROJECT_ID = {project}
GetBuildInfo = function() return "x", "1", "jan", {interface} end
CombatLogGetCurrentEventInfo = function() return table.unpack(CLEU or {{}}) end
"""]
    if damage_meter:
        lua.append("""
Enum = Enum or {}
Enum.DamageMeterType = { DamageDone = 0, HealingDone = 2 }
Enum.DamageMeterSessionType = { Overall = 0, Current = 1 }
C_DamageMeter = {
  GetAvailableCombatSessions = function() return { { sessionID = 4 } } end,
  GetCombatSessionFromID = function(id, kind)
    if kind == 0 then return { durationSeconds = 20, combatSources = {
      { name = "Lyra", classFilename = "MAGE", totalAmount = 50000, amountPerSecond = 2500 },
      { name = "Brok-Hyjal", classFilename = "WARRIOR", totalAmount = 30000 },
      { name = SECRET, totalAmount = 999 } } } end
    return { combatSources = { { name = "Lyra", classFilename = "MAGE", totalAmount = 1200 } } }
  end,
}
""")
    if menu:
        lua.append("""
MENUS = {}
Menu = { ModifyMenu = function(tag, fn) MENUS[tag] = fn end }
""")
    else:
        lua.append("""
UnitPopup_ShowMenu = function() end
UIDROPDOWNMENU_MENU_LEVEL = 1
DROPDOWN = {}
UIDropDownMenu_CreateInfo = function() return {} end
UIDropDownMenu_AddButton = function(info) DROPDOWN[#DROPDOWN + 1] = info end
""")
    if retail_ah:
        lua.append("""
REPLICATE = {}
C_AuctionHouse = {
  ReplicateItems = function() REPLICATE.asked = true end,
  GetNumReplicateItems = function() return #REPLICATE end,
  GetReplicateItemInfo = function(i) local r = REPLICATE[i + 1]
    return "n", 0, r[2], 1, true, 1, 0, 0, 0, r[3], 0, false, nil, "o", nil, 0, r[1], true end,
}
""")
    else:
        lua.append("""
LISTING = {}
CanSendAuctionQuery = function() return true, true end
QueryAuctionItems = function(...) QUERY = { ... } end
GetNumAuctionItems = function() return #LISTING end
GetAuctionItemInfo = function(_, i) local r = LISTING[i]
  return "n", 0, r[2], 1, true, 1, 0, 0, 0, r[3], 0, false, nil, "o", nil, 0, r[1], true end
""")
    return "\n".join(lua)


def toc_files(toc: Path = TOC) -> list[str]:
    return [line.strip() for line in toc.read_text(encoding="utf-8").splitlines()
            if line.strip().endswith(".lua") and not line.startswith("#")]


def load_addon(flavor: str = "classic", extra: str = "", before_aq: str = "", ori: bool = False, after_ori: str = "",
               carto: bool = False, art: bool = False):
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(FAKE)
    lua.execute(flavor_globals(**FLAVORS[flavor]))
    if extra:
        lua.execute(extra)
    ns = lua.table_from({})
    for name in toc_files():
        chunk, error = lua.execute(LOAD, (ADDON_DIR / name).read_text(encoding="utf-8"))
        assert chunk, f"{name} : {error}"
        chunk("HermesAssistant", ns)          # un addon WoW reçoit (nom, table partagée entre ses fichiers)
    g = lua.globals()
    if before_aq:
        lua.execute(before_aq)                # ex. : la base sauvegardée par une version précédente
    aq = lua.table_from({})
    for name in toc_files(AQ_TOC):            # Aether Quest : chargé après Hermes (## Dependencies)
        chunk, error = lua.execute(LOAD, (AQ_DIR / name).read_text(encoding="utf-8"))
        assert chunk, f"AetherQuest/{name} : {error}"
        chunk("AetherQuest", aq)
    if ori:                                   # Orihime : dépend aussi de Hermes
        o = lua.table_from({})
        for name in toc_files(ORI_TOC):
            chunk, error = lua.execute(LOAD, (ORI_DIR / name).read_text(encoding="utf-8"))
            assert chunk, f"Orihime/{name} : {error}"
            chunk("Orihime", o)
        if after_ori:
            lua.execute(after_ori)            # ex. : un pack de voix ou Orihime_Regles, chargés après Orihime
    if carto:                                 # Cartographe : dépend de Hermes
        c = lua.table_from({})
        for name in toc_files(CARTO_TOC):
            chunk, error = lua.execute(LOAD, (CARTO_DIR / name).read_text(encoding="utf-8"))
            assert chunk, f"Cartographe/{name} : {error}"
            chunk("Cartographe", c)
    if art:                                   # Artisan : dépend de Hermes
        t = lua.table_from({})
        for name in toc_files(ART_TOC):
            chunk, error = lua.execute(LOAD, (ART_DIR / name).read_text(encoding="utf-8"))
            assert chunk, f"Artisan/{name} : {error}"
            chunk("Artisan", t)
    g.FIRE("ADDON_LOADED", "HermesAssistant")
    g.FIRE("ADDON_LOADED", "AetherQuest")
    g.FIRE("PLAYER_LOGIN")
    return lua, g, ns


# --------------------------------------------------------------------------- .toc et textures
def test_toc_targets_every_game_version_and_lists_existing_files() -> None:
    text = TOC.read_text(encoding="utf-8")
    interfaces = {int(v) for v in re.search(r"## Interface:\s*(.+)", text).group(1).split(",")}
    assert {11509, 20506, 50504, 120107, 120105, 16001} <= interfaces
    assert "HermesAssistantDB" in text and "HermesAssistantCharDB" in text
    files = toc_files()
    assert files[:3] == ["Locale.lua", "HermesAssistant.lua", "Theme.lua"]  # textes anglais, puis le socle
    assert all((ADDON_DIR / f).is_file() for f in files)
    assert set(files) == {p.name for p in ADDON_DIR.glob("*.lua")}


def test_aether_quest_toc_depends_on_hermes_and_lists_its_files() -> None:
    text = AQ_TOC.read_text(encoding="utf-8")
    interfaces = {int(v) for v in re.search(r"## Interface:\s*(.+)", text).group(1).split(",")}
    hermes = re.search(r"## Interface:\s*(.+)", TOC.read_text(encoding="utf-8")).group(1)
    assert interfaces == {int(v) for v in hermes.split(",")}
    assert "## Dependencies: HermesAssistant" in text and "## SavedVariables: AetherQuestDB" in text
    files = toc_files(AQ_TOC)
    assert files[0] == "Core.lua" and files.index("Data.lua") < files.index("Quests.lua") < files.index("Planner.lua")
    assert set(files) == {p.name for p in AQ_DIR.glob("*.lua")}
    assert not (AQ_DIR / "Data").exists() or not any((AQ_DIR / "Data").iterdir())   # jamais de paquet généré ici


@pytest.mark.parametrize("name", ["icon", "book_sellier", "book_patine", "book_bordeaux", "paper", "panel", "corner",
                                  "arrow", "divider", "ribbon",
                                  "btn", "btnedge", "round", "ring", "cross"])
def test_textures_are_uncompressed_power_of_two_tga(name: str) -> None:
    data = (ADDON_DIR / "Media" / f"{name}.tga").read_bytes()
    image_type, width, height, depth = data[2], *struct.unpack("<HH", data[12:16]), data[16]
    assert image_type == 2 and depth == 32                  # vraies couleurs, non compressé, avec transparence
    assert width & (width - 1) == 0 and height & (height - 1) == 0 and width <= 1024


# --------------------------------------------------------------------------- versions du jeu
@pytest.mark.parametrize("flavor", list(FLAVORS))
def test_every_file_loads_on_every_version(flavor: str) -> None:
    lua, g, ns = load_addon(flavor)
    name, interface = ns.Flavor()
    assert name == flavor and interface == FLAVORS[flavor]["interface"]
    expected = "blizzard" if FLAVORS[flavor]["damage_meter"] and flavor in ("retail", "forever") else "cleu"
    assert ns.Meter.mode == expected
    listens = any(f.events["COMBAT_LOG_EVENT_UNFILTERED"] for f in g.FRAMES.values())
    assert listens is (expected == "cleu")       # Midnight : écouter le journal de combat est interdit
    for command in ("note", "carnet", "gps", "hv", "meter", "icone", "quetes", "parcours"):
        assert ns.commands[command] is not None
    assert g.SlashCmdList.AETHERQUEST is not None and ns.Planner is not None
    assert g.HermesAssistantMinimapButton is not None
    assert ns.Notebook.menuHook == ("Menu" if FLAVORS[flavor]["menu"] else "UnitPopup")


def test_secret_values_are_treated_as_missing() -> None:
    lua, g, ns = load_addon("retail", "SECRET = {} issecretvalue = function(v) return v == SECRET end")
    assert ns.Plain(g.SECRET) is None and ns.Plain(3) == 3 and ns.Plain(None) is None


# --------------------------------------------------------------------------- carnet
def target(lua, **kw) -> None:
    base = dict(name="Brok", realm="Hyjal", level=58, **{"class": "Guerrier"}, classFile="WARRIOR", race="Orc",
                faction="Horde", guild="Les Marteaux", rank="Officier", guid="Player-2-BBB")
    base.update(kw)
    lua.globals().UNITS.target = lua.table_from(base)


def test_right_click_on_a_portrait_adds_a_filled_card() -> None:
    lua, g, ns = load_addon("retail")
    target(lua)
    menu = g.MENUS["MENU_UNIT_TARGET"]
    root = lua.eval("""function(buttons) local r = {}
      function r:CreateDivider() end function r:CreateTitle() end
      function r:CreateButton(label, fn) buttons[#buttons + 1] = { label = label, fn = fn } end return r end""")
    b = lua.table_from({})
    menu(None, root(b), lua.table_from({"unit": "target"}))
    buttons = list(b.values())
    assert buttons and buttons[0].label == "Ajouter au carnet"
    buttons[0].fn()
    card = g.HermesAssistantDB.players["Brok-Hyjal"]
    assert card.noted and card.level == 58 and card.classFile == "WARRIOR" and card.race == "Orc"
    assert card.faction == "Horde" and card.guild == "Les Marteaux" and card.guildRank == "Officier"
    assert card.lastZone == "Orgrimmar" and card.seen == 1 and card.history[1].by == "Lyra-MirageRaceway"
    assert g.HermesAssistantNotebook.shown                       # le livre s'ouvre sur la fiche
    # même menu une 2e fois : « Ouvrir dans le carnet »
    b2 = lua.table_from({})
    menu(None, root(b2), lua.table_from({"unit": "target"}))
    assert list(b2.values())[0].label == "Ouvrir dans le carnet"


def test_legacy_unit_popup_on_classic() -> None:
    lua, g, ns = load_addon("classic")
    target(lua)
    g.HOOKS.UnitPopup_ShowMenu(lua.table_from({}), "TARGET", "target", "Brok")
    entry = g.DROPDOWN[1]
    assert "Ajouter au carnet" in entry.text
    entry.func()
    assert g.HermesAssistantDB.players["Brok-Hyjal"].noted
    g.HOOKS.UnitPopup_ShowMenu(lua.table_from({}), "SELF", "player", "Lyra")    # pas sur soi-même
    assert len(g.DROPDOWN) == 1


def test_secret_fields_never_reach_the_card() -> None:
    lua, g, ns = load_addon("retail", "SECRET = {} issecretvalue = function(v) return v == SECRET end")
    target(lua, guild=g.SECRET, level=g.SECRET)
    ns.Notebook.Add("target")
    card = g.HermesAssistantDB.players["Brok-Hyjal"]
    assert card.guild is None and card.level is None and card.race == "Orc"


def test_meetings_are_merged_then_counted_again_later() -> None:
    lua, g, ns = load_addon("classic")
    target(lua)
    nb = ns.Notebook
    nb.Add("target")
    nb.Record(nb.UnitInfo("target"))                  # même minute, même contexte : même rencontre
    card = g.HermesAssistantDB.players["Brok-Hyjal"]
    assert card.seen == 1
    g.NOW = g.NOW + 3600
    target(lua, level=60, guild=None)
    nb.Record(nb.UnitInfo("target"))
    assert card.seen == 2 and card.level == 60 and len(card.history) == 2
    assert card.guild == "Les Marteaux"               # une info absente ne l'efface pas


def test_noted_player_joining_the_group_raises_one_alert() -> None:
    lua, g, ns = load_addon("classic")
    target(lua)
    ns.Notebook.Add("target")
    card = g.HermesAssistantDB.players["Brok-Hyjal"]
    card.note, card.rating = "A volé le coffre du boss", -1
    g.UNITS.party1 = g.UNITS.target
    g.UNITS.party2 = lua.table_from(dict(name="Nouveau", level=12, classFile="PRIEST", faction="Alliance"))
    g.FIRE("GROUP_ROSTER_UPDATE")
    g.RUN_TIMERS()
    alerts = [line for line in g.LOGS.values() if "Carnet : " in line and "groupe" in line]
    assert len(alerts) == 1 and "Brok" in alerts[0] and "À éviter" in alerts[0] and "coffre" in alerts[0]
    assert g.HermesAssistantDB.players["Nouveau-MirageRaceway"].noted is None     # inscrit seul, sans alerte
    g.FIRE("GROUP_ROSTER_UPDATE")
    g.RUN_TIMERS()
    assert len([x for x in g.LOGS.values() if "Carnet : " in x and "groupe" in x]) == 1   # une seule fois


@pytest.mark.parametrize("flavor", ["classic", "retail"])
def test_battleground_scoreboard_spots_a_noted_enemy(flavor: str) -> None:
    extra = """
SCORES = { { "Brok-Hyjal", 3, 10, 2, 0, 0, "Orc", "Guerrier", "WARRIOR", 1000, 0 },
           { "Ami-MirageRaceway", 0, 0, 0, 0, 1, "Humain", "Prêtre", "PRIEST", 0, 900 } }
GetNumBattlefieldScores = function() return #SCORES end
GetBattlefieldScore = function(i) return table.unpack(SCORES[i]) end
"""
    if flavor == "retail":
        extra += """
C_PvP = { GetScoreInfo = function(i) local s = SCORES[i]
  return { name = s[1], faction = s[6], raceName = s[7], className = s[8], classToken = s[9] } end }
"""
    lua, g, ns = load_addon(flavor, extra)
    g.HermesAssistantDB.players["Brok-Hyjal"] = lua.table_from({"name": "Brok", "realm": "Hyjal", "noted": True,
                                                                "seen": 1, "history": lua.table_from({})})
    g.INSTANCE = "pvp"
    g.FIRE("UPDATE_BATTLEFIELD_SCORE")
    card = g.HermesAssistantDB.players["Brok-Hyjal"]
    assert card.classFile == "WARRIOR" and card.faction == "Horde" and card.lastCtx == "champ de bataille"
    assert any("chez l'adversaire" in line for line in g.LOGS.values())
    assert g.HermesAssistantDB.players["Ami-MirageRaceway"] is None      # non noté : pas enregistré par défaut


def test_tooltip_shows_the_note() -> None:
    lua, g, ns = load_addon("classic")
    target(lua)
    ns.Notebook.Add("target")
    g.HermesAssistantDB.players["Brok-Hyjal"].note = "Bon tank"
    g.GameTooltip.GetUnit = lua.eval("function() return 'Brok', 'target' end")
    g.GameTooltip.hooks.OnTooltipSetUnit(g.GameTooltip)
    lines = list(g.GameTooltip.lines.values())
    assert any("Carnet" in line for line in lines) and "Bon tank" in lines


def test_note_command_and_search() -> None:
    lua, g, ns = load_addon("classic")
    g.SlashCmdList.HERMESASSISTANT("note Zed-Ysondre")
    g.SlashCmdList.HERMESASSISTANT("note Brok")
    players = g.HermesAssistantDB.players
    assert players["Zed-Ysondre"].noted and players["Brok-MirageRaceway"].noted
    players["Zed-Ysondre"].note = "rencontré en raid, très bon soigneur"
    assert list(ns.Notebook.Search("soigneur").values()) == ["Zed-Ysondre"]


# --------------------------------------------------------------------------- GPS
WAY = """
C_Map = {
  GetBestMapForUnit = function() return 37 end,
  GetPlayerMapPosition = function() return { x = PX or 0.5, y = PY or 0.5 } end,
  GetMapInfo = function(id) return { name = "Forêt d'Elwynn" } end,
  -- 1 % de carte = 10 mètres du monde ; x du monde = nord (vers le haut de la carte), y = ouest
  GetWorldPosFromMapPos = function(map, v) return 0, { x = (1 - v.y) * 1000, y = (1 - v.x) * 1000 } end,
}
GetPlayerFacing = function() return FACING or 0 end
"""


def test_arrow_points_at_the_destination_and_advances_on_arrival() -> None:
    lua, g, ns = load_addon("classic", WAY)
    g.SlashCmdList.HERMESASSISTANT("way 50 40 Nord ; 37 60 50 Est")
    w = ns.Waypoint
    queue = g.HermesAssistantDB.waypoints
    assert len(queue) == 2 and queue[1].title == "Nord" and queue[2].map == 37
    yards, why, rel = w.Bearing(queue[1])
    assert abs(yards - 100) < 1e-6 and abs(rel) < 1e-9                 # droit devant
    g.FACING = math.pi / 2                                            # tourné vers l'ouest : il faut tourner à droite
    assert abs(w.Bearing(queue[1])[2] + math.pi / 2) < 1e-9
    yards, _, rel = w.Bearing(queue[2])
    assert abs(yards - 100) < 1e-6 and abs(rel + math.pi) < 1e-9       # est = derrière quand on regarde l'ouest
    arrow = g.HermesAssistantArrow
    assert arrow.shown
    g.PX, g.PY = 0.5, 0.405                                           # à 5 mètres du point
    arrow.scripts.OnUpdate(arrow, 1)
    assert len(queue) == 1 and queue[1].title == "Est"
    g.SlashCmdList.HERMESASSISTANT("way clear")
    assert len(queue) == 0


def test_quest_guidance_uses_the_game_or_questie() -> None:
    retail = WAY + """
C_SuperTrack = { GetSuperTrackedQuestID = function() return 77 end, SetSuperTrackedUserWaypoint = function() end }
C_QuestLog = { GetNextWaypoint = function(id) if id == 77 then return 37, 0.25, 0.75 end end,
               GetTitleForQuestID = function() return "Les loups" end }
"""
    lua, g, ns = load_addon("retail", retail)
    g.SlashCmdList.HERMESASSISTANT("way quest")
    p = g.HermesAssistantDB.waypoints[1]
    assert p.map == 37 and p.x == 25 and p.y == 75 and p.title == "Les loups"


# --------------------------------------------------------------------------- hôtel des ventes
@pytest.mark.parametrize("flavor", ["classic", "retail"])
def test_full_scan_keeps_the_lowest_unit_price(flavor: str) -> None:
    lua, g, ns = load_addon(flavor)
    rows = [(2589, 20, 2000), (2589, 5, 750), (19019, 1, 5_000_000), (7, 3, 0)]     # (objet, quantité, rachat)
    table = g.REPLICATE if flavor == "retail" else g.LISTING
    for i, (item, count, buyout) in enumerate(rows, start=1):
        table[i] = lua.table_from([item, count, buyout])
    ns.Auction.Scan()
    if flavor == "retail":
        assert g.REPLICATE.asked
        g.FIRE("REPLICATE_ITEM_LIST_UPDATE")
    else:
        assert g.QUERY[7] is True                                   # « tout d'un coup »
        g.FIRE("AUCTION_ITEM_LIST_UPDATE")
    g.RUN_TICKERS()
    price, qty, scanned = ns.Auction.Price(2589)
    assert price == 100 and qty == 25 and scanned == g.NOW           # 2000/20 = 100 < 750/5 = 150
    assert ns.Auction.Price(19019)[0] == 5_000_000 and ns.Auction.Price(7) is None   # sans prix de rachat : ignoré
    store = ns.Auction.Store()[0]
    assert store.count == 2 and store.history[2589] == f"{g.NOW // 86400}:100"
    assert store.names[2589] == "n"
    g.NOW = g.NOW + 86400                                           # le lendemain : l'historique s'allonge
    ns.Auction.Scan()
    g.FIRE("REPLICATE_ITEM_LIST_UPDATE" if flavor == "retail" else "AUCTION_ITEM_LIST_UPDATE")
    g.RUN_TICKERS()
    assert len(store.history[2589].split(",")) == 2


# --------------------------------------------------------------------------- compteur
def test_classic_meter_counts_group_damage_healing_and_pets() -> None:
    lua, g, ns = load_addon("classic")
    g.UNITS.pet = lua.table_from({"name": "Gronk", "guid": "Pet-9"})
    ns.Meter.RefreshPets()
    g.FIRE("PLAYER_REGEN_DISABLED")
    fire = lua.eval("function(...) CLEU = { ... } FIRE('COMBAT_LOG_EVENT_UNFILTERED') end")
    me, party, stranger, pet = 0x511, 0x512, 0x548, 0x1111
    fire(1, "SWING_DAMAGE", False, "Player-1-AAA", "Lyra", me, 0, "C", "Loup", 0, 0, 120)
    fire(1, "SPELL_DAMAGE", False, "Player-1-AAA", "Lyra", me, 0, "C", "Loup", 0, 0, 133, "Boule de feu", 4, 880)
    fire(1, "SPELL_HEAL", False, "Player-2-BBB", "Brok-Hyjal", party, 0, "P", "Lyra", 0, 0, 2061, "Soins", 2, 500, 200)
    fire(1, "SPELL_DAMAGE", False, "Creature-1", "Ogre", stranger, 0, "P", "Lyra", 0, 0, 1, "Coup", 1, 9999)
    fire(1, "SWING_DAMAGE", False, "Pet-9", "Gronk", pet, 0, "C", "Loup", 0, 0, 50)
    actors = ns.Meter.current.actors
    assert actors.Lyra.damage == 120 + 880 + 50 and actors.Brok.healing == 300 and actors.Ogre is None
    g.NOW = g.NOW + 20
    g.FIRE("PLAYER_REGEN_ENABLED")
    g.RUN_TIMERS()
    fight = g.HermesAssistantDB.meter.fights[1]
    assert fight.mode == "cleu" and fight.damage == 1050 and fight.healing == 300 and fight.duration == 20
    assert fight.rows[1].name == "Lyra" and ns.Meter.overall.actors.Lyra.damage == 1050


def test_midnight_meter_reads_the_game_numbers_after_combat() -> None:
    lua, g, ns = load_addon("retail", "SECRET = {} issecretvalue = function(v) return v == SECRET end")
    g.FIRE("PLAYER_REGEN_ENABLED")
    g.RUN_TIMERS()
    fight = g.HermesAssistantDB.meter.fights[1]
    assert fight.mode == "blizzard" and fight.duration == 20 and fight.damage == 80000 and fight.healing == 1200
    names = [row.name for row in fight.rows.values()]
    assert names == ["Lyra", "Brok"]                                  # la source au nom secret est écartée


def test_book_summary_alphabetical_pages_and_player_spread() -> None:
    lua, g, ns = load_addon("classic")
    players = g.HermesAssistantDB.players = lua.table_from({})
    classes = [("Mage", "MAGE"), ("Guerrier", "WARRIOR"), ("Prêtre", "PRIEST")]
    for i in range(30):
        name = f"{chr(65 + i % 26)}joueur{i}"
        cls, token = classes[i % 3]
        players[f"{name}-Hyjal"] = lua.table_from({
            "name": name, "realm": "Hyjal", "class": cls, "classFile": token, "race": "Orc" if i % 2 else "Humain",
            "faction": "Horde" if i % 2 else "Alliance", "seen": 1, "lastSeen": g.NOW, "history": lua.table_from({})})
    nb = ns.Notebook
    nb.Toggle()
    book = g.HermesAssistantNotebook
    left, right = book.homeLeft, book.homeRight
    assert book.shown and left.shown and not book.playerLeft.shown
    assert [(c[1], c[2]) for c in nb.Counts("class").values()] == [("Guerrier", 10), ("Mage", 10), ("Prêtre", 10)]
    # 30 fiches + lettrines : plusieurs pages à tourner
    assert right.pageText.text.startswith("1 / ") and right.next.scripts.OnClick
    first_page = [r.text.text for r in right.rows.values() if r.shown]
    assert first_page[0] == "A" and first_page[1].startswith("Ajoueur0")      # lettrine puis le joueur
    right.next.scripts.OnClick(right.next)
    assert right.pageText.text.startswith("2 / ")
    # sommaire : les trois chapitres toujours ouverts ; cocher « Mage » filtre la page de droite
    assert all(any(r.shown for r in c.rows.values()) for c in left.chapters.values())   # 3 chapitres remplis
    classes_box = left.chapters[3]
    mage = next(r for r in classes_box.rows.values() if r.shown and r.text.text == "Mage")
    assert mage.right.text == "10"
    mage.scripts.OnClick(mage)
    assert nb.State().filters["class"]["Mage"] and nb.State().page == 1 and right.count.text == "10 fiche(s)"
    # deux filtres dans le même chapitre : ou ; entre chapitres : et
    pretre = next(r for r in classes_box.rows.values() if r.shown and r.value == "Prêtre")
    pretre.scripts.OnClick(pretre)
    assert right.count.text == "20 fiche(s)"
    pretre.scripts.OnClick(pretre)                                       # second clic : décoché
    assert right.count.text == "10 fiche(s)"
    horde = next(r for r in left.chapters[1].rows.values() if r.shown and r.value == "Horde")
    horde.scripts.OnClick(horde)
    assert right.count.text == "5 fiche(s)"
    horde.scripts.OnClick(horde)
    # la molette fait défiler la liste d'un chapitre sans erreur
    classes_box.scripts.OnMouseWheel(classes_box, -1)
    row = next(r for r in right.rows.values() if r.shown and r.scripts.OnClick)
    row.scripts.OnClick(row)                                             # le pseudo ouvre sa double page
    assert book.playerLeft.shown and book.playerRight.shown and not right.shown
    first = book.playerLeft.name.text
    assert first == "Ajoueur0" and "Mage" in book.playerLeft.who.text
    # « Suivant » : mage suivant de la liste filtrée ; « Précédent » revient
    book.playerRight.next.scripts.OnClick(book.playerRight.next)
    second = book.playerLeft.name.text
    assert second != first and "Mage" in book.playerLeft.who.text
    book.playerLeft.back.scripts.OnClick(book.playerLeft.back)
    assert book.playerLeft.name.text == first
    # au bout de la liste : double page de fin, gauche vierge, retour aux chapitres
    for _ in range(10):
        book.playerRight.next.scripts.OnClick(book.playerRight.next)
    assert nb.State().view == "end" and book.endLeft.shown and book.endRight.shown
    assert book.endRight.count.text.startswith("10 ")
    book.endRight.back.scripts.OnClick(book.endRight.back)               # « Précédent » : dernier mage
    assert nb.State().view == "player"
    book.playerRight.next.scripts.OnClick(book.playerRight.next)
    book.endRight.home.scripts.OnClick(book.endRight.home)
    assert right.shown and nb.State().view == "home" and nb.State().filters["class"]["Mage"]
    # icône « Chapitres » : retour direct au sommaire
    nb.Step(1)
    book.playerLeft.chapters.scripts.OnClick(book.playerLeft.chapters)
    assert nb.State().view == "home"
    # « Précédent » depuis la première fiche : retour à la liste
    nb.Step(1)
    book.playerLeft.back.scripts.OnClick(book.playerLeft.back)
    assert nb.State().view == "home"
    # blason : grand par défaut, filigrane au clic
    nb.Step(1)
    assert book.playerLeft.faction.shown and not book.playerLeft.factionBig.shown
    book.playerLeft.crestButton.scripts.OnClick(book.playerLeft.crestButton)
    assert book.playerLeft.crest.texture   # le blason de classe reste une texture
    assert book.playerLeft.factionBig.shown and not book.playerLeft.faction.shown
    assert g.HermesAssistantDB.settings.crestStyle == "filigrane"
    ns.commands.carnet("blason grand")
    assert book.playerLeft.faction.shown
    # cuir : trois au choix, le premier par défaut
    assert book.leather.texture.endswith("book_sellier.tga")
    ns.commands.carnet("cuir bordeaux")
    assert book.leather.texture.endswith("book_bordeaux.tga") and g.HermesAssistantDB.settings.leather == "bordeaux"
    nb.CycleLeather()
    assert book.leather.texture.endswith("book_sellier.tga")
    # recherche rapide par pseudo : un seul résultat + Entrée → sa fiche (dans ce qui est coché)
    nb.State().view = "home"
    mage.scripts.OnClick(mage)                                           # on décoche : tout le carnet
    right.search.text = "Bjoueur1"
    right.search.scripts.OnTextChanged(right.search, True)
    right.search.scripts.OnEnterPressed(right.search)
    assert nb.State().view == "player" and book.playerLeft.name.text == "Bjoueur1"


# --------------------------------------------------------------------------- quêtes (notre propre base)
QUESTS = WAY + """
QLOG, DONE = {}, {}
GetNumQuestLogEntries = function() return #QLOG end
GetQuestLogTitle = function(i) local q = QLOG[i] return q.title, 10, nil, false, false, q.complete, nil, q.id end
GetNumQuestLeaderBoards = function(i) return #QLOG[i].obj end
GetQuestLogLeaderBoard = function(j, i) local o = QLOG[i].obj[j] return o.text, "monster", o.done end
GetQuestID = function() return QID end
GetTitleText = function() return QTITLE end
IsQuestFlaggedCompleted = function(id) return DONE[id] or false end
UnitIsDead = function(u) return UNITS[u] and UNITS[u].dead end
UNITS.npc = { name = "Garde Thomas", guid = "Creature-0-1-2-3-1234-0000", npc = true }
function SET_WOLVES(n, complete)
  QLOG[1] = { id = 501, title = "Les loups", complete = complete,
              obj = { { text = "Loup tué : " .. n .. "/5", done = n >= 5 } } }
end
"""


def test_quests_are_learned_while_playing_and_drive_the_gps() -> None:
    lua, g, ns = load_addon("classic", QUESTS)
    q, w = ns.Quests, ns.Waypoint
    g.FIRE("PLAYER_ENTERING_WORLD")
    g.RUN_TIMERS()
    # le PNJ propose la quête : donneur + position apprise
    g.QID, g.QTITLE = 501, "Les loups"
    g.FIRE("QUEST_DETAIL")
    giver = q.Get(501).giver
    assert giver.npc == 1234 and giver.name == "Garde Thomas" and (giver.map, giver.x, giver.y) == (37, 50, 50)
    pins = list(q.PinsFor(37).values())
    assert [(p.kind, p.title) for p in pins] == [("available", "Les loups")]
    # quête acceptée : la première photo du journal n'enregistre rien
    g.SET_WOLVES(0)
    g.FIRE("QUEST_LOG_UPDATE")
    g.RUN_TIMERS()
    assert not q.Get(501).obj[1].spots
    # un loup tué plus loin : position de l'objectif + nom de la cible morte
    g.PX = 0.6
    g.UNITS.target = lua.table_from({"name": "Loup", "dead": True, "npc": True})
    g.SET_WOLVES(1)
    g.FIRE("QUEST_LOG_UPDATE")
    g.RUN_TIMERS()
    obj = q.Get(501).obj[1]
    assert obj.text == "Loup tué" and obj.mob == "Loup" and (obj.spots[1].x, obj.spots[1].y) == (60, 50)
    assert [p.kind for p in q.PinsFor(37).values()] == ["objective"]
    assert list(q.LinesForMob("Loup").values()) == ["Les loups — Loup tué (1/5)"]
    # le GPS suit la quête tout seul (aucun point manuel)
    point, kind = w.Current()
    assert kind == "quest" and (point.x, point.y) == (60, 50) and "Les loups" in point.title
    # un point manuel passe devant, puis on le retire : la quête reprend la main
    g.SlashCmdList.HERMESASSISTANT("way 20 20 Forge")
    assert w.Current()[1] == "manual"
    g.SlashCmdList.HERMESASSISTANT("way clear")
    assert w.Current()[1] == "quest"
    g.SlashCmdList.HERMESASSISTANT("way auto off")
    assert w.Current() is None
    g.SlashCmdList.HERMESASSISTANT("way auto on")
    # quête terminée puis rendue : le rendu est appris, plus de « ! » pour cette quête
    g.SET_WOLVES(5, 1)
    g.FIRE("QUEST_LOG_UPDATE")
    g.RUN_TIMERS()
    g.PX, g.PY = 0.3, 0.3
    g.FIRE("QUEST_COMPLETE")
    g.RUN_TIMERS()
    assert q.Get(501).ender.x == 30 and [p.kind for p in q.PinsFor(37).values()] == ["turnin"]
    g.QLOG[1] = None
    g.DONE[501] = True
    g.FIRE("QUEST_TURNED_IN", 501)
    g.RUN_TIMERS()
    assert len(q.PinsFor(37)) == 0
    # paquet de données en coordonnées de carte : lu comme la base apprise
    pack = lua.eval('{ quests = { [900] = { t = "Paquet", giver = { map = 37, x = 10, y = 10 } } } }')
    assert ns.QuestData.Register("classic", pack)
    assert [p.title for p in q.PinsFor(37).values()] == ["Paquet"]


def test_minimap_offsets_follow_north_or_the_rotating_minimap() -> None:
    lua, g, ns = load_addon("classic", QUESTS)
    off = ns.Quests.MinimapOffset
    assert off(0, 0, 100, 0, 200, 70, None) == (0, 35)               # au nord : en haut
    assert off(0, 0, 0, 100, 200, 70, None) == (-35, 0)              # à l'ouest : à gauche
    x, y = off(0, 0, 0, 100, 200, 70, math.pi / 2)                   # tourné vers l'ouest, minicarte qui tourne
    assert abs(x) < 1e-9 and abs(y - 35) < 1e-9
    assert off(0, 0, 500, 0, 200, 70, None) is None                  # hors de la minicarte


def test_guides_run_on_their_own_and_record_your_route() -> None:
    lua, g, ns = load_addon("classic", QUESTS)
    gd, w = ns.Guides, ns.Waypoint
    g.FIRE("PLAYER_ENTERING_WORLD")
    g.RUN_TIMERS()
    g.SET_WOLVES(0)
    g.FIRE("QUEST_LOG_UPDATE")
    g.RUN_TIMERS()
    guide = lua.eval("""{ id = "essai", title = "Essai", steps = {
        { ["goto"] = { 37, 70, 50 }, note = "Aller voir le garde" },
        { accept = 501 },
        { level = 61 },
    } }""")
    assert gd.Register(guide)
    g.SlashCmdList.HERMESASSISTANT("parcours essai")
    point, kind = w.Current()
    assert kind == "guide" and point.x == 70 and point.title == "Aller voir le garde"
    assert g.AetherQuestGuide.shown
    g.PX = 0.7                                                        # arrivée sur le point de l'étape 1
    g.HermesAssistantArrow.scripts.OnUpdate(g.HermesAssistantArrow, 1)
    g.RUN_TIMERS()
    _, step, _ = gd.Current()
    assert step == 3                                                  # « prendre 501 » déjà fait → passé tout seul
    assert gd.StepDone(guide.steps[3]) is False
    g.SlashCmdList.HERMESASSISTANT("parcours stop")
    assert gd.Current() is None
    # enregistreur : on joue, Aether Quest écrit les étapes
    g.SlashCmdList.HERMESASSISTANT("parcours rec Mon parcours")
    g.FIRE("QUEST_ACCEPTED", 2, 502)                                   # ancien client : (index, id)
    g.SlashCmdList.HERMESASSISTANT("parcours note prendre le bateau")
    g.FIRE("QUEST_TURNED_IN", 502)
    g.SlashCmdList.HERMESASSISTANT("parcours fin")
    draft = g.AetherQuestDB.guideDrafts["Mon parcours"]
    steps = list(draft.steps.values())
    assert [s.accept for s in steps] == [502, None, None] and steps[1].note == "prendre le bateau"
    assert steps[2].turnin == 502 and steps[0]["goto"][1] == 37
    assert any(x.id == "Mon parcours" for x in gd.Available().values())


def test_external_guide_names_come_from_the_client_and_never_feed_the_learned_base() -> None:
    lua, g, ns = load_addon("classic", QUESTS + """
TITLES, ASKED = {}, {}
C_QuestLog = C_QuestLog or {}
C_QuestLog.GetTitleForQuestID = function(id) return TITLES[id] end
C_QuestLog.RequestLoadQuestByID = function(id) ASKED[#ASKED + 1] = id end
""")
    gd = ns.Guides
    g.FIRE("PLAYER_ENTERING_WORLD")
    g.RUN_TIMERS()
    count = "(function() local n = 0 for _ in pairs(AetherQuestDB.questdb or {}) do n = n + 1 end return n end)()"
    before = lua.eval(count)
    faction = g.UNITS.player.faction
    other = "Alliance" if faction == "Horde" else "Horde"
    guide = lua.eval(f"""{{ id = "ext", title = "Guide extérieur", external = true, steps = {{
        {{ ["goto"] = {{ 37, 70, 50 }}, accept = 9701, only = {{ "{other}" }}, note = "Talk to Somebody" }},
        {{ ["goto"] = {{ 37, 60, 50 }}, accept = 9702, note = "Talk to Gornek" }},
    }} }}""")
    assert gd.Register(guide) and guide.steps[2].external
    g.SlashCmdList.HERMESASSISTANT("parcours ext")
    g.RUN_TIMERS()
    _, step, _ = gd.Current()
    assert step == 2                                               # étape de l'autre faction : passée toute seule
    text = g.AetherQuestGuide.text.text
    assert "quête n° 9702" in text and "|cff9d9d9dTalk to Gornek|r" in text   # anglais du guide : en gris
    assert 9702 in list(g.ASKED.values())                          # le nom est demandé au client
    g.TITLES[9702] = "L'épreuve de Gornek"                          # le client FR le charge…
    g.FIRE("QUEST_DATA_LOAD_RESULT", 9702, True)
    assert "Prendre : L'épreuve de Gornek" in g.AetherQuestGuide.text.text   # … et l'étape se met à jour
    # suivre un guide extérieur n'écrit rien dans la base apprise (seul ce que le jeu montre y entre)
    after = lua.eval(count)
    assert after == before
    flat = str(lua.eval("(function() local out = {} local function walk(t, d) if d > 6 then return end "
                        "for k, v in pairs(t) do if type(v) == 'table' then walk(v, d + 1) "
                        "else out[#out + 1] = tostring(v) end end end "
                        "walk(AetherQuestDB, 0) return table.concat(out, ' ') end)()"))
    assert "Gornek" not in flat and "Somebody" not in flat


# --------------------------------------------------------------------------- Aether Quest
# monde → carte : l'inverse exact du faux GetWorldPosFromMapPos (1 % de carte = 10 mètres)
WORLD = QUESTS + """
C_Map.GetMapPosFromWorldPos = function(continent, v, override)
  if continent ~= 0 then return nil end
  return override or 37, { x = 1 - v.y / 1000, y = 1 - v.x / 1000 }
end
UnitRace = function(u) if u == "player" then return "Humaine", "Human", 1 end return UNITS[u] and UNITS[u].race end
UnitClass = function(u)
  if u == "player" then return "Mage", "MAGE", 8 end
  local x = UNITS[u] if x then return x.class, x.classFile end
end
"""

# Paquet « monde » fictif (identifiants de test, rien d'un vrai jeu) : continent 0, x du monde = nord, y = ouest.
WORLD_PACK = """{
  npcs = { [7001] = { "Garde Ana", { { 0, 500, 500 } } }, [7002] = { "Sergent Bo", { { 0, 300, 300 } } },
           [7003] = { "Chef Orc", { { 0, 200, 650 } } } },
  quests = {
    [9001] = { t = "Proche", lvl = 60, start = { 7001 }, finish = { 7002 },
               area = { { 0, 450, 400 }, { 0, 100, 100 } } },
    [9002] = { t = "Suite", lvl = 60, prev = 9001, start = { 7002 }, finish = { 7002 } },
    [9003] = { t = "Horde seulement", lvl = 60, side = 2, start = { 7003 }, finish = { 7003 } },
    [9004] = { t = "Nains seulement", lvl = 60, races = 4, start = { 7003 }, finish = { 7003 } },
    [9005] = { t = "Trop haute", lvl = 60, min = 61, start = { 7003 }, finish = { 7003 } },
    [9006] = { t = "Mages", lvl = 60, classes = 128, start = { 7003 }, finish = { 7003 } },
  } }"""


def test_aether_quest_takes_over_the_quest_base_learned_by_hermes() -> None:
    old = """HermesAssistantDB = { questdb = { classic = { quests = { [501] = { t = "Les loups" } } } },
        guideDrafts = { Vieux = { id = "Vieux", steps = {} } },
        guideRun = { ["Lyra-Mirage Raceway"] = { id = "Vieux", step = 1 } },
        players = { ["Brok-Hyjal"] = { note = "garde" } } }"""
    lua, g, ns = load_addon("classic", QUESTS, before_aq=old)
    assert ns.Quests.Get(501).t == "Les loups"
    db, hermes = g.AetherQuestDB, g.HermesAssistantDB
    assert db.questdb.classic.quests[501].t == "Les loups" and db.guideDrafts.Vieux.id == "Vieux"
    assert db.guideRun["Lyra-Mirage Raceway"].step == 1 and db.migrated == 1
    assert hermes.questdb is None and hermes.guideDrafts is None and hermes.guideRun is None
    assert hermes.players["Brok-Hyjal"].note == "garde"                 # le carnet reste à Hermes
    # /aq et /ha mènent aux mêmes commandes
    g.SlashCmdList.AETHERQUEST("quetes")
    assert any("Quêtes apprises" in line and ": 1 (classic)" in line for line in g.LOGS.values())
    g.SlashCmdList.AETHERQUEST("")
    assert any("/aq suivant" in line for line in g.LOGS.values())


def test_world_packs_are_converted_and_filtered_for_this_character() -> None:
    lua, g, ns = load_addon("classic", WORLD)
    assert ns.QuestData.RegisterWorld("classic", lua.eval(WORLD_PACK))
    q = ns.Quests
    near = q.Get(9001)
    giver = near.giver
    assert (giver.map, giver.x, giver.y, giver.name, giver.npc) == (37, 50, 50, "Garde Ana", 7001)
    assert (near.ender.x, near.ender.y) == (70, 70) and [(s.x, s.y) for s in near.area.values()] == [(60, 55), (90, 90)]
    g.FIRE("PLAYER_ENTERING_WORLD")
    g.RUN_TIMERS()
    # Alliance, humaine, mage, niveau 60 : ni la Horde, ni les nains, ni trop haut, ni « Suite » avant « Proche »
    titles = sorted(p.title for p in q.PinsFor(37).values() if p.kind == "available")
    assert titles == ["Mages", "Proche"]
    g.DONE[9001] = True
    titles = sorted(p.title for p in q.PinsFor(37).values() if p.kind == "available")
    assert titles == ["Mages", "Suite"]
    # ce qu'on apprend en jeu (titre dans sa langue) passe devant le paquet, qui comble les trous
    q.Store().quests[9002] = lua.eval('{ t = "La suite" }')
    assert q.Get(9002).t == "La suite" and q.Get(9002).giver.name == "Sergent Bo"


def test_learned_base_never_keeps_pack_data_and_exports_only_what_the_game_showed() -> None:
    lua, g, ns = load_addon("classic", WORLD)
    credited = WORLD_PACK.replace(
        "quests = {", 'credit = { name = "Base fictive", license = "GPL-3.0", url = "https://exemple.invalid" },\n'
        "  quests = {", 1)
    assert ns.QuestData.RegisterWorld("classic", lua.eval(credited))
    q, qd = ns.Quests, ns.QuestData
    near = q.Get(9001)
    assert qd.FromPack(near) and qd.FromPack(near.giver)
    store = q.Store().quests
    store[9002] = lua.eval('{ t = "La suite" }')
    merged = q.Get(9002)
    assert qd.FromPack(merged) and not qd.FromPack(store[9002])         # la fiche fusionnée hérite du paquet
    # erreurs simulées : des tables de paquet glissées dans la base apprise et les brouillons
    store[9001] = near
    store[9002].giver = near.giver
    store[9003] = merged
    store[9004] = lua.eval('{ t = "Vieille fiche", pack = true }')
    g.AetherQuestDB.guideDrafts = lua.eval('{ Gen = { id = "Gen", steps = {}, pack = true }, Moi = { id = "Moi" } }')
    store[9005] = lua.eval("""{ t = "Apprise", lvl = 12,
        giver = { map = 37, x = 10, y = 20, npc = 7003, name = "Chef" },
        obj = { [1] = { text = "Loups", mob = "Loup", spots = { { map = 37, x = 1, y = 2, n = 3 } } } } }""")
    g.FIRE("PLAYER_LOGOUT")                                            # juste avant l'écriture d'AetherQuestDB
    assert store[9001] is None and store[9003] is None and store[9004] is None
    assert store[9002].t == "La suite" and store[9002].giver is None
    assert g.AetherQuestDB.guideDrafts.Gen is None and g.AetherQuestDB.guideDrafts.Moi.id == "Moi"
    # export (future base communautaire) : liste blanche, rien du paquet (ni zone, ni donneur, ni filtres)
    out = q.ExportLearned("classic")
    assert out.source == "appris en jeu" and sorted(out.quests.keys()) == [9002, 9005]
    learned = out.quests[9005]
    assert (learned.t, learned.lvl, learned.giver.npc, learned.giver.name) == ("Apprise", 12, 7003, "Chef")
    assert learned.obj[1].spots[1].n == 3 and learned.obj[1].mob == "Loup"
    assert out.quests[9002].giver is None and out.quests[9002].area is None
    assert not qd.FromPack(out) and not qd.FromPack(learned.giver)
    # le travail des autres est cité : en jeu avec /aq quetes
    assert qd.Credits("classic")[1].name == "Base fictive"
    g.SlashCmdList.AETHERQUEST("quetes")
    assert any("Base fictive (GPL-3.0)" in line and "exemple.invalid" in line for line in g.LOGS.values())


def test_planner_picks_the_cheapest_next_step_and_drives_the_gps() -> None:
    lua, g, ns = load_addon("classic", WORLD)
    ns.QuestData.RegisterWorld("classic", lua.eval(WORLD_PACK))
    p, w = ns.Planner, ns.Waypoint
    g.FIRE("PLAYER_ENTERING_WORLD")
    g.RUN_TIMERS()
    step = p.Next()                                     # au donneur de « Proche », sur place (0 m)
    assert step.kind == "available" and step.id == 9001 and step.yards < 1
    point, kind = w.Current()
    assert kind == "quest" and point.title == step.title    # rien de suivi : le GPS suit le planificateur
    # quête prise : l'objectif le plus proche de la zone du paquet
    g.QLOG[1] = lua.eval('{ id = 9001, title = "Proche", obj = { { text = "Loup tué : 0/5", done = false } } }')
    g.FIRE("QUEST_LOG_UPDATE")
    g.RUN_TIMERS()
    step = p.Next()
    assert step.kind == "objective" and (step.x, step.y) == (60, 55)
    # terminée : rendre coûte moins cher que prendre une autre quête à distance égale
    g.QLOG[1].complete = 1
    g.QLOG[1].obj[1].done = True
    g.FIRE("QUEST_LOG_UPDATE")
    g.RUN_TIMERS()
    step = p.Next()
    assert step.kind == "turnin" and "Sergent Bo" in step.title
    g.SlashCmdList.AETHERQUEST("plan off")
    assert g.AetherQuestDB.settings.plan is False
    g.SlashCmdList.AETHERQUEST("suivant")                 # à la main : un point manuel du GPS
    assert w.Current()[1] == "manual"
    assert any("Prochaine étape — Rendre" in line for line in g.LOGS.values())


def test_planner_uses_retail_quest_lines() -> None:
    extra = WORLD + """
C_QuestLine = { GetAvailableQuestLines = function(map) return {
  { questID = 9100, questName = "Campagne", questLineName = "Ligne", x = 0.52, y = 0.5, isCampaign = true },
  { questID = 9101, questName = "Cachée", x = 0.5, y = 0.5, isHidden = true } } end }
"""
    lua, g, ns = load_addon("retail", extra)
    g.FIRE("PLAYER_ENTERING_WORLD")
    g.RUN_TIMERS()
    step = ns.Planner.Next()
    assert step.id == 9100 and step.title == "Campagne — Ligne" and abs(step.yards - 20) < 1e-6


def test_generated_routes_take_their_points_from_the_quests() -> None:
    lua, g, ns = load_addon("classic", WORLD)
    ns.QuestData.RegisterWorld("classic", lua.eval(WORLD_PACK))
    gd, w = ns.Guides, ns.Waypoint
    g.FIRE("PLAYER_ENTERING_WORLD")
    g.RUN_TIMERS()
    route = lua.eval("""{ id = "zone-12-a", zone = true, levels = "58–60", note = "généré, à vérifier",
        flavor = { classic = true, forever = true }, faction = "Alliance",
        steps = { { accept = 9001 }, { complete = 9001 }, { turnin = 9001 } } }""")
    assert gd.Register(route)
    listed = [x.title for x in gd.Available().values()]
    assert "Forêt d'Elwynn — niveaux 58–60 (généré, à vérifier)" in listed
    g.SlashCmdList.AETHERQUEST("parcours zone-12-a")
    point, kind = w.Current()
    assert kind == "guide" and (point.x, point.y) == (50, 50)           # le donneur de 9001
    g.QLOG[1] = lua.eval('{ id = 9001, title = "Proche", obj = { { text = "Loup tué : 0/5", done = false } } }')
    g.FIRE("QUEST_ACCEPTED", 9001)
    g.RUN_TIMERS()
    point, kind = w.Current()
    assert gd.Current()[1] == 2 and (point.x, point.y) == (60, 55)        # zone d'objectifs la plus proche


# --------------------------------------------------------------------------- panneau de l'hôtel des ventes
AH_PANEL = """
AuctionFrame = NEWOBJ("Frame")
BAGS = { [0] = { { 2589, 12 }, { 19019, 1 } } }
C_Container = {
  GetContainerNumSlots = function(bag) return BAGS[bag] and #BAGS[bag] or 0 end,
  GetContainerItemInfo = function(bag, slot) local i = BAGS[bag][slot] return { itemID = i[1], stackCount = i[2] } end,
}
BuyoutPrice, StartPrice = NEWOBJ("Frame"), NEWOBJ("Frame")
MoneyInputFrame_SetCopper = function(frame, copper) frame.copper = copper end
"""


def test_auction_panel_prices_selling_and_shopping_list() -> None:
    lua, g, ns = load_addon("classic", AH_PANEL)
    ah = ns.Auction
    for i, row in enumerate([(2589, 20, 2000), (19019, 1, 5_000_000)], start=1):
        g.LISTING[i] = lua.table_from(list(row))
    ah.Scan()
    g.FIRE("AUCTION_ITEM_LIST_UPDATE")
    g.RUN_TICKERS()
    st = ah.Stats(2589)
    assert st.price == 100 and st.avg == 100 and st.days == 1
    assert ah.Suggest(2589)[0] == 99                                  # stratégie par défaut : juste en dessous
    g.HermesAssistantDB.settings.ahStrategy = "patient"
    assert ah.Suggest(2589)[0] == 110
    g.HermesAssistantDB.settings.ahStrategy = None
    bags = list(ah.BagValues().values())
    assert [(b.id, b.total) for b in bags] == [(19019, 5_000_000), (2589, 1200)]   # triés par valeur
    assert ah.ApplyPrice(99) and g.BuyoutPrice.copper == 99
    # liste d'achats : bonne affaire quand le prix scanné passe sous le maximum
    ah.ShoppingAdd(2589, 150)
    ah.ShoppingAdd(19019, 1000)
    assert [(x.id, x.deal) for x in ah.ShoppingList().values()] == [(2589, True), (19019, False)]
    # le panneau s'ouvre avec l'hôtel des ventes, ses trois onglets se remplissent
    g.FIRE("AUCTION_HOUSE_SHOW")
    g.RUN_TIMERS()
    assert g.HermesAssistantAuction.shown
    for tab in ("prix", "vendre", "achats"):
        ah.Panel.tab = tab
        assert len(ah.Panel.Refresh()) == 2
    assert ah.RegisterStrategy(lua.eval("{ id = 'fixe', label = 'Fixe', fn = function() return 42 end }"))
    g.HermesAssistantDB.settings.ahStrategy = "fixe"
    assert ah.Suggest(2589)[0] == 42


# --------------------------------------------------------------------------- analyse détaillée du compteur
def _classic_fight(lua, g):
    g.FIRE("PLAYER_REGEN_DISABLED")
    fire = lua.eval("function(...) CLEU = { ... } FIRE('COMBAT_LOG_EVENT_UNFILTERED') end")
    me = 0x511
    lyra = ("Player-1-AAA", "Lyra", me, 0, "C", "Loup", 0, 0)
    fire(1, "SPELL_CAST_SUCCESS", False, *lyra, 133, "Boule de feu", 4)
    fire(1, "SPELL_DAMAGE", False, *lyra, 133, "Boule de feu", 4, 880, 0, 4, None, None, None, True)   # critique
    g.NOW = g.NOW + 2
    fire(1, "SPELL_CAST_SUCCESS", False, *lyra, 133, "Boule de feu", 4)
    fire(1, "SPELL_MISSED", False, *lyra, 133, "Boule de feu", 4, "RESIST")
    fire(1, "SWING_DAMAGE", False, *lyra, 120)
    fire(1, "SWING_MISSED", False, *lyra, "PARRY")
    fire(1, "SWING_MISSED", False, *lyra, "DODGE")
    fire(1, "SWING_MISSED", False, *lyra, "MISS")
    g.NOW = g.NOW + 8
    g.FIRE("PLAYER_REGEN_ENABLED")
    g.RUN_TIMERS()


def test_classic_meter_keeps_spells_avoidance_and_the_cast_cycle() -> None:
    lua, g, ns = load_addon("classic")
    _classic_fight(lua, g)
    fight = g.HermesAssistantDB.meter.fights[1]
    lyra = fight.details.Lyra
    fireball, melee = lyra.spells[133], lyra.spells[6603]
    assert fireball.d == 880 and fireball.n == 1 and fireball.cr == 1 and fireball.ca == 2 and fireball.rs == 1
    assert melee.d == 120 and melee.pa == 1 and melee.dg == 1 and melee.ms == 1
    assert lyra.casts == 2 and lyra.act == 2
    timeline = list(ns.Meter.DecodeTimeline(lyra.tl).values())
    assert [(e.t, e.k) for e in timeline] == [(0, 133), (2, 133)]
    spells, total = ns.MeterDetail.Spells(lyra, "damage")
    rows = list(spells.values())
    assert total == 1000 and rows[0].key == 133 and abs(rows[0].share - 0.88) < 1e-9
    assert (rows[1].parry, rows[1].dodge, rows[1].miss) == (1, 1, 1)
    text = ns.MeterDetail.ExportText(fight, "Lyra")
    assert "joueur;classe;degats" in text and "cycle;Lyra;2.0;" in text and ";133;880;" in text


def test_meter_detail_window_draws_every_tab() -> None:
    lua, g, ns = load_addon("classic", "GetSpellInfo = function(id) return 'Sort ' .. id, nil, 'icone' .. id end")
    _classic_fight(lua, g)
    det = ns.MeterDetail
    det.Open("Lyra")
    win = g.HermesAssistantMeterDetail
    assert win.shown and win.player.text == "Lyra"
    page = win.pages.player
    assert page.table.rows[1].name.text == "Sort 133" and page.table.rows[1].cells[2].text == "88.0"
    assert page.table.rows[2].cells[6].text == "1"                    # paré (mêlée)
    win.tabs.cycle.scripts.OnClick(win.tabs.cycle)
    assert det.state.tab == "cycle" and win.pages.cycle.lanes[1].fs.text == "Sort 133"
    shown = sum(1 for ic in win.pages.cycle.icons.values() if ic.shown)
    assert shown == 2
    win.tabs.cycle.scripts.OnClick(win.tabs.cycle)                   # recliquer l'onglet choisi : rien ne change
    assert det.state.tab == "cycle"
    win.tabs.report.scripts.OnClick(win.tabs.report)
    assert win.pages.report.table.rows[1].name.text == "Lyra"
    win.tabs.export.scripts.OnClick(win.tabs.export)
    assert "Hermes Assistant" in win.pages.export.box.text


def test_meter_buttons_are_radio_and_raid_mode_keeps_everything() -> None:
    lua, g, ns = load_addon("classic")
    mt = ns.Meter
    mt.Toggle()
    win = g.HermesAssistantMeter
    heal = win.radio.healing
    heal.scripts.OnClick(heal)
    heal.scripts.OnClick(heal)                                        # deuxième clic : rien ne bascule
    assert mt.view.kind == "healing"
    win.radio.damage.scripts.OnClick(win.radio.damage)
    assert mt.view.kind == "damage"
    g.SlashCmdList.HERMESASSISTANT("meter raid")
    assert g.HermesAssistantDB.settings.raidMode is True
    for _ in range(30):
        _classic_fight(lua, g)
    meter = g.HermesAssistantDB.meter
    assert len(meter.raid) == 30 and all(f.details for f in meter.raid.values())   # sans limite, détail compris
    assert len(meter.fights) == 25
    g.SlashCmdList.HERMESASSISTANT("meter raid")
    for _ in range(7):
        _classic_fight(lua, g)
    normal = [f for f in meter.fights.values() if not f.raid]
    assert len(meter.raid) == 30 and len(normal) == 7                 # le mode arrêté : plus rien d'ajouté au raid
    assert [bool(f.details) for f in normal] == [False, False, True, True, True, True, True]   # 5 derniers détaillés
    assert len(mt.Records()) >= 30


def test_midnight_meter_reads_spells_from_the_game_and_casts_from_the_group() -> None:
    extra = """
SECRET = {} issecretvalue = function(v) return v == SECRET end
C_DamageMeter.GetCombatSessionFromID = function(id, kind)
  if kind == 0 then return { durationSeconds = 12, combatSources = {
    { name = "Lyra", classFilename = "MAGE", totalAmount = 9000, sourceGUID = "Player-1-AAA" } } } end
  return { combatSources = {} }
end
C_DamageMeter.GetCombatSessionSourceFromID = function(id, kind, guid)
  return { combatSpells = { { spellID = 133, totalAmount = 6000 }, { spellID = 116, totalAmount = 3000 },
                            { spellID = SECRET, totalAmount = 5 } } }
end
"""
    lua, g, ns = load_addon("retail", extra)
    g.FIRE("PLAYER_REGEN_DISABLED")
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-1", 133)
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "raid1", "cast-1", 133)           # même lancer vu deux fois : compté une fois
    g.NOW = g.NOW + 3
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-2", 116)
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-3", g.SECRET)     # sort secret : ignoré
    g.FIRE("PLAYER_REGEN_ENABLED")
    g.RUN_TIMERS()
    lyra = g.HermesAssistantDB.meter.fights[1].details.Lyra
    assert lyra.spells[133].d == 6000 and lyra.spells[116].d == 3000 and lyra.casts == 2
    assert lyra.spells[133].ca == 1
    assert [(e.t, e.k) for e in ns.Meter.DecodeTimeline(lyra.tl).values()] == [(0, 133), (3, 116)]


def test_metal_theme_recolors_titles_and_tints_gold_textures() -> None:
    lua, g, ns = load_addon("classic")
    T = ns.Theme
    assert T.METAL == "or" and abs(T.GOLD[1] - 1.0) < 1e-6
    ns.commands.theme("argent")
    assert g.HermesAssistantDB.settings.metal == "argent"
    T.SetMetal(g.HermesAssistantDB.settings.metal)               # ce que fait ADDON_LOADED au /reload suivant
    assert T.METAL == "argent" and T.GOLD[3] > 0.9
    tex = lua.eval('CreateFrame("Frame"):CreateTexture()')
    T.TintGold(tex)
    assert tex.desaturated and tex.vertex[3] == 1.0
    ns.commands.theme("")                                        # sans argument : le métal suivant
    assert g.HermesAssistantDB.settings.metal == "or"


def test_lua_texture_paths_use_escaped_backslashes() -> None:
    """Chemin de texture dans une chaîne Lua : une barre oblique inverse seule (Interface puis une lettre) est un
    échappement invalide, le fichier entier est rejeté par le jeu."""
    bad = []
    for path in ADDON_DIR.glob("*.lua"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"Interface\\[A-Za-z]", line) and not line.lstrip().startswith("--"):
                bad.append(f"{path.name}:{n}")
    assert not bad


# --------------------------------------------------------------------------- messages dans la discussion (Chat.lua)
def visible_width(line: str) -> int:
    text = line.replace("||", "§")                          # « || » s'affiche « | » dans le jeu
    text = re.sub(r"\|c[0-9a-fA-F]{8}", "", text).replace("|r", "")
    return len(text)


def chat_lines(g, start: int) -> list[str]:
    return [g.LOGS[i] for i in range(start + 1, len(g.LOGS) + 1)]


def test_dashboards_and_help_list_every_registered_command_in_short_lines() -> None:
    lua, g, ns = load_addon("classic", QUESTS)
    g.RUN_TIMERS()
    loads = [line for line in g.LOGS.values() if "pour tout voir" in line]
    assert len(loads) == 2 and "Hermes" in loads[0] and "Aether Quest" in loads[1]   # une ligne par addon
    for key, slash in (("ha", "HERMESASSISTANT"), ("aq", "AETHERQUEST")):
        start = len(g.LOGS)
        g.SlashCmdList[slash]("")
        g.SlashCmdList[slash]("aide tout")
        out = chat_lines(g, start)
        assert all(visible_width(line) <= 90 for line in out), [x for x in out if visible_width(x) > 90]
        addon = ns.Chat.addons[key]
        names = [addon.list[i] for i in range(1, len(addon.list) + 1)]
        assert len(names) >= 5
        text = "\n".join(out)
        for name in names:
            assert f"{addon.slash} {name}" in text or f" · {name}" in text, name
    # une commande précise, puis une faute de frappe
    start = len(g.LOGS)
    g.SlashCmdList.HERMESASSISTANT("aide meter")
    assert any("/ha meter raid" in line for line in chat_lines(g, start))
    start = len(g.LOGS)
    g.SlashCmdList.HERMESASSISTANT("metre")
    g.SlashCmdList.AETHERQUEST("parcour")
    out = "\n".join(chat_lines(g, start))
    assert "Vouliez-vous dire" in out and "/ha meter" in out and "/aq parcours" in out
    assert ns.Chat.Suggest("ha", "zzzzzz") is None


def test_silence_hides_the_load_lines_until_asked_again() -> None:
    lua, g, ns = load_addon("classic")
    g.SlashCmdList.HERMESASSISTANT("silence")
    assert g.HermesAssistantDB.settings.silentLoad is True
    start = len(g.LOGS)
    ns.Chat.LoadLine("ha")
    assert len(g.LOGS) == start
    g.SlashCmdList.HERMESASSISTANT("silence")
    ns.Chat.LoadLine("ha")
    assert len(g.LOGS) == start + 2                     # « rétablies » puis la ligne de chargement


def test_long_lines_are_wrapped_with_an_indent_and_keep_accents_whole() -> None:
    lua, g, ns = load_addon("classic")
    lines = ns.Chat.Wrap("à " * 80, 90, "   ")
    assert len(lines) >= 2 and all(visible_width(lines[i]) <= 90 for i in range(1, len(lines) + 1))
    assert lines[2].startswith("   à")
    assert ns.Chat.Visible("|cff33ff99Hermes|r · é") == 10


# --------------------------------------------------------------------------- Orihime (alertes, voix, lien Hermes)
ORI_GAME = r"""
CHAT = {}
DEFAULT_CHAT_FRAME = NEWOBJ("ScrollingMessageFrame")
function DEFAULT_CHAT_FRAME:AddMessage(t) CHAT[#CHAT + 1] = t end
SOUNDS = {}
PlaySoundFile = function(path, channel) SOUNDS[#SOUNDS + 1] = path .. "@" .. channel return true end
PlaySound = function(kit) SOUNDS[#SOUNDS + 1] = "kit:" .. tostring(kit) return true end
SOUNDKIT = { RAID_WARNING = 8959 }
LoggingChat = function(on) if on ~= nil then CHATLOG = on end return CHATLOG end
HP = { player = { 100, 100 } }
UnitHealth = function(u) return HP[u] and HP[u][1] end
UnitHealthMax = function(u) return HP[u] and HP[u][2] end
UnitPowerType = function() return 0 end
UnitPower = function() return MANA or 100 end
UnitPowerMax = function() return 100 end
UnitIsDeadOrGhost = function(u) return UNITS[u] and UNITS[u].dead or false end
UnitCanAttack = function(_, u) return UNITS[u] and UNITS[u].npc or false end
CASTING = {}
UnitCastingInfo = function(u) local c = CASTING[u]
  if c then return c.name, c.name, 1, 0, 1, false, "cast", c.locked or false, c.id end end
UnitChannelInfo = function() end
UnitThreatSituation = function() return THREAT end
UnitGroupRolesAssigned = function(u) return (UNITS[u] and UNITS[u].role) or "NONE" end
GetSpellInfo = function(id) return SPELLS[id] and SPELLS[id].name end
GetSpellDescription = function(id) return SPELLS[id] and SPELLS[id].desc end
GetSpellCooldown = function(id) return SPELLS[id] and SPELLS[id].cd or 0, SPELLS[id] and SPELLS[id].cdd or 0 end
SPELLS = { [2139] = { name = "Contresort", desc = "Interrompt l'incantation de la cible." },
           [116] = { name = "Éclair de givre", desc = "Inflige des dégâts de Givre." } }
GetNumSpellTabs = function() return 1 end
GetSpellTabInfo = function() return "Général", nil, 0, 2 end
GetSpellBookItemInfo = function(slot) return "SPELL", ({ 116, 2139 })[slot] end
AURAS = {}
UnitDebuff = function(u, i) local a = AURAS[u] and AURAS[u][i] if a then return a[1], nil, 1, a[2] end end
UnitAura = function(u, i, filter) local a = AURAS[u] and AURAS[u][i] if a then return a[1] end end
"""


def ori_chat(g) -> list[str]:
    return [g.CHAT[i] for i in range(1, len(g.CHAT) + 1)]


def load_ori(flavor: str = "classic", extra: str = "", after_ori: str = ""):
    lua, g, ns = load_addon(flavor, ORI_GAME + extra, ori=True, after_ori=after_ori)
    return lua, g, ns, g.OrihimeNS


def test_orihime_toc_depends_on_hermes_and_lists_its_files() -> None:
    text = ORI_TOC.read_text(encoding="utf-8")
    interfaces = {int(v) for v in re.search(r"## Interface:\s*(.+)", text).group(1).split(",")}
    assert {11509, 20506, 50504, 120107, 120105, 16001} <= interfaces
    assert "## Dependencies: HermesAssistant" in text and "OrihimeDB" in text
    files = toc_files(ORI_TOC)
    assert files[0] == "Core.lua" and set(files) == {p.name for p in ORI_DIR.glob("*.lua")}


@pytest.mark.parametrize("flavor", sorted(FLAVORS))
def test_orihime_loads_everywhere_and_its_diagnostic_fits_the_chat(flavor: str) -> None:
    secret = "issecretvalue = function() return false end" if flavor in ("retail", "mists", "forever") else ""
    lua, g, ns, o = load_ori(flavor, secret)
    g.RUN_TIMERS()
    assert any("Orihime" in line and "/ori" in line for line in g.LOGS.values())
    start = len(g.LOGS)
    g.SlashCmdList.ORIHIME("")
    g.SlashCmdList.ORIHIME("diag")
    g.SlashCmdList.ORIHIME("aide tout")
    out = chat_lines(g, start)
    assert all(visible_width(line) <= 90 for line in out), [x for x in out if visible_width(x) > 90]
    text = "\n".join(out)
    for name in ("raid", "diag", "voix", "lien", "interruption", "timers", "regles"):
        assert f"/ori {name}" in text or f" · {name}" in text
    closed = "fermé aux addons" in text
    assert closed == (flavor in ("retail", "forever"))         # Midnight et Forever : journal fermé (MoP ouvert)
    assert ("limité" in text) == bool(secret)                                # valeurs secrètes en combat


def test_interrupt_alert_shows_writes_for_hermes_and_reports_a_miss() -> None:
    lua, g, ns, o = load_ori("classic")
    g.SlashCmdList.ORIHIME("interruption")
    assert any("1. Contresort" in line for line in g.LOGS.values())          # seul sort qui « interrompt »
    g.SlashCmdList.ORIHIME("interruption 1")
    assert o.Settings().interrupt.name == "Contresort" and o.Settings().interrupt.id == 2139
    g.SlashCmdList.ORIHIME("lien print")
    assert g.CHATLOG is True                                                  # /chatlog activé avec le lien
    lua.execute("UNITS.target = { name = 'Nécromancien', npc = true } "
                "CASTING.target = { name = \"Trait de l'ombre\", id = 686 }")
    g.FIRE("UNIT_SPELLCAST_START", "target")
    assert "Interromps : Trait de l'ombre" in g.OrihimeAlertFrame.text.text
    lines = ori_chat(g)
    assert lines[-1].startswith("[Ori] interruption ; sort=Trait de l'ombre ; id=686 ; cible=target ; pret=1")
    lua.execute("NOW = NOW + 3")
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "target", "cast", 686)
    assert "rate=1" in ori_chat(g)[-1] and "urgent" not in ori_chat(g)[-1]
    # un sort non interruptible ne déclenche rien
    lua.execute("CASTING.target = { name = 'Bouclier', id = 17, locked = true } NOW = NOW + 10")
    n = len(g.CHAT)
    g.FIRE("UNIT_SPELLCAST_START", "target")
    assert len(g.CHAT) == n


def test_bridge_throttles_lines_and_raid_mode_keeps_hermes_quiet_until_the_end() -> None:
    lua, g, ns, o = load_ori("classic")
    g.SlashCmdList.ORIHIME("lien print")
    o.Emit("proc", lua.eval("{ text = 'Proc : A', key = 'a' }"))
    o.Emit("proc", lua.eval("{ text = 'Proc : B', key = 'b' }"))
    assert len(g.CHAT) == 1                                                    # une ligne toutes les 2 s
    lua.execute("NOW = NOW + 2")
    g.RUN_TIMERS()
    assert len(g.CHAT) == 2 and g.CHAT[2].startswith("[Ori] proc ; texte=Proc : B")
    g.SlashCmdList.ORIHIME("raid")
    assert o.Settings().hermesCombat is False
    lua.execute("NOW = NOW + 5")
    g.RUN_TIMERS()
    assert "[Ori] reglage ; raid=1" in ori_chat(g)
    n = len(g.CHAT)
    g.FIRE("PLAYER_REGEN_DISABLED")
    lua.execute("HP.player = { 20, 100 } NOW = NOW + 5")
    g.FIRE("UNIT_HEALTH", "player")
    assert "PV bas : 20 %" in g.OrihimeAlertFrame.text.text                  # l'alerte, elle, s'affiche
    assert len(g.CHAT) == n                                                    # mais rien pour Hermes
    lua.execute("NOW = NOW + 40")
    g.FIRE("PLAYER_REGEN_ENABLED")
    last = ori_chat(g)[-1]
    assert last.startswith("[Ori] fin_combat") and "raid=1" in last and "resume=pv_bas:1" in last
    assert "duree=45" in last


def test_low_health_warns_once_and_ignores_secret_values() -> None:
    lua, g, ns, o = load_ori("retail", "SECRET_HP = false issecretvalue = function(v) return SECRET_HP and v == 20 end")
    lua.execute("HP.player = { 30, 100 }")
    g.FIRE("UNIT_HEALTH", "player")
    assert o.history[1].event == "pv_bas"
    lua.execute("NOW = NOW + 10")
    g.FIRE("UNIT_HEALTH", "player")
    assert len(o.history) == 1                                                 # pas de répétition sous le seuil
    lua.execute("HP.player = { 90, 100 }")
    g.FIRE("UNIT_HEALTH", "player")
    lua.execute("HP.player = { 20, 100 } SECRET_HP = true NOW = NOW + 10")
    g.FIRE("UNIT_HEALTH", "player")
    assert len(o.history) == 1                                                 # valeur secrète : silence


def test_group_alerts_name_allies_in_game_but_only_slots_for_hermes() -> None:
    lua, g, ns, o = load_ori("classic")
    g.SlashCmdList.ORIHIME("lien print")
    lua.execute("UNITS.party1 = { name = 'Brok', class = 'Guerrier', classFile = 'WARRIOR', role = 'TANK' } "
                "AURAS.party1 = { { 'Malédiction de faiblesse', 'Curse' } }")
    g.FIRE("UNIT_AURA", "party1")                                              # mage : malédictions
    assert "Dissipe Brok : Malédiction de faiblesse" in g.OrihimeAlertFrame.text.text
    line = ori_chat(g)[-1]
    assert "unite=party1 ; role=TANK" in line
    g.SlashCmdList.ORIHIME("dissipation magie")
    dispels = o.Alerts.Dispels()[0]
    assert dispels["Magic"] and not dispels["Curse"]
    lua.execute("UNITS.party1.dead = true NOW = NOW + 10")
    g.FIRE("UNIT_HEALTH", "party1")
    assert o.history[1].event == "allie_mort"
    lua.execute("NOW = NOW + 10")
    g.RUN_TIMERS()
    assert any(x.startswith("[Ori] allie_mort") and "urgent=1" in x for x in ori_chat(g))
    lua.execute("THREAT = 3 UNITS.player.role = 'DAMAGER'")
    g.FIRE("UNIT_THREAT_SITUATION_UPDATE", "player")
    assert o.history[1].event == "aggro"


def test_killed_enemies_are_not_dead_allies() -> None:
    """UNIT_HEALTH arrive aussi pour la cible et les barres d'ennemis : un monstre tué n'est pas un allié mort."""
    lua, g, ns, o = load_ori("retail")
    before = len(o.history)
    for unit in ("target", "nameplate3", "focus", "partypet1", "boss1", "mouseover"):
        lua.execute(f"UNITS['{unit}'] = {{ name = 'Loup', dead = true }}")
        g.FIRE("UNIT_HEALTH", unit)
    assert len(o.history) == before                                            # aucune alerte
    assert o.Alerts.IsGroupMember("party2") and o.Alerts.IsGroupMember("raid12")
    assert not o.Alerts.IsGroupMember("target") and not o.Alerts.IsGroupMember("raidpet1")


VOICE_PACK = r"""
OrihimeNS.RegisterVoice("siwis", { label = "Siwis", credit = "Piper siwis (CC-BY 4.0)",
  base = "Interface\\AddOns\\Orihime_Voix_siwis\\sons\\",
  events = { interruption = { "interruption_1.ogg" }, pv_bas = { "pv_bas_1.ogg", "pv_bas_2.ogg" } } })
"""

RULES = r"""
OrihimeNS.LoadRules({ source = "WoW Assistant",
  rules = { { id = "ombre", label = "Trait de l'ombre", kind = "incantation", spell = "Trait de l'ombre",
              texte = "Coupe le trait !", danger = true },
            { id = "bouclier", kind = "aura", aura = "Bouclier de glace", texte = "Bouclier actif" },
            { id = "bizarre", kind = "inconnu", spell = "x" } },
  timers = { [1234] = { name = "Gardien", n = 3,
             spells = { { id = 4321, name = "Souffle", first = 10, every = 20 } } } } })
"""


def test_voice_pack_plays_a_line_per_event_and_falls_back_to_the_game_sound() -> None:
    lua, g, ns, o = load_ori("classic", after_ori=VOICE_PACK)
    assert o.Settings().voice == "siwis"                                       # premier pack = voix par défaut
    o.Emit("interruption", lua.eval("{ text = 'x' }"))
    assert g.SOUNDS[1] == "Interface\\AddOns\\Orihime_Voix_siwis\\sons\\interruption_1.ogg@Dialog"
    g.SlashCmdList.ORIHIME("voix off")
    o.Emit("allie_mort", lua.eval("{ text = 'y' }"))
    assert g.SOUNDS[2] == "kit:8959"                                           # urgent : le son du jeu
    o.Emit("proc", lua.eval("{ text = 'z' }"))
    assert len(g.SOUNDS) == 2


def test_user_rules_fire_mark_dangerous_misses_and_skip_unknown_kinds() -> None:
    lua, g, ns, o = load_ori("classic", after_ori=RULES)
    assert len(o.Rules.rules) == 2 and o.Rules.Dangerous("trait de l'ombre", None)
    g.SlashCmdList.ORIHIME("lien print")
    lua.execute("UNITS.target = { name = 'Nécro', npc = true } "
                "CASTING.target = { name = \"Trait de l'ombre\", id = 686 }")
    g.FIRE("UNIT_SPELLCAST_START", "target")
    assert [o.history[i].event for i in (1, 2)] == ["regle", "interruption"]
    lua.execute("NOW = NOW + 3")
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "target", "c", 686)
    lua.execute("NOW = NOW + 3")
    g.RUN_TIMERS()
    assert any("rate=1" in x and "urgent=1" in x for x in ori_chat(g))
    lua.execute("AURAS.player = { { 'Bouclier de glace' } }")
    g.FIRE("UNIT_AURA", "player")
    assert o.history[1].text == "Bouclier actif"


def test_learned_boss_timers_count_down_and_warn_five_seconds_before() -> None:
    lua, g, ns, o = load_ori("classic", after_ori=RULES)
    assert o.Timers.Next(lua.eval("{ first = 10, every = 20 }"), 35) == 50
    g.FIRE("ENCOUNTER_START", 1234, "Gardien")
    assert "Souffle — 10 s" in g.OrihimeTimersFrame.text.text
    lua.execute("NOW = NOW + 6")
    g.RUN_TICKERS(1)
    assert o.history[1].event == "timer" and o.history[1].text == "Dans 4 s : Souffle"
    lua.execute("NOW = NOW + 1")
    g.RUN_TICKERS(1)
    assert len([1 for i in range(1, len(o.history) + 1) if o.history[i].event == "timer"]) == 1
    g.FIRE("ENCOUNTER_END", 1234)
    assert o.Timers.running is None and not g.OrihimeTimersFrame.shown


TIMELINE = r"""
Enum = Enum or {}
Enum.EncounterTimelineEventSource = { Encounter = 0, Script = 1, EditMode = 2 }
SECRET = {}
issecretvalue = function(v) return v == SECRET end
LEFT = {}
C_EncounterTimeline = {
  IsFeatureAvailable = function() return true end, IsFeatureEnabled = function() return true end,
  GetEventTimeRemaining = function(id) return LEFT[id] end,
}
WARN_SHOWN = true
C_EncounterWarnings = { GetWarningsShown = function() return WARN_SHOWN end }
"""


def test_game_timeline_warns_before_each_spell_and_voices_boss_warnings() -> None:
    lua, g, ns, o = load_ori("retail", TIMELINE)
    g.FIRE("ENCOUNTER_START", 2900, "Reine des ombres")
    g.FIRE("ENCOUNTER_TIMELINE_EVENT_ADDED", lua.eval(
        "{ id = 7, source = 0, spellName = 'Lame du néant', spellID = 444, duration = 12 }"))
    g.FIRE("ENCOUNTER_TIMELINE_EVENT_ADDED", lua.eval("{ id = 8, source = 1, spellName = 'à nous', duration = 3 }"))
    g.FIRE("ENCOUNTER_TIMELINE_EVENT_ADDED", lua.eval("{ id = 9, source = 0, spellName = SECRET, duration = 30 }"))
    lua.execute("LEFT[7] = 8")
    g.RUN_TICKERS(1)
    assert o.history[1] is None or o.history[1].event != "timer"
    lua.execute("LEFT[7] = 4.2")
    g.RUN_TICKERS(1)
    assert o.history[1].event == "timer" and o.history[1].text == "Dans 5 s : Lame du néant"
    g.RUN_TICKERS(1)
    assert len([1 for i in range(1, len(o.history) + 1) if o.history[i].event == "timer"]) == 1   # une seule fois
    assert o.Timeline.events[8] is None                     # nos propres ajouts (source Script) ignorés
    assert o.Timeline.events[9].name is None and o.Timeline.stats.secret >= 1   # secret : jamais deviné
    g.FIRE("ENCOUNTER_WARNING", lua.eval("{ text = 'La reine canalise !', isDeadly = true }"))
    assert o.history[1].event == "avertissement" and o.history[1].text == "La reine canalise !"
    # le jeu affiche déjà l'avertissement : Orihime ne le répète pas au milieu de l'écran
    assert "La reine canalise" not in (g.OrihimeAlertFrame.text.text or "")
    lua.execute("NOW = NOW + 40")
    g.FIRE("ENCOUNTER_TIMELINE_EVENT_ADDED", lua.eval(
        "{ id = 10, source = 0, spellName = 'Lame du néant', spellID = 444, duration = 12 }"))
    g.FIRE("ENCOUNTER_END", 2900, "Reine des ombres", 16, 20, 1)
    book = g.OrihimeDB.frise[2900]
    spell = book.spells["s444"]
    assert (book.kills, book.pulls, spell.first, spell.every, spell.n) == (1, 1, 12, 40, 2)
    g.SlashCmdList.ORIHIME("frise")
    assert any("Reine des ombres" in x and "1 victoires" in x for x in g.LOGS.values())


def test_timeline_is_skipped_where_the_game_has_none() -> None:
    lua, g, ns, o = load_ori("classic")
    g.FIRE("ENCOUNTER_START", 1, "Boss")
    assert o.Timeline.encounter is None
    g.SlashCmdList.ORIHIME("frise")
    assert any("pas de frise" in x for x in g.LOGS.values())


# --------------------------------------------------------------------------- fenêtres et boutons de la minicarte
def click(button, mouse: str = "LeftButton") -> None:
    button.scripts.OnClick(button, mouse)


@pytest.mark.parametrize("flavor", sorted(FLAVORS))
def test_each_addon_gets_its_own_minimap_button_with_its_cat_face(flavor: str) -> None:
    lua, g, ns, o = load_ori(flavor)
    buttons = {"HermesAssistantMinimapButton": "HermesAssistant", "AetherQuestMinimapButton": "AetherQuest",
               "OrihimeMinimapButton": "Orihime"}
    for name, addon in buttons.items():
        b = g[name]
        assert b is not None, name
        assert addon in b.icon.texture
    assert g.AetherQuestMinimapButton.icon.desaturated is not True    # le visage garde ses couleurs
    assert g.OrihimeMinimapButton.icon.desaturated is not True
    assert g.HermesAssistantMinimapButton.spec.tint is True            # le logo Hermes suit le métal du thème
    assert g.AetherQuestMinimapButton.spec.tint is False and g.OrihimeMinimapButton.spec.tint is False
    for addon in ("AetherQuest", "Orihime"):
        toc = (ADDON_DIR.parent / addon / f"{addon}.toc").read_text(encoding="utf-8")
        assert rf"## IconTexture: Interface\AddOns\{addon}\Media\icon" in toc
        assert f"## AddonCompartmentFunc: {addon}_OnCompartmentClick" in toc
        assert g[f"{addon}_OnCompartmentClick"] is not None


@pytest.mark.parametrize(("addon", "name"), [("AetherQuest", "icon"), ("AetherQuest", "portrait"),
                                             ("AetherQuest", "icon_donnees"), ("Orihime", "icon"),
                                             ("Orihime", "portrait"), ("Orihime", "icon_voix")])
def test_cat_faces_are_uncompressed_power_of_two_tga(addon: str, name: str) -> None:
    data = (ADDON_DIR.parent / addon / "Media" / f"{name}.tga").read_bytes()
    image_type, width, height, depth = data[2], *struct.unpack("<HH", data[12:16]), data[16]
    assert image_type == 2 and depth == 32
    assert width == height and width in (64, 128)


def test_aether_quest_window_drives_planner_quests_and_guides() -> None:
    lua, g, ns, o = load_ori("classic")
    g.SlashCmdList.AETHERQUEST("fenetre")
    win = g.AetherQuestWindow
    assert win.shown and win.next.text and "Le GPS suit le planificateur : oui" in win.plan.label.text
    click(win.plan)
    assert ns.QuestDB().settings.plan is False and "non" in win.plan.label.text
    carte = win.toggles[1]
    assert carte.label.text == "Carte : oui"
    click(carte)
    assert ns.AccountDB().settings.questMap is False and carte.label.text == "Carte : non"
    click(win.go)                                                      # ne doit pas lever d'erreur
    shown = [b for b in win.list.values() if b.shown]
    if shown:                                                          # un parcours livré pour cette version
        click(shown[0])
        guide, index, _ = ns.Guides.Current()
        assert guide is not None and index == 1 and str(guide.title or guide.id) in win.guide.text
        click(win.nextStep)
        assert ns.Guides.Current()[1] == 2
        click(win.stop)
        assert ns.Guides.Current() is None
    click(win.rec)
    assert ns.Guides.recording is not None and win.rec.label.text == "Terminer"
    click(win.rec)
    assert ns.Guides.recording is None
    g.SlashCmdList.AETHERQUEST("fenetre")
    assert not win.shown


def test_orihime_window_toggles_alerts_thresholds_link_and_raid() -> None:
    lua, g, ns, o = load_ori("classic")
    g.SlashCmdList.ORIHIME("fenetre")
    win = g.OrihimeWindow
    s = o.Settings()
    assert win.shown and win.enabled.label.text == "Active"
    click(win.enabled)
    assert s.enabled is False and win.enabled.label.text == "En pause"
    click(win.enabled)
    click(win.raid)
    assert s.hermesCombat is False and "oui" in win.raid.label.text
    links = []
    for _ in range(3):
        click(win.link)
        links.append(s.link)
    assert links == ["print", "chuchoter", "off"]
    aggro = next(b for b in win.alerts.values() if b.id == "aggro")
    click(aggro)
    assert s.alerts.aggro is False and aggro.label.text.endswith(": off")
    start = s.pvBas
    click(win.pv.plus)
    assert s.pvBas == start + 5 and win.pv.text == f"PV bas : {start + 5} %"
    click(win.res.minus)
    assert s.ressourceBasse == 15
    click(aggro.test)                                                  # essai d'une alerte coupée : rien
    click(next(b for b in win.alerts.values() if b.id == "interruption").test)
    assert "Essai : Interruption" in g.OrihimeAlertFrame.text.text
    g.SlashCmdList.ORIHIME("icone")
    assert s.minimap.hidden is True
    g.SlashCmdList.ORIHIME("icone")
    assert g.OrihimeMinimapButton.shown and s.minimap.hidden is False


def test_minimap_menu_lists_live_state_and_a_hide_entry() -> None:
    lua, g, ns, o = load_ori("classic")
    b = g.OrihimeMinimapButton
    click(b, "RightButton")
    labels = [i.label.text for i in ns.Minimap.menus[b]["items"].values() if i.shown]
    assert labels[0] == "Ouvrir la fenêtre" and labels[-1] == "Cacher cette icône"
    assert any(text.startswith("Mode raid : non") for text in labels)
    hide = [i for i in ns.Minimap.menus[b]["items"].values() if i.shown][-1]
    click(hide)
    assert o.Settings().minimap.hidden is True


LEGACY_TALENTS = """
GetNumTalentTabs = function() return 3 end
GetTalentTabInfo = function(tab)
  local names = { "Équilibre", "Combat farouche", "Restauration" }
  if tab == 2 then return 282, names[tab], "desc", 132276, 0 end      -- forme des clients récents : id d'abord
  return names[tab], 136096, 0, "DruidBalance"
end
GetNumTalents = function(tab) return 2 end
GetTalentInfo = function(tab, i)
  local data = { [1] = { { "Colère améliorée", 1, 1, 5, 5 }, { "Grâce de la nature", 3, 2, 1, 1 } },
                 [2] = { { "Férocité", 1, 2, 0, 5 }, { "Instinct de survie", 2, 1, 0, 1 } },
                 [3] = { { "Furie de la nature", 1, 1, 2, 5 }, { "Soins naturels", 2, 3, 0, 3 } } }
  local t = data[tab][i]
  local icon = (tab == 3) and "Interface\\\\Icons\\\\Spell_Nature_HealingTouch.blp" or (135000 + tab * 10 + i)
  return t[1], icon, t[2], t[3], t[4], t[5], false, true
end
GetTalentPrereqs = function(tab, i)
  if tab == 1 and i == 2 then return 1, 1, true end                   -- Grâce de la nature demande Colère améliorée
end
"""


@pytest.mark.parametrize("flavor", ["classic", "tbc"])
def test_classic_and_tbc_talents_come_from_the_three_trees(flavor: str) -> None:
    """Retour d'Ov3rLoRd (04/12) : en SoD et en TBC, l'arbre de talents n'était pas récupéré (seul C_Traits lu)."""
    lua, g, ns = load_addon(flavor, LEGACY_TALENTS)
    out, complete = ns.A.CollectTalents(ns.A)
    assert complete
    nodes = [(n.name, n.rank, n.maxRank, n.tree, n.x, n.y) for n in out.nodes.values()]
    assert nodes == [("Colère améliorée", 5, 5, "Équilibre", 1, 1), ("Grâce de la nature", 1, 1, "Équilibre", 2, 3),
                     ("Férocité", 0, 5, "Combat farouche", 2, 1), ("Instinct de survie", 0, 1, "Combat farouche", 1, 2),
                     ("Furie de la nature", 2, 5, "Restauration", 1, 1), ("Soins naturels", 0, 3, "Restauration", 3, 2)]
    assert out.points == 8 and out.trees == "Équilibre 6 / Combat farouche 0 / Restauration 2"
    grace = out.nodes[2]
    assert (grace.reqX, grace.reqY, grace.icon) == (1, 1, 135012) and out.nodes[1].reqX == 0
    assert (out.nodes[5].icon, out.nodes[5].iconName) == (0, "spell_nature_healingtouch")   # ancien client : chemin
    tabs = [(tb.name, tb.points, tb.icon) for tb in out.tabs.values()]
    assert tabs == [("Équilibre", 6, 136096), ("Combat farouche", 0, 132276), ("Restauration", 2, 136096)]


LEGACY_BOOK = """
BOOKTYPE_SPELL = "spell"
GetNumSpellTabs = function() return 2 end
GetSpellTabInfo = function(t)
  if t == 1 then return "Général", 1, 0, 2 end
  return "Équilibre", 2, 2, 4
end
local BOOK = { { "Attaque", "", 6603, false }, { "Pêche", "Apprenti", 7620, false },
  { "Colère", "Rang 1", 5176, false }, { "Colère", "Rang 2", 5177, false },
  { "Instinct de la nature", "Passif", 16814, true }, { "Ouragan", "Rang 1", 16914, false } }
GetSpellBookItemName = function(i) local s = BOOK[i] return s[1], s[2] end
GetSpellBookItemInfo = function(i) if i == 6 then return "FUTURESPELL", 16914 end return "SPELL", BOOK[i][3] end
IsPassiveSpell = function(i) return BOOK[i][4] end
"""


@pytest.mark.parametrize("flavor", ["classic", "tbc"])
def test_classic_and_tbc_spellbook_keeps_the_highest_rank_of_each_spell(flavor: str) -> None:
    """Grimoire de Classic / TBC (05/12) : vide jusqu'ici (seul C_SpellBook de Retail était lu)."""
    lua, g, ns = load_addon(flavor, LEGACY_BOOK)
    out, complete = ns.A.CollectSpellbook(ns.A)
    assert complete
    book = [(line.name, [(s.name, s.id, s.rank, s.passive) for s in line.spells.values()]) for line in out.values()]
    assert book == [("Général", [("Attaque", 6603, "", False), ("Pêche", 7620, "Apprenti", False)]),
                    ("Équilibre", [("Colère", 5177, "Rang 2", False),
                                   ("Instinct de la nature", 16814, "Passif", True)])]


@pytest.mark.parametrize("flavor", ["classic", "tbc", "mists"])
def test_classic_tbc_and_mists_count_damage_from_the_combat_log_even_with_the_game_meter(flavor: str) -> None:
    """Retour d'Ov3rLoRd (04/12) : en TBC le compteur gardait le cycle sans les dégâts, en SoD rien ; sur MoP Classic,
    aucun combat gardé. Leurs clients ont aussi C_DamageMeter, vide : le journal de combat reste la source."""
    lua, g, ns = load_addon(flavor, "C_DamageMeter = { GetAvailableCombatSessions = function() return {} end }")
    assert ns.Meter.mode == "cleu"
    assert any(f.events["COMBAT_LOG_EVENT_UNFILTERED"] for f in g.FRAMES.values())
    assert ns.Meter.ChooseMode("retail", True) == "blizzard" and ns.Meter.ChooseMode("mists", True) == "cleu"
    assert ns.Meter.ChooseMode("forever", True) == "blizzard" and ns.Meter.ChooseMode("retail", False) == "cleu"


def test_forever_game_meter_name_is_matched_to_the_player_by_guid() -> None:
    """SavedVariables de Forever (04/12) : le compteur du jeu nommait le joueur « Inoue Fuma », les sorts lancés
    « Inoue » : deux lignes, dont une à 0 dégât. Le GUID (ou le début du nom) les réunit."""
    extra = """
C_DamageMeter.GetCombatSessionFromID = function(id, kind)
  if kind == 0 then return { durationSeconds = 5, combatSources = {
    { name = "Lyra Fuma", classFilename = "MAGE", totalAmount = 47, sourceGUID = "Player-1-AAA" },
    { name = "Lyra Autre", classFilename = "MAGE", totalAmount = 3 } } } end
  return { combatSources = {} }
end
"""
    lua, g, ns = load_addon("forever", extra)
    assert ns.Meter.mode == "blizzard"
    g.FIRE("PLAYER_REGEN_DISABLED")
    g.FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-1", 5176)
    g.FIRE("PLAYER_REGEN_ENABLED")
    g.RUN_TIMERS()
    fight = g.HermesAssistantDB.meter.fights[1]
    lyra = fight.details.Lyra
    assert lyra.d == 50 and lyra.casts == 1 and fight.details["Lyra Fuma"] is None   # « Lyra Autre » : même début
    assert ns.Meter.NameFor(None, "Brok-Hyjal") == "Brok"


def test_forever_empty_realm_gets_a_readable_key() -> None:
    """Forever rend un nom de royaume vide : l'HV était rangé sous la clé « » (04/12)."""
    lua, g, ns = load_addon("forever", 'GetRealmName = function() return "" end')
    assert ns.RealmName() == "Forever"
    lua, g, ns = load_addon("retail")
    assert ns.RealmName() == "Mirage Raceway"


def test_turned_in_quest_keeps_its_title_when_the_game_forgets_it() -> None:
    """Journal de MoP Classic (04/12) : « Quête rendue : Quête 30039 », le titre n'étant plus donné une fois rendue."""
    lua, g, ns = load_addon("mists", "C_QuestLog = C_QuestLog or {} C_QuestLog.GetTitleForQuestID = function() end")
    A = ns.A
    A.questTitles = lua.table_from({30039: "La leçon de la fourrure sèche"})
    assert A.TurnedInTitle(A, 30039) == "La leçon de la fourrure sèche"
    lua.execute('GetTitleText = function() return "Titre de la fenêtre" end')
    assert A.TurnedInTitle(A, 1) == "Titre de la fenêtre"
    lua.execute('GetTitleText = function() return "" end')
    assert A.TurnedInTitle(A, 2) == "Quête 2"


def test_mists_reputations_use_the_old_api_and_open_collapsed_groups() -> None:
    """MoP Classic : 0 réputation relevée le 04/12 (seul C_Reputation était lu). Les groupes repliés sont ouverts le
    temps de la lecture, puis refermés."""
    extra = """
FACTIONS = {
  { name = "Pandarie", header = true, collapsed = true, children = {
      { name = "Académie Shang Xi", standing = 5, min = 0, max = 3000, value = 1200, id = 1216 } } },
  { name = "Autres", header = true, collapsed = false, children = {
      { name = "Hurlevent", standing = 4, min = 0, max = 3000, value = 10, id = 72 } } },
}
local function rows()
  local out = {}
  for _, h in ipairs(FACTIONS) do
    out[#out + 1] = h
    if not h.collapsed then for _, c in ipairs(h.children) do out[#out + 1] = c end end
  end
  return out
end
C_Reputation = nil
GetNumFactions = function() return #rows() end
GetFactionInfo = function(i) local r = rows()[i] if not r then return nil end
  return r.name, "", r.standing, r.min, r.max, r.value, false, false, r.header, r.collapsed,
    false, false, false, r.id end
ExpandFactionHeader = function(i) rows()[i].collapsed = false end
CollapseFactionHeader = function(i) rows()[i].collapsed = true end
"""
    lua, g, ns = load_addon("mists", extra)
    out, ok = ns.A.CollectFactions(ns.A)
    got = [(f.name, f.group, f.cur, f.max) for f in out.values()]
    assert ok and got == [("Académie Shang Xi", "Pandarie", 1200, 3000), ("Hurlevent", "Autres", 10, 3000)]
    assert g.FACTIONS[1].collapsed is True and g.FACTIONS[2].collapsed is False      # état du joueur rendu


def test_currencies_inside_collapsed_groups_are_read() -> None:
    """0 monnaie relevée le 04/12 sur les trois versions : les catégories repliées cachent leurs lignes."""
    extra = """
GROUPS = { { name = "Divers", open = false, items = { { name = "Écu", quantity = 7, currencyTypesID = 1 } } } }
local function rows()
  local out = {}
  for _, h in ipairs(GROUPS) do
    out[#out + 1] = { name = h.name, isHeader = true, isHeaderExpanded = h.open, group = h }
    if h.open then for _, c in ipairs(h.items) do out[#out + 1] = c end end
  end
  return out
end
C_CurrencyInfo = {
  GetCurrencyListSize = function() return #rows() end,
  GetCurrencyListInfo = function(i) return rows()[i] end,
  ExpandCurrencyList = function(i, open) rows()[i].group.open = open end,
}
"""
    lua, g, ns = load_addon("retail", extra)
    out, ok = ns.A.CollectCurrencies(ns.A)
    assert ok and [(c.name, c.quantity, c.group) for c in out.values()] == [("Écu", 7, "Divers")]
    assert g.GROUPS[1].open is False


@pytest.mark.parametrize("form", ["recent", "index"])
def test_mists_talents_are_read_as_rows_of_three_choices(form: str) -> None:
    """MoP Classic n'a plus d'arbres (GetNumTalentTabs absent) : 6 rangées de 3 choix. Prévu sans essai en jeu."""
    if form == "recent":
        api = """
GetTalentInfo = function(tier, column, group)
  local name = "T" .. tier .. "-" .. column
  return tier * 100 + column, name, 600000 + tier, (column == 2 and tier <= 2), true, 9000 + tier
end"""
    else:
        api = """
GetTalentInfo = function(i)
  local tier, column = math.ceil(i / 3), (i - 1) % 3 + 1
  return "T" .. tier .. "-" .. column, 600000 + tier, tier, column, (column == 2 and tier <= 2)
end"""
    extra = api + """
GetNumTalentTabs = nil C_ClassTalents = nil
GetActiveSpecGroup = function() return 1 end
GetSpecialization = function() return 1 end
GetSpecializationInfo = function() return 269, "Marche-vent", "", 608951 end
"""
    lua, g, ns = load_addon("mists", extra)
    out, complete = ns.A.CollectTalents(ns.A)
    nodes = list(out.nodes.values())
    assert complete and len(nodes) == 18 and out.points == 2 and out.trees == "Marche-vent 2"
    assert [(n.name, n.x, n.y, n.rank) for n in nodes[:3]] == [("T1-1", 1, 1, 0), ("T1-2", 2, 1, 1), ("T1-3", 3, 1, 0)]
    assert out.tabs[1].name == "Marche-vent" and out.tabs[1].icon == 608951 and nodes[0].icon == 600001


# --------------------------------------------------------------------------- cohabitation avec d'autres addons
OTHERS = """
LOADED = { Details = true, Auctionator = true, ["DBM-Core"] = true }
C_AddOns = { IsAddOnLoaded = function(name) return LOADED[name] == true end }
HermesAssistantDB = { settings = { meterShown = true } }
"""


def test_other_addons_are_detected_and_keep_their_place() -> None:
    lua, g, ns, ori = load_ori("retail", OTHERS)
    found = ns.A.OtherAddons(ns.A)
    assert (found.meter, found.prices, found.bossmods, found.quests) == ("Details", "Auctionator", "DBM-Core", None)
    logs = " | ".join(g.LOGS[i] for i in range(1, len(g.LOGS) + 1))
    assert "Details est actif : la fenêtre du compteur reste fermée" in logs     # compteur : place à Details
    start = len(g.LOGS)
    ns.Meter.Toggle()                                                            # ouvert à la main : retenu
    assert g.HermesAssistantDB.settings.meterWithOthers is True
    ns.Auction.SetAuto(True)                                                     # HV : scan partagé signalé
    assert any("Auctionator est actif" in line for line in chat_lines(g, start))
    assert ori.LeftToBossMod("timer") and ori.LeftToBossMod("avertissement")     # boss : place à DBM
    assert not ori.LeftToBossMod("interruption")                                 # le reste d'Orihime ne change pas
    assert any("DBM-Core est actif" in line for line in chat_lines(g, start))
    g.SlashCmdList.ORIHIME("cohabitation off")
    assert not ori.LeftToBossMod("timer")


def test_without_other_addons_nothing_changes() -> None:
    lua, g, ns, ori = load_ori("classic", 'HermesAssistantDB = { settings = { meterShown = true } }')
    found = ns.A.OtherAddons(ns.A)
    assert found.meter is None and found.bossmods is None
    assert not any("est actif" in g.LOGS[i] for i in range(1, len(g.LOGS) + 1))
    assert not ori.LeftToBossMod("timer")
