"""Addon HermesAssistant (Lua) : compilé à chaque lancement des tests (on le modifie sans pouvoir lancer WoW), et
sa collecte Mythique+ exécutée contre de fausses API du jeu."""
from __future__ import annotations

from pathlib import Path

import pytest

lupa = pytest.importorskip("lupa")

ADDON = (Path(__file__).resolve().parents[2] / "modules" / "gaming_hud" / "addon" / "HermesAssistant"
         / "HermesAssistant.lua")

LOAD = "local f, e = load(...) if f then return f, '' end return false, e"

# Fausses API du jeu : juste assez pour charger le fichier et appeler CollectMythicPlus.
FAKE_GAME = """
local frame = { RegisterEvent = function() end, SetScript = function() end }
CreateFrame = function() return frame end
SlashCmdList = {}
C_Timer = { After = function() end, NewTicker = function() return {} end }
InCombatLockdown = function() return false end
GetTime = function() return 0 end
C_ChallengeMode = {
  GetOverallDungeonScore = function() return 2735 end,
  GetMapTable = function() return { 501, 502 } end,
  GetMapUIInfo = function(id) return ({ [501] = "Cavernes", [502] = "Prieuré" })[id] end,
}
C_MythicPlus = {
  GetOwnedKeystoneChallengeMapID = function() return 502 end,
  GetOwnedKeystoneLevel = function() return 12 end,
  GetSeasonBestAffixScoreInfoForMap = function(id)
    if id == 501 then return { { level = 11, overTime = false }, { level = 9, overTime = true } }, 310 end
    return nil, 0
  end,
  GetRunHistory = function() return { { mapChallengeModeID = 501, level = 11, completed = true } } end,
}
"""


def test_addon_compiles() -> None:
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    chunk, error = lua.execute(LOAD, ADDON.read_text(encoding="utf-8"))
    assert chunk is not None, error


def test_mythic_plus_collection_on_fake_game_api() -> None:
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(FAKE_GAME)
    addon = {}
    # « A » est une variable locale du fichier : on la rend en fin de chargement pour l'appeler
    chunk, error = lua.execute(LOAD, ADDON.read_text(encoding="utf-8") + "\nreturn A\n")
    assert chunk is not None, error
    a = chunk("HermesAssistant", lua.table_from(addon))  # un addon WoW reçoit (nom, table privée)
    out, complete = a.CollectMythicPlus(a)
    assert complete is True and out.score == 2735
    assert out.keystone.name == "Prieuré" and out.keystone.level == 12
    assert out.dungeons[1].name == "Cavernes" and out.dungeons[1].level == 11 and out.dungeons[1].inTime is True
    assert out.dungeons[2].level == 0 and out.week[1].completed is True


BANK_GAME = """
local frame = { RegisterEvent = function() end, SetScript = function() end }
CreateFrame = function() return frame end
SlashCmdList = {}
C_Timer = { After = function() end, NewTicker = function() return {} end }
time = os.time
GetTime = function() return 0 end
InCombatLockdown = function() return false end
local contents = {
  [6] = { { itemID = 2589, hyperlink = "|cff|Hitem:2589|h[Étoffe de lin]|h|r", stackCount = 20, quality = 1 },
          { itemID = 2589, hyperlink = "|cff|Hitem:2589|h[Étoffe de lin]|h|r", stackCount = 5, quality = 1 } },
  [7] = { { itemID = 19019, hyperlink = "[Thunderfury]", stackCount = 1, quality = 5 } },
  [-1] = { { itemID = 7, hyperlink = "[Caillou]", stackCount = 3, quality = 0 } },
  [-3] = {},
}
C_Container = {
  GetContainerNumSlots = function(bag) return contents[bag] and #contents[bag] or 0 end,
  GetContainerItemInfo = function(bag, slot) return contents[bag] and contents[bag][slot] end,
}
"""

NEW_BANK = BANK_GAME + """
Enum = { BankType = { Character = 0, Account = 2 }, BagIndex = { CharacterBankTab_1 = 6, CharacterBankTab_2 = 7 } }
C_Bank = {
  CanViewBank = function() return true end,
  FetchPurchasedBankTabData = function(t) if t == 0 then return { { name = "Minerais" }, { name = "" } } end end,
}
"""

OLD_BANK = BANK_GAME + """
Enum = { BagIndex = { Bank = -1, Reagentbank = -3 } }
"""


def _bank(game: str):
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(game)
    chunk, error = lua.execute(LOAD, ADDON.read_text(encoding="utf-8") + "\nreturn A\n")
    assert chunk is not None, error
    a = chunk("HermesAssistant", lua.table_from({}))
    a.ScanCharacterBank(a)
    return lua.globals().HermesAssistantCharDB.characterBank


def test_character_bank_with_tabs() -> None:
    bank = _bank(NEW_BANK)
    assert bank.tabs[1].name == "Minerais" and bank.tabs[2].name == "Onglet 2"
    linen = bank.tabs[1]["items"][1]
    assert linen.id == 2589 and linen.count == 25 and linen.name == "Étoffe de lin"
    assert bank.tabs[2]["items"][1].id == 19019


