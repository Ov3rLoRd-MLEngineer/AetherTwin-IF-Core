-- Meter.lua : compteur de dégâts et de soins, sans addon tiers.
--
-- * Versions Classic (Era, Hardcore, TBC Anniversary, MoP Classic sans C_DamageMeter) : notre propre compteur, lu
--   dans le journal de combat du jeu (COMBAT_LOG_EVENT_UNFILTERED), groupe et familiers compris.
-- * Versions avec C_DamageMeter (Retail 12.x « Midnight », WoW Forever, MoP Classic 5.5.4) : les addons n'ont plus
--   le droit de lire le journal de combat ; le jeu a son propre compteur. On lit ses chiffres une fois le combat fini
--   (pendant le combat ils sont « secrets ») et on les montre dans la même fenêtre.
-- Chaque combat terminé est gardé (25 derniers) dans HermesAssistantDB.meter pour WoW Assistant et l'agent coach.
--   /ha meter            afficher / cacher la fenêtre
--   /ha meter reset      remettre à zéro
local ADDON_NAME, NS = ...
local T = NS.Theme
local MT = {}
NS.Meter = MT

local MAX_FIGHTS, ROWS = 25, 8
local try, plain = NS.try, NS.Plain
local band = bit and bit.band or bit32 and bit32.band or function(a, b)
    local r, m = 0, 1
    while a > 0 and b > 0 do
        if a % 2 == 1 and b % 2 == 1 then r = r + m end
        a, b, m = math.floor(a / 2), math.floor(b / 2), m * 2
    end
    return r
end

MT.mode = (C_DamageMeter and "blizzard") or "cleu"
MT.view = { kind = "damage", segment = "current" }

local function newSegment()
    return { actors = {}, start = GetTime and GetTime() or 0, duration = 0, zone = try(GetRealZoneText) or "" }
end
MT.current, MT.overall = newSegment(), newSegment()

local function fights()
    local db = NS.AccountDB()
    db.meter = db.meter or { fights = {} }
    return db.meter.fights
end

---------------------------------------------------------------------------
-- Notre compteur (journal de combat, versions Classic)
---------------------------------------------------------------------------
local AFFILIATION_OK = 0x7           -- moi, mon groupe, mon raid
local TYPE_PET, TYPE_GUARDIAN = 0x1000, 0x2000
local petOwner = {}

function MT.RefreshPets()
    wipe(petOwner)
    local function add(unit, owner)
        local guid = plain(try(UnitGUID, unit))
        local name = plain((try(UnitName, owner)))
        if guid and name then petOwner[guid] = name end
    end
    add("pet", "player")
    for i = 1, 4 do add("party" .. i .. "pet", "party" .. i) end
    for i = 1, 40 do add("raid" .. i .. "pet", "raid" .. i) end
end

local function actor(segment, name, guid)
    local a = segment.actors[name]
    if not a then
        a = { name = name, damage = 0, healing = 0 }
        if guid and GetPlayerInfoByGUID then
            local _, classFile = try(GetPlayerInfoByGUID, guid)
            a.classFile = plain(classFile)
        end
        segment.actors[name] = a
    end
    return a
end

local function credit(name, guid, damage, healing)
    for _, seg in ipairs({ MT.current, MT.overall }) do
        local a = actor(seg, name, guid)
        a.damage = a.damage + damage
        a.healing = a.healing + healing
    end
end

