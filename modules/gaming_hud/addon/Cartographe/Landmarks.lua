-- Landmarks.lua : repères appris en jouant, jamais copiés d'une base extérieure.
--
--   vol         maîtres de vol : la liste du jeu à l'ouverture de la carte des vols (C_TaxiMap), sinon votre position
--   marchand, reparation, entraineur, banque, courrier, hv, auberge : la position du joueur quand la fenêtre s'ouvre
--   herbe, minerai : la position d'une récolte réussie (nom du sort lu dans le jeu) et ce qui a été ramassé
--   rare, tresor : les vignettes que le jeu montre sur la minicarte (Retail : C_VignetteInfo)
--
--   CartographeDB.landmarks[version] = { { kind, map, x, y, name, seen, n } }   (x, y en % de la carte du jeu)
local C = CartographeNS
if not C then return end
local NS = C.NS
local try, plain = C.try, C.plain
local L = {}
C.Landmarks = L
L.MERGE = 1.2           -- deux repères du même type à moins de 1,2 % l'un de l'autre : le même endroit
L.MAX = 6000

L.KINDS = {
    vol = { label = "Maître de vol", color = "7fd1ff", icon = "Interface\\Minimap\\Tracking\\FlightMaster" },
    marchand = { label = "Marchand", color = "e8d27a", icon = "Interface\\Minimap\\Tracking\\Food" },
    reparation = { label = "Réparation", color = "c0c0c0", icon = "Interface\\Minimap\\Tracking\\Repair" },
    entraineur = { label = "Entraîneur", color = "c9a7ff", icon = "Interface\\Minimap\\Tracking\\Class" },
    banque = { label = "Banque", color = "ffd100", icon = "Interface\\Minimap\\Tracking\\Banker" },
    courrier = { label = "Boîte aux lettres", color = "ffffff", icon = "Interface\\Minimap\\Tracking\\Mailbox" },
    hv = { label = "Hôtel des ventes", color = "ffb347", icon = "Interface\\Minimap\\Tracking\\Auctioneer" },
    auberge = { label = "Auberge", color = "ff9f7f", icon = "Interface\\Minimap\\Tracking\\Innkeeper" },
    herbe = { label = "Herbe", color = "66dd66", icon = "Interface\\Icons\\INV_Misc_Herb_07" },
    minerai = { label = "Minerai", color = "d9a066", icon = "Interface\\Icons\\INV_Ore_Copper_01" },
    rare = { label = "Rare", color = "ff6666", icon = "Interface\\Minimap\\ObjectIconsAtlas" },
    tresor = { label = "Trésor", color = "ffe066", icon = "Interface\\Icons\\INV_Misc_Bag_10" },
}
L.ALIASES = { ["réparation"] = "reparation", ["entraîneur"] = "entraineur", taxi = "vol", herbes = "herbe",
              minerais = "minerai", ["trésor"] = "tresor", rares = "rare", poste = "courrier" }

function L.Book()
    local db = C.DB()
    local flavor = C.Flavor()
    db.landmarks[flavor] = db.landmarks[flavor] or {}
    return db.landmarks[flavor]
end

function L.Count()
    local n = 0
    for _, book in pairs(C.DB().landmarks) do n = n + #book end
    return n
end

