-- Meter.lua : compteur de dégâts et de soins, sans addon tiers, avec le détail de chaque joueur.
--
-- * Versions Classic (Era, Hardcore, TBC Anniversary, MoP Classic) : notre propre compteur, lu
--   dans le journal de combat du jeu (COMBAT_LOG_EVENT_UNFILTERED), groupe et familiers compris : dégâts et soins
--   par sort, coups critiques, ratés, parades, esquives, blocages, résistances, absorptions, sorts lancés (cycle).
-- * Retail 12.x « Midnight » et WoW Forever (compteur du jeu C_DamageMeter rempli) : les addons n'ont plus
--   le droit de lire le journal de combat ; le jeu a son propre compteur. On lit ses chiffres une fois le combat fini
--   (pendant le combat ils sont « secrets »), sort par sort quand le jeu les donne ; le cycle vient des sorts lancés
--   par le groupe (UNIT_SPELLCAST_SUCCEEDED). Ratés / parades / esquives : non fournis par le jeu sur ces versions.
-- Chaque combat terminé est gardé (25 derniers, détail des 5 derniers) dans HermesAssistantDB.meter ; en mode Raid
-- (icône crâne de la fenêtre), TOUS les combats sont gardés avec leur détail, sans limite, jusqu'à ce qu'on l'arrête.
--   /ha meter            afficher / cacher la fenêtre
--   /ha meter reset      réinitialiser
--   /ha meter raid       mode Raid marche / arrêt
--   /ha meter details    fenêtre d'analyse (joueur, cycle, rapport, export)
local ADDON_NAME, NS = ...
local T = NS.Theme
local MT = {}
NS.Meter = MT

local MAX_FIGHTS, DETAILED_KEEP, POOL = 25, 5, 40
local MAX_TIMELINE = 3000
MT.MELEE = 6603
local try, plain = NS.try, NS.Plain
local band = bit and bit.band or bit32 and bit32.band or function(a, b)
    local r, m = 0, 1
    while a > 0 and b > 0 do
        if a % 2 == 1 and b % 2 == 1 then r = r + m end
        a, b, m = math.floor(a / 2), math.floor(b / 2), m * 2
    end
    return r
end

-- Classic (Era, SoD, Hardcore), TBC Anniversary et MoP Classic : leur client récent a aussi C_DamageMeter, mais il y
-- reste vide (seuls les sorts lancés remontaient : « le cycle sans les dégâts » ; sur MoP, aucun combat gardé le 04/12) ;
-- le journal de combat y est ouvert aux addons. Seuls Retail (Midnight) et WoW Forever le ferment : compteur du jeu.
function MT.ChooseMode(flavor, hasMeter)
    if hasMeter and (flavor == "retail" or flavor == "forever") then return "blizzard" end
    return "cleu"
end
MT.mode = MT.ChooseMode(NS.Flavor and (NS.Flavor()) or "", C_DamageMeter ~= nil)
MT.view = { kind = "damage", segment = "current" }

local function now() return GetTime and GetTime() or 0 end

local function newSegment()
    return { actors = {}, start = now(), duration = 0, zone = try(GetRealZoneText) or "", boss = MT.boss }
end
MT.current, MT.overall = newSegment(), newSegment()

local function meterDB()
    local db = NS.AccountDB()
    db.meter = db.meter or { fights = {} }
    db.meter.fights = db.meter.fights or {}
    db.meter.raid = db.meter.raid or {}
    return db.meter
end
local function fights() return meterDB().fights end

function MT.RaidMode() return NS.AccountDB().settings.raidMode == true end

---------------------------------------------------------------------------
-- Acteurs et sorts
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
        a = { name = name, damage = 0, healing = 0, casts = 0, spells = {}, tl = {}, act = {} }
        if guid and GetPlayerInfoByGUID then
            local _, classFile = try(GetPlayerInfoByGUID, guid)
            a.classFile = plain(classFile)
        end
        segment.actors[name] = a
    end
    return a
end
MT.Actor = actor

function MT.SpellKey(id, name)
    id = tonumber(id)
    if id and id > 0 then return id end
    if type(name) == "string" and name ~= "" then return "n:" .. name end
    return "?"
end

