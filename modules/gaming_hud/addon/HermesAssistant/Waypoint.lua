-- Waypoint.lua : GPS en jeu, sans addon tiers. Flèche dorée qui pointe la destination, distance, file de points,
-- passage automatique au point suivant à l'arrivée. Toutes les versions : la position vient de C_Map (carte →
-- coordonnées du monde), l'orientation de GetPlayerFacing. Là où le jeu ne donne pas la position (certaines
-- instances, valeurs secrètes en combat sur Midnight), la flèche affiche « position indisponible » et attend.
--
--   /ha way x y [titre]                point dans la zone actuelle
--   /ha way carte x y [titre]          point sur une carte précise (identifiant uiMapID)
--   /ha way 37 45 60 A; 37 50 52 B     plusieurs points d'un coup (itinéraire donné par WoW Assistant / Hermes)
--   /ha way list | next | clear | quest
local ADDON_NAME, NS = ...
local T = NS.Theme
local W = {}
NS.Waypoint = W

local ARRIVAL_YARDS = 8
local try, plain = NS.try, NS.Plain

local function queue()
    local db = NS.AccountDB()
    db.waypoints = db.waypoints or {}
    return db.waypoints
end

-- Coordonnées du monde (nord, ouest, continent) d'un point de carte en pourcentage.
local function world(mapID, x, y)
    if not (C_Map and C_Map.GetWorldPosFromMapPos) then return nil end
    local vec = CreateVector2D and CreateVector2D(x / 100, y / 100) or { x = x / 100, y = y / 100 }
    local continent, pos = try(C_Map.GetWorldPosFromMapPos, mapID, vec)
    if not pos then return nil end
    local north, west = plain(pos.x), plain(pos.y)
    if type(north) ~= "number" or type(west) ~= "number" then return nil end
    return north, west, continent
end

W.World = world

function W.PlayerPosition()
    local mapID = C_Map and C_Map.GetBestMapForUnit and plain(try(C_Map.GetBestMapForUnit, "player"))
    if not mapID then return nil end
    local pos = C_Map.GetPlayerMapPosition and try(C_Map.GetPlayerMapPosition, mapID, "player")
    if not pos then return nil end
    local x, y = plain(pos.x), plain(pos.y)
    if type(x) ~= "number" or type(y) ~= "number" or (x == 0 and y == 0) then return nil end
    return mapID, x * 100, y * 100
end

