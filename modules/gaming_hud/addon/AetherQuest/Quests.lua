-- Quests.lua : les quêtes d'Aether Quest (écrit pour AetherTwin, aucun code ni donnée d'un autre addon).
--
-- La base se remplit en jouant, sur le compte entier et par version du jeu (AetherQuestDB) :
--   * donneur  : quand un PNJ vous propose une quête (QUEST_DETAIL) → PNJ + position ;
--   * rendu    : quand vous rendez une quête (QUEST_COMPLETE) → PNJ + position ;
--   * objectifs: chaque fois qu'un compteur d'objectif monte → position (et la cible morte, pour les butins).
-- S'y ajoutent les paquets de données (Data.lua) : ceux que le script local génère sur votre PC, jamais publiés.
--
-- Ce qu'on en tire : « ! » (quêtes à prendre), « ? » (quêtes à rendre) et zones d'objectifs sur la carte du monde
-- et la minicarte, ligne de quête dans la bulle des monstres, et le GPS qui suit la quête par défaut.
--
--   /aq quetes                         état de la base          (ou /ha quetes)
--   /aq quetes carte|minicarte|gps on|off
local _, AQ = ...
local NS = HermesAssistantNS
if not NS then return end
local T = NS.Theme
local Q = {}
NS.Quests = Q
local try, plain = NS.try, NS.Plain

local MAX_SPOTS = 12          -- points retenus par objectif
local MERGE_DIST = 1.5        -- en % de carte : deux points plus proches que ça n'en font qu'un

local function settings()
    local s = NS.AccountDB().settings
    if s.questMap == nil then s.questMap = true end
    if s.questMinimap == nil then s.questMinimap = true end
    if s.gpsQuest == nil then s.gpsQuest = true end
    return s
end

function Q.Store()
    local db = NS.QuestDB()
    db.questdb = db.questdb or {}
    local flavor = NS.Flavor()
    db.questdb[flavor] = db.questdb[flavor] or { quests = {} }
    return db.questdb[flavor]
end