-- Ajoute (ou rafraîchit) un repère ; renvoie le repère et true s'il est nouveau.
function L.Add(kind, map, x, y, name)
    if not (L.KINDS[kind] and map and x and y) then return nil end
    if not C.Settings().landmarks then return nil end
    local book = L.Book()
    for _, r in ipairs(book) do
        if r.kind == kind and r.map == map and math.abs(r.x - x) < L.MERGE and math.abs(r.y - y) < L.MERGE then
            r.seen, r.n = time and time() or 0, (r.n or 1) + 1
            if name and name ~= "" then r.name = name end
            return r, false
        end
    end
    if #book >= L.MAX then table.remove(book, 1) end
    local r = { kind = kind, map = map, x = math.floor(x * 10 + 0.5) / 10, y = math.floor(y * 10 + 0.5) / 10,
                name = name, seen = time and time() or 0, n = 1 }
    book[#book + 1] = r
    if C.WorldMap and C.WorldMap.Refresh then C.WorldMap.Refresh() end
    return r, true
end

-- Au pied du joueur (fenêtre de marchand ouverte, récolte…) : la carte du jeu seulement, sinon rien.
function L.Here(kind, name)
    local p = C.Position.Get()
    if not p or p.space ~= "map" then return nil end
    return L.Add(kind, p.map, p.x, p.y, name)
end

local function npcName() return plain(try(UnitName, "npc")) end

-- Maîtres de vol : la liste que le jeu donne pour la carte du continent (ceux qu'on connaît)
function L.LearnTaxi()
    local learned = 0
    local p = C.Position.Get()
    local mapID = C_Map and C_Map.GetBestMapForUnit and plain(try(C_Map.GetBestMapForUnit, "player"))
    if C_TaxiMap and C_TaxiMap.GetAllTaxiNodes and mapID then
        local nodes = try(C_TaxiMap.GetAllTaxiNodes, mapID)
        for _, node in ipairs(type(nodes) == "table" and nodes or {}) do
            local pos = node.position
            local x, y = pos and plain(pos.x), pos and plain(pos.y)
            local state = plain(node.state)
            local unreachable = Enum and Enum.FlightPathState and state == Enum.FlightPathState.Unreachable
            if type(x) == "number" and type(y) == "number" and not unreachable then
                local _, new = L.Add("vol", mapID, x * 100, y * 100, plain(node.name))
                if new then learned = learned + 1 end
            end
        end
    end
    if learned == 0 and p and p.space == "map" then
        local _, new = L.Add("vol", p.map, p.x, p.y, npcName())
        if new then learned = 1 end
    end
    if learned > 0 then C.Log(string.format("%d maître(s) de vol appris.", learned)) end
    return learned
end

-- Récolte : le nom du sort lancé (lu dans le jeu, aucun identifiant écrit en dur)
L.GATHER = {
    { kind = "herbe", words = { "herbe", "herbal", "herb" } },
    { kind = "minerai", words = { "minière", "miniere", "minage", "mining" } },
}
function L.GatherKind(spellName)
    if type(spellName) ~= "string" then return nil end
    local lower = spellName:lower()
    for _, g in ipairs(L.GATHER) do
        for _, w in ipairs(g.words) do if lower:find(w, 1, true) then return g.kind end end
    end
    return nil
end

local function spellName(id)
    if C_Spell and C_Spell.GetSpellName then return plain(try(C_Spell.GetSpellName, id)) end
    return plain(try(GetSpellInfo, id))
end

-- Rares et trésors : les vignettes que le jeu affiche
function L.LearnVignette(guid)
    if not (C_VignetteInfo and C_VignetteInfo.GetVignetteInfo and C_VignetteInfo.GetVignettePosition) then return end
    local info = try(C_VignetteInfo.GetVignetteInfo, guid)
    if not info or not plain(info.onMinimap) and not plain(info.onWorldMap) then return end
    local mapID = C_Map and C_Map.GetBestMapForUnit and plain(try(C_Map.GetBestMapForUnit, "player"))
    local pos = mapID and try(C_VignetteInfo.GetVignettePosition, guid, mapID)
    local x, y = pos and plain(pos.x), pos and plain(pos.y)
    if type(x) ~= "number" or type(y) ~= "number" then return end
    local atlas = (plain(info.atlasName) or ""):lower()
    local kind = (atlas:find("treasure", 1, true) or atlas:find("chest", 1, true)) and "tresor" or "rare"
    local _, new = L.Add(kind, mapID, x * 100, y * 100, plain(info.name))
    return new
end

-- Repères triés par distance au joueur (même continent), d'un type ou de tous
function L.Nearest(kind, max)
    local p = C.Position.Get()
    if not p or p.space ~= "map" then return {}, "position indisponible" end
    local W = NS.Waypoint
    local pn, pw, pc = W.World(p.map, p.x, p.y)
    local list = {}
    for _, r in ipairs(L.Book()) do
        if not kind or r.kind == kind then
            local tn, tw, tc = W.World(r.map, r.x, r.y)
            if pn and tn and (not pc or not tc or pc == tc) then
                list[#list + 1] = { r = r, yards = math.sqrt((tn - pn) ^ 2 + (tw - pw) ^ 2) }
            elseif r.map == p.map then
                list[#list + 1] = { r = r, yards = math.sqrt((r.x - p.x) ^ 2 + (r.y - p.y) ^ 2) * 10 }
            end
        end
    end
    table.sort(list, function(a, b) return a.yards < b.yards end)
    while max and #list > max do table.remove(list) end
    return list
end

function L.Label(r)
    local k = L.KINDS[r.kind]
    return string.format("|cff%s%s|r%s", k.color, k.label, r.name and (" — " .. r.name) or "")
end

C.commands.reperes = function(arg)
    local word, rest = (arg or ""):lower():match("^(%S*)%s*(.*)$")
    if word == "carte" then
        local s = C.Settings()
        s.mapPins = C.OnOff(rest, s.mapPins)
        if C.WorldMap then C.WorldMap.Refresh() end
        C.Log(s.mapPins and "Repères affichés sur la carte du monde." or "Repères masqués sur la carte du monde.")
        return
    end
    if word == "on" or word == "off" then
        C.Settings().landmarks = word == "on"
        C.Log(word == "on" and "Les repères s'apprennent en jouant." or "Apprentissage des repères arrêté.")
        return
    end
    local kind = word ~= "" and (L.ALIASES[word] or word) or nil
    if kind and not L.KINDS[kind] then C.Log("Type inconnu : " .. word .. " (voir /carto aide reperes).", "warn") return end
    local list, why = L.Nearest(kind, 8)
    if #list == 0 then
        C.Log(why and ("Position " .. why .. ".") or "Aucun repère connu ici pour l'instant : ils s'apprennent en jouant.")
        return
    end
    for _, e in ipairs(list) do
        C.Log(string.format("%s : %.1f, %.1f (%s, ~%d m)", L.Label(e.r), e.r.x, e.r.y,
            C.Position.MapName(e.r.map) or "?", e.yards))
    end
end

-- GPS : le maître de vol connu le plus proche (utile quand la destination est sur un autre continent)
function L.GoTaxi()
    local list = L.Nearest("vol", 1)
    local e = list[1]
    if not e then
        C.Log("Aucun maître de vol connu sur ce continent : ouvrez la carte des vols chez l'un d'eux pour les apprendre.")
        return false
    end
    NS.Waypoint.Add(e.r.map, e.r.x, e.r.y, "Maître de vol" .. (e.r.name and (" — " .. e.r.name) or ""), true)
    C.Log(string.format("GPS : maître de vol %s (~%d m).", e.r.name or "", e.yards))
    return true
end
C.commands.vol = function() L.GoTaxi() end

local gatherAt
local ev = CreateFrame("Frame")
for _, e in ipairs({ "TAXIMAP_OPENED", "MERCHANT_SHOW", "TRAINER_SHOW", "BANKFRAME_OPENED", "MAIL_SHOW",
                     "AUCTION_HOUSE_SHOW", "CONFIRM_BINDER", "UNIT_SPELLCAST_SUCCEEDED", "LOOT_OPENED",
                     "VIGNETTE_MINIMAP_UPDATED" }) do
    pcall(ev.RegisterEvent, ev, e)
end
ev:SetScript("OnEvent", function(_, event, a, _, c)
    if event == "TAXIMAP_OPENED" then L.LearnTaxi()
    elseif event == "MERCHANT_SHOW" then
        L.Here("marchand", npcName())
        if plain(try(CanMerchantRepair)) then L.Here("reparation", npcName()) end
    elseif event == "TRAINER_SHOW" then L.Here("entraineur", npcName())
    elseif event == "BANKFRAME_OPENED" then L.Here("banque", npcName())
    elseif event == "MAIL_SHOW" then L.Here("courrier")
    elseif event == "AUCTION_HOUSE_SHOW" then L.Here("hv", npcName())
    elseif event == "CONFIRM_BINDER" then L.Here("auberge", npcName())
    elseif event == "UNIT_SPELLCAST_SUCCEEDED" then
        if a == "player" then
            local kind = L.GatherKind(spellName(plain(c)))
            if kind then gatherAt = { kind = kind, t = GetTime and GetTime() or 0 } end
        end
    elseif event == "LOOT_OPENED" then
        if gatherAt and (GetTime and GetTime() or 0) - gatherAt.t < 5 then
            local item = GetLootSlotInfo and select(2, NS.tryAll(GetLootSlotInfo, 1)) or nil
            L.Here(gatherAt.kind, plain(item))
        end
        gatherAt = nil
    elseif event == "VIGNETTE_MINIMAP_UPDATED" then
        if a then L.LearnVignette(a) end
    end
end)
