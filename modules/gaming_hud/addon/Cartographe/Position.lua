-- Position.lua : où est le joueur, d'après ce que le jeu donne à un addon, et rien d'autre.
--
-- Deux sources, dans cet ordre :
--   1. la carte (C_Map.GetPlayerMapPosition) : x, y en % de la carte affichée par le jeu (zone, ville, étage) ;
--   2. le monde (UnitPosition) : coordonnées du monde en mètres, avec l'identifiant de l'instance.
-- Si aucune ne répond (le jeu ferme la position dans la plupart des donjons et raids, et les valeurs « secrètes »
-- de Midnight en combat), on le dit : aucune position n'est inventée.
local C = CartographeNS
if not C then return end
local NS = C.NS
local try, plain = C.try, C.plain
local P = {}
C.Position = P

local function instanceInfo()
    local inside, kind = try(IsInInstance)
    inside, kind = plain(inside), plain(kind)
    local name, _, _, _, _, _, _, instanceID = nil, nil, nil, nil, nil, nil, nil, nil
    if GetInstanceInfo then
        name, _, _, _, _, _, _, instanceID = NS.tryAll(GetInstanceInfo)
    end
    return inside and true or false, kind, plain(instanceID), plain(name)
end

function P.MapName(mapID)
    local info = mapID and C_Map and C_Map.GetMapInfo and try(C_Map.GetMapInfo, mapID)
    return info and plain(info.name) or nil
end

-- Renvoie une table { space = "map"|"world", map, x, y, inst, kind, zone } ou nil et la raison.
function P.Get()
    local inside, kind, instanceID, instanceName = instanceInfo()
    local mapID = C_Map and C_Map.GetBestMapForUnit and plain(try(C_Map.GetBestMapForUnit, "player"))
    if mapID and C_Map.GetPlayerMapPosition then
        local pos = try(C_Map.GetPlayerMapPosition, mapID, "player")
        local x, y = pos and plain(pos.x), pos and plain(pos.y)
        if type(x) == "number" and type(y) == "number" and not (x == 0 and y == 0) then
            return { space = "map", map = mapID, x = x * 100, y = y * 100, inst = instanceID, kind = kind,
                     inside = inside, zone = P.MapName(mapID) or instanceName }
        end
    end
    if UnitPosition then
        local wy, wx, _, inst = try(UnitPosition, "player")
        wy, wx, inst = plain(wy), plain(wx), plain(inst)
        if type(wx) == "number" and type(wy) == "number" and not (wx == 0 and wy == 0) then
            return { space = "world", map = mapID, x = wx, y = wy, inst = inst or instanceID, kind = kind,
                     inside = inside, zone = instanceName or P.MapName(mapID) }
        end
    end
    if inside then return nil, "fermée par le jeu dans cette instance", instanceName end
    return nil, "indisponible pour l'instant", P.MapName(mapID)
end

-- Clé d'une carte générée : la carte du jeu (identifiant) ou, en coordonnées du monde, l'instance.
function P.Key(p)
    if not p then return nil end
    if p.space == "map" then return "m" .. tostring(p.map) end
    return "w" .. tostring(p.inst or p.map or 0)
end

function P.Describe()
    local p, reason, zone = P.Get()
    if not p then return string.format("position %s%s", reason, zone and (" (" .. zone .. ")") or "") end
    if p.space == "map" then
        return string.format("%s : %.1f, %.1f (carte du jeu)", p.zone or "?", p.x, p.y)
    end
    return string.format("%s : %.0f, %.0f m (coordonnées du monde)", p.zone or "?", p.x, p.y)
end

C.commands.diag = function()
    local p, reason, zone = P.Get()
    local inside, kind, instanceID = instanceInfo()
    C.Log("Ici : " .. P.Describe())
    C.Log(string.format("Instance : %s%s", inside and "oui" or "non",
        inside and string.format(" (%s, n° %s)", tostring(kind), tostring(instanceID)) or ""))
    local api = {}
    api[#api + 1] = "carte " .. ((C_Map and C_Map.GetPlayerMapPosition) and "oui" or "non")
    api[#api + 1] = "monde " .. (UnitPosition and "oui" or "non")
    api[#api + 1] = "orientation " .. (GetPlayerFacing and "oui" or "non")
    C.Log("Fonctions du jeu présentes : " .. table.concat(api, ", "))
    if not p then
        C.Log("Le traceur ne note rien ici (" .. reason .. (zone and (", " .. zone) or "") ..
            ") : il reprend tout seul dès que le jeu redonne la position.", "warn")
    elseif p.space == "world" then
        C.Log("Pas de carte du jeu ici, mais la position du monde répond : le Cartographe dessine sa propre carte.")
    end
end