-- Une quête apprise complète celle du paquet : ce que vous avez vu en jeu (titre dans votre langue, points
-- d'objectifs) passe devant, le paquet comble les trous (donneur, destinataire, zone des objectifs, filtres).
local function merge(own, packed)
    if not own then return packed end
    if not packed or own == packed then return own end
    local merged = setmetatable({}, { __index = packed })
    for k, v in pairs(own) do merged[k] = v end
    return merged
end

function Q.Get(id)
    local own = Q.Store().quests[id]
    local packed
    for _, pack in ipairs(NS.QuestData.For(NS.Flavor())) do
        if pack.quests[id] then packed = pack.quests[id] break end
    end
    return merge(own, packed)
end

-- Toutes les quêtes connues (apprises + paquets), sans doublon.
local function allQuests()
    local out = {}
    for _, pack in ipairs(NS.QuestData.For(NS.Flavor())) do
        for id, q in pairs(pack.quests) do out[id] = q end
    end
    for id, q in pairs(Q.Store().quests) do out[id] = merge(q, out[id]) end
    return out
end
Q.All = allQuests

local function round1(v) return math.floor(v * 10 + 0.5) / 10 end

local function here()
    local mapID, x, y = NS.Waypoint.PlayerPosition()
    if not mapID then return nil end
    return { map = mapID, x = round1(x), y = round1(y) }
end

local function npcInfo(unit)
    local guid = plain(try(UnitGUID, unit))
    local name = plain(try(UnitName, unit))
    local npc
    if type(guid) == "string" then
        local kind, _, _, _, _, id = strsplit and strsplit("-", guid)
        if not kind then kind, id = guid:match("^(%a+)%-%d+%-%d+%-%d+%-%d+%-(%d+)") end
        if kind == "Creature" or kind == "GameObject" then npc = tonumber(id) end
    end
    return npc, type(name) == "string" and name or nil
end

function Q.IsDone(id)
    if C_QuestLog and C_QuestLog.IsQuestFlaggedCompleted then
        local v = plain(try(C_QuestLog.IsQuestFlaggedCompleted, id))
        if v ~= nil then return v and true or false end
    end
    if IsQuestFlaggedCompleted then return plain(try(IsQuestFlaggedCompleted, id)) and true or false end
    return Q.Store().done and Q.Store().done[id] or false
end

---------------------------------------------------------------------------
-- Journal de quêtes (toutes versions)
---------------------------------------------------------------------------
local function stripCount(text)
    text = (text or ""):gsub("%s*:?%s*%d+%s*/%s*%d+%s*:?%s*", " ")
    return (text:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function objectivesOf(entry)
    local out = {}
    if C_QuestLog and C_QuestLog.GetQuestObjectives then
        local list = try(C_QuestLog.GetQuestObjectives, entry.id)
        if type(list) == "table" then
            for i, o in ipairs(list) do
                local text = plain(o.text)
                text = type(text) == "string" and text or ""
                local have, need = tonumber(plain(o.numFulfilled)), tonumber(plain(o.numRequired))
                if not have then have, need = text:match("(%d+)%s*/%s*(%d+)") have, need = tonumber(have), tonumber(need) end
                out[i] = { text = stripCount(text), done = plain(o.finished) and true or false, have = have or 0,
                    need = need or 1, kind = plain(o.type) }
            end
            return out
        end
    end
    if GetNumQuestLeaderBoards and GetQuestLogLeaderBoard and entry.index then
        for i = 1, (try(GetNumQuestLeaderBoards, entry.index) or 0) do
            local text, kind, finished = try(GetQuestLogLeaderBoard, i, entry.index)
            text = type(text) == "string" and text or ""
            local have, need = text:match("(%d+)%s*/%s*(%d+)")
            out[i] = { text = stripCount(text), done = finished and true or false, have = tonumber(have) or 0,
                need = tonumber(need) or 1, kind = kind }
        end
    end
    return out
end

function Q.Log()
    local out = {}
    if C_QuestLog and C_QuestLog.GetNumQuestLogEntries and C_QuestLog.GetInfo then
        for i = 1, (try(C_QuestLog.GetNumQuestLogEntries) or 0) do
            local info = try(C_QuestLog.GetInfo, i)
            if type(info) == "table" and not info.isHeader and (info.questID or 0) > 0 then
                local complete = C_QuestLog.IsComplete and try(C_QuestLog.IsComplete, info.questID)
                out[#out + 1] = { id = info.questID, title = info.title, level = info.level, index = i,
                    complete = complete and true or false }
            end
        end
    elseif GetNumQuestLogEntries and GetQuestLogTitle then
        for i = 1, (try(GetNumQuestLogEntries) or 0) do
            local title, level, _, isHeader, _, isComplete, _, id = NS.tryAll(GetQuestLogTitle, i)
            if title and not isHeader and id and id > 0 then
                out[#out + 1] = { id = id, title = title, level = level, index = i, complete = isComplete == 1 or isComplete == true }
            end
        end
    end
    for _, e in ipairs(out) do
        e.objectives = objectivesOf(e)
        if not e.complete and #e.objectives > 0 then
            local all = true
            for _, o in ipairs(e.objectives) do if not o.done then all = false end end
            e.complete = all
        end
    end
    return out
end

---------------------------------------------------------------------------
-- Apprentissage
---------------------------------------------------------------------------
local function entry(id, title)
    local quests = Q.Store().quests
    if NS.QuestData.FromPack(quests[id]) then quests[id] = nil end     -- jamais une fiche de paquet ici
    quests[id] = quests[id] or { t = title }
    if title and title ~= "" then quests[id].t = title end
    return quests[id]
end

local function addSpot(obj, spot)
    obj.spots = obj.spots or {}
    for _, s in ipairs(obj.spots) do
        if s.map == spot.map and math.abs(s.x - spot.x) < MERGE_DIST and math.abs(s.y - spot.y) < MERGE_DIST then
            s.n = (s.n or 1) + 1
            return
        end
    end
    spot.n = 1
    table.insert(obj.spots, spot)
    if #obj.spots > MAX_SPOTS then table.remove(obj.spots, 1) end
end

function Q.LearnGiver(id, title, unit)
    if not id or id == 0 then return end
    local q = entry(id, title)
    local pos = here()
    if not pos then return end
    local npc, name = npcInfo(unit or "npc")
    pos.npc, pos.name = npc, name
    q.giver = pos
    Q.dirty = true
end

function Q.LearnEnder(id, title, unit)
    if not id or id == 0 then return end
    local q = entry(id, title)
    local pos = here()
    if not pos then return end
    local npc, name = npcInfo(unit or "npc")
    pos.npc, pos.name = npc, name
    q.ender = pos
    Q.dirty = true
end

-- Compare le journal à la photo précédente : chaque compteur qui monte ajoute la position actuelle.
local progress, primed = {}, false
function Q.ScanLog()
    local log = Q.Log()
    Q.active = log
    local pos = here()
    for _, e in ipairs(log) do
        local q = entry(e.id, e.title)
        if e.level and e.level > 0 then q.lvl = e.level end
        q.obj = q.obj or {}
        progress[e.id] = progress[e.id] or {}
        for i, o in ipairs(e.objectives) do
            q.obj[i] = q.obj[i] or {}
            q.obj[i].text = o.text
            local before = progress[e.id][i]
            if primed and before and o.have > before and pos then
                addSpot(q.obj[i], { map = pos.map, x = pos.x, y = pos.y })
                local dead = plain(try(UnitIsDead, "target"))
                local mob = dead and plain(try(UnitName, "target"))
                if type(mob) == "string" then q.obj[i].mob = mob end
                Q.dirty = true
            end
            progress[e.id][i] = o.have
        end
    end
    primed = true
    return log
end

---------------------------------------------------------------------------
-- Base apprise : 100 % ce que le jeu a montré (jamais les paquets GPL)
---------------------------------------------------------------------------
-- Retire de la base apprise (toutes versions) et des brouillons de parcours tout ce qui viendrait d'un paquet.
-- Appelé à la déconnexion, juste avant que le jeu n'écrive AetherQuestDB, et avant tout export.
function Q.Clean()
    local db = NS.QuestDB()
    return NS.QuestData.Scrub(db.questdb) + NS.QuestData.Scrub(db.guideDrafts)
end

local function text(v) return type(v) == "string" and v or nil end

local function copySpot(s)
    if type(s) ~= "table" or NS.QuestData.FromPack(s) then return nil end
    if type(s.map) ~= "number" or type(s.x) ~= "number" or type(s.y) ~= "number" then return nil end
    return { map = s.map, x = s.x, y = s.y, npc = tonumber(s.npc), name = text(s.name), n = tonumber(s.n) }
end

-- Copie de la base apprise d'une version, champ par champ (liste blanche, valeurs simples seulement) : la seule
-- porte de sortie prévue pour une future base communautaire. Rien d'un paquet ne peut y passer.
function Q.ExportLearned(flavor)
    Q.Clean()
    flavor = flavor or NS.Flavor()
    local store = (NS.QuestDB().questdb or {})[flavor] or {}
    local out = { flavor = flavor, source = "appris en jeu", quests = {} }
    for id, q in pairs(store.quests or {}) do
        if type(id) == "number" and type(q) == "table" and not NS.QuestData.FromPack(q) then
            local e = { t = text(q.t), lvl = tonumber(q.lvl), giver = copySpot(q.giver), ender = copySpot(q.ender) }
            if type(q.obj) == "table" then
                e.obj = {}
                for i, o in pairs(q.obj) do
                    if type(i) == "number" and type(o) == "table" and not NS.QuestData.FromPack(o) then
                        local spots = {}
                        for _, s in ipairs(type(o.spots) == "table" and o.spots or {}) do
                            spots[#spots + 1] = copySpot(s)
                        end
                        e.obj[i] = { text = text(o.text), mob = text(o.mob), spots = spots }
                    end
                end
            end
            out.quests[id] = e
        end
    end
    return out
end

---------------------------------------------------------------------------
-- Ce qu'on affiche sur une carte donnée
---------------------------------------------------------------------------
local function inLog(id)
    for _, e in ipairs(Q.active or {}) do if e.id == id then return e end end
    return nil
end
Q.InLog = inLog

-- Points d'objectifs d'une quête en cours : ceux appris pour cet objectif, sinon la zone du paquet de données.
local function objectiveSpots(q, i)
    local known = q.obj and q.obj[i]
    if known and known.spots and #known.spots > 0 then return known.spots end
    return q.area
end
Q.ObjectiveSpots = objectiveSpots

-- Liste de repères { kind = "available"|"turnin"|"objective", map, x, y, id, title, text }
function Q.PinsFor(mapID)
    local pins = {}
    if not mapID then return pins end
    local level = plain(try(UnitLevel, "player")) or 1
    local who = NS.QuestData.Player()
    for id, q in pairs(allQuests()) do
        local active = inLog(id)
        if not active then
            if q.giver and q.giver.map == mapID and not Q.IsDone(id) and (not q.min or q.min <= level)
                and NS.QuestData.Allowed(q, who) then
                pins[#pins + 1] = { kind = "available", map = mapID, x = q.giver.x, y = q.giver.y, id = id,
                    title = q.t, text = q.giver.name, lvl = q.lvl }
            end
        elseif active.complete then
            if q.ender and q.ender.map == mapID then
                pins[#pins + 1] = { kind = "turnin", map = mapID, x = q.ender.x, y = q.ender.y, id = id,
                    title = q.t, text = q.ender.name, lvl = q.lvl }
            end
        else
            for i, o in ipairs(active.objectives) do
                local spots = objectiveSpots(q, i)
                if not o.done and spots then
                    for _, s in ipairs(spots) do
                        if s.map == mapID then
                            pins[#pins + 1] = { kind = "objective", map = mapID, x = s.x, y = s.y, id = id,
                                title = q.t, text = o.text .. string.format(" (%d/%d)", o.have, o.need), lvl = q.lvl }
                        end
                    end
                end
            end
        end
    end
    return pins
end

---------------------------------------------------------------------------
-- Cible du GPS pour une quête : rendu si terminée, sinon l'objectif le plus proche, sinon le donneur.
---------------------------------------------------------------------------
local function yardsTo(point)
    if not point then return nil end
    local mapID, px, py = NS.Waypoint.PlayerPosition()
    if not mapID then return nil end
    local pn, pw, pc = NS.Waypoint.World(mapID, px, py)
    local tn, tw, tc = NS.Waypoint.World(point.map, point.x, point.y)
    if not pn or not tn or (pc and tc and pc ~= tc) then return nil end
    return math.sqrt((tn - pn) ^ 2 + (tw - pw) ^ 2)
end
Q.YardsTo = yardsTo

function Q.Target(id)
    local q = Q.Get(id)
    if not q then return nil end
    local active = inLog(id)
    local title = q.t or ("Quête " .. id)
    if not active then
        if q.giver then return { map = q.giver.map, x = q.giver.x, y = q.giver.y, title = title .. " — " .. (q.giver.name or "donneur") } end
        return nil
    end
    if active.complete then
        if q.ender then return { map = q.ender.map, x = q.ender.x, y = q.ender.y, title = title .. " — rendre à " .. (q.ender.name or "?") } end
        return nil
    end
    local best, bestYards
    for i, o in ipairs(active.objectives) do
        local spots = objectiveSpots(q, i)
        if not o.done and spots then
            for _, s in ipairs(spots) do
                local y = yardsTo(s) or math.huge
                if not best or y < bestYards then
                    best, bestYards = { map = s.map, x = s.x, y = s.y, title = title .. " — " .. o.text }, y
                end
            end
        end
    end
    return best
end

local function trackedQuest()
    if C_SuperTrack and C_SuperTrack.GetSuperTrackedQuestID then
        local id = plain(try(C_SuperTrack.GetSuperTrackedQuestID))
        if id and id > 0 then return id end
    end
    if C_QuestLog and C_QuestLog.GetQuestIDForQuestWatchIndex then
        local id = try(C_QuestLog.GetQuestIDForQuestWatchIndex, 1)
        if id and id > 0 then return id end
    end
    if GetQuestIndexForWatch and GetQuestLogTitle then
        local index = try(GetQuestIndexForWatch, 1)
        if index then
            local id = select(8, NS.tryAll(GetQuestLogTitle, index))
            if id and id > 0 then return id end
        end
    end
    return nil
end

-- Le GPS suit la quête suivie ; sans quête suivie, la cible connue la plus proche du journal.
function Q.UpdateAuto()
    if not NS.Waypoint.SetAuto then return end
    if settings().gpsQuest == false then NS.Waypoint.SetAuto(nil) return end
    local id = trackedQuest()
    local point = id and Q.Target(id)
    if not point and id and C_QuestLog and C_QuestLog.GetNextWaypoint then
        local mapID, x, y = try(C_QuestLog.GetNextWaypoint, id)
        if mapID and x and y then
            point = { map = mapID, x = x * 100, y = y * 100, title = (Q.Get(id) and Q.Get(id).t) or ("Quête " .. id) }
        end
    end
    if not point and NS.Planner and NS.QuestDB().settings.plan then
        local step = NS.Planner.Next()                -- rien de suivi : la prochaine étape du planificateur
        if step then point = { map = step.map, x = step.x, y = step.y, title = step.title } end
    end
    if not point then
        local best, bestYards
        for _, e in ipairs(Q.active or {}) do
            local p = Q.Target(e.id)
            local y = p and yardsTo(p)
            if p and y and (not best or y < bestYards) then best, bestYards = p, y end
        end
        point = best
    end
    NS.Waypoint.SetAuto(point)
end

---------------------------------------------------------------------------
-- Repères sur la carte du monde
---------------------------------------------------------------------------
local ICONS = {
    available = "Interface\\GossipFrame\\AvailableQuestIcon",
    turnin = "Interface\\GossipFrame\\ActiveQuestIcon",
    objective = "Interface\\COMMON\\Indicator-Yellow",
}

local function pinTooltip(self)
    local p = self.pin
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:AddLine(NS.Translate((p.title or ("Quête " .. p.id)) .. (p.lvl and (" [" .. p.lvl .. "]") or "")), 1, 0.82, 0.38)
    local label = (p.kind == "available" and "À prendre") or (p.kind == "turnin" and "À rendre") or "Objectif"
    GameTooltip:AddLine(NS.Translate(label .. (p.text and (" : " .. p.text) or "")), 0.9, 0.9, 0.9, true)
    GameTooltip:AddLine(NS.Translate("Clic : envoyer au GPS"), 0.6, 0.6, 0.6)
    GameTooltip:Show()
end

local function pinClick(self)
    local p = self.pin
    NS.Waypoint.Add(p.map, p.x, p.y, (p.title or "?") .. (p.text and (" — " .. p.text) or ""), true)
end

local function makePin(parent, pool, i)
    local b = pool[i]
    if b then return b end
    b = CreateFrame("Button", nil, parent)
    b.tex = b:CreateTexture(nil, "OVERLAY")
    b.tex:SetAllPoints()
    b:SetScript("OnEnter", pinTooltip)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    b:SetScript("OnClick", pinClick)
    pool[i] = b
    return b
end

local mapPool = {}
function Q.RefreshWorldMap()
    local frame = WorldMapFrame
    local child = frame and frame.ScrollContainer and frame.ScrollContainer.Child
    for _, b in ipairs(mapPool) do b:Hide() end
    if not child or not frame:IsShown() or not settings().questMap then return 0 end
    local mapID = frame.GetMapID and frame:GetMapID()
    local w, h = child:GetWidth(), child:GetHeight()
    if not mapID or not w or w <= 0 then return 0 end
    local size = math.max(12, w * 0.016)
    local pins = Q.PinsFor(mapID)
    for i, p in ipairs(pins) do
        local b = makePin(child, mapPool, i)
        b.pin = p
        b:SetFrameLevel((child:GetFrameLevel() or 1) + 20)
        b:SetSize(p.kind == "objective" and size * 0.7 or size, p.kind == "objective" and size * 0.7 or size)
        b.tex:SetTexture(ICONS[p.kind])
        b:ClearAllPoints()
        b:SetPoint("CENTER", child, "TOPLEFT", w * p.x / 100, -h * p.y / 100)
        b:Show()
    end
    return #pins
end

---------------------------------------------------------------------------
-- Repères sur la minicarte
---------------------------------------------------------------------------
local OUTDOOR = { [0] = 466.67, 400, 333.33, 266.67, 200, 133.33 }
local INDOOR = { [0] = 300, 240, 180, 120, 80, 50 }
local miniPool = {}
Q.miniPins = {}

function Q.MinimapOffset(pn, pw, tn, tw, radius, half, facing)
    local dx, dy = -(tw - pw), tn - pn            -- est à droite, nord en haut
    if facing then
        local c, s = math.cos(facing), math.sin(facing)
        dx, dy = dx * c + dy * s, -dx * s + dy * c
    end
    local d = math.sqrt(dx * dx + dy * dy)
    if d > radius then return nil end
    return dx / radius * half, dy / radius * half
end

function Q.RefreshMinimap()
    for _, b in ipairs(miniPool) do b:Hide() end
    if not Minimap or not settings().questMinimap then return 0 end
    local mapID, px, py = NS.Waypoint.PlayerPosition()
    if not mapID then return 0 end
    local pn, pw = NS.Waypoint.World(mapID, px, py)
    if not pn then return 0 end
    local zoom = Minimap.GetZoom and Minimap:GetZoom() or 0
    local indoors = IsIndoors and plain(try(IsIndoors))
    local radius = ((indoors and INDOOR or OUTDOOR)[zoom] or 466.67) / 2
    local half = (Minimap:GetWidth() or 140) / 2
    local facing = GetCVar and GetCVar("rotateMinimap") == "1" and plain(try(GetPlayerFacing)) or nil
    local shown = 0
    for _, p in ipairs(Q.miniPins) do
        local tn, tw = NS.Waypoint.World(p.map, p.x, p.y)
        local ox, oy
        if tn then ox, oy = Q.MinimapOffset(pn, pw, tn, tw, radius, half, facing) end
        if ox then
            shown = shown + 1
            local b = makePin(Minimap, miniPool, shown)
            b.pin = p
            b:SetSize(p.kind == "objective" and 9 or 13, p.kind == "objective" and 9 or 13)
            b.tex:SetTexture(ICONS[p.kind])
            b:SetFrameLevel((Minimap:GetFrameLevel() or 1) + 5)
            b:ClearAllPoints()
            b:SetPoint("CENTER", Minimap, "CENTER", ox, oy)
            b:Show()
        end
    end
    return shown
end

---------------------------------------------------------------------------
-- Bulle des monstres : « Quête : titre — objectif »
---------------------------------------------------------------------------
function Q.LinesForMob(name)
    local lines = {}
    if type(name) ~= "string" or name == "" then return lines end
    local lower = name:lower()
    for _, e in ipairs(Q.active or {}) do
        local q = Q.Get(e.id)
        for i, o in ipairs(e.objectives) do
            local known = q and q.obj and q.obj[i]
            local match = (o.text ~= "" and o.text:lower():find(lower, 1, true))
                or (known and known.mob == name)
            if match and not o.done then
                lines[#lines + 1] = string.format("%s — %s (%d/%d)", e.title or "?", o.text, o.have, o.need)
            end
        end
    end
    return lines
end

local function onUnitTooltip(tip)
    if not tip or not tip.GetUnit then return end
    local _, unit = tip:GetUnit()
    unit = plain(unit)
    if not unit or plain(try(UnitIsPlayer, unit)) then return end
    for _, line in ipairs(Q.LinesForMob(plain(try(UnitName, unit)))) do
        tip:AddLine(NS.Translate("|cffffd100!|r " .. line), 0.95, 0.85, 0.6)
    end
end

local function hookTooltip()
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
        TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Unit, onUnitTooltip)
    elseif GameTooltip and GameTooltip.HookScript then
        pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetUnit", onUnitTooltip)
    end
end

---------------------------------------------------------------------------
-- Rafraîchissement
---------------------------------------------------------------------------
local pending = false
function Q.Refresh()
    Q.ScanLog()
    local mapID = NS.Waypoint.PlayerPosition()
    Q.miniPins = Q.PinsFor(mapID)
    Q.RefreshWorldMap()
    Q.UpdateAuto()
    Q.dirty = false
end

local function soon()
    if pending then return end
    pending = true
    C_Timer.After(0.4, function() pending = false Q.Refresh() end)
end
Q.Soon = soon

function Q.Command(arg)
    local word, value = (arg or ""):lower():match("^(%S*)%s*(%S*)")
    local s = settings()
    local keys = { carte = "questMap", minicarte = "questMinimap", gps = "gpsQuest" }
    if keys[word] and (value == "on" or value == "off") then
        s[keys[word]] = (value == "on")
        NS.Log("Quêtes — " .. word .. " : " .. value)
        Q.Refresh()
        Q.RefreshMinimap()
        return
    end
    local n, givers, enders, spots = 0, 0, 0, 0
    for _, q in pairs(Q.Store().quests) do
        n = n + 1
        if q.giver then givers = givers + 1 end
        if q.ender then enders = enders + 1 end
        for _, o in pairs(q.obj or {}) do spots = spots + #(o.spots or {}) end
    end
    local packs, packed = 0, 0
    for _, pack in ipairs(NS.QuestData.For(NS.Flavor())) do
        packs = packs + 1
        for _ in pairs(pack.quests) do packed = packed + 1 end
    end
    local function out(label, text)
        if NS.Chat then NS.Chat.Field("aq", label, text) else NS.Log(label .. " : " .. text) end
    end
    out("Quêtes apprises", string.format("%d (%s) — donneurs %d, rendus %d, points d'objectifs %d",
        n, NS.Flavor(), givers, enders, spots))
    out("Paquets", string.format("%d (%d quêtes)", packs, packed))
    for _, c in ipairs(NS.QuestData.Credits(NS.Flavor())) do
        out("Données des paquets", string.format("%s (%s) — %s — merci à ses contributeurs", c.name,
            c.license or "licence ?", c.url or ""))
    end
    out("Affichage", string.format("carte %s, minicarte %s, GPS %s — /aq quetes carte|minicarte|gps on|off",
        s.questMap and "on" or "off", s.questMinimap and "on" or "off", s.gpsQuest and "on" or "off"))
end
for _, word in ipairs({ "quetes", "quêtes", "quests" }) do
    NS.commands[word] = Q.Command
    AQ.commands[word] = Q.Command
end

local ev = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_ENTERING_WORLD", "QUEST_DETAIL", "QUEST_COMPLETE", "QUEST_TURNED_IN", "QUEST_ACCEPTED",
    "QUEST_LOG_UPDATE", "QUEST_REMOVED", "ZONE_CHANGED_NEW_AREA", "ZONE_CHANGED", "SUPER_TRACKING_CHANGED",
    "QUEST_WATCH_LIST_CHANGED", "PLAYER_LOGOUT" }) do
    pcall(ev.RegisterEvent, ev, e)
end
ev:SetScript("OnEvent", function(_, event, a1, a2)
    if event == "PLAYER_LOGOUT" then
        Q.Clean()
    elseif event == "PLAYER_ENTERING_WORLD" then
        settings()
        if not Q.hooked then
            Q.hooked = true
            hookTooltip()
            if WorldMapFrame then
                WorldMapFrame:HookScript("OnShow", function() Q.RefreshWorldMap() end)
                if type(WorldMapFrame.OnMapChanged) == "function" then
                    hooksecurefunc(WorldMapFrame, "OnMapChanged", function() Q.RefreshWorldMap() end)
                end
            end
        end
        C_Timer.After(2, Q.Refresh)
    elseif event == "QUEST_DETAIL" then
        Q.LearnGiver(plain(try(GetQuestID)), plain(try(GetTitleText)), "npc")
    elseif event == "QUEST_COMPLETE" then
        Q.LearnEnder(plain(try(GetQuestID)), plain(try(GetTitleText)), "npc")
    elseif event == "QUEST_TURNED_IN" then
        local store = Q.Store()
        store.done = store.done or {}
        if a1 then store.done[a1] = true end
        soon()
    else
        soon()
    end
end)

-- La minicarte bouge avec le personnage : petit rafraîchissement régulier.
local mini = CreateFrame("Frame")
local acc = 0
mini:SetScript("OnUpdate", function(_, dt)
    acc = acc + dt
    if acc < 0.2 then return end
    acc = 0
    if #Q.miniPins > 0 or #miniPool > 0 then Q.RefreshMinimap() end
end)

Q.state = function() return { active = Q.active, mini = Q.miniPins } end