-- Distance (mètres) et angle relatif (radians, sens trigonométrique depuis l'avant du personnage).
function W.Bearing(point)
    local mapID, px, py = W.PlayerPosition()
    if not mapID then return nil, "position indisponible" end
    local pn, pw, pc = world(mapID, px, py)
    local tn, tw, tc = world(point.map, point.x, point.y)
    if not pn or not tn then return nil, "position indisponible" end
    if pc and tc and pc ~= tc then return nil, "sur un autre continent" end
    local dn, dw = tn - pn, tw - pw
    local yards = math.sqrt(dn * dn + dw * dw)
    local facing = plain(try(GetPlayerFacing))
    local angle = math.atan2 and math.atan2(dw, dn) or math.atan(dw, dn)
    return yards, nil, facing and (angle - facing) or nil
end

---------------------------------------------------------------------------
-- La flèche
---------------------------------------------------------------------------
local arrow
local function buildArrow()
    if arrow then return end
    local f = CreateFrame("Button", "HermesAssistantArrow", UIParent)
    f:SetSize(120, 110)
    local s = NS.AccountDB().settings
    if s.arrowPos then f:SetPoint(s.arrowPos[1], UIParent, s.arrowPos[1], s.arrowPos[2], s.arrowPos[3])
    else f:SetPoint("TOP", 0, -140) end
    f:SetMovable(true)
    f:EnableMouse(true)
    f:SetClampedToScreen(true)
    f:RegisterForDrag("LeftButton")
    f:RegisterForClicks("RightButtonUp")
    f:SetScript("OnDragStart", f.StartMoving)
    f:SetScript("OnDragStop", function(self)
        self:StopMovingOrSizing()
        local point, _, _, x, y = self:GetPoint()
        NS.AccountDB().settings.arrowPos = { point, x, y }
    end)
    f:SetScript("OnClick", function() W.Next(true) end)
    f.tex = f:CreateTexture(nil, "ARTWORK")
    f.tex:SetTexture(NS.media .. "arrow.tga")
    T.TintGold(f.tex)
    f.tex:SetSize(56, 56)
    f.tex:SetPoint("TOP", 0, -2)
    f.title = T.Title(f, 13)
    f.title:SetPoint("TOP", f.tex, "BOTTOM", 0, -2)
    f.title:SetWidth(220)
    f.dist = T.Text(f, 12)
    f.dist:SetPoint("TOP", f.title, "BOTTOM", 0, -2)
    f.dist:SetJustifyH("CENTER")
    f:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
        GameTooltip:AddLine("GPS Hermes", 1, 0.82, 0.38)
        local q = queue()
        for i, p in ipairs(q) do
            GameTooltip:AddLine(string.format("%d. %s (%.1f, %.1f)", i, p.title or "?", p.x, p.y), 0.9, 0.9, 0.9)
            if i >= 8 then break end
        end
        GameTooltip:AddLine(NS.Translate("Glisser : déplacer — clic droit : point suivant"), 0.6, 0.6, 0.6)
        GameTooltip:Show()
    end)
    f:SetScript("OnLeave", function() GameTooltip:Hide() end)
    local elapsed = 0
    f:SetScript("OnUpdate", function(self, dt)
        elapsed = elapsed + dt
        if elapsed < 0.05 then return end
        elapsed = 0
        local point, kind = W.Current()
        if not point then self:Hide() return end
        local yards, why, rel = W.Bearing(point)
        if not yards then
            self.tex:SetVertexColor(0.5, 0.5, 0.5)
            self.tex:SetRotation(0)
            if why == "sur un autre continent" and NS.Carto and NS.Carto.Landmarks then
                why = why .. " — /carto vol : maître de vol le plus proche"     -- Cartographe installé
            end
            self.dist:SetText(NS.Translate(why))
            return
        end
        if yards <= ARRIVAL_YARDS then
            if kind == "manual" then
                T.Alert("GPS : arrivé — " .. (point.title or ""), true)
                W.Next(false)
            elseif kind == "guide" then
                W.guidePoint = nil
                if NS.Guides and NS.Guides.Arrived then NS.Guides.Arrived(point) end
                W.Refresh()
            else
                point.reached = true                   -- quête : on attend le prochain objectif
                W.Refresh()
            end
            return
        end
        self.tex:SetVertexColor(1, 1, 1)
        if rel then
            self.tex:SetRotation(rel)
            -- plus la flèche est dans l'axe, plus elle est verte : on sait qu'on va dans le bon sens
            local off = math.abs(((rel + math.pi) % (2 * math.pi)) - math.pi) / math.pi
            self.tex:SetVertexColor(1 - 0.5 * (1 - off), 1, 1 - 0.6 * (1 - off))
        end
        local meters = yards * 0.9144
        self.dist:SetText(meters >= 1000 and string.format("%.1f km", meters / 1000) or string.format("%d m", meters))
    end)
    f:Hide()
    arrow = f
end

-- Trois sources, dans cet ordre : vos points (/ha way), le parcours en cours, la quête suivie (automatique).
W.guidePoint, W.autoPoint = nil, nil

function W.Current()
    if queue()[1] then return queue()[1], "manual" end
    if W.guidePoint then return W.guidePoint, "guide" end
    if W.autoPoint and not W.autoPoint.reached and NS.AccountDB().settings.gpsQuest ~= false then
        return W.autoPoint, "quest"
    end
    return nil