-- Un évènement du journal de combat → crédit au joueur (ou au maître du familier). Exposé pour les tests.
function MT.OnCombatEvent(...)
    local _, sub, _, srcGUID, srcName, srcFlags = ...
    if not srcName or not srcFlags or band(srcFlags, AFFILIATION_OK) == 0 then return end
    local damage, healing = 0, 0
    if sub == "SWING_DAMAGE" then
        damage = select(12, ...) or 0
    elseif sub == "SPELL_DAMAGE" or sub == "SPELL_PERIODIC_DAMAGE" or sub == "RANGE_DAMAGE"
        or sub == "DAMAGE_SHIELD" or sub == "DAMAGE_SPLIT" then
        damage = select(15, ...) or 0
    elseif sub == "SPELL_HEAL" or sub == "SPELL_PERIODIC_HEAL" then
        local amount, over = select(15, ...)
        healing = math.max(0, (amount or 0) - (over or 0))
    else
        return
    end
    if damage <= 0 and healing <= 0 then return end
    local name, guid = srcName, srcGUID
    if band(srcFlags, TYPE_PET + TYPE_GUARDIAN) ~= 0 then
        name = petOwner[srcGUID] or (band(srcFlags, 0x1) ~= 0 and plain((try(UnitName, "player")))) or srcName
        guid = nil
    else
        name = (srcName:match("^([^%-]+)")) or srcName
    end
    credit(name, guid, damage, healing)
    MT.dirty = true
end

---------------------------------------------------------------------------
-- Compteur du jeu (C_DamageMeter) : lu hors combat
---------------------------------------------------------------------------
local function enumValue(enumName, field, fallback)
    local e = Enum and Enum[enumName]
    return e and e[field] ~= nil and e[field] or fallback
end