def test_character_bank_before_tabs() -> None:
    bank = _bank(OLD_BANK)
    assert bank.tabs[1].name == "Banque" and bank.tabs[1]["items"][1].id == 7
    assert bank.tabs[2] is None   # banque de composants vide : pas d'onglet


WAY_GAME = """
local frame = { RegisterEvent = function() end, SetScript = function() end }
CreateFrame = function() return frame end
SlashCmdList = {}
C_Timer = { After = function() end, NewTicker = function() return {} end }
GetTime = function() return 0 end
InCombatLockdown = function() return false end
strtrim = function(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
LOGS = {}
print = function(...) local t = {...} LOGS[#LOGS + 1] = table.concat(t, " ", 2) end
WAYPOINT = nil
UiMapPoint = { CreateFromCoordinates = function(map, x, y) return { map = map, x = x, y = y } end }
C_Map = {
  GetBestMapForUnit = function() return 37 end,
  GetMapInfo = function(id) return ({ [37] = { name = "Forêt d'Elwynn" }, [2112] = { name = "Valdrakken" } })[id] end,
  SetUserWaypoint = function(p) WAYPOINT = p end,
}
C_SuperTrack = { SetSuperTrackedUserWaypoint = function() end }
C_QuestLog = {
  GetNumQuestLogEntries = function() return 3, 2 end,
  GetMaxNumQuestsCanAccept = function() return 35 end,
  GetAllCompletedQuestIDs = function() return { 1, 2 } end,
  GetInfo = function(i)
    return ({ { isHeader = true, title = "Elwynn" }, { questID = 10, title = "Loups" },
              { questID = 11, title = "Ailleurs" } })[i]
  end,
  GetQuestsOnMap = function(map) return { { questID = 10, x = 0.4537, y = 0.6012 } } end,
  GetNextWaypoint = function(id) if id == 11 then return 2112, 0.5, 0.25 end end,
  IsFailed = function() return false end,
  ReadyForTurnIn = function() return false end,
  GetQuestObjectives = function() return {} end,
  GetQuestWatchType = function() return nil end,
}
"""


def _way_addon():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(WAY_GAME)
    chunk, error = lua.execute(LOAD, ADDON.read_text(encoding="utf-8") + "\nreturn A\n")
    assert chunk is not None, error
    return lua, chunk("HermesAssistant", lua.table_from({}))


def test_quests_carry_their_coordinates() -> None:
    _lua, a = _way_addon()
    quests = a.CollectQuests(a)
    here, other = quests.list[1], quests.list[2]
    assert here.way.map == 37 and here.way.x == 45.4 and here.way.y == 60.1 and here.way.zone == "Forêt d'Elwynn"
    assert other.way.map == 2112 and other.way.x == 50 and other.way.y == 25


def test_way_command_sets_a_game_waypoint() -> None:
    lua, _a = _way_addon()
    g = lua.globals()
    g.SlashCmdList.HERMESASSISTANT("way 45,3 60.1 Loups")
    assert g.WAYPOINT.map == 37 and abs(g.WAYPOINT.x - 0.453) < 1e-9 and abs(g.WAYPOINT.y - 0.601) < 1e-9
    g.SlashCmdList.HERMESASSISTANT("way #2112 50 25")
    assert g.WAYPOINT.map == 2112 and "Valdrakken" in g.LOGS[len(g.LOGS)]
    g.SlashCmdList.HERMESASSISTANT("way nulle part")
    assert "Usage" in g.LOGS[len(g.LOGS)]


DECOR_GAME = """
WOW_PROJECT_MAINLINE, WOW_PROJECT_MISTS_CLASSIC = 1, 19
WOW_PROJECT_ID = WOW_PROJECT_MAINLINE
HOUSING_CALLS = 0
local frame = { RegisterEvent = function() end, SetScript = function() end }
CreateFrame = function() return frame end
SlashCmdList = {}
LATER = {}
C_Timer = { After = function(_, fn) LATER[#LATER + 1] = fn end, NewTicker = function() return {} end }
InCombatLockdown = function() return false end
GetTime = function() return 0 end
time = function() return 1000 end
CALLBACK = nil
local searcher = {
  SetCollected = function(self, v) self.collected = v end,
  SetResultsUpdatedCallback = function(self, fn) CALLBACK = fn end,
  RunSearch = function(self) end,
  GetAllSearchItems = function(self) return { { recordID = 7, entryType = 1 }, 8 } end,
}
C_HousingCatalog = {
  GetDecorTotalOwnedCount = function() return 42, 3 end,
  GetDecorMaxOwnedCount = function() return 5000 end,
  CreateCatalogSearcher = function() return searcher end,
  GetCatalogEntryInfo = function(e)
    if e.recordID == 7 then return { name = "Lanterne", itemID = 245001, totalNumStored = 1, totalNumPlaced = 2,
                                     quality = 3, sourceText = "Vendeur" } end
  end,
  GetCatalogEntryInfoByRecordID = function(_, id) if id == 8 then return { name = "Tapis", totalNumStored = 4 } end end,
}
"""


