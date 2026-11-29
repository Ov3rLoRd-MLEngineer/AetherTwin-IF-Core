"""Addon HermesAssistant 2.0 : tous les fichiers du .toc chargés ensemble (espace de noms partagé), sur chaque version
du jeu visée (Classic Era/Hardcore, TBC Anniversary, MoP Classic, Retail, WoW Forever), contre de fausses API.
Carnet des rencontres, GPS, hôtel des ventes et compteur de dégâts exécutés pour de vrai dans Lua (lupa).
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
print = function(...) local t = { ... } LOGS[#LOGS + 1] = table.concat(t, " ", 2) end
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


def toc_files() -> list[str]:
    return [line.strip() for line in TOC.read_text(encoding="utf-8").splitlines()
            if line.strip().endswith(".lua") and not line.startswith("#")]


def load_addon(flavor: str = "classic", extra: str = ""):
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
    g.FIRE("ADDON_LOADED", "HermesAssistant")
    g.FIRE("PLAYER_LOGIN")
    return lua, g, ns


# --------------------------------------------------------------------------- .toc et textures
def test_toc_targets_every_game_version_and_lists_existing_files() -> None:
    text = TOC.read_text(encoding="utf-8")
    interfaces = {int(v) for v in re.search(r"## Interface:\s*(.+)", text).group(1).split(",")}
    assert {11509, 20506, 50504, 120105, 16001} <= interfaces
    assert "HermesAssistantDB" in text and "HermesAssistantCharDB" in text
    files = toc_files()
    assert files[0] == "HermesAssistant.lua" and files[1] == "Theme.lua"        # le socle d'abord
    assert all((ADDON_DIR / f).is_file() for f in files)
    assert set(files) == {p.name for p in ADDON_DIR.glob("*.lua")}


@pytest.mark.parametrize("name", ["icon", "book", "paper", "panel", "corner", "arrow"])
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
    expected = "blizzard" if FLAVORS[flavor]["damage_meter"] else "cleu"
    assert ns.Meter.mode == expected
    listens = any(f.events["COMBAT_LOG_EVENT_UNFILTERED"] for f in g.FRAMES.values())
    assert listens is (expected == "cleu")       # Midnight : écouter le journal de combat est interdit
    for command in ("note", "carnet", "gps", "hv", "meter", "icon"):
        assert ns.commands[command] is not None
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