local function readSession(meterType)
    local DM = C_DamageMeter
    local session
    if DM.GetAvailableCombatSessions and DM.GetCombatSessionFromID then
        local list = try(DM.GetAvailableCombatSessions)
        local last = type(list) == "table" and list[#list]
        local id = type(last) == "table" and (last.sessionID or last.combatSessionID or last.id) or last
        if id then session = try(DM.GetCombatSessionFromID, id, meterType) end
    end
    if not session and DM.GetCombatSessionFromType then
        local current = enumValue("DamageMeterSessionType", "Current", 1)
        session = try(DM.GetCombatSessionFromType, current, meterType)
    end
    if type(session) ~= "table" then return nil end
    local out, duration = {}, plain(session.durationSeconds)
    for _, src in ipairs(type(session.combatSources) == "table" and session.combatSources or {}) do
        local name, amount = plain(src.name), plain(src.totalAmount)
        if type(name) == "string" and type(amount) == "number" then
            out[#out + 1] = { name = (name:match("^([^%-]+)")) or name, amount = amount,
                              classFile = plain(src.classFilename), dps = plain(src.amountPerSecond) }
        end
    end
    return out, duration
end

function MT.ReadBlizzard()
    if not C_DamageMeter then return false end
    local seg = newSegment()
    local dmg, duration = readSession(enumValue("DamageMeterType", "DamageDone", 0))
    local heal = readSession(enumValue("DamageMeterType", "HealingDone", 2))
    if not dmg then return false end
    for _, row in ipairs(dmg) do
        local a = actor(seg, row.name)
        a.damage, a.classFile = row.amount, row.classFile or a.classFile
    end
    for _, row in ipairs(heal or {}) do
        local a = actor(seg, row.name)
        a.healing, a.classFile = row.amount, row.classFile or a.classFile
    end
    seg.duration = type(duration) == "number" and duration or 0
    MT.current = seg
    MT.dirty = true
    return true
end

---------------------------------------------------------------------------
-- Fin de combat : résumé gardé pour l'application
---------------------------------------------------------------------------
function MT.Summarize(seg, mode)
    local list = {}
    for _, a in pairs(seg.actors) do list[#list + 1] = a end
    if #list == 0 then return nil end
    table.sort(list, function(a, b) return a.damage > b.damage end)
    local rows, totalD, totalH = {}, 0, 0
    for i, a in ipairs(list) do
        totalD, totalH = totalD + a.damage, totalH + a.healing
        if i <= 10 then rows[#rows + 1] = { name = a.name, class = a.classFile, damage = a.damage, healing = a.healing } end
    end
    local me = plain((try(UnitName, "player")))
    return { t = time(), duration = math.floor((seg.duration or 0) * 10 + 0.5) / 10, zone = seg.zone, mode = mode,
             damage = totalD, healing = totalH, rows = rows, me = me }
end

function MT.EndFight()
    if MT.mode == "blizzard" and MT.ReadBlizzard() then
        for name, a in pairs(MT.current.actors) do          -- le total de la session = somme des combats lus
            local o = actor(MT.overall, name)
            o.damage, o.healing, o.classFile = o.damage + a.damage, o.healing + a.healing, a.classFile or o.classFile
        end
        MT.overall.duration = (MT.overall.duration or 0) + (MT.current.duration or 0)
    end
    if MT.mode == "cleu" then MT.current.duration = (GetTime() - (MT.current.start or GetTime())) end
    MT.overall.duration = (MT.overall.duration or 0) + (MT.mode == "cleu" and MT.current.duration or 0)
    local summary = MT.Summarize(MT.current, MT.mode)
    if summary and (summary.damage > 0 or summary.healing > 0) then
        local list = fights()
        list[#list + 1] = summary
        while #list > MAX_FIGHTS do table.remove(list, 1) end
    end
    MT.dirty = true
end

function MT.Reset()
    MT.current, MT.overall = newSegment(), newSegment()
    if C_DamageMeter and C_DamageMeter.ResetAllCombatSessions then pcall(C_DamageMeter.ResetAllCombatSessions) end
    MT.dirty = true
end

---------------------------------------------------------------------------
-- Fenêtre
---------------------------------------------------------------------------
local win
local function shortNumber(n)
    if n >= 1e6 then return string.format("%.2fM", n / 1e6) end
    if n >= 1e3 then return string.format("%.1fk", n / 1e3) end
    return tostring(math.floor(n))
end

function MT.Refresh()
    if not win or not win:IsShown() then return end
    local seg = MT.view.segment == "overall" and MT.overall or MT.current
    local key = MT.view.kind
    local list = {}
    for _, a in pairs(seg.actors) do if a[key] > 0 then list[#list + 1] = a end end
    table.sort(list, function(a, b) return a[key] > b[key] end)
    local top = list[1] and list[1][key] or 1
    local duration = seg.duration and seg.duration > 0 and seg.duration
        or (MT.mode == "cleu" and InCombatLockdown() and (GetTime() - seg.start)) or 0
    for i = 1, ROWS do
        local bar, a = win.bars[i], list[i]
        if a then
            local c = a.classFile and RAID_CLASS_COLORS and RAID_CLASS_COLORS[a.classFile]
            bar:SetStatusBarColor(c and c.r or 0.8, c and c.g or 0.65, c and c.b or 0.3, 0.85)
            bar:SetValue(a[key] / top)
            bar.left:SetText(i .. ". " .. a.name)
            local per = duration > 0 and (" (" .. shortNumber(a[key] / duration) .. "/s)") or ""
            bar.right:SetText(shortNumber(a[key]) .. per)
            bar:Show()
        else
            bar:Hide()
        end
    end
    win.title:SetText(NS.Translate((key == "damage" and "Dégâts" or "Soins") .. " — "
        .. (MT.view.segment == "overall" and "Total" or "Combat")))
    win.info:SetText(#list == 0 and NS.Translate(MT.mode == "blizzard"
        and "Chiffres lus à la fin du combat (le jeu les cache pendant)" or "En attente de combat") or "")
    MT.dirty = false
end

local function build()
    if win then return end
    win = T.Window("HermesAssistantMeter", 290, 64 + ROWS * 18, "Dégâts")
    win:SetFrameStrata("MEDIUM")
    local s = NS.AccountDB().settings
    if s.meterPos then win:ClearAllPoints() win:SetPoint(s.meterPos[1], UIParent, s.meterPos[1], s.meterPos[2], s.meterPos[3]) end
    win:SetScript("OnDragStop", function(self)
        self:StopMovingOrSizing()
        local point, _, _, x, y = self:GetPoint()
        NS.AccountDB().settings.meterPos = { point, x, y }
    end)
    win.title:SetFont(T.TitleFont(), 14, "OUTLINE")
    win.bars = {}
    for i = 1, ROWS do
        local bar = CreateFrame("StatusBar", nil, win)
        bar:SetSize(270, 16)
        bar:SetPoint("TOPLEFT", 10, -32 - (i - 1) * 18)
        bar:SetStatusBarTexture("Interface\\TargetingFrame\\UI-StatusBar")
        bar:SetMinMaxValues(0, 1)
        local bg = bar:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints()
        bg:SetColorTexture(0, 0, 0, 0.35)
        bar.left = T.Text(bar, 11, false, "OUTLINE")
        bar.left:SetPoint("LEFT", 4, 0)
        bar.right = T.Text(bar, 11, false, "OUTLINE")
        bar.right:SetPoint("RIGHT", -4, 0)
        bar.right:SetJustifyH("RIGHT")
        win.bars[i] = bar
    end
    win.info = T.Text(win, 11)
    win.info:SetPoint("TOP", 0, -40)
    win.info:SetWidth(260)
    win.info:SetJustifyH("CENTER")
    local kind = T.Button(win, "Dégâts / Soins", 96, function()
        MT.view.kind = MT.view.kind == "damage" and "healing" or "damage"
        MT.Refresh()
    end)
    kind:SetPoint("BOTTOMLEFT", 10, 8)
    local seg = T.Button(win, "Combat / Total", 96, function()
        MT.view.segment = MT.view.segment == "current" and "overall" or "current"
        MT.Refresh()
    end)
    seg:SetPoint("LEFT", kind, "RIGHT", 6, 0)
    local reset = T.Button(win, "Zéro", 60, MT.Reset)
    reset:SetPoint("LEFT", seg, "RIGHT", 6, 0)
    win:SetScript("OnShow", MT.Refresh)
    local elapsed = 0
    win:SetScript("OnUpdate", function(_, dt)
        elapsed = elapsed + dt
        if elapsed > 0.5 then elapsed = 0 if MT.dirty or InCombatLockdown() then MT.Refresh() end end
    end)
end

function MT.Toggle()
    build()
    if win:IsShown() then win:Hide() NS.AccountDB().settings.meterShown = false
    else win:Show() NS.AccountDB().settings.meterShown = true end
end

NS.commands.meter = function(arg)
    if (arg or ""):lower() == "reset" then MT.Reset() NS.Log("Compteur remis à zéro.") else MT.Toggle() end
end

local ev = CreateFrame("Frame")
for _, name in ipairs({ "PLAYER_LOGIN", "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "GROUP_ROSTER_UPDATE",
                        "UNIT_PET" }) do
    pcall(ev.RegisterEvent, ev, name)
end
-- Le journal de combat n'est écouté QUE sans C_DamageMeter : sur Midnight, l'écouter est interdit aux addons
-- (fenêtre d'erreur du jeu). On ne tente même pas.
if MT.mode == "cleu" and type(CombatLogGetCurrentEventInfo) == "function" then
    pcall(ev.RegisterEvent, ev, "COMBAT_LOG_EVENT_UNFILTERED")
end
ev:SetScript("OnEvent", function(_, event)
    if event == "COMBAT_LOG_EVENT_UNFILTERED" then
        MT.OnCombatEvent(CombatLogGetCurrentEventInfo())
    elseif event == "PLAYER_REGEN_DISABLED" then
        if MT.mode == "cleu" then MT.current = newSegment() end
    elseif event == "PLAYER_REGEN_ENABLED" then
        C_Timer.After(MT.mode == "blizzard" and 1.5 or 0, function() pcall(MT.EndFight) MT.Refresh() end)
    elseif event == "PLAYER_LOGIN" then
        MT.RefreshPets()
        if NS.AccountDB().settings.meterShown then build() win:Show() end
    else
        MT.RefreshPets()
    end
end)
