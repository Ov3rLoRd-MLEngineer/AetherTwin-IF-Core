-- WowDevSandbox : API du jeu simulée, alimentée par le profil de personnage WDS_P (préparé en Python).
-- Chaque version (Retail, Mists, Classic, TBC, Forever) n'expose que ce que son client expose : un addon qui teste
-- « if C_Engraving then » voit la même chose qu'en jeu. Ce qui n'est pas simulé reste nil, comme une API absente,
-- et son usage est noté (rapport des API manquantes).

local P = WDS_P
local WDS = WDS
local V = P.version or "_retail_"
local RETAIL = V == "_retail_"
local MISTS = V == "_classic_"
local CLASSIC = not RETAIL and not MISTS            -- Classic Era / Anniversary (TBC) / Forever : API « à l'ancienne »
local MODERN = RETAIL or MISTS

---------------------------------------------------------------------------
-- Bibliothèque Lua du jeu (alias globaux)
if not bit then
    local function norm(x) x = math.floor(tonumber(x) or 0) % 4294967296 return x end
    local function op(a, b, f)
        a, b = norm(a), norm(b)
        local r, p = 0, 1
        for _ = 1, 32 do
            local x, y = a % 2, b % 2
            if f(x, y) then r = r + p end
            a, b, p = (a - x) / 2, (b - y) / 2, p * 2
        end
        return r
    end
    local function signed(x) x = norm(x) return x >= 2147483648 and x - 4294967296 or x end
    bit = {
        band = function(a, b, ...) local r = op(a, b, function(x, y) return x == 1 and y == 1 end) if ... then return bit.band(r, ...) end return signed(r) end,
        bor = function(a, b, ...) local r = op(a, b or 0, function(x, y) return x == 1 or y == 1 end) if ... then return bit.bor(r, ...) end return signed(r) end,
        bxor = function(a, b, ...) local r = op(a, b or 0, function(x, y) return x ~= y end) if ... then return bit.bxor(r, ...) end return signed(r) end,
        bnot = function(a) return signed(4294967295 - norm(a)) end,
        lshift = function(a, n) return signed(norm(a) * 2 ^ (n % 32)) end,
        rshift = function(a, n) return signed(math.floor(norm(a) / 2 ^ (n % 32))) end,
        arshift = function(a, n) return math.floor(signed(a) / 2 ^ (n % 32)) end,
        mod = math.fmod,
    }
end
---------------------------------------------------------------------------
format, gsub, strfind, strmatch, strsub, strlen, strlower, strupper, strrep, strbyte, strchar =
    string.format, string.gsub, string.find, string.match, string.sub, string.len, string.lower, string.upper,
    string.rep, string.byte, string.char
gmatch = string.gmatch
tinsert, tremove, sort, tconcat = table.insert, table.remove, table.sort, table.concat
floor, ceil, abs, max, min, sqrt, random = math.floor, math.ceil, math.abs, math.max, math.min, math.sqrt, math.random
mod = math.fmod
getn = function(t) return #t end
function strtrim(s, chars)
    chars = chars and ("[" .. chars:gsub("%p", "%%%0") .. "]") or "%s"
    return (tostring(s or ""):gsub("^" .. chars .. "+", ""):gsub(chars .. "+$", ""))