local function spell(a, key)
    local s = a.spells[key]
    if not s then
        s = { d = 0, h = 0, oh = 0, n = 0, cr = 0, ms = 0, pa = 0, dg = 0, bl = 0, ab = 0, rs = 0, im = 0, ca = 0 }
        a.spells[key] = s
    end
    return s
end
MT.Spell = spell

local MISS_FIELD = { MISS = "ms", PARRY = "pa", DODGE = "dg", BLOCK = "bl", ABSORB = "ab", RESIST = "rs",
                     IMMUNE = "im", EVADE = "ms", DEFLECT = "ms", REFLECT = "ms" }

local function shortName(name) return (name:match("^([^%-]+)")) or name end

-- applique fn(acteur, estLeCombatEnCours) au combat en cours et au total de la session
local function credit(name, guid, fn)
    fn(actor(MT.current, name, guid), true)
    fn(actor(MT.overall, name, guid), false)
    MT.dirty = true
end

local function mark(a, key)
    local t = now() - (MT.current.start or now())
    a.act[math.floor(t)] = true
    if key and #a.tl < MAX_TIMELINE then a.tl[#a.tl + 1] = { t = math.floor(t * 10 + 0.5) / 10, k = key } end
end

-- Un évènement du journal de combat → crédit au joueur (ou au maître du familier). Exposé pour les tests.
function MT.OnCombatEvent(...)
    local _, sub, _, srcGUID, srcName, srcFlags = ...
    if not srcName or not srcFlags or band(srcFlags, AFFILIATION_OK) == 0 then return end
    local damage, healing, over, key, crit, miss, cast = 0, 0, 0, nil, false, nil, false
    if sub == "SWING_DAMAGE" then
        damage, key = select(12, ...) or 0, MT.MELEE
        crit = select(18, ...)
    elseif sub == "SPELL_DAMAGE" or sub == "SPELL_PERIODIC_DAMAGE" or sub == "RANGE_DAMAGE"
        or sub == "DAMAGE_SHIELD" or sub == "DAMAGE_SPLIT" then
        local id, sname = select(12, ...)
        key, damage = MT.SpellKey(id, sname), select(15, ...) or 0
        crit = select(21, ...)
    elseif sub == "SPELL_HEAL" or sub == "SPELL_PERIODIC_HEAL" then
        local id, sname = select(12, ...)
        local amount, overheal, _, critical = select(15, ...)
        key, crit = MT.SpellKey(id, sname), critical
        over = overheal or 0
        healing = math.max(0, (amount or 0) - over)
    elseif sub == "SWING_MISSED" then
        key, miss = MT.MELEE, select(12, ...)
    elseif sub == "SPELL_MISSED" or sub == "RANGE_MISSED" or sub == "SPELL_PERIODIC_MISSED" then
        local id, sname = select(12, ...)
        key, miss = MT.SpellKey(id, sname), select(15, ...)
    elseif sub == "SPELL_CAST_SUCCESS" then
        local id, sname = select(12, ...)
        key, cast = MT.SpellKey(id, sname), true
    else
        return
    end
    if not miss and not cast and damage <= 0 and healing <= 0 and over <= 0 then return end
    local name, guid = srcName, srcGUID
    if band(srcFlags, TYPE_PET + TYPE_GUARDIAN) ~= 0 then
        name = petOwner[srcGUID] or (band(srcFlags, 0x1) ~= 0 and plain((try(UnitName, "player")))) or srcName
        guid = nil
        key = "p:" .. shortName(srcName)                -- une ligne par familier dans le détail du maître
        if cast then return end
    else
        name = shortName(srcName)
    end
    credit(name, guid, function(a, live)
        local s = spell(a, key)
        if cast then
            s.ca, a.casts = s.ca + 1, a.casts + 1
            if live then mark(a, key) end
            return
        end
        if miss then
            local field = MISS_FIELD[miss] or "ms"
            s[field] = s[field] + 1
            return
        end
        a.damage, a.healing = a.damage + damage, a.healing + healing
        s.d, s.h, s.oh, s.n = s.d + damage, s.h + healing, s.oh + over, s.n + 1
        if crit then s.cr = s.cr + 1 end
        if live then mark(a, nil) end
    end)
end

---------------------------------------------------------------------------
-- Compteur du jeu (C_DamageMeter) : lu hors combat ; sorts lancés suivis pendant le combat
---------------------------------------------------------------------------
local function enumValue(enumName, field, fallback)
    local e = Enum and Enum[enumName]
    return e and e[field] ~= nil and e[field] or fallback