end

local shownPoint
local function show()
    buildArrow()
    local point, kind = W.Current()
    if not point then
        arrow:Hide()
        shownPoint = nil
        return
    end
    local more = (kind == "manual" and #queue() > 1) and string.format(" |cff999999(+%d)|r", #queue() - 1) or ""
    local prefix = (kind == "quest" and "|cffffd100!|r ") or (kind == "guide" and "|cff9fd0ff»|r ") or ""
    arrow.title:SetText(NS.Translate(prefix .. (point.title or string.format("%.1f, %.1f", point.x, point.y)) .. more))
    arrow:Show()
    if shownPoint == point then return end
    shownPoint = point
    -- point du jeu (marqueur sur la carte et le bord de l'écran) là où l'API existe
    if C_Map and C_Map.SetUserWaypoint and UiMapPoint and UiMapPoint.CreateFromCoordinates then
        if pcall(C_Map.SetUserWaypoint, UiMapPoint.CreateFromCoordinates(point.map, point.x / 100, point.y / 100))
            and C_SuperTrack and C_SuperTrack.SetSuperTrackedUserWaypoint then
            pcall(C_SuperTrack.SetSuperTrackedUserWaypoint, true)
        end
    end
end

W.Refresh = function() show() end

-- Point d'un parcours (Guides.lua) ou de la quête suivie (Quests.lua) ; nil l'efface.
function W.SetGuide(point) W.guidePoint = point show() end
function W.SetAuto(point)
    local old = W.autoPoint
    if old and point and old.map == point.map and math.abs(old.x - point.x) < 0.3 and math.abs(old.y - point.y) < 0.3
        and old.title == point.title then
        return                                     -- même cible : on ne relance pas l'alerte d'arrivée
    end
    W.autoPoint = point
    show()
end

function W.Add(mapID, x, y, title, front)
    if not (mapID and x and y) then return false end
    local point = { map = mapID, x = x, y = y, title = title, added = time and time() or 0 }
    local info = C_Map and C_Map.GetMapInfo and try(C_Map.GetMapInfo, mapID)
    point.zone = info and info.name or nil
    if front then table.insert(queue(), 1, point) else table.insert(queue(), point) end
    show()
    return true
end

function W.Next(manual)
    table.remove(queue(), 1)
    if #queue() == 0 then
        if C_Map and C_Map.ClearUserWaypoint then pcall(C_Map.ClearUserWaypoint) end
        if manual then NS.Log("GPS : plus aucun point.") end
    end
    show()
end

function W.Clear()
    wipe(queue())
    if C_Map and C_Map.ClearUserWaypoint then pcall(C_Map.ClearUserWaypoint) end
    show()
    NS.Log("GPS : points effacés.")
end

-- Quête suivie : notre base de quêtes (Quests.lua) d'abord ; puis le jeu (Retail : C_QuestLog.GetNextWaypoint) ;
-- en dernier recours Questie s'il est installé (lu à l'exécution, rien de Questie n'est copié dans l'addon).
function W.FollowQuest(questID)
    if not questID and C_SuperTrack and C_SuperTrack.GetSuperTrackedQuestID then
        questID = plain(try(C_SuperTrack.GetSuperTrackedQuestID))
        if questID == 0 then questID = nil end
    end
    if not questID and GetQuestIndexForWatch and GetQuestLogTitle then
        local index = try(GetQuestIndexForWatch, 1)
        if index then questID = select(8, try(GetQuestLogTitle, index)) end
    end
    if not questID and C_QuestLog and C_QuestLog.GetQuestIDForQuestWatchIndex then
        questID = try(C_QuestLog.GetQuestIDForQuestWatchIndex, 1)
    end
    if not questID then NS.Log("GPS : aucune quête suivie.") return end
    local title = C_QuestLog and C_QuestLog.GetTitleForQuestID and try(C_QuestLog.GetTitleForQuestID, questID)
    -- notre propre base de quêtes d'abord (apprise en jouant, ou paquets de données)
    local own = NS.Quests and NS.Quests.Target(questID)
    if own then
        W.Add(own.map, own.x, own.y, own.title, true)
        return
    end
    if C_QuestLog and C_QuestLog.GetNextWaypoint then
        local mapID, x, y = try(C_QuestLog.GetNextWaypoint, questID)
        if mapID and x and y then
            W.Add(mapID, x * 100, y * 100, title or ("Quête " .. questID), true)
            return
        end
    end
    if C_QuestLog and C_QuestLog.GetQuestsOnMap then
        local mapID = W.PlayerPosition()
        for _, q in ipairs(mapID and try(C_QuestLog.GetQuestsOnMap, mapID) or {}) do
            if q.questID == questID and q.x and q.y then
                W.Add(mapID, q.x * 100, q.y * 100, title or ("Quête " .. questID), true)
                return
            end
        end
    end
    local info = NS.A and NS.A.QuestieInfo and NS.A:QuestieInfo(questID)
    if info and info.way then
        W.Add(info.way.map, info.way.x, info.way.y, (title or ("Quête " .. questID)) .. " — " .. (info.finisher or ""), true)
        return
    end
    NS.Log("GPS : pas de position connue pour cette quête (installez Questie sur Classic / WoW Forever).")
end

local function parseOne(text)
    local nums, rest = {}, {}
    for tok in text:gmatch("%S+") do
        local n = (#rest == 0 and #nums < 3) and tonumber((tok:gsub("^#", ""):gsub(",", "."))) or nil
        if n then nums[#nums + 1] = n else rest[#rest + 1] = tok end
    end
    local mapID, x, y
    if #nums == 3 then mapID, x, y = nums[1], nums[2], nums[3]
    elseif #nums == 2 then mapID, x, y = W.PlayerPosition(), nums[1], nums[2] end
    if not (mapID and x and y and x >= 0 and x <= 100 and y >= 0 and y <= 100) then return nil end
    return math.floor(mapID), x, y, (#rest > 0) and table.concat(rest, " ") or nil
end

function W.Command(arg)
    arg = (arg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word = arg:lower()
    if word == "clear" or word == "reset" then W.Clear() return end
    if word == "next" then W.Next(true) return end
    if word == "quest" or word == "quete" or word == "quête" then W.FollowQuest() return end
    if word == "auto on" or word == "auto off" then
        NS.AccountDB().settings.gpsQuest = (word == "auto on")
        NS.Log("GPS automatique des quêtes : " .. (word == "auto on" and "activé" or "désactivé"))
        if NS.Quests and NS.Quests.UpdateAuto then NS.Quests.UpdateAuto() end
        show()
        return
    end
    if word == "" or word == "list" then
        if #queue() == 0 then NS.Log("GPS : aucun point. /ha way x y [titre]") end
        for i, p in ipairs(queue()) do
            NS.Log(string.format("%d. %s — %s %.1f %.1f", i, p.title or "?", p.zone or tostring(p.map), p.x, p.y))
        end
        return
    end
    local added = 0
    for part in arg:gmatch("[^;]+") do
        local mapID, x, y, title = parseOne(part)
        if mapID and W.Add(mapID, x, y, title) then added = added + 1 end
    end
    if added == 0 then
        NS.Log("Usage : /ha way [carte] x y [titre]  (plusieurs : séparés par ;)  — /ha way list | next | clear | quest")
    else
        local p = queue()[#queue()]
        NS.Log(string.format("Point de route : %s %.1f %.1f", p.zone or tostring(p.map), p.x, p.y)
            .. (added > 1 and string.format(" (+%d)", added - 1) or ""))
    end
end

NS.commands.gps = W.Command

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_ENTERING_WORLD")
ev:SetScript("OnEvent", function() C_Timer.After(1, show) end)