end
function strsplit(sep, s, limit)
    local out, start, n = {}, 1, 0
    s = tostring(s or "")
    while true do
        n = n + 1
        if limit and n >= limit then out[#out + 1] = s:sub(start) break end
        local i, j = s:find(sep, start, true)
        if not i then out[#out + 1] = s:sub(start) break end
        out[#out + 1] = s:sub(start, i - 1)
        start = j + 1
    end
    return unpack(out)
end
function strjoin(sep, ...) return table.concat({ ... }, sep) end
function strconcat(...) return table.concat({ ... }) end
function wipe(t) for k in pairs(t) do t[k] = nil end return t end
table.wipe = wipe
function tContains(t, v) for _, x in pairs(t) do if x == v then return true end end return false end
function tIndexOf(t, v) for i, x in ipairs(t) do if x == v then return i end end end
function CopyTable(t) local c = {} for k, v in pairs(t) do c[k] = type(v) == "table" and CopyTable(v) or v end return c end
function Mixin(o, ...) for _, m in ipairs({ ... }) do for k, v in pairs(m) do o[k] = v end end return o end
function CreateFromMixins(...) return Mixin({}, ...) end
function securecall(fn, ...) if type(fn) == "string" then fn = _G[fn] end return fn(...) end
function issecurevariable() return true, nil end
function issecure() return true end
function hooksecurefunc(tbl, name, hook)
    if type(tbl) == "string" then tbl, name, hook = _G, tbl, name end
    local orig = tbl[name]
    if type(orig) ~= "function" then WDS.missing("hooksecurefunc", tostring(name)) return end
    tbl[name] = function(...)
        local r = { orig(...) }
        hook(...)
        return unpack(r)
    end
end
function debugprofilestop() return WDS_Now * 1000 end
function debugstack() return "" end
function geterrorhandler() return function(e) WDS.error("erreur", tostring(e)) end end
function seterrorhandler() end
function GetTime() return WDS_Now end
function GetServerTime() return WDS.clock() end
function GetFramerate() return 60 end
function GetTimePreciseSec() return WDS_Now end
function date(...) return os.date(...) end
function time(...) return os.time(...) end

---------------------------------------------------------------------------
-- Constantes
---------------------------------------------------------------------------
WOW_PROJECT_MAINLINE, WOW_PROJECT_CLASSIC, WOW_PROJECT_BURNING_CRUSADE_CLASSIC = 1, 2, 5
WOW_PROJECT_WRATH_CLASSIC, WOW_PROJECT_CATACLYSM_CLASSIC, WOW_PROJECT_MISTS_CLASSIC = 11, 14, 19
WOW_PROJECT_ID = P.projectId or 1
LE_EXPANSION_LEVEL_CURRENT = P.expansion or 0
NUM_BAG_SLOTS, NUM_BANKBAGSLOTS = 4, RETAIL and 0 or (CLASSIC and 6 or 7)
NUM_TOTAL_EQUIPPED_BAG_SLOTS = RETAIL and 5 or 4
REAGENTBANK_CONTAINER, BANK_CONTAINER, BACKPACK_CONTAINER = -3, -1, 0
BOOKTYPE_SPELL, BOOKTYPE_PET = "spell", "pet"
MAX_TALENT_TIERS, NUM_TALENT_COLUMNS = MISTS and 6 or 7, MISTS and 3 or 4
NUM_CHAT_WINDOWS = 10
STANDARD_TEXT_FONT, UNIT_NAME_FONT, DAMAGE_TEXT_FONT = "Fonts\\FRIZQT__.TTF", "Fonts\\FRIZQT__.TTF", "Fonts\\FRIZQT__.TTF"
UNKNOWNOBJECT = "Inconnu"
CR_VERSATILITY_DAMAGE_DONE = 29
UIDROPDOWNMENU_MENU_LEVEL = 1
SOUNDKIT = setmetatable({}, { __index = function() return 0 end })
UISpecialFrames = {}
CLASS_ICON_TCOORDS = setmetatable({}, { __index = function() return { 0, 1, 0, 1 } end })
RAID_CLASS_COLORS = {}
local CLASS_COLORS = { WARRIOR = "c69b6d", PALADIN = "f48cba", HUNTER = "aad372", ROGUE = "fff468", PRIEST = "ffffff",
    DEATHKNIGHT = "c41e3a", SHAMAN = "0070dd", MAGE = "3fc7eb", WARLOCK = "8788ee", MONK = "00ff98", DRUID = "ff7c0a",
    DEMONHUNTER = "a330c9", EVOKER = "33937f" }
for k, hex in pairs(CLASS_COLORS) do
    local r, g, b = tonumber(hex:sub(1, 2), 16) / 255, tonumber(hex:sub(3, 4), 16) / 255, tonumber(hex:sub(5, 6), 16) / 255
    RAID_CLASS_COLORS[k] = { r = r, g = g, b = b, colorStr = "ff" .. hex,
        GenerateHexColor = function() return "ff" .. hex end,
        WrapTextInColorCode = function(_, t) return "|cff" .. hex .. t .. "|r" end }
end
ITEM_QUALITY_COLORS = {}
local QHEX = { [0] = "9d9d9d", "ffffff", "1eff00", "0070dd", "a335ee", "ff8000", "e6cc80", "00ccff", "00ccff" }
for q, hex in pairs(QHEX) do ITEM_QUALITY_COLORS[q] = { r = 1, g = 1, b = 1, hex = "|cff" .. hex, color = { GenerateHexColor = function() return "ff" .. hex end } } end
ChatTypeInfo = setmetatable({}, { __index = function() return { r = 1, g = 1, b = 1, id = 1 } end })
Enum = {
    ItemQuality = { Poor = 0, Common = 1, Uncommon = 2, Rare = 3, Epic = 4, Legendary = 5, Artifact = 6, Heirloom = 7, WoWToken = 8 },
    PowerType = { Mana = 0, Rage = 1, Focus = 2, Energy = 3, RunicPower = 6, Insanity = 13, Maelstrom = 11 },
    BagIndex = { Backpack = 0, Bag_1 = 1, Bag_2 = 2, Bag_3 = 3, Bag_4 = 4, ReagentBag = 5, Bank = -1, Reagentbank = -3,
                 AccountBankTab_1 = 12, AccountBankTab_2 = 13, AccountBankTab_3 = 14, AccountBankTab_4 = 15, AccountBankTab_5 = 16 },
    BankType = { Character = 0, Guild = 1, Account = 2 },
    UIMapType = { Cosmic = 0, World = 1, Continent = 2, Zone = 3, Dungeon = 4, Micro = 5, Orphan = 6 },
    QuestTag = {}, QuestFrequency = { Default = 0, Daily = 1, Weekly = 2 },
    TooltipDataType = { Item = 0, Spell = 1, Unit = 2 },
    WeeklyRewardChestThresholdType = { Activities = 1, RankedPvP = 2, Raid = 3, World = 6 },
}
if RETAIL or MISTS then
    Enum.ItemClass = { Consumable = 0, Container = 1, Weapon = 2, Gem = 3, Armor = 4, Reagent = 5, Projectile = 6,
                       Tradegoods = 7, Recipe = 9, Questitem = 12, Miscellaneous = 15 }
end

---------------------------------------------------------------------------
-- Polices, fenêtres de base du jeu
---------------------------------------------------------------------------
local fontObjects = {}
function CreateFont(name)
    local f = { _font = { "Fonts\\FRIZQT__.TTF", 12, "" }, _name = name }
    function f:SetFont(path, size, flags) self._font = { path, size, flags or "" } end
    function f:GetFont() return self._font[1], self._font[2], self._font[3] end
    function f:SetTextColor(r, g, b) self._color = { r, g, b } end
    function f:SetFontObject(o) if type(o) == "table" and o._font then self._font = { o._font[1], o._font[2], o._font[3] } end end
    function f:SetShadowColor() end
    function f:SetShadowOffset() end
    function f:SetJustifyH() end
    function f:GetName() return self._name end
    if name then _G[name] = f end
    fontObjects[#fontObjects + 1] = f
    return f
end
for name, spec in pairs({ GameFontNormal = { 12, 1, 0.82, 0 }, GameFontNormalSmall = { 10, 1, 0.82, 0 },
    GameFontNormalLarge = { 16, 1, 0.82, 0 }, GameFontHighlight = { 12, 1, 1, 1 }, GameFontHighlightSmall = { 10, 1, 1, 1 },
    GameFontHighlightLarge = { 16, 1, 1, 1 }, GameFontDisable = { 12, 0.5, 0.5, 0.5 }, GameFontDisableSmall = { 10, 0.5, 0.5, 0.5 },
    GameFontGreen = { 12, 0.1, 1, 0.1 }, GameFontRed = { 12, 1, 0.1, 0.1 }, GameFontWhite = { 12, 1, 1, 1 },
    GameFontNormalHuge = { 20, 1, 0.82, 0 }, NumberFontNormal = { 12, 1, 1, 1 }, NumberFontNormalSmall = { 10, 1, 1, 1 },
    ChatFontNormal = { 13, 1, 1, 1 }, SystemFont_Small = { 10, 1, 1, 1 }, GameFontHighlightMedium = { 14, 1, 1, 1 },
    GameFontNormalMed3 = { 14, 1, 0.82, 0 }, QuestFont = { 13, 0.2, 0.1, 0 }, Game15Font = { 15, 1, 1, 1 },
    GameFontBlack = { 12, 0, 0, 0 }, GameFontNormalLeft = { 12, 1, 0.82, 0 }, GameFontHighlightLeft = { 12, 1, 1, 1 },
    GameFontNormalOutline = { 12, 1, 0.82, 0 }, SubZoneTextFont = { 22, 1, 0.82, 0 } }) do
    local f = CreateFont(name)
    f._font = { "Fonts\\FRIZQT__.TTF", spec[1], "" }
    f._color = { spec[2], spec[3], spec[4] }
end

UIParent = CreateFrame("Frame", "UIParent")
UIParent._w, UIParent._h = WDS_W, WDS_H
WorldFrame = CreateFrame("Frame", "WorldFrame")
WorldFrame._w, WorldFrame._h = WDS_W, WDS_H

MinimapCluster = CreateFrame("Frame", "MinimapCluster", UIParent)
MinimapCluster:SetSize(192, 192)
MinimapCluster:SetPoint("TOPRIGHT", UIParent, "TOPRIGHT", -8, -8)
Minimap = CreateFrame("Minimap", "Minimap", MinimapCluster)
Minimap:SetSize(140, 140)
Minimap:SetPoint("CENTER", MinimapCluster, "CENTER", 0, -8)
function Minimap:GetZoom() return 0 end
function Minimap:SetZoom() end
function Minimap:GetZoomLevels() return 6 end
function GetMinimapShape() return "ROUND" end
function GetMinimapZoneText() return P.zone and P.zone.subzone or "" end
if RETAIL then
    AddonCompartmentFrame = CreateFrame("Button", "AddonCompartmentFrame", MinimapCluster)
    AddonCompartmentFrame:SetSize(18, 18)
    AddonCompartmentFrame:SetPoint("TOPRIGHT", MinimapCluster, "TOPRIGHT", -2, -2)
    AddonCompartmentFrame.registeredAddons = {}
    function AddonCompartmentFrame:RegisterAddon(info) self.registeredAddons[#self.registeredAddons + 1] = info end
end

DEFAULT_CHAT_FRAME = CreateFrame("ScrollingMessageFrame", "ChatFrame1", UIParent)
DEFAULT_CHAT_FRAME:Hide()                          -- la discussion est la grande fenêtre du bac à sable
SELECTED_CHAT_FRAME = DEFAULT_CHAT_FRAME
for i = 2, NUM_CHAT_WINDOWS do local f = CreateFrame("ScrollingMessageFrame", "ChatFrame" .. i, UIParent) f:Hide() end
UIErrorsFrame = CreateFrame("ScrollingMessageFrame", "UIErrorsFrame", UIParent)
UIErrorsFrame:Hide()
RaidWarningFrame = CreateFrame("ScrollingMessageFrame", "RaidWarningFrame", UIParent)
RaidWarningFrame:Hide()
function print(...)                                -- comme en jeu : print écrit dans la fenêtre de discussion
    local parts = {}
    for i = 1, select("#", ...) do parts[#parts + 1] = tostring((select(i, ...))) end
    WDS.chat(table.concat(parts, " "), 1, 1, 1, "print")
end
function RaidNotice_AddMessage(_, text) WDS.chat(tostring(text or ""), 1, 0.3, 0.1, "raid") end
GameTooltip = CreateFrame("GameTooltip", "GameTooltip", UIParent)
GameTooltip:SetFrameStrata("TOOLTIP")
GameTooltip:Hide()
ItemRefTooltip = CreateFrame("GameTooltip", "ItemRefTooltip", UIParent)
ItemRefTooltip:Hide()
WorldMapFrame = CreateFrame("Frame", "WorldMapFrame", UIParent)
WorldMapFrame:Hide()
WorldMapFrame.ScrollContainer = CreateFrame("ScrollFrame", nil, WorldMapFrame)
WorldMapFrame.ScrollContainer.Child = CreateFrame("Frame", nil, WorldMapFrame.ScrollContainer)
WorldMapFrame.ScrollContainer.Child:SetSize(1002, 668)
function WorldMapFrame.ScrollContainer:GetNormalizedCursorPosition() return 0.5, 0.5 end
function WorldMapFrame.ScrollContainer:GetCanvasScale() return 1 end
function WorldMapFrame:OnMapChanged() end
function WorldMapFrame:GetCanvasContainer() return self.ScrollContainer end
function WorldMapFrame:GetCanvas() return self.ScrollContainer.Child end
function WorldMapFrame:GetMapID() return P.zone and P.zone.mapId end
GossipFrame = CreateFrame("Frame", "GossipFrame", UIParent)
GossipFrame:Hide()
function UIDropDownMenu_CreateInfo() return {} end
function UIDropDownMenu_AddButton(info) end
function UIDropDownMenu_Initialize() end
function ToggleDropDownMenu() end
function CloseDropDownMenus() end
function ChatFrame_AddMessageEventFilter() end
function ChatFrame_RemoveMessageEventFilter() end
function ChatFrame_SendTell(name) WDS.chat("(murmure à " .. tostring(name) .. ")", 1, 0.5, 1, "system") end
function ChatFrame_OpenChat(text) WDS.openChat(tostring(text or "")) end
function UnitPopup_ShowMenu() end
function MoneyInputFrame_SetCopper() end
function PlaySound() return true, 0 end
function PlaySoundFile() return true, 0 end
function StopSound() end
function ReloadUI() WDS.reload() end
function InCombatLockdown() return WDS_InCombat and true or false end
function IsControlKeyDown() return WDS.mods("ctrl") end
function IsShiftKeyDown() return WDS.mods("shift") end
function IsAltKeyDown() return WDS.mods("alt") end
function IsModifierKeyDown() return IsControlKeyDown() or IsShiftKeyDown() or IsAltKeyDown() end
function GetCursorPosition() return WDS.cursor() end
function GetScreenWidth() return WDS_W end
function GetScreenHeight() return WDS_H end
local cvars = { autoLootDefault = "1", Sound_EnableAllSound = "1", portal = "EU", textLocale = "frFR" }
function GetCVar(k) return cvars[k] end
function SetCVar(k, v) cvars[k] = v and tostring(v) end
function GetCVarBool(k) return cvars[k] == "1" end
C_CVar = { GetCVar = GetCVar, SetCVar = SetCVar, GetCVarBool = GetCVarBool }
function CreateColor(r, g, b, a)
    local c = { r = r, g = g, b = b, a = a or 1 }
    function c:GetRGB() return self.r, self.g, self.b end
    function c:GetRGBA() return self.r, self.g, self.b, self.a end
    function c:GenerateHexColor() return string.format("ff%02x%02x%02x", self.r * 255, self.g * 255, self.b * 255) end
    function c:WrapTextInColorCode(t) return "|c" .. self:GenerateHexColor() .. t .. "|r" end
    return c
end
function WrapTextInColorCode(t, hex) return "|c" .. hex .. t .. "|r" end
function CreateVector2D(x, y)
    local v = { x = x, y = y }
    function v:GetXY() return self.x, self.y end
    return v
end
UiMapPoint = { CreateFromCoordinates = function(mapID, x, y) return { uiMapID = mapID, position = CreateVector2D(x, y) } end,
               CreateFromVector2D = function(mapID, pos) return { uiMapID = mapID, position = pos } end }

---------------------------------------------------------------------------
-- Version, royaume, langue
---------------------------------------------------------------------------
function GetBuildInfo() return P.build or "12.0.7", tostring(P.buildNum or 60000), "Dec 1 2026", P.interface or 120007 end
function GetLocale() return (WDS_P and WDS_P.locale) or "frFR" end   -- client français sauf profil « locale »
function GetRealmName() return P.player.realm end
function GetNormalizedRealmName() return (P.player.realm:gsub("[%s%-']", "")) end
function GetCurrentRegion() return 3 end
function GetCurrentRegionName() return "EU" end
function IsTrialAccount() return false end
function IsLoggedIn() return WDS_LoggedIn and true or false end
function IsPublicBuild() return true end
function IsTestBuild() return false end

---------------------------------------------------------------------------
-- Unités
---------------------------------------------------------------------------
local me = P.player
local function unitData(u)
    u = tostring(u or ""):lower()
    if u == "player" or u == me.name:lower() then return me end
    if u == "target" or u == "softenemy" then return WDS_Target end
    if u == "mouseover" then return nil end
    return nil
end
function UnitExists(u) return unitData(u) ~= nil end
function UnitIsUnit(a, b) local x, y = unitData(a), unitData(b) return x ~= nil and x == y end
function UnitIsPlayer(u) local d = unitData(u) return d ~= nil and d.isPlayer ~= false end
function UnitName(u) local d = unitData(u) if d then return d.name, nil end return nil end
function UnitFullName(u) local d = unitData(u) if d then return d.name, d.realm end end
function UnitNameUnmodified(u) return UnitName(u) end
function UnitPVPName(u) local d = unitData(u) return d and d.name end
function UnitGUID(u) local d = unitData(u) return d and d.guid end
function UnitClass(u) local d = unitData(u) if d and d.class then return d.className, d.class, d.classId end end
function UnitClassBase(u) local d = unitData(u) if d then return d.class, d.classId end end
function UnitRace(u) local d = unitData(u) if d and d.race then return d.raceName, d.race, d.raceId end end
function UnitSex(u) local d = unitData(u) return d and (d.sex or 2) end
function UnitLevel(u) local d = unitData(u) return d and d.level or 0 end
function UnitEffectiveLevel(u) return UnitLevel(u) end
function UnitFactionGroup(u) local d = unitData(u) if d and d.faction then return d.faction, d.faction == "Alliance" and "Alliance" or "Horde" end end
function UnitHealth(u) local d = unitData(u) return d and (d.health or 1) or 0 end
function UnitHealthMax(u) local d = unitData(u) return d and (d.healthMax or 1) or 0 end
function UnitPower(u, t) local d = unitData(u) return d and (d.power or 0) or 0 end
function UnitPowerMax(u, t) local d = unitData(u) return d and (d.powerMax or 0) or 0 end
function UnitPowerType(u) local d = unitData(u) return d and (d.powerType or 0) or 0, d and d.powerToken or "MANA" end
function UnitXP() return me.xp or 0 end
function UnitXPMax() return me.xpMax or 1 end
function GetXPExhaustion() return me.rested end
function GetRestState() return me.rested and 1 or 2 end
function IsXPUserDisabled() return false end
function UnitIsDead(u) local d = unitData(u) return d ~= nil and (d.health or 1) <= 0 end
UnitIsDeadOrGhost, UnitIsCorpse = UnitIsDead, UnitIsDead
function UnitIsGhost() return false end
function UnitAffectingCombat(u) return (u == "player" and WDS_InCombat) and true or false end
function UnitCanAttack(a, b) local d = unitData(b) return d ~= nil and d.hostile == true end
function UnitIsEnemy(a, b) return UnitCanAttack(a, b) end
function UnitIsFriend(a, b) return not UnitCanAttack(a, b) end
function UnitReaction(a, b) local d = unitData(b) return d and (d.hostile and 2 or 5) end
function UnitClassification(u) local d = unitData(u) return d and (d.classification or "normal") end
function UnitCreatureType(u) local d = unitData(u) return d and d.creatureType end
function UnitCreatureFamily(u) local d = unitData(u) return d and d.family end
function UnitStat(u, i) local s = (me.stats or {})[i] or 0 return s, s, 0, 0 end
function UnitArmor() return me.armor or 0, me.armor or 0, me.armor or 0, 0, 0 end
function UnitAttackPower() return me.attackPower or 0, 0, 0 end
function UnitAura() return nil end
function UnitBuff() return nil end
function UnitDebuff() return nil end
function UnitCastingInfo() return nil end
function UnitChannelInfo() return nil end
function UnitThreatSituation() return nil end
function UnitDetailedThreatSituation() return nil end
function UnitGroupRolesAssigned() return "NONE" end
function UnitOnTaxi() return false end
function UnitInVehicle() return false end
function UnitIsAFK() return false end
function UnitIsConnected(u) return UnitExists(u) end
function UnitInParty(u) return u == "player" end
function UnitInRaid() return nil end
function GetUnitSpeed() return 0, 7, 7, 4.72 end
function GetPlayerFacing() return 0 end
function GetPlayerInfoByGUID(guid)
    if guid == me.guid then return me.className, me.class, me.raceName, me.race, me.sex, me.name, me.realm end
end
function IsInGroup() return false end
function IsInRaid() return false end
function IsInInstance() return false, "none" end
function IsIndoors() return false end
function IsResting() return true end
function GetNumGroupMembers() return 0 end
function GetNumSubgroupMembers() return 0 end
function GetGuildInfo() if me.guild then return me.guild, "Membre", 3 end end
function IsInGuild() return me.guild ~= nil end
function InviteUnit() end
function GetMoney() return me.money or 0 end
function GetAverageItemLevel() return me.ilvl or 0, me.ilvl or 0, me.ilvl or 0 end
function GetCritChance() return me.crit or 0 end
function GetSpellCritChance() return me.crit or 0 end
function GetRangedCritChance() return me.crit or 0 end
function GetHaste() return me.haste or 0 end
function GetMasteryEffect() return me.mastery or 0, 1 end
function GetVersatilityBonus() return me.versatility or 0 end
function GetCombatRatingBonus() return me.versatility or 0 end
function GetDodgeChance() return 5 end
function GetParryChance() return 5 end
function GetBlockChance() return 0 end
function RequestTimePlayed() C_Timer.After(0.2, function() WDS_FireEvent("TIME_PLAYED_MSG", me.played or 3600, me.playedLevel or 600) end) end

---------------------------------------------------------------------------
-- Zone et carte
---------------------------------------------------------------------------
local Z = P.zone or { mapId = 84, name = "Hurlevent", subzone = "", x = 0.5, y = 0.5 }
function GetZoneText() return Z.name end
function GetRealZoneText() return Z.name end
function GetSubZoneText() return Z.subzone or "" end
C_Map = {}
function C_Map.GetBestMapForUnit(u) if u == "player" then return Z.mapId end end
function C_Map.GetPlayerMapPosition(mapID, u) if mapID == Z.mapId then return CreateVector2D(Z.x, Z.y) end return nil end
function C_Map.GetMapInfo(id)
    if id == Z.mapId then return { mapID = id, name = Z.name, mapType = 3, parentMapID = Z.parent or 0 } end
    local m = (P.maps or {})[id]
    if m then return { mapID = id, name = m.name, mapType = m.mapType or 3, parentMapID = m.parent or 0 } end
end
function C_Map.GetMapInfoAtPosition(id) return C_Map.GetMapInfo(id) end
function C_Map.GetWorldPosFromMapPos(id, pos) return 0, CreateVector2D(pos.x * 1000, pos.y * 1000) end
function C_Map.GetMapPosFromWorldPos(cont, pos, id) return id or Z.mapId, CreateVector2D(pos.x / 1000, pos.y / 1000) end
function C_Map.GetMapChildrenInfo() return {} end
function C_Map.GetMapGroupID() return nil end
local waypoint
function C_Map.SetUserWaypoint(p) waypoint = p WDS.event("SET_USER_WAYPOINT") end
function C_Map.ClearUserWaypoint() waypoint = nil end
function C_Map.HasUserWaypoint() return waypoint ~= nil end
function C_Map.GetUserWaypoint() return waypoint end
function C_Map.CanSetUserWaypointOnMap() return true end
if MODERN or CLASSIC then
    C_SuperTrack = { SetSuperTrackedUserWaypoint = function() end, GetSuperTrackedQuestID = function() return 0 end,
                     SetSuperTrackedQuestID = function() end, IsSuperTrackingUserWaypoint = function() return waypoint ~= nil end }
end

---------------------------------------------------------------------------
-- Objets, équipement, sacs
---------------------------------------------------------------------------
local ITEMS = P.items or {}
local QCOLOR = { [0] = "ff9d9d9d", "ffffffff", "ff1eff00", "ff0070dd", "ffa335ee", "ffff8000", "ffe6cc80", "ff00ccff", "ff00ccff" }
local function itemId(x)
    if type(x) == "number" then return x end
    if type(x) == "string" then return tonumber(x:match("item:(%d+)") or x) end
end
local function item(x) local id = itemId(x) return id, id and ITEMS[id] end
function WDS_ItemName(id) local it = ITEMS[itemId(id) or 0] return it and it.name end
local function link(id)
    local it = ITEMS[id]
    if not it then return nil end
    return "|c" .. (QCOLOR[it.quality or 1] or "ffffffff") .. "|Hitem:" .. id .. "::::::::" .. (me.level or 1) .. ":::::|h[" .. it.name .. "]|h|r"
end
function GetItemInfo(x)
    local id, it = item(x)
    if not it then return nil end
    return it.name, link(id), it.quality or 1, it.ilvl or 1, it.reqLevel or 1, it.className or "", it.subclassName or "",
        it.stack or 1, it.equipLoc or "", it.icon or 134400, it.sellPrice or 0, it.classId or 15, it.subclassId or 0,
        it.bind or 0, P.expansion or 0, nil, false
end
function GetItemInfoInstant(x)
    local id, it = item(x)
    if not it then return nil end
    return id, it.className or "", it.subclassName or "", it.equipLoc or "", it.icon or 134400, it.classId or 15, it.subclassId or 0
end
function GetItemIcon(x) local _, it = item(x) return it and it.icon end
function GetItemQualityColor(q) local hex = QCOLOR[q or 1] or "ffffffff" return 1, 1, 1, hex end
function GetDetailedItemLevelInfo(x) local _, it = item(x) return it and it.ilvl end
function GetItemCount(x) local id = itemId(x) local n = 0 for _, bag in pairs(P.bags or {}) do for _, s in pairs(bag.slots or {}) do if s.id == id then n = n + (s.count or 1) end end end return n end
function GetItemSpell() return nil end
function IsEquippableItem(x) local _, it = item(x) return it ~= nil and (it.equipLoc or "") ~= "" end
C_Item = {
    GetItemInfo = GetItemInfo, GetItemInfoInstant = GetItemInfoInstant, GetItemIconByID = GetItemIcon,
    GetItemNameByID = function(x) local _, it = item(x) return it and it.name end,
    GetItemQualityByID = function(x) local _, it = item(x) return it and it.quality end,
    GetDetailedItemLevelInfo = GetDetailedItemLevelInfo, GetItemCount = GetItemCount,
    RequestLoadItemDataByID = function() end, IsItemDataCachedByID = function(x) return select(2, item(x)) ~= nil end,
    GetCurrentItemLevel = function(loc) local id = loc and loc.equipmentSlotIndex and P.equipment[loc.equipmentSlotIndex] return id and ITEMS[id] and ITEMS[id].ilvl end,
    DoesItemExistByID = function(x) return select(2, item(x)) ~= nil end,
    GetItemLink = function(loc) local id = loc and loc.equipmentSlotIndex and P.equipment[loc.equipmentSlotIndex] return id and link(id) end,
}
ItemLocation = { CreateFromEquipmentSlot = function(_, slot) return { equipmentSlotIndex = slot, IsValid = function() return true end } end,
                 CreateFromBagAndSlot = function(_, bag, slot) return { bagID = bag, slotIndex = slot, IsValid = function() return true end } end }
local EQUIP = P.equipment or {}
function GetInventoryItemID(u, slot) if u == "player" then return EQUIP[slot] end end
function GetInventoryItemLink(u, slot) local id = GetInventoryItemID(u, slot) return id and link(id) end
function GetInventoryItemTexture(u, slot) local id = GetInventoryItemID(u, slot) return id and ITEMS[id] and ITEMS[id].icon end
function GetInventoryItemQuality(u, slot) local id = GetInventoryItemID(u, slot) return id and ITEMS[id] and ITEMS[id].quality end
function GetInventoryItemDurability(slot) if EQUIP[slot] then return 100, 100 end end
function GetInventoryItemCount() return 1 end
local SLOTS = { HEADSLOT = 1, NECKSLOT = 2, SHOULDERSLOT = 3, SHIRTSLOT = 4, CHESTSLOT = 5, WAISTSLOT = 6, LEGSSLOT = 7,
    FEETSLOT = 8, WRISTSLOT = 9, HANDSSLOT = 10, FINGER0SLOT = 11, FINGER1SLOT = 12, TRINKET0SLOT = 13, TRINKET1SLOT = 14,
    BACKSLOT = 15, MAINHANDSLOT = 16, SECONDARYHANDSLOT = 17, RANGEDSLOT = 18, TABARDSLOT = 19 }
function GetInventorySlotInfo(name) local id = SLOTS[name] return id, 136525 end

local BAGS = P.bags or {}
local function slotInfo(bag, slot)
    local b = BAGS[bag]
    local s = b and b.slots and b.slots[slot]
    if not s then return nil end
    local it = ITEMS[s.id] or {}
    return { iconFileID = it.icon or 134400, stackCount = s.count or 1, isLocked = false, quality = it.quality or 1,
             isReadable = false, hasLoot = false, hyperlink = link(s.id), isFiltered = false, hasNoValue = (it.sellPrice or 0) == 0,
             itemID = s.id, isBound = (it.bind or 0) == 1 }
end
C_Container = {
    GetContainerNumSlots = function(bag) local b = BAGS[bag] return b and (b.size or 0) or 0 end,
    GetContainerItemInfo = slotInfo,
    GetContainerItemID = function(bag, slot) local i = slotInfo(bag, slot) return i and i.itemID end,
    GetContainerItemLink = function(bag, slot) local i = slotInfo(bag, slot) return i and i.hyperlink end,
    GetContainerNumFreeSlots = function(bag)
        local b = BAGS[bag]
        if not b then return 0, 0 end
        local used = 0 for _ in pairs(b.slots or {}) do used = used + 1 end
        return (b.size or 0) - used, 0
    end,
    GetBagName = function(bag) local b = BAGS[bag] return b and b.name end,
    UseContainerItem = function() end, PickupContainerItem = function() end,
    GetContainerItemCooldown = function() return 0, 0, 0 end,
}
if CLASSIC then                                     -- les clients « Classic » gardent aussi les anciennes fonctions
    GetContainerNumSlots = C_Container.GetContainerNumSlots
    GetContainerNumFreeSlots = C_Container.GetContainerNumFreeSlots
    GetContainerItemLink = C_Container.GetContainerItemLink
    GetContainerItemID = C_Container.GetContainerItemID
    function GetContainerItemInfo(bag, slot)
        local i = slotInfo(bag, slot)
        if not i then return nil end
        return i.iconFileID, i.stackCount, i.isLocked, i.quality, i.isReadable, i.hasLoot, i.hyperlink, i.isFiltered, i.hasNoValue, i.itemID
    end
end
if RETAIL then
    C_Bank = { CanViewBank = function() return WDS_BankOpen and true or false end,
               FetchDepositedMoney = function() return P.warbandMoney or 0 end,
               FetchPurchasedBankTabData = function() return {} end,
               FetchPurchasedBankTabIDs = function() return {} end }
end
function GetGuildBankMoney() return 0 end
function GetCurrentGuildBankTab() return 1 end
function GetNumGuildBankTabs() return 0 end
function GetGuildBankTabInfo() return nil end
function GetGuildBankItemInfo() return nil end
function GetGuildBankItemLink() return nil end

---------------------------------------------------------------------------
-- Quêtes
---------------------------------------------------------------------------
local QUESTS = P.quests or {}
local QUESTS_DONE = P.questsDone or {}
local function quest(i) return QUESTS[i] end
local function questById(id) for i, q in ipairs(QUESTS) do if q.id == id then return q, i end end end
function GetQuestID() return 0 end
function IsQuestFlaggedCompleted(id) return QUESTS_DONE[id] == true end
function GetQuestResetTime() return 3600 * 7 end
function GetQuestLogRewardMoney() return 0 end
function GetQuestLogRewardXP() return 0 end
function GetNumQuestLogRewards() return 0 end
function GetQuestLogRewardInfo() return nil end
if CLASSIC then
    function GetNumQuestLogEntries() return #QUESTS, #QUESTS end
    function GetQuestLogTitle(i)
        local q = quest(i)
        if not q then return nil end
        return q.title, q.level or me.level, nil, false, false, q.complete and 1 or nil, q.frequency or 0, q.id
    end
    function SelectQuestLogEntry(i) WDS_QuestSel = i end
    function GetQuestLogSelection() return WDS_QuestSel or 0 end
    function GetNumQuestLeaderBoards(i) local q = quest(i or WDS_QuestSel) return q and #(q.objectives or {}) or 0 end
    function GetQuestLogLeaderBoard(n, i)
        local q = quest(i or WDS_QuestSel)
        local o = q and q.objectives and q.objectives[n]
        if o then return o.text, o.type or "monster", o.done and true or false end
    end
    function GetQuestLogQuestText(i) local q = quest(i or WDS_QuestSel) return q and q.text or "", q and q.objective or "" end
    function GetQuestIndexForWatch(n) return n <= #QUESTS and n or nil end
    function GetNumQuestWatches() return math.min(5, #QUESTS) end
    function IsQuestWatched() return true end
    function GetQuestLink(id) local q = questById(id) return q and ("|cffffff00|Hquest:" .. id .. ":" .. (q.level or 1) .. "|h[" .. q.title .. "]|h|r") end
    function GetQuestsCompleted() return QUESTS_DONE end
end
C_QuestLog = {
    IsQuestFlaggedCompleted = IsQuestFlaggedCompleted,
    GetMaxNumQuestsCanAccept = function() return RETAIL and 35 or 25 end,
    GetQuestObjectives = function(id)
        local q = questById(id)
        local out = {}
        for _, o in ipairs(q and q.objectives or {}) do
            out[#out + 1] = { text = o.text, type = o.type or "monster", finished = o.done and true or false,
                              numFulfilled = o.have or 0, numRequired = o.need or 1 }
        end
        return out
    end,
    GetTitleForQuestID = function(id) local q = questById(id) return q and q.title end,
    IsComplete = function(id) local q = questById(id) return q and q.complete and true or false end,
    GetQuestsOnMap = function() return {} end,
    GetNextWaypoint = function() return nil end,
}
if MODERN then
    C_QuestLog.GetNumQuestLogEntries = function() return #QUESTS, #QUESTS end
    C_QuestLog.GetInfo = function(i)
        local q = quest(i)
        if not q then return nil end
        return { title = q.title, questID = q.id, level = q.level or me.level, isHeader = false, isHidden = false,
                 isComplete = q.complete and 1 or nil, frequency = q.frequency or 0, isOnMap = true, hasLocalPOI = false,
                 campaignID = q.campaign, isTask = false, startEvent = false, suggestedGroup = 0, overridesSortOrder = false }
    end
    C_QuestLog.GetLogIndexForQuestID = function(id) local _, i = questById(id) return i end
    C_QuestLog.GetQuestIDForQuestWatchIndex = function(n) local q = quest(n) return q and q.id end
    C_QuestLog.GetNumQuestWatches = function() return math.min(5, #QUESTS) end
    C_QuestLog.GetSelectedQuest = function() return WDS_QuestSel end
    C_QuestLog.SetSelectedQuest = function(id) WDS_QuestSel = id end
    C_QuestLog.GetQuestTagInfo = function() return nil end
    C_QuestLog.IsOnQuest = function(id) return questById(id) ~= nil end
    C_QuestLog.GetAllCompletedQuestIDs = function() local out = {} for id in pairs(QUESTS_DONE) do out[#out + 1] = id end return out end
    C_QuestLine = { GetAvailableQuestLines = function() return {} end, RequestQuestLinesForMap = function() end }
    C_SuperTrackedQuest = nil
end
if CLASSIC then C_SuperTrackedQuest = { GetSuperTrackedQuestID = function() return 0 end } end

---------------------------------------------------------------------------
-- Métiers, compétences
---------------------------------------------------------------------------
local PROFS = P.professions or {}
if MODERN then
    function GetProfessions()
        local idx = {}
        for i = 1, 5 do idx[i] = PROFS[i] and i or nil end
        return idx[1], idx[2], idx[3], idx[4], idx[5]
    end
    function GetProfessionInfo(i)
        local p = PROFS[i]
        if p then return p.name, p.icon or 136240, p.rank or 1, p.max or 100, 0, 0, p.skillLine or 0, 0, 0, 0, p.name end
    end
    C_TradeSkillUI = {
        GetBaseProfessionInfo = function() local p = PROFS[WDS_OpenProfession or 1] return p and { professionID = p.skillLine, professionName = p.name, skillLevel = p.rank, maxSkillLevel = p.max } end,
        GetAllRecipeIDs = function() local p = PROFS[WDS_OpenProfession or 1] local out = {} for _, r in ipairs(p and p.recipes or {}) do out[#out + 1] = r.id end return out end,
        GetRecipeInfo = function(id) for _, p in ipairs(PROFS) do for _, r in ipairs(p.recipes or {}) do if r.id == id then return { recipeID = id, name = r.name, learned = r.learned ~= false, icon = r.icon or 134400, categoryID = 0 } end end end end,
        GetRecipeSchematic = function(id) return { recipeID = id, reagentSlotSchematics = {}, outputItemID = nil, quantityMin = 1, quantityMax = 1 } end,
        IsTradeSkillGuild = function() return false end, IsTradeSkillLinked = function() return false end,
        IsTradeSkillReady = function() return true end, GetChildProfessionInfo = function() return nil end,
    }
else
    -- Fenêtre des compétences du jeu : des en-têtes, puis les lignes ; seuls les métiers principaux sont
    -- abandonnables. Ordre du client : Métiers, Compétences secondaires, Compétences d'armes, Armures, Langues.
    local SKILLS = { { "Métiers", true } }
    for _, p in ipairs(PROFS) do SKILLS[#SKILLS + 1] = { p.name, false, p.rank or 1, p.max or 300, true } end
    local cap = (PROFS[1] and PROFS[1].max) or 300
    SKILLS[#SKILLS + 1] = { "Compétences secondaires", true }
    SKILLS[#SKILLS + 1] = { "Cuisine", false, cap, cap, false }
    SKILLS[#SKILLS + 1] = { "Secourisme", false, cap, cap, false }
    SKILLS[#SKILLS + 1] = { "Compétences d'armes", true }
    SKILLS[#SKILLS + 1] = { "Défense", false, P.player.level * 5, P.player.level * 5, false }
    SKILLS[#SKILLS + 1] = { "Mains nues", false, P.player.level * 5, P.player.level * 5, false }
    SKILLS[#SKILLS + 1] = { "Langues", true }
    SKILLS[#SKILLS + 1] = { P.player.faction == "Horde" and "Orc" or "Commun", false, 300, 300, false }
    function GetNumSkillLines() return #SKILLS end
    function GetSkillLineInfo(i)
        local s = SKILLS[i]
        if not s then return nil end
        if s[2] then return s[1], true, true, 0, 0, 0, 0, false, 0, 0, 0, 0, "" end
        return s[1], false, false, s[3], 0, 0, s[4], s[5], 0, 0, 0, 0, ""
    end
    local function openRecipes() local p = PROFS[WDS_OpenProfession or 1] return p and p.recipes or {} end
    function GetTradeSkillLine() local p = PROFS[WDS_OpenProfession or 1] if p then return p.name, p.rank, p.max end return "UNKNOWN", 0, 0 end
    function GetNumTradeSkills() return #openRecipes() end
    function GetTradeSkillInfo(i) local r = openRecipes()[i] if r then return r.name, "optimal", r.count or 0, false end end
    function GetTradeSkillItemLink(i) local r = openRecipes()[i] return r and r.item and link(r.item) end
    function GetTradeSkillRecipeLink(i) local r = openRecipes()[i] return r and ("|cffffd000|Henchant:" .. (r.id or 0) .. "|h[" .. r.name .. "]|h|r") end
    function GetTradeSkillNumReagents(i) local r = openRecipes()[i] return r and #(r.reagents or {}) or 0 end
    function GetTradeSkillReagentInfo(i, n) local g = (openRecipes()[i] or {}).reagents and openRecipes()[i].reagents[n] if g then local it = ITEMS[g.id] or {} return it.name, it.icon, g.count or 1, GetItemCount(g.id) end end
    function GetTradeSkillReagentItemLink(i, n) local g = (openRecipes()[i] or {}).reagents and openRecipes()[i].reagents[n] return g and link(g.id) end
    function GetCraftDisplaySkillLine() return nil end
    function GetCraftSkillLine() return nil end
    function GetNumCrafts() return 0 end
    function GetCraftInfo() return nil end
    function GetCraftItemLink() return nil end
    function GetCraftRecipeLink() return nil end
    function GetCraftNumReagents() return 0 end
    function GetCraftReagentInfo() return nil end
    function GetCraftReagentItemLink() return nil end
end

---------------------------------------------------------------------------
-- Grimoire et talents
---------------------------------------------------------------------------
local SPELLS = P.spells or {}                       -- { {tab = "Général", id = 6603, name = "Attaque", icon = 135641}, ... }
local TABS = {}
for _, s in ipairs(SPELLS) do
    local t = TABS[#TABS]
    if not t or t.name ~= s.tab then t = { name = s.tab, icon = s.tabIcon or 136243, first = 0, spells = {} } TABS[#TABS + 1] = t end
    t.spells[#t.spells + 1] = s
end
local offset = 0
for _, t in ipairs(TABS) do t.offset = offset offset = offset + #t.spells end
local function spellAt(i) return SPELLS[i] end
local function spellById(id) for _, s in ipairs(SPELLS) do if s.id == id then return s end end end
local function spellName(id) local s = spellById(id) return s and s.name or ((P.spellNames or {})[id]) end
if RETAIL then
    C_Spell = {
        GetSpellInfo = function(id) local n = spellName(id) if n then local s = spellById(id) or {} return { name = n, spellID = id, iconID = s.icon or 134400, castTime = 0, minRange = 0, maxRange = 0, originalIconID = s.icon or 134400 } end end,
        GetSpellName = spellName,
        GetSpellTexture = function(id) local s = spellById(id) return s and s.icon end,
        GetSpellDescription = function(id) local s = spellById(id) return s and s.desc or "" end,
        GetSpellCooldown = function() return { startTime = 0, duration = 0, isEnabled = true, modRate = 1 } end,
        IsSpellPassive = function() return false end,
        DoesSpellExist = function(id) return spellName(id) ~= nil end,
    }
    C_SpellBook = {
        GetNumSpellBookSkillLines = function() return #TABS end,
        GetSpellBookSkillLineInfo = function(i) local t = TABS[i] if t then return { name = t.name, iconID = t.icon, itemIndexOffset = t.offset, numSpellBookItems = #t.spells, isGuild = false, shouldHide = false } end end,
        GetSpellBookItemInfo = function(i) local s = spellAt(i) if s then return { itemType = 1, spellID = s.id, actionID = s.id, name = s.name, iconID = s.icon or 134400, isPassive = s.passive and true or false, isOffSpec = false } end end,
        GetSpellBookItemName = function(i) local s = spellAt(i) return s and s.name, "" end,
        GetSpellBookItemTexture = function(i) local s = spellAt(i) return s and s.icon end,
    }
    Enum.SpellBookSpellBank = { Player = 0, Pet = 1 }
    Enum.SpellBookItemType = { None = 0, Spell = 1, FutureSpell = 2, PetAction = 3, Flyout = 4 }
else
    function GetSpellInfo(id)
        if type(id) == "string" then for _, s in ipairs(SPELLS) do if s.name == id then id = s.id break end end end
        local n = spellName(id)
        if n then local s = spellById(id) or {} return n, nil, s.icon or 134400, 0, 0, 0, id end
    end
    function GetSpellTexture(id) local s = spellById(id) return s and s.icon end
    function GetSpellDescription(id) local s = spellById(id) return s and s.desc or "" end
    function GetSpellCooldown() return 0, 0, 1 end
    function GetNumSpellTabs() return #TABS end
    function GetSpellTabInfo(i) local t = TABS[i] if t then return t.name, t.icon, t.offset, #t.spells, false, 0 end end
    function GetSpellBookItemName(i) local s = spellAt(i) return s and s.name, "" end
    function GetSpellBookItemInfo(i) local s = spellAt(i) if s then return "SPELL", s.id end end
    function GetSpellBookItemTexture(i) local s = spellAt(i) return s and s.icon end
    function IsPassiveSpell(i) local s = spellAt(i) return s and s.passive and true or false end
    function GetSpellLink(id) local n = spellName(id) return n and ("|cff71d5ff|Hspell:" .. id .. "|h[" .. n .. "]|h|r") end
    if MISTS then C_Spell = { GetSpellName = spellName } end
end

local TALENTS = P.talents or {}                    -- Classic : { {name, icon, background, talents = { {name, icon, tier, column, rank, maxRank}, ...}}, ... }
if CLASSIC then
    function GetNumTalentTabs() return #TALENTS end
    function GetTalentTabInfo(tab)
        local t = TALENTS[tab]
        if not t then return nil end
        local spent = 0
        for _, x in ipairs(t.talents or {}) do spent = spent + (x.rank or 0) end
        if WOW_PROJECT_ID == WOW_PROJECT_CLASSIC and V ~= "_forever_" then
            return t.name, t.icon, spent, t.background
        end
        return t.id or tab, t.name, t.desc or "", t.icon, spent, t.background
    end
    function GetNumTalents(tab) local t = TALENTS[tab] return t and #(t.talents or {}) or 0 end
    function GetTalentInfo(tab, i)
        local x = TALENTS[tab] and TALENTS[tab].talents and TALENTS[tab].talents[i]
        if x then return x.name, x.icon, x.tier, x.column, x.rank or 0, x.maxRank or 1, false, true end
    end
    function GetTalentPrereqs() return nil end
    function GetActiveTalentGroup() return 1 end
    function GetUnspentTalentPoints() return 0 end
elseif MISTS then
    local rows = P.mopTalents or {}                -- { [tier] = {selectedColumn, {name, icon} x3} }
    function GetTalentInfo(tier, column, group)
        local r = rows[tier]
        local x = r and r[column]
        if x then return x.id or (tier * 3 + column), x.name, x.icon, r.selected == column, true, x.spellId, false, tier, column, r.selected == column end
    end
    function GetActiveSpecGroup() return 1 end
    function GetNumGlyphSockets() return 6 end
    function GetGlyphSocketInfo(i) local g = (P.glyphs or {})[i] if g then return true, g.type or 1, i, g.spellId, g.icon end return true, i <= 3 and 1 or 2, i, nil, nil end
end
if MODERN then
    local spec = me.spec or {}
    C_SpecializationInfo = {
        GetSpecialization = function() return spec.index or 1 end,
        GetSpecializationInfo = function(i) if i == (spec.index or 1) then return spec.id, spec.name, spec.desc or "", spec.icon or 134400, spec.role or "DAMAGER" end end,
        GetSpecializationInfoByID = function(id) if id == spec.id then return spec.id, spec.name, spec.desc or "", spec.icon or 134400, spec.role or "DAMAGER", me.class, me.className end end,
    }
    GetSpecialization = C_SpecializationInfo.GetSpecialization
    GetSpecializationInfo = C_SpecializationInfo.GetSpecializationInfo
    GetSpecializationInfoByID = C_SpecializationInfo.GetSpecializationInfoByID
    function GetSpecializationRole() return spec.role or "DAMAGER" end
    function GetInspectSpecialization() return spec.id end
    function GetActiveSpecGroup() return 1 end
end
if RETAIL then
    C_ClassTalents = { GetActiveConfigID = function() return nil end, GetActiveHeroTalentSpec = function() return nil end }
    C_Traits = { GetConfigInfo = function() return nil end, GetTreeNodes = function() return {} end, GetNodeInfo = function() return nil end,
                 GetEntryInfo = function() return nil end, GetDefinitionInfo = function() return nil end,
                 GetSubTreeInfo = function() return nil end, GenerateImportString = function() return "" end }
end
if V == "_classic_era_" and P.season == "sod" then
    C_Engraving = { IsEngravingEnabled = function() return true end, RefreshRunesList = function() end,
                    GetRuneCategories = function() return {} end, GetRunesForCategory = function() return {} end,
                    GetRuneForEquipmentSlot = function() return nil end }
end

---------------------------------------------------------------------------
-- Monnaies, réputations, hauts faits
---------------------------------------------------------------------------
local CUR = P.currencies or {}
if MODERN then
    C_CurrencyInfo = {
        GetCurrencyListSize = function() return #CUR end,
        GetCurrencyListInfo = function(i) local c = CUR[i] if c then return { name = c.name, isHeader = c.header or false, isHeaderExpanded = true, quantity = c.count or 0, iconFileID = c.icon or 463446, maxQuantity = c.max or 0, currencyID = c.id } end end,
        GetCurrencyListLink = function(i) local c = CUR[i] return c and ("|cffffffff|Hcurrency:" .. (c.id or 0) .. "|h[" .. c.name .. "]|h|r") end,
        ExpandCurrencyList = function() end,
        GetCurrencyInfo = function(id) for _, c in ipairs(CUR) do if c.id == id then return { name = c.name, quantity = c.count or 0, iconFileID = c.icon or 463446, maxQuantity = c.max or 0 } end end end,
    }
end
local REPS = P.reputations or {}
if RETAIL then
    C_Reputation = {
        GetNumFactions = function() return #REPS end,
        GetFactionDataByIndex = function(i) local r = REPS[i] if r then return { factionID = r.id, name = r.name, reaction = r.standing or 5, currentStanding = r.value or 0, currentReactionThreshold = 0, nextReactionThreshold = 21000, isHeader = r.header or false, isCollapsed = false, isWatched = false } end end,
        IsMajorFaction = function() return false end, ExpandFactionHeader = function() end, CollapseFactionHeader = function() end,
    }
    C_MajorFactions = { GetMajorFactionData = function() return nil end }
    C_GossipInfo = { GetFriendshipReputation = function() return { friendshipFactionID = 0 } end }
else
    function GetNumFactions() return #REPS end
    function GetFactionInfo(i)
        local r = REPS[i]
        if r then return r.name, "", r.standing or 5, 0, 21000, r.value or 0, false, false, r.header or false, false, false, false, false, r.id end
    end
    function ExpandFactionHeader() end
    function CollapseFactionHeader() end
end
function GetTotalAchievementPoints() return P.achievementPoints or 0 end
function GetNumCompletedAchievements() return 0, 0 end
function GetLatestCompletedAchievements() return nil end
function GetCategoryList() return {} end
function GetStatisticsCategoryList() return {} end
function GetCategoryInfo() return nil end
function GetCategoryNumAchievements() return 0, 0, 0 end
function GetAchievementInfo() return nil end
function GetStatistic() return "--" end
function GetNumSavedInstances() return 0 end
function GetSavedInstanceInfo() return nil end
function GetSavedInstanceEncounterInfo() return nil end
function GetNumSavedWorldBosses() return 0 end
function GetSavedWorldBossInfo() return nil end
function RequestRaidInfo() C_Timer.After(0.1, function() WDS_FireEvent("UPDATE_INSTANCE_INFO") end) end
C_DateAndTime = { GetSecondsUntilWeeklyReset = function() return 3 * 86400 end, GetCurrentCalendarTime = function() local t = os.date("*t") return { year = t.year, month = t.month, monthDay = t.day, weekday = t.wday, hour = t.hour, minute = t.min } end }

---------------------------------------------------------------------------
-- Collections (Retail surtout) : vides mais présentes là où le jeu les a
---------------------------------------------------------------------------
if RETAIL or MISTS then
    C_MountJournal = { GetMountIDs = function() return P.mountIDs or {} end,
        GetMountInfoByID = function(id) local m = (P.mounts or {})[id] if m then return m.name, m.spellId or 0, m.icon or 132261, false, true, 0, false, false, 0, false, true, id end end,
        GetMountInfoExtraByID = function() return 0, "", "", false, 0 end, GetNumMounts = function() return #(P.mountIDs or {}) end }
    C_PetJournal = { GetNumPets = function() return 0, 0 end, GetPetInfoByIndex = function() return nil end, GetPetStats = function() return nil end,
                     SetSearchFilter = function() end, ClearSearchFilter = function() end }
    C_ToyBox = { GetNumLearnedDisplayedToys = function() return 0 end, GetNumTotalDisplayedToys = function() return 0 end,
                 GetToyFromIndex = function() return nil end, GetToyInfo = function() return nil end }
    function PlayerHasToy() return false end
end
if RETAIL then
    C_Heirloom = { GetHeirloomItemIDs = function() return {} end, GetHeirloomInfo = function() return nil end, PlayerHasHeirloom = function() return false end }
    C_TransmogSets = { GetAllSets = function() return {} end, GetSetPrimaryAppearances = function() return {} end }
    C_TransmogCollection = { GetAppearanceSources = function() return {} end, PlayerHasTransmog = function() return false end }
    C_Transmog = { GetSlotVisualInfo = function() return nil end }
    TransmogUtil = { GetTransmogLocation = function() return {} end }
    C_BarberShop = { GetAvailableCustomizations = function() return {} end }
    C_ChallengeMode = { GetMapTable = function() return {} end, GetMapUIInfo = function() return nil end, GetOverallDungeonScore = function() return 0 end }
    C_MythicPlus = { GetOwnedKeystoneChallengeMapID = function() return nil end, GetOwnedKeystoneLevel = function() return nil end,
                     GetRunHistory = function() return {} end, GetSeasonBestAffixScoreInfoForMap = function() return nil end,
                     RequestMapInfo = function() end, RequestRewards = function() end }
    C_WeeklyRewards = { CanClaimRewards = function() return false end, GetActivities = function() return {} end, HasAvailableRewards = function() return false end }
    C_TooltipInfo = { GetInventoryItem = function(u, slot) local id = GetInventoryItemID(u, slot) if id then return { lines = { { leftText = WDS_ItemName(id) or "" } } } end end }
    TooltipDataProcessor = { AddTooltipPostCall = function() end }
    TooltipUtil = { GetDisplayedItem = function(tt) return tt.GetItem and tt:GetItem() end }
    C_DamageMeter = { ResetAllCombatSessions = function() end }
    C_EncounterTimeline = nil
    C_HousingCatalog = nil
    PlayerUtil = { GetCurrentSpecID = function() return me.spec and me.spec.id end, GetClassColor = function() return RAID_CLASS_COLORS[me.class] end }
end
C_UnitAuras = (RETAIL or MISTS) and { GetAuraDataByIndex = function() return nil end, GetPlayerAuraBySpellID = function() return nil end } or nil
C_PvP = (RETAIL or MISTS) and { GetScoreInfo = function() return nil end } or nil
function GetNumBattlefieldScores() return 0 end
function GetBattlefieldScore() return nil end
function RequestBattlefieldScoreData() end
C_PartyInfo = (RETAIL or MISTS) and { InviteUnit = function() end } or nil
function GetNumLootItems() return 0 end
function GetLootSlotInfo() return nil end
function GetLootSlotLink() return nil end
function GetLootSlotType() return 0 end
function GetLootSourceInfo() return nil end
function GetTitleText() return "" end

---------------------------------------------------------------------------
-- Discussion, addons
---------------------------------------------------------------------------
function SendChatMessage(msg, chatType, lang, target)
    WDS.chat("[" .. (chatType or "SAY") .. "] " .. me.name .. " : " .. tostring(msg), 1, 1, 1, "say")
    if chatType == "WHISPER" and target == me.name then
        C_Timer.After(0, function() WDS_FireEvent("CHAT_MSG_WHISPER", msg, me.name .. "-" .. GetNormalizedRealmName()) end)
    end
end
C_ChatInfo = { SendChatMessage = SendChatMessage, RegisterAddonMessagePrefix = function() return true end,
               SendAddonMessage = function() return true end, IsAddonMessagePrefixRegistered = function() return true end }
ChatFrameUtil = { AddMessageEventFilter = function() end, OpenChat = function(t) WDS.openChat(tostring(t or "")) end }
local ADDONS = WDS_AddOns or {}                    -- rempli par runtime.py : { {name, title, version, loaded, notes}, ... }
local function addonInfo(nameOrIndex)
    if type(nameOrIndex) == "number" then return ADDONS[nameOrIndex] end
    for _, a in ipairs(ADDONS) do if a.name == nameOrIndex then return a end end
end
C_AddOns = {
    GetNumAddOns = function() return #ADDONS end,
    GetAddOnInfo = function(x) local a = addonInfo(x) if a then return a.name, a.title, a.notes or "", true, "", "INSECURE", false end end,
    GetAddOnMetadata = function(x, field) local a = addonInfo(x) return a and a.meta and a.meta[field] end,
    IsAddOnLoaded = function(x) local a = addonInfo(x) return (a and a.loaded) and true or false, (a and a.loaded) and true or false end,
    LoadAddOn = function(x) local a = addonInfo(x) if a then WDS.loadAddon(a.name) return true end return false, "MISSING" end,
    EnableAddOn = function() end, DisableAddOn = function() end,
    GetAddOnEnableState = function(x) return addonInfo(x) and 2 or 0 end,
}
if not RETAIL then
    GetAddOnMetadata = C_AddOns.GetAddOnMetadata
    IsAddOnLoaded = C_AddOns.IsAddOnLoaded
    GetNumAddOns = C_AddOns.GetNumAddOns
    GetAddOnInfo = C_AddOns.GetAddOnInfo
    LoadAddOn = C_AddOns.LoadAddOn
end

---------------------------------------------------------------------------
-- Hôtel des ventes (ouverture simulée : WDS_OpenAuctionHouse)
---------------------------------------------------------------------------
local AUCTIONS = P.auctions or {}                  -- { {id, count, buyout, quality}, ... }
if RETAIL or MISTS then
    C_AuctionHouse = {
        ReplicateItems = function() C_Timer.After(1, function() WDS_FireEvent("REPLICATE_ITEM_LIST_UPDATE") end) end,
        GetNumReplicateItems = function() return #AUCTIONS end,
        GetReplicateItemInfo = function(i)
            local a = AUCTIONS[i + 1]
            if not a then return nil end
            local it = ITEMS[a.id] or { name = "Objet " .. a.id }
            return it.name, it.icon or 134400, a.count or 1, it.quality or 1, true, it.reqLevel or 1, "", 0, 0, a.buyout or 0,
                0, nil, nil, "Vendeur", "Vendeur", 0, a.id, true
        end,
        GetReplicateItemLink = function(i) local a = AUCTIONS[i + 1] return a and link(a.id) end,
        CloseAuctionHouse = function() WDS_CloseAuctionHouse() end,
        SendBrowseQuery = function() end, GetBrowseResults = function() return {} end,
    }
end
if CLASSIC then
    function CanSendAuctionQuery() return true, true end
    function QueryAuctionItems() C_Timer.After(1, function() WDS_FireEvent("AUCTION_ITEM_LIST_UPDATE") end) end
    function GetNumAuctionItems(kind) if kind == "list" then return #AUCTIONS, #AUCTIONS end return 0, 0 end
    function GetAuctionItemInfo(kind, i)
        local a = kind == "list" and AUCTIONS[i]
        if not a then return nil end
        local it = ITEMS[a.id] or { name = "Objet " .. a.id }
        return it.name, it.icon or 134400, a.count or 1, it.quality or 1, true, it.reqLevel or 1, "", 0, 0, a.buyout or 0, 0, false, nil, "Vendeur", nil, 0, a.id, true
    end
    function GetAuctionItemLink(kind, i) local a = kind == "list" and AUCTIONS[i] return a and link(a.id) end
end
function WDS_OpenAuctionHouse()
    local name = (RETAIL or MISTS) and "AuctionHouseFrame" or "AuctionFrame"
    local f = _G[name]
    if not f then
        f = CreateFrame("Frame", name, UIParent, "BackdropTemplate")
        f:SetSize(800, 520)
        f:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
        f:SetBackdropColor(0.06, 0.05, 0.04, 0.95)
        local t = f:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
        t:SetPoint("TOP", f, "TOP", 0, -10)
        t:SetText("Hôtel des ventes (simulé)")
        local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
        close:SetPoint("TOPRIGHT", f, "TOPRIGHT", -4, -4)
        close:SetScript("OnClick", function() WDS_CloseAuctionHouse() end)
        if not (RETAIL or MISTS) then
            BrowseName = CreateFrame("EditBox", "BrowseName", f, "InputBoxTemplate")
            BrowseName:SetSize(160, 20)
            BrowseName:SetPoint("TOPLEFT", f, "TOPLEFT", 20, -40)
            AuctionFrameBrowse_Search = function() QueryAuctionItems(BrowseName:GetText()) end
        end
    end
    f:Show()
    WDS_FireEvent("AUCTION_HOUSE_SHOW")
end
function WDS_CloseAuctionHouse()
    local f = _G["AuctionHouseFrame"] or _G["AuctionFrame"]
    if f then f:Hide() end
    WDS_FireEvent("AUCTION_HOUSE_CLOSED")
end

---------------------------------------------------------------------------
-- Journal de combat (événement simulé : WDS_CombatEvent)
---------------------------------------------------------------------------
local currentCLEU = {}
function CombatLogGetCurrentEventInfo() return unpack(currentCLEU, 1, currentCLEU.n or #currentCLEU) end
function WDS_CombatEvent(...)
    currentCLEU = { n = select("#", ...), ... }
    WDS_FireEvent("COMBAT_LOG_EVENT_UNFILTERED")
end
function LoggingCombat(on) if on ~= nil then WDS_CombatLogging = on and true or false end return WDS_CombatLogging or false end
function LoggingChat(on) if on ~= nil then WDS_ChatLogging = on and true or false end return WDS_ChatLogging or false end
function WDS_SetTarget(t) WDS_Target = t end
