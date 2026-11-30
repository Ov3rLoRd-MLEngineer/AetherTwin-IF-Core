-- Data.lua : paquets de données de quêtes et filtres (qui peut prendre quoi).
--
-- Deux formes de paquets, même contenu une fois chargés :
--   * en coordonnées de carte (comme la base apprise) :
--       NS.QuestData.Register("classic", { quests = { [id] = { t = "titre", lvl = 5, giver = { map, x, y }, … } } })
--   * en coordonnées du monde (sortie du script local scripts/aetherquest_data.py, jamais publiée) :
--       NS.QuestData.RegisterWorld("classic", { npcs = { [id] = { "nom", { { continent, x, y }, … } } },
--           quests = { [id] = { t = "titre", lvl = 5, min = 3, side = 1|2, races = masque, classes = masque,
--                               prev = id, start = { npc… }, finish = { npc… }, area = { { continent, x, y }, … } } } })
--     Un PNJ « objet » (coffre, plante…) a un identifiant négatif. Les points sont convertis en coordonnées de carte
--     au premier besoin (C_Map.GetMapPosFromWorldPos), puis gardés.
local _, AQ = ...
local NS = HermesAssistantNS
if not NS then return end
local try, plain = NS.try, NS.Plain

local QD = NS.QuestData or {}
NS.QuestData = QD
QD.packs = QD.packs or {}
QD.pending = QD.pending or {}

QD.credits = QD.credits or {}

local function flavorOk(flavor, data)
    return type(flavor) == "string" and type(data) == "table" and type(data.quests) == "table"
end

---------------------------------------------------------------------------
-- Étanchéité : rien d'un paquet n'entre dans la base apprise
---------------------------------------------------------------------------
-- Les paquets viennent de bases sous licence GPL : ils aident en jeu, mais la base apprise (AetherQuestDB) et tout
-- ce qu'on en exportera un jour (base communautaire) ne doivent contenir QUE ce que le jeu a montré au joueur.
-- Chaque table d'un paquet est donc marquée ; QD.Scrub retire de la base apprise toute table marquée (ou portant
-- pack = true), et toute table qui hérite d'un paquet par métatable.
local origin = setmetatable({}, { __mode = "k" })

local function mark(t)
    if type(t) ~= "table" or origin[t] then return t end
    origin[t] = true
    for _, v in pairs(t) do mark(v) end
    return t
end
QD.Mark = mark

function QD.FromPack(t)
    if type(t) ~= "table" then return false end
    if origin[t] or rawget(t, "pack") == true then return true end
    local mt = getmetatable(t)
    return type(mt) == "table" and type(mt.__index) == "table" and origin[mt.__index] == true
end

-- Retire de `t` (récursivement) tout ce qui vient d'un paquet ; renvoie le nombre de valeurs retirées.
function QD.Scrub(t, seen)
    if type(t) ~= "table" then return 0 end
    seen = seen or {}
    if seen[t] then return 0 end
    seen[t] = true
    local removed = 0
    for k, v in pairs(t) do
        if QD.FromPack(v) then
            t[k] = nil
            removed = removed + 1
        elseif type(v) == "table" then
            removed = removed + QD.Scrub(v, seen)
        end
    end
    return removed
end

-- Crédits des bases utilisées par les paquets chargés : { name, license, url }.
local function credit(flavor, data)
    local c = type(data.credit) == "table" and data.credit or nil
    if not c or type(c.name) ~= "string" then return end
    for _, known in ipairs(QD.credits[flavor] or {}) do
        if known.name == c.name then return end
    end
    QD.credits[flavor] = QD.credits[flavor] or {}
    table.insert(QD.credits[flavor], { name = c.name, license = c.license, url = c.url })
end

function QD.Credits(flavor)
    return QD.credits[flavor] or {}
end

function QD.Register(flavor, data)
    if not flavorOk(flavor, data) then return false end
    mark(data)
    credit(flavor, data)
    QD.packs[flavor] = QD.packs[flavor] or {}
    table.insert(QD.packs[flavor], data)
    if NS.Quests then NS.Quests.dirty = true end
    return true
end

function QD.RegisterWorld(flavor, data)
    if not flavorOk(flavor, data) then return false end
    mark(data)
    credit(flavor, data)
    QD.pending[flavor] = QD.pending[flavor] or {}
    table.insert(QD.pending[flavor], data)
    if NS.Quests then NS.Quests.dirty = true end
    return true
end

---------------------------------------------------------------------------
-- Monde → carte
---------------------------------------------------------------------------
local function round1(v) return math.floor(v * 10 + 0.5) / 10 end
local function vector(x, y)
    if CreateVector2D then return CreateVector2D(x, y) end
    return { x = x, y = y }