def test_housing_decor_scan_is_defensive() -> None:
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(DECOR_GAME)
    chunk, error = lua.execute(LOAD, ADDON.read_text(encoding="utf-8") + "\nreturn A\n")
    assert chunk is not None, error
    a = chunk("HermesAssistant", lua.table_from({}))
    g = lua.globals()
    done = []
    a.ScanDecor(a, lambda: done.append(1))
    assert not done and g.CALLBACK is not None
    g.CALLBACK()
    g.LATER[1]()                      # le délai de secours ne relance pas une 2e fin
    assert done == [1]
    decor = g.HermesAssistantCharDB.decor
    assert decor.owned == 42 and decor.exempt == 3 and decor.max == 5000
    rows = decor.list.split("¶")
    assert rows[0].split("¦")[:4] == ["245001", "Lanterne", "1", "2"] and rows[1].split("¦")[1] == "Tapis"
    from game_connection import _normalize_decor
    out = _normalize_decor({"owned": 42, "max": 5000, "list": decor.list})
    assert out["list"][0]["placed"] == 2 and out["list"][1]["stored"] == 4 and out["list"][1]["record"] == 8
    # MoP Classic 5.5.4 : le catalogue existe mais l'appeler fait planter le jeu (crash du 04/12) -> jamais touché
    lua.execute("WOW_PROJECT_ID = WOW_PROJECT_MISTS_CLASSIC "
                "for k, fn in pairs(C_HousingCatalog) do "
                "  C_HousingCatalog[k] = function() HOUSING_CALLS = HOUSING_CALLS + 1 end end")
    a.ScanDecor(a, lambda: done.append(3))
    assert done == [1, 3] and g.HOUSING_CALLS == 0
    # sans le catalogue (vieille version du jeu) : rien ne casse
    lua.execute("WOW_PROJECT_ID = WOW_PROJECT_MAINLINE")
    g.C_HousingCatalog = None
    a.ScanDecor(a, lambda: done.append(2))
    assert done == [1, 3, 2]


CLASSIC_GAME = """
local frame = { RegisterEvent = function() end, SetScript = function() end }
CreateFrame = function() return frame end
SlashCmdList = {}
C_Timer = { After = function() end, NewTicker = function() return {} end }
InCombatLockdown = function() return false end
GetTime = function() return 0 end
C_QuestLog = { GetAllCompletedQuestIDs = function() return {} end }
GetNumQuestLogEntries = function() return 2, 1 end
GetQuestLogTitle = function(i)
  if i == 1 then return "Elwynn", 0, nil, true end
  return "Loups", 7, nil, false, false, 1, 0, 10
end
GetNumQuestLeaderBoards = function() return 1 end
GetQuestLogLeaderBoard = function() return "Loup tué : 8/8", "monster", true end
C_Map = { GetMapInfo = function(id) return { name = "Forêt d'Elwynn" } end }
IsAddOnLoaded = function(name) return name == "Questie" end
GetAddOnMetadata = function() return "12.9.0" end
local QuestieDB = {
  GetQuest = function(id) if id == 10 then return { level = 7, requiredLevel = 5,
                                                    Finisher = { Type = "monster", Id = 240 } } end end,
  GetNPC = function(self, id) return { name = "Marshal Dughan", spawns = { [12] = { { 42.1, 65.9 } } } } end,
}
local ZoneDB = { GetUiMapIdByAreaId = function(self, area) return 37 end }
QuestieLoader = { ImportModule = function(self, name) return ({ QuestieDB = QuestieDB, ZoneDB = ZoneDB })[name] end }
"""


def test_classic_quest_log_and_questie() -> None:
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(CLASSIC_GAME)
    chunk, error = lua.execute(LOAD, ADDON.read_text(encoding="utf-8") + "\nreturn A\n")
    assert chunk is not None, error
    a = chunk("HermesAssistant", lua.table_from({}))
    quests = a.CollectQuests(a)
    assert quests.valid and quests.questie == "12.9.0" and quests.max == 25
    q = quests.list[1]
    assert q.title == "Loups" and q.zone == "Elwynn" and q.status == "complete" and q.level == 7
    assert q.objectives[1].done is True and q.objectives[1].have == 8
    assert q.questie.finisher == "Marshal Dughan" and q.questie.required == 5
    assert q.way.map == 37 and q.way.x == 42.1 and q.way.zone == "Forêt d'Elwynn"     # rendu : chez Dughan


def test_addon_messages_follow_the_game_language() -> None:
    lua, _a = _way_addon()
    g = lua.globals()
    g.GetLocale = lua.eval("function() return 'enUS' end")
    g.SlashCmdList.HERMESASSISTANT("way nulle part")
    assert "Usage: /ha way [map] x y" in g.LOGS[len(g.LOGS)]
    g.SlashCmdList.HERMESASSISTANT("auto off")
    assert g.LOGS[len(g.LOGS)] == "Automatic sync disabled."
    g.GetLocale = lua.eval("function() return 'frFR' end")
    g.SlashCmdList.HERMESASSISTANT("auto off")
    assert g.LOGS[len(g.LOGS)] == "Synchronisation automatique désactivée."
