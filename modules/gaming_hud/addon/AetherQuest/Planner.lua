-- Planner.lua : la prochaine étape conseillée, calculée en direct (toutes les versions du jeu).
--
-- Candidats : rendre une quête terminée, avancer un objectif, prendre une quête disponible (base apprise et paquets,
-- filtrée par faction, race, classe, niveau et quête précédente). Chacun a un coût : la distance, pondérée par ce
-- que l'étape rapporte (rendre d'abord : l'expérience tombe tout de suite), plus une pénalité pour les quêtes trop
-- hautes ou presque grises. Le moins cher gagne : c'est un plus proche voisin, recalculé à chaque changement.
-- Sur Retail, le jeu donne en plus les lignes de quêtes de la carte (C_QuestLine) et le chemin des quêtes en cours
-- (C_QuestLog.GetNextWaypoint) : la campagne passe devant.
local _, AQ = ...
local NS = HermesAssistantNS
if not NS then return end
local try, plain = NS.try, NS.Plain

local P = {}
NS.Planner = P

P.WEIGHT = { turnin = 0.6, objective = 0.9, available = 1.0, campaign = 0.7 }
P.ABOVE = 3          -- niveaux au-dessus du joueur encore proposés
P.GREY = 6           -- niveaux en dessous : au-delà, la quête ne rapporte presque plus rien
P.PER_LEVEL = 120    -- pénalité (en mètres) par niveau d'écart à la zone idéale
P.FAR = 100000       -- point sur un autre continent ou distance inconnue

local function maxLog()
    local n = C_QuestLog and C_QuestLog.GetMaxNumQuestsCanAccept and plain(try(C_QuestLog.GetMaxNumQuestsCanAccept))
    if n and n > 0 then return n end
    local flavor = NS.Flavor()
    return (flavor == "classic" or flavor == "forever") and 20 or 25
end

local function levelPenalty(qlvl, level)
    if not qlvl then return 0 end
    if qlvl > level + 1 then return (qlvl - level - 1) * P.PER_LEVEL end
    if qlvl < level - 2 then return (level - 2 - qlvl) * P.PER_LEVEL / 2 end
    return 0
end

local function add(out, kind, id, point, title, weight, penalty)
    if not point or not point.map or not point.x or not point.y then return end
    local yards = NS.Quests.YardsTo(point)
    local cost = (yards or P.FAR) * weight + (penalty or 0)
    out[#out + 1] = { kind = kind, id = id, map = point.map, x = point.x, y = point.y, title = title,
        yards = yards, cost = cost }
end

-- Lignes de quêtes disponibles sur la carte (Retail) : { questID, questName, x, y (0..1), isCampaign… }
local function retailLines(mapID)
    if not (C_QuestLine and C_QuestLine.GetAvailableQuestLines) or not mapID then return {} end
    if C_QuestLine.RequestQuestLinesForMap then try(C_QuestLine.RequestQuestLinesForMap, mapID) end
    local lines = try(C_QuestLine.GetAvailableQuestLines, mapID)
    return type(lines) == "table" and lines or {}
end

function P.Candidates()
    local Q = NS.Quests
    local out = {}
    if not Q then return out end
    local who = NS.QuestData.Player()
    local level = who.level or 1
    local log = Q.active or Q.ScanLog()
    local seen = {}
    for _, e in ipairs(log) do
        seen[e.id] = true
        local q = Q.Get(e.id) or {}
        local title = q.t or e.title or ("Quête " .. e.id)
        local before = #out
        if e.complete then
            if q.ender then
                add(out, "turnin", e.id, q.ender, title .. " — rendre à " .. (q.ender.name or "?"), P.WEIGHT.turnin)
            end
        else
            for i, o in ipairs(e.objectives or {}) do
                if not o.done then
                    for _, s in ipairs(Q.ObjectiveSpots(q, i) or {}) do
                        add(out, "objective", e.id, s, title .. " — " .. (o.text or ""), P.WEIGHT.objective)
                    end
                end
            end
        end
        if #out == before and C_QuestLog and C_QuestLog.GetNextWaypoint then
            local mapID, x, y = NS.tryAll(C_QuestLog.GetNextWaypoint, e.id)
            if mapID and x and y then
                add(out, e.complete and "turnin" or "objective", e.id, { map = mapID, x = x * 100, y = y * 100 },
                    title, e.complete and P.WEIGHT.turnin or P.WEIGHT.objective)
            end
        end
    end
    if #log >= maxLog() then return out end                  -- journal plein : finir avant de prendre
    for id, q in pairs(Q.All()) do
        if not seen[id] and q.giver and (not q.lvl or (q.lvl <= level + P.ABOVE and q.lvl >= level - P.GREY))
            and not Q.IsDone(id) and NS.QuestData.Allowed(q, who) then
            seen[id] = true
            add(out, "available", id, q.giver, (q.t or ("Quête " .. id)) .. " — " .. (q.giver.name or "donneur"),
                P.WEIGHT.available, levelPenalty(q.lvl, level))
        end
    end
    local mapID = NS.Waypoint.PlayerPosition()
    for _, line in ipairs(retailLines(mapID)) do
        local id = line.questID
        if id and not seen[id] and line.x and line.y and not line.isHidden and not Q.IsDone(id) then
            seen[id] = true
            add(out, "available", id, { map = mapID, x = line.x * 100, y = line.y * 100 },
                (line.questName or ("Quête " .. id)) .. (line.questLineName and (" — " .. line.questLineName) or ""),
                line.isCampaign and P.WEIGHT.campaign or P.WEIGHT.available)
        end
    end
    return out
end

function P.Next()
    local best
    for _, c in ipairs(P.Candidates()) do
        if not best or c.cost < best.cost then best = c end
    end
    return best
end

local VERBS = { turnin = "Rendre", objective = "Objectif", available = "Prendre" }

function P.Describe(step)
    step = step or P.Next()
    if not step then return "Rien à proposer ici pour l'instant (la base se remplit en jouant, ou avec un paquet de données)." end
    local dist = step.yards and string.format(" (≈ %d m)", math.floor(step.yards + 0.5)) or ""
    return string.format("Prochaine étape — %s : %s%s", VERBS[step.kind] or step.kind, step.title or "?", dist)
end

function P.Go()
    local step = P.Next()
    AQ.Log(P.Describe(step))
    if step and NS.Waypoint.Add then NS.Waypoint.Add(step.map, step.x, step.y, step.title, true) end
    return step
end

function P.Command(arg)
    local word = (arg or ""):lower():match("^(%S*)")
    if word == "on" or word == "off" then
        NS.QuestDB().settings.plan = (word == "on")
        AQ.Log("Planificateur pour le GPS : " .. (word == "on" and "activé" or "désactivé"))
        if NS.Quests and NS.Quests.UpdateAuto then NS.Quests.UpdateAuto() end
        return
    end
    AQ.Log(P.Describe())
end

AQ.commands.suivant = P.Go
AQ.commands.next = P.Go
AQ.commands.plan = P.Command