end
local function xy(pos)
    if type(pos) ~= "table" then return nil end
    if pos.GetXY then return pos:GetXY() end
    return pos.x, pos.y
end

-- (continent, x, y du monde) → carte de zone, x %, y % ; nil si le jeu ne sait pas placer le point.
function QD.ToMap(continent, wx, wy)
    if not (C_Map and C_Map.GetMapPosFromWorldPos) or not continent or not wx or not wy then return nil end
    local map, pos = NS.tryAll(C_Map.GetMapPosFromWorldPos, continent, vector(wx, wy))
    local x, y = xy(pos)
    if not map or not x then return nil end
    -- sur la carte du continent : on descend à la zone qui contient le point
    if C_Map.GetMapInfoAtPosition then
        local info = try(C_Map.GetMapInfoAtPosition, map, x, y)
        local child = type(info) == "table" and info.mapID
        if child and child ~= map then
            local m2, p2 = NS.tryAll(C_Map.GetMapPosFromWorldPos, continent, vector(wx, wy), child)
            local x2, y2 = xy(p2)
            if m2 and x2 and x2 >= 0 and x2 <= 1 and y2 >= 0 and y2 <= 1 then map, x, y = child, x2, y2 end
        end
    end
    if x < 0 or x > 1 or y < 0 or y > 1 then return nil end
    return map, round1(x * 100), round1(y * 100)
end

local function spot(p, extra)
    if type(p) ~= "table" then return nil end
    local map, x, y = QD.ToMap(p[1], p[2], p[3])
    if not map then return nil end
    local s = { map = map, x = x, y = y }
    for k, v in pairs(extra or {}) do s[k] = v end
    return s
end

-- Premier point connu parmi les PNJ de la liste (donneur ou destinataire).
local function npcSpot(data, list)
    for _, id in ipairs(list or {}) do
        local npc = data.npcs and data.npcs[id]
        if npc then
            for _, p in ipairs(npc[2] or {}) do
                local s = spot(p, { npc = id, name = npc[1] })
                if s then return s end
            end
        end
    end
    return nil
end

local function convert(data)
    local out = { quests = {}, world = true }
    for id, w in pairs(data.quests) do
        local q = { t = w.t, lvl = w.lvl, min = w.min, side = w.side, races = w.races, classes = w.classes,
            prev = w.prev, pack = true }
        q.giver = npcSpot(data, w.start)
        q.ender = npcSpot(data, w.finish)
        if w.area then
            q.area = {}
            for _, p in ipairs(w.area) do
                local s = spot(p)
                if s then q.area[#q.area + 1] = s end
            end
        end
        out.quests[id] = q
    end
    return mark(out)
end

-- Paquets prêts à l'emploi pour cette version (les paquets « monde » sont convertis au premier appel).
function QD.For(flavor)
    local waiting = QD.pending[flavor]
    if waiting and #waiting > 0 and C_Map and C_Map.GetMapPosFromWorldPos then
        QD.pending[flavor] = {}
        QD.packs[flavor] = QD.packs[flavor] or {}
        for _, data in ipairs(waiting) do table.insert(QD.packs[flavor], convert(data)) end
    end
    return QD.packs[flavor] or {}
end

---------------------------------------------------------------------------
-- Filtres : faction, race, classe, quête précédente
---------------------------------------------------------------------------
local SIDES = { Alliance = 1, Horde = 2 }

local function bit(mask, index)
    if not mask or mask == 0 or not index or index < 1 then return true end
    return math.floor(mask / 2 ^ (index - 1)) % 2 == 1
end

function QD.Player()
    local _, _, race = NS.tryAll(UnitRace, "player")
    local _, _, class = NS.tryAll(UnitClass, "player")
    return {
        side = SIDES[plain(try(UnitFactionGroup, "player")) or ""],
        race = tonumber(plain(race)),
        class = tonumber(plain(class)),
        level = plain(try(UnitLevel, "player")) or 1,
    }
end

-- true si ce personnage peut prendre la quête (les données inconnues ne bloquent jamais).
function QD.Allowed(q, who)
    if type(q) ~= "table" then return false end
    who = who or QD.Player()
    if q.side and who.side and q.side ~= who.side then return false end
    if not bit(q.races, who.race) or not bit(q.classes, who.class) then return false end
    if q.min and q.min > (who.level or 1) then return false end
    local prev = tonumber(q.prev)
    if prev and prev ~= 0 and NS.Quests then
        if prev > 0 and not NS.Quests.IsDone(prev) then return false end
        if prev < 0 and not (NS.Quests.InLog(-prev) or NS.Quests.IsDone(-prev)) then return false end
    end
    return true
end