end

MT.liveCasts = {}
local seenCast = {}

function MT.OnSpellCast(unit, castGUID, spellID)
    unit, spellID = plain(unit), plain(spellID)
    if type(unit) ~= "string" or not (unit == "player" or unit:match("^party%d") or unit:match("^raid%d")) then return end
    if unit:find("pet") or type(spellID) ~= "number" then return end
    castGUID = plain(castGUID)
    if castGUID then
        if seenCast[castGUID] then return end
        seenCast[castGUID] = true
    end
    local name = plain((try(UnitName, unit)))
    if type(name) ~= "string" then return end
    name = shortName(name)
    local entry = MT.liveCasts[name]
    if not entry then
        local _, classFile = try(UnitClass, unit)
        entry = { tl = {}, counts = {}, act = {}, classFile = plain(classFile) }
        MT.liveCasts[name] = entry
    end
    local t = now() - (MT.combatStart or now())
    if #entry.tl < MAX_TIMELINE then entry.tl[#entry.tl + 1] = { t = math.floor(t * 10 + 0.5) / 10, k = spellID } end
    entry.counts[spellID] = (entry.counts[spellID] or 0) + 1
    entry.act[math.floor(t)] = true
end

-- Le compteur du jeu peut nommer autrement que UnitName (WoW Forever : « Inoue Fuma » pour « Inoue », 04/12) :
-- on retrouve le joueur par son GUID, sinon par le début du nom, pour ne pas couper dégâts et sorts lancés en deux.
local GROUP_UNITS = { "player" }
for i = 1, 4 do GROUP_UNITS[#GROUP_UNITS + 1] = "party" .. i end
for i = 1, 40 do GROUP_UNITS[#GROUP_UNITS + 1] = "raid" .. i end
function MT.NameFor(guid, name)
    if type(guid) == "string" then
        for _, unit in ipairs(GROUP_UNITS) do
            if plain((try(UnitGUID, unit))) == guid then
                local n = plain((try(UnitName, unit)))
                if type(n) == "string" and n ~= "" then return n end
            end
        end
    end
    local me = plain((try(UnitName, "player")))
    if type(me) == "string" and me ~= "" and name:sub(1, #me + 1) == me .. " " then return me end
    return shortName(name)
end

local function readSession(meterType)
    local DM = C_DamageMeter
    local session, sessionID
    if DM.GetAvailableCombatSessions and DM.GetCombatSessionFromID then
        local list = try(DM.GetAvailableCombatSessions)
        local last = type(list) == "table" and list[#list]
        sessionID = type(last) == "table" and (last.sessionID or last.combatSessionID or last.id) or last
        if sessionID then session = try(DM.GetCombatSessionFromID, sessionID, meterType) end
    end
    if not session and DM.GetCombatSessionFromType then
        local current = enumValue("DamageMeterSessionType", "Current", 1)
        session = try(DM.GetCombatSessionFromType, current, meterType)
        sessionID = nil
    end
    if type(session) ~= "table" then return nil end
    local out, duration = {}, plain(session.durationSeconds)
    for _, src in ipairs(type(session.combatSources) == "table" and session.combatSources or {}) do
        local name, amount = plain(src.name), plain(src.totalAmount)
        if type(name) == "string" and type(amount) == "number" then
            local row = { name = MT.NameFor(plain(src.sourceGUID), name), amount = amount, classFile = plain(src.classFilename),
                          dps = plain(src.amountPerSecond), guid = plain(src.sourceGUID), spells = {} }
            -- détail par sort, quand le jeu le donne
            local detail
            if row.guid and sessionID and DM.GetCombatSessionSourceFromID then
                detail = try(DM.GetCombatSessionSourceFromID, sessionID, meterType, row.guid)
            elseif row.guid and DM.GetCombatSessionSourceFromType then
                detail = try(DM.GetCombatSessionSourceFromType, enumValue("DamageMeterSessionType", "Current", 1),
                    meterType, row.guid)
            end
            for _, sp in ipairs(type(detail) == "table" and type(detail.combatSpells) == "table" and detail.combatSpells or {}) do
                local id, total = plain(sp.spellID), plain(sp.totalAmount)
                if type(id) == "number" and type(total) == "number" then row.spells[id] = (row.spells[id] or 0) + total end
            end
            out[#out + 1] = row
        end
    end
    return out, duration
end

function MT.ReadBlizzard()
    if not C_DamageMeter then return false end
    local seg = newSegment()
    seg.start = MT.combatStart or seg.start
    local dmg, duration = readSession(enumValue("DamageMeterType", "DamageDone", 0))
    local heal = readSession(enumValue("DamageMeterType", "HealingDone", 2))
    if not dmg then return false end
    for _, row in ipairs(dmg) do
        local a = actor(seg, row.name)
        a.damage, a.classFile = a.damage + row.amount, row.classFile or a.classFile   -- deux lignes du jeu, un joueur
        for id, total in pairs(row.spells) do spell(a, id).d = total end
    end
    for _, row in ipairs(heal or {}) do
        local a = actor(seg, row.name)
        a.healing, a.classFile = a.healing + row.amount, row.classFile or a.classFile
        for id, total in pairs(row.spells) do spell(a, id).h = total end
    end
    for name, entry in pairs(MT.liveCasts) do
        local a = actor(seg, name)
        a.classFile = a.classFile or entry.classFile
        a.tl, a.act = entry.tl, entry.act
        for id, n in pairs(entry.counts) do
            spell(a, id).ca = n
            a.casts = a.casts + n
        end
    end
    seg.duration = type(duration) == "number" and duration or 0
    MT.current = seg
    MT.dirty = true
    return true
end

---------------------------------------------------------------------------
-- Fin de combat : résumé (pour l'application) et détail (pour la fenêtre d'analyse)
---------------------------------------------------------------------------
local function count(set)
    local n = 0
    for _ in pairs(set or {}) do n = n + 1 end
    return n
end

local function encodeTimeline(tl)
    local parts = {}
    for i, e in ipairs(tl or {}) do parts[i] = string.format("%.1f@%s", e.t, tostring(e.k)) end
    return table.concat(parts, ";")
end

function MT.DecodeTimeline(raw)
    local out = {}
    for t, k in tostring(raw or ""):gmatch("([%d%.]+)@([^;]+)") do
        out[#out + 1] = { t = tonumber(t), k = tonumber(k) or k }
    end
    return out
end

function MT.Summarize(seg, mode)
    local list = {}
    for _, a in pairs(seg.actors) do if a.damage > 0 or a.healing > 0 or a.casts > 0 then list[#list + 1] = a end end
    if #list == 0 then return nil end
    table.sort(list, function(a, b) return a.damage > b.damage end)
    local rows, totalD, totalH, details = {}, 0, 0, {}
    for i, a in ipairs(list) do
        totalD, totalH = totalD + a.damage, totalH + a.healing
        if i <= 10 then rows[#rows + 1] = { name = a.name, class = a.classFile, damage = a.damage, healing = a.healing } end
        local spells = {}
        for key, s in pairs(a.spells) do
            if s.d > 0 or s.h > 0 or s.ca > 0 or s.ms + s.pa + s.dg > 0 then
                local copy = {}
                for k, v in pairs(s) do if v ~= 0 then copy[k] = v end end
                spells[key] = copy
            end
        end
        details[a.name] = { c = a.classFile, d = a.damage, h = a.healing, casts = a.casts, act = count(a.act),
                            spells = spells, tl = encodeTimeline(a.tl) }
    end
    local me = plain((try(UnitName, "player")))
    local duration = math.floor((seg.duration or 0) * 10 + 0.5) / 10
    return { t = time(), start = time() - math.floor(duration), duration = duration, zone = seg.zone, boss = seg.boss,
             mode = mode, damage = totalD, healing = totalH, rows = rows, me = me, details = details }
end

function MT.EndFight()
    if MT.mode == "blizzard" and MT.ReadBlizzard() then
        for name, a in pairs(MT.current.actors) do          -- le total de la session = somme des combats lus
            local o = actor(MT.overall, name)
            o.damage, o.healing, o.classFile = o.damage + a.damage, o.healing + a.healing, a.classFile or o.classFile
            o.casts = o.casts + a.casts
            for key, s in pairs(a.spells) do
                local os = spell(o, key)
                for k, v in pairs(s) do os[k] = (os[k] or 0) + v end
            end
        end
        MT.overall.duration = (MT.overall.duration or 0) + (MT.current.duration or 0)
    end
    if MT.mode == "cleu" then MT.current.duration = (now() - (MT.current.start or now())) end
    MT.overall.duration = (MT.overall.duration or 0) + (MT.mode == "cleu" and MT.current.duration or 0)
    MT.current.boss = MT.current.boss or MT.boss
    local summary = MT.Summarize(MT.current, MT.mode)
    if summary and (summary.damage > 0 or summary.healing > 0) then
        local db = meterDB()
        if MT.RaidMode() then
            summary.raid = true
            table.insert(db.raid, summary)                  -- gardé sans limite tant que le mode Raid est actif
        end
        local list = db.fights
        list[#list + 1] = summary
        while #list > MAX_FIGHTS do table.remove(list, 1) end
        for i = 1, #list - DETAILED_KEEP do
            if not list[i].raid then list[i].details = nil end   -- hors mode Raid : détail des 5 derniers seulement
        end
        MT.last = summary
    end
    wipe(MT.liveCasts)
    wipe(seenCast)
    MT.dirty = true
end

function MT.Reset()
    MT.current, MT.overall = newSegment(), newSegment()
    wipe(MT.liveCasts)
    if C_DamageMeter and C_DamageMeter.ResetAllCombatSessions then pcall(C_DamageMeter.ResetAllCombatSessions) end
    MT.dirty = true
end

function MT.SetRaidMode(on)
    NS.AccountDB().settings.raidMode = on and true or false
    T.Alert(on and "Mode Raid : chaque combat est gardé avec tout son détail" or "Mode Raid arrêté", true)
    NS.Log(on and string.format(NS.Translate("Mode Raid actif (%d combats déjà gardés). /ha meter raid pour l'arrêter."), #meterDB().raid)
        or "Mode Raid arrêté : les combats gardés restent consultables dans l'analyse.")
    MT.dirty = true
    if MT.RefreshRaidIcon then MT.RefreshRaidIcon() end
end

-- Combats consultables dans l'analyse : le combat en cours / dernier, puis les combats gardés (récents d'abord).
function MT.Records()
    local out = {}
    local live = MT.Summarize(MT.current, MT.mode)
    if live then live.label = "Dernier combat" out[#out + 1] = live end
    local db = meterDB()
    local seen = {}
    for i = #db.raid, 1, -1 do
        local f = db.raid[i]
        if f.details and f ~= MT.last then out[#out + 1] = f seen[f] = true end
    end
    for i = #db.fights, 1, -1 do
        local f = db.fights[i]
        if f.details and not seen[f] and f ~= MT.last then out[#out + 1] = f end
    end
    return out
end

---------------------------------------------------------------------------
-- Fenêtre principale
---------------------------------------------------------------------------
local win
local function shortNumber(n)
    if n >= 1e6 then return string.format("%.2fM", n / 1e6) end
    if n >= 1e3 then return string.format("%.1fk", n / 1e3) end
    return tostring(math.floor(n))
end
MT.Short = shortNumber

local function visibleRows()
    local h = win and win:GetHeight() or 300
    return math.max(3, math.min(POOL, math.floor((h - 32 - 62) / 18)))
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
        or (MT.mode == "cleu" and InCombatLockdown() and (now() - seg.start)) or 0
    local rows = visibleRows()
    local width = (win:GetWidth() or 330) - 24
    for i = 1, POOL do
        local bar, a = win.bars[i], list[i]
        if a and i <= rows then
            local c = a.classFile and RAID_CLASS_COLORS and RAID_CLASS_COLORS[a.classFile]
            bar:SetWidth(width)
            bar:SetStatusBarColor(c and c.r or 0.8, c and c.g or 0.65, c and c.b or 0.3, 0.85)
            bar:SetValue(a[key] / top)
            bar.left:SetText(i .. ". " .. a.name)
            local per = duration > 0 and (" (" .. shortNumber(a[key] / duration) .. "/s)") or ""
            bar.right:SetText(shortNumber(a[key]) .. per)
            bar.who = a.name
            bar:Show()
        else
            bar:Hide()
        end
    end
    win.title:SetText(NS.Translate((key == "damage" and "Dégâts" or "Soins") .. " — "
        .. (MT.view.segment == "overall" and "Total" or "Combat")))
    win.info:SetText(#list == 0 and NS.Translate(MT.mode == "blizzard"
        and "Chiffres lus à la fin du combat (le jeu les cache pendant)" or "En attente de combat") or "")
    for id, b in pairs(win.radio) do b:SetSelected(id == MT.view.kind or id == MT.view.segment) end
    MT.dirty = false
end

local function layout()
    if not win then return end
    local width = win:GetWidth() or 340
    win.info:SetWidth(width - 30)
    for _, row in ipairs(win.buttonRows or {}) do
        local gap, n = 6, #row
        local each = (width - 24 - gap * (n - 1)) / n
        for i, b in ipairs(row) do
            b:SetWidth(each)
            b:ClearAllPoints()
            b:SetPoint("BOTTOMLEFT", 12 + (i - 1) * (each + gap), row.y)
        end
    end
    MT.Refresh()
end

function MT.RefreshRaidIcon()
    if not win then return end
    local on = MT.RaidMode()
    win.raid.tex:SetDesaturated(not on)
    win.raid.tex:SetAlpha(on and 1 or 0.55)
    win.raid.glow:SetShown(on)
end

local function build()
    if win then return end
    win = T.Window("HermesAssistantMeter", 340, 64 + 8 * 18 + 26, "Dégâts")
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
    for i = 1, POOL do
        local bar = CreateFrame("StatusBar", nil, win)
        bar:SetSize(316, 16)
        bar:SetPoint("TOPLEFT", 12, -32 - (i - 1) * 18)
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
        bar:EnableMouse(true)
        bar:SetScript("OnMouseUp", function(self, button)
            if button == "LeftButton" and self.who and NS.MeterDetail then NS.MeterDetail.Open(self.who) end
        end)
        bar:SetScript("OnEnter", function(self)
            GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
            GameTooltip:AddLine(NS.Translate("Clic : analyse détaillée de ") .. (self.who or ""), 1, 0.82, 0.38)
            GameTooltip:Show()
        end)
        bar:SetScript("OnLeave", function() GameTooltip:Hide() end)
        bar:Hide()
        win.bars[i] = bar
    end
    win.info = T.Text(win, 11)
    win.info:SetPoint("TOP", 0, -40)
    win.info:SetWidth(300)
    win.info:SetJustifyH("CENTER")
    -- boutons « radio » : cliquer sur celui déjà choisi ne change rien
    win.radio = {}
    local function radio(id, label, width, group)
        local b = T.Button(win, label, width, function()
            if MT.view[group] == id then return end
            MT.view[group] = id
            MT.Refresh()
        end)
        win.radio[id] = b
        return b
    end
    local dmg = radio("damage", "Dégâts", 62, "kind")
    local heal = radio("healing", "Soins", 56, "kind")
    local cur = radio("current", "Combat", 64, "segment")
    local tot = radio("overall", "Total", 56, "segment")
    local details = T.Button(win, "Analyse détaillée", 150, function()
        if NS.MeterDetail then NS.MeterDetail.Open() end
    end)
    local reset = T.Button(win, "Réinitialiser", 100, function() MT.Reset() MT.Refresh() end)
    -- deux lignes de boutons réparties sur toute la largeur (recalculé quand la fenêtre change de taille)
    win.buttonRows = { { y = 38, dmg, heal, cur, tot }, { y = 10, details, reset } }
    -- mode Raid : crâne en haut à gauche
    local raid = CreateFrame("Button", nil, win)
    raid:SetSize(20, 20)
    raid:SetPoint("TOPLEFT", 10, -8)
    raid.glow = raid:CreateTexture(nil, "BACKGROUND")
    raid.glow:SetPoint("CENTER")
    raid.glow:SetSize(30, 30)
    raid.glow:SetColorTexture(T.RED[1], T.RED[2], T.RED[3], 0.45)
    raid.tex = raid:CreateTexture(nil, "ARTWORK")
    raid.tex:SetAllPoints()
    raid.tex:SetTexture("Interface\\TargetingFrame\\UI-RaidTargetingIcon_8")
    raid:SetScript("OnClick", function() MT.SetRaidMode(not MT.RaidMode()) end)
    raid:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:AddLine(NS.Translate("Mode Raid"), 1, 0.82, 0.38)
        GameTooltip:AddLine(NS.Translate(MT.RaidMode() and "Actif : chaque combat est gardé avec tout son détail."
            or "Arrêté : clic pour garder tous les combats (sauvegarde permanente)."), 0.9, 0.9, 0.9, true)
        GameTooltip:AddLine(string.format(NS.Translate("Combats gardés : %d"), #meterDB().raid), 0.6, 0.6, 0.6)
        GameTooltip:Show()
    end)
    raid:SetScript("OnLeave", function() GameTooltip:Hide() end)
    win.raid = raid
    MT.RefreshRaidIcon()
    T.Resizable(win, { minW = 300, minH = 200, maxW = 700, maxH = 900, onResize = layout })
    win:SetScript("OnShow", layout)
    local elapsed = 0
    win:SetScript("OnUpdate", function(_, dt)
        elapsed = elapsed + dt
        if elapsed > 0.5 then elapsed = 0 if MT.dirty or InCombatLockdown() then MT.Refresh() end end
    end)
end

function MT.Toggle()
    build()
    local settings = NS.AccountDB().settings
    if win:IsShown() then win:Hide() settings.meterShown = false
    else
        win:Show()
        settings.meterShown = true
        -- ouvert à la main alors qu'un autre compteur est là : le joueur veut les deux, on le retient
        if NS.OtherAddon("meter") then settings.meterWithOthers = true end
    end
end

NS.commands.meter = function(arg)
    local word = (arg or ""):lower()
    if word == "reset" then MT.Reset() NS.Log("Compteur réinitialisé.")
    elseif word == "raid" then MT.SetRaidMode(not MT.RaidMode())
    elseif word == "details" or word == "détails" or word == "analyse" then
        if NS.MeterDetail then NS.MeterDetail.Open() end
    else MT.Toggle() end
end

local ev = CreateFrame("Frame")
for _, name in ipairs({ "PLAYER_LOGIN", "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "GROUP_ROSTER_UPDATE",
                        "UNIT_PET", "ENCOUNTER_START", "ENCOUNTER_END" }) do
    pcall(ev.RegisterEvent, ev, name)
end
-- Le journal de combat n'est écouté QUE hors mode « blizzard » : sur Midnight, l'écouter est interdit aux addons
-- (fenêtre d'erreur du jeu). On ne tente même pas. Le cycle y vient des sorts lancés par le groupe.
if MT.mode == "cleu" and type(CombatLogGetCurrentEventInfo) == "function" then
    pcall(ev.RegisterEvent, ev, "COMBAT_LOG_EVENT_UNFILTERED")
else
    pcall(ev.RegisterEvent, ev, "UNIT_SPELLCAST_SUCCEEDED")
end
ev:SetScript("OnEvent", function(_, event, a1, a2, a3)
    if event == "COMBAT_LOG_EVENT_UNFILTERED" then
        MT.OnCombatEvent(CombatLogGetCurrentEventInfo())
    elseif event == "UNIT_SPELLCAST_SUCCEEDED" then
        if MT.inCombat then MT.OnSpellCast(a1, a2, a3) end
    elseif event == "PLAYER_REGEN_DISABLED" then
        MT.inCombat, MT.combatStart = true, now()
        wipe(MT.liveCasts)
        wipe(seenCast)
        if MT.mode == "cleu" then MT.current = newSegment() end
    elseif event == "PLAYER_REGEN_ENABLED" then
        MT.inCombat = false
        C_Timer.After(MT.mode == "blizzard" and 1.5 or 0, function() pcall(MT.EndFight) MT.Refresh() end)
    elseif event == "ENCOUNTER_START" then
        MT.boss = plain(a2)
        MT.current.boss = MT.boss
    elseif event == "ENCOUNTER_END" then
        C_Timer.After(3, function() MT.boss = nil end)
    elseif event == "PLAYER_LOGIN" then
        MT.RefreshPets()
        local settings = NS.AccountDB().settings
        local other = NS.OtherAddon("meter")
        if settings.meterShown and other and not settings.meterWithOthers then
            -- cohabitation : un autre compteur est actif ; le nôtre continue de noter les combats (bilans, coach)
            NS.Log(other, "est actif : la fenêtre du compteur reste fermée ; les combats sont toujours notés pour les bilans. /ha meter l'ouvre.")
        elseif settings.meterShown then
            build()
            win:Show()
        end
    else
        MT.RefreshPets()
    end
end)
