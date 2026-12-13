-- Guides.lua : parcours de montée de niveau d'Aether Quest (gratuits ; écrits par nous, enregistrés par vous, ou
-- générés sur votre PC par le script local à partir d'une base de données d'émulateur : ceux-là sont marqués
-- « généré, à vérifier » et ne sont jamais publiés).
--
-- Un parcours est une liste d'étapes. Chaque étape peut porter :
--   goto = { carte, x, y }   aller à ce point (le GPS le suit) ; sans goto, le point vient de la quête de l'étape
--                            (donneur pour prendre, zone des objectifs pour finir, destinataire pour rendre)
--   accept = idQuête         prendre la quête          (validée quand elle est dans le journal ou faite)
--   complete = idQuête       finir ses objectifs       (validée quand elle est terminée)
--   turnin = idQuête         rendre la quête           (validée quand le jeu la marque faite)
--   level = n                atteindre le niveau n
--   hearth = "lieu"          pierre de foyer   ·   fly = "lieu"   trajet aérien
--   note = "texte"           conseil affiché ; une étape sans condition se valide à l'arrivée au point ou à la main
--
--   NS.Guides.Register({ id = "...", title = "...", flavor = "classic", faction = "Alliance", steps = { ... } })
--   (zone = true : le titre prend le nom de la zone du premier donneur, suivi de levels, ex. « 1–10 »)
--
--   /aq parcours                       liste des parcours et brouillons        (ou /ha parcours)
--   /aq parcours <n°|id>               lancer      ·   /aq parcours stop | suivant | precedent
--   /aq parcours rec [nom]             enregistrer votre propre parcours (positions + quêtes prises et rendues)
--   /aq parcours note <texte>          ajouter une note à l'enregistrement  ·  /aq parcours fin   le ranger
local _, AQ = ...
local NS = HermesAssistantNS
if not NS then return end
local T = NS.Theme
local G = { list = {} }
NS.Guides = G
local try, plain = NS.try, NS.Plain

function G.Register(guide)
    if type(guide) ~= "table" or type(guide.id) ~= "string" or type(guide.steps) ~= "table" then return false end
    -- guide extérieur (external = true) : affiché et suivi, mais jamais recopié dans la base apprise ni exporté
    if guide.external then for _, st in ipairs(guide.steps) do st.external = true end end
    for i, g in ipairs(G.list) do
        if g.id == guide.id then G.list[i] = guide return true end
    end
    table.insert(G.list, guide)
    return true
end

-- Parcours d'exemple : il montre le format sans inventer de quête.
G.Register({
    id = "exemple",
    title = "Exemple — prise en main des parcours",
    steps = {
        { note = "Les parcours Aether Quest avancent tout seuls : prendre, finir, rendre une quête valide l'étape." },
        { note = "Une étape avec un point envoie le GPS ; arriver dessus passe à la suite." },
        { note = "Enregistrez le vôtre : /aq parcours rec MonParcours, jouez, puis /aq parcours fin." },
        { level = 2, note = "Exemple de condition : atteindre le niveau 2." },
    },
})

local function account() return NS.QuestDB() end

---------------------------------------------------------------------------
-- Filtre d'une étape : only = "Warrior/Shaman" ou { "Troll Mage", "!Undead" } (toutes les entrées doivent passer).
-- Dans une entrée : alternatives séparées par /, conditions par espace, ! pour « sauf ». Une étape qui ne vous
-- concerne pas est passée toute seule.
---------------------------------------------------------------------------
local RACES = { Undead = "Scourge", Scourge = "Scourge" }
local FLAVORS = { classic = "classic", era = "classic", vanilla = "classic", tbc = "tbc", mop = "mists", mists = "mists",
                  retail = "retail", forever = "forever" }

local function term(t)
    local neg = t:sub(1, 1) == "!"
    if neg then t = t:sub(2) end
    local _, classFile = try(UnitClass, "player")
    local _, raceFile = try(UnitRace, "player")
    local faction = plain(try(UnitFactionGroup, "player"))
    local ok
    local up = t:upper():gsub("%s", "")
    if RACES[t] then ok = RACES[t] == raceFile
    elseif type(raceFile) == "string" and t == raceFile then ok = true
    elseif type(classFile) == "string" and (up == classFile or (up == "DK" and classFile == "DEATHKNIGHT")
        or (up == "DH" and classFile == "DEMONHUNTER")) then ok = true
    elseif t == "Horde" or t == "Alliance" then ok = t == faction
    elseif FLAVORS[t:lower()] then
        local f = NS.Flavor()
        ok = FLAVORS[t:lower()] == f or (f == "forever" and FLAVORS[t:lower()] == "classic")
    else ok = false end
    if neg then return not ok end
    return ok
end

local function allowedOne(filter)
    if not filter or filter == "" then return true end
    for alt in filter:gmatch("[^/]+") do
        local all = true
        for t in alt:gmatch("%S+") do if not term(t) then all = false break end end
        if all then return true end
    end
    return false
end

function G.Allowed(only)
    if type(only) == "table" then
        for _, f in ipairs(only) do if not allowedOne(f) then return false end end
        return true
    end
    return allowedOne(only)
end
local function charKey()
    return (plain(try(UnitName, "player")) or "?") .. "-" .. (plain(try(GetRealmName)) or "?")
end

local function drafts()
    account().guideDrafts = account().guideDrafts or {}
    return account().guideDrafts
end

-- Titre d'un parcours généré par zone : le nom de la zone du premier donneur connu, puis les niveaux.
local function zoneTitle(g)
    if g.titled then return end
    for _, step in ipairs(g.steps) do
        local q = step.accept and NS.Quests.Get(step.accept)
        local map = q and q.giver and q.giver.map
        local info = map and C_Map and C_Map.GetMapInfo and try(C_Map.GetMapInfo, map)
        if type(info) == "table" and info.name then
            g.title = info.name .. (g.levels and (" — niveaux " .. g.levels) or "") .. (g.note and (" (" .. g.note .. ")") or "")
            g.titled = true
            return
        end
    end
end

-- Tous les parcours jouables ici : ceux du code, filtrés par version et faction, puis vos brouillons.
function G.Available()
    local out = {}
    local faction = plain(try(UnitFactionGroup, "player"))
    for _, g in ipairs(G.list) do
        if (not g.flavor or g.flavor == NS.Flavor() or (type(g.flavor) == "table" and g.flavor[NS.Flavor()]))
            and (not g.faction or g.faction == faction) then
            if g.zone then zoneTitle(g) end
            out[#out + 1] = g
        end
    end
    local names = {}
    for name in pairs(drafts()) do names[#names + 1] = name end
    table.sort(names)
    for _, name in ipairs(names) do
        local d = drafts()[name]
        if not d.flavor or d.flavor == NS.Flavor() then out[#out + 1] = d end
    end
    return out
end

local function find(idOrIndex)
    local list = G.Available()
    local n = tonumber(idOrIndex)
    if n then return list[n] end
    for _, g in ipairs(list) do if g.id == idOrIndex then return g end end
    return nil
end

---------------------------------------------------------------------------
-- Lecture d'une étape
---------------------------------------------------------------------------
-- Nom de la quête dans la langue du client : celui appris en jouant, sinon celui que le client connaît ; s'il ne
-- l'a pas encore, on le lui demande (QUEST_DATA_LOAD_RESULT) et l'étape se met à jour dès qu'il arrive.
local asked = {}
local function questName(id)
    local q = NS.Quests and NS.Quests.Get(id)
    if q and q.t then return q.t end
    local title = C_QuestLog and C_QuestLog.GetTitleForQuestID and plain(try(C_QuestLog.GetTitleForQuestID, id))
    if type(title) == "string" and title ~= "" then return title end
    if not asked[id] and C_QuestLog and C_QuestLog.RequestLoadQuestByID then
        asked[id] = true
        try(C_QuestLog.RequestLoadQuestByID, id)
    end
    return "quête n° " .. id
end
G.QuestName = questName
G.asked = asked

local function inLog(id)
    for _, e in ipairs(NS.Quests and NS.Quests.active or {}) do if e.id == id then return e end end
    return nil
end

function G.Describe(step)
    local parts = {}
    if step.accept then parts[#parts + 1] = "Prendre : " .. questName(step.accept) end
    if step.complete then parts[#parts + 1] = "Finir : " .. questName(step.complete) end
    if step.turnin then parts[#parts + 1] = "Rendre : " .. questName(step.turnin) end
    if step.level then parts[#parts + 1] = "Atteindre le niveau " .. step.level end
    if step.hearth then parts[#parts + 1] = "Pierre de foyer : " .. step.hearth end
    if step.fly then parts[#parts + 1] = "Vol vers " .. step.fly end
    if step.note then
        -- texte d'un guide extérieur (souvent en anglais) : en gris, sous les lignes dans la langue du client
        parts[#parts + 1] = step.external and ("|cff9d9d9d" .. step.note .. "|r") or step.note
    end
    if #parts == 0 and step["goto"] then parts[1] = "Aller au point" end
    return table.concat(parts, "\n")
end

-- true quand l'étape est faite ; nil quand elle n'a pas de condition vérifiable (arrivée ou clic)
function G.StepDone(step)
    if step.only and not G.Allowed(step.only) then return true end   -- pas pour ce personnage
    local checked = false
    local function need(ok) checked = true return ok end
    if step.accept and not need(inLog(step.accept) or NS.Quests.IsDone(step.accept)) then return false end
    if step.complete then
        local e = inLog(step.complete)
        if not need((e and e.complete) or NS.Quests.IsDone(step.complete)) then return false end
    end
    if step.turnin and not need(NS.Quests.IsDone(step.turnin)) then return false end
    if step.level and not need((plain(try(UnitLevel, "player")) or 0) >= step.level) then return false end
    if checked then return true end
    return nil
end

---------------------------------------------------------------------------
-- Le lecteur
---------------------------------------------------------------------------
local function run()
    local all = account()
    all.guideRun = all.guideRun or {}
    return all.guideRun[charKey()], all.guideRun
end

function G.Current()
    local r = run()
    if not r then return nil end
    local g = find(r.id)
    if not g then return nil end
    return g, r.step, g.steps[r.step]
end

local win
local function buildWindow()
    if win then return end
    local f = T.Window("AetherQuestGuide", 320, 150, "Parcours")
    f:ClearAllPoints()
    f:SetPoint("RIGHT", UIParent, "RIGHT", -60, 120)
    f:SetFrameStrata("MEDIUM")
    f.step = T.Text(f, 11)
    f.step:SetPoint("TOPLEFT", 16, -34)
    f.text = T.Text(f, 13)
    f.text:SetPoint("TOPLEFT", f.step, "BOTTOMLEFT", 0, -6)
    f.text:SetWidth(288)
    f.text:SetJustifyH("LEFT")
    f.prev = T.Button(f, "<", 34, function() G.Step(-1) end)
    f.prev:SetPoint("BOTTOMLEFT", 12, 10)
    f.next = T.Button(f, ">", 34, function() G.Step(1) end)
    f.next:SetPoint("LEFT", f.prev, "RIGHT", 6, 0)
    f.stop = T.Button(f, "Arrêter", 80, function() G.Stop() end)
    f.stop:SetPoint("BOTTOMRIGHT", -12, 10)
    T.Resizable(f, { minW = 260, minH = 120, maxW = 700, maxH = 500,
        onResize = function(self) self.text:SetWidth((self:GetWidth() or 320) - 32) end })
    win = f
end

-- Point d'une étape sans goto, tiré de la quête : donneur, zone d'objectifs la plus proche, destinataire.
function G.QuestSpot(step)
    local Q = NS.Quests
    local function pick(id, kind)
        local q = id and Q.Get(id)
        if not q then return nil end
        if kind == "accept" then return q.giver end
        if kind == "turnin" then return q.ender end
        local e = Q.InLog(id)
        local best, bestYards
        for i = 1, math.max(1, e and #e.objectives or 1) do
            for _, s in ipairs(Q.ObjectiveSpots(q, i) or {}) do
                local y = Q.YardsTo(s) or math.huge
                if not best or y < bestYards then best, bestYards = s, y end
            end
        end
        return best
    end
    return pick(step.turnin, "turnin") or pick(step.complete, "complete") or pick(step.accept, "accept")
end

function G.Show()
    local g, index, step = G.Current()
    if not g then
        if win then win:Hide() end
        if NS.Waypoint.SetGuide then NS.Waypoint.SetGuide(nil) end
        return
    end
    buildWindow()
    if win.SetTitle then win:SetTitle(g.title or g.id) elseif win.title then win.title:SetText(NS.Translate(g.title or g.id)) end
    if not step then
        win.step:SetText(string.format("%d / %d", #g.steps, #g.steps))
        win.text:SetText(NS.Translate("Parcours terminé. Bravo !"))
        NS.Waypoint.SetGuide(nil)
        win:Show()
        return
    end
    win.step:SetText(NS.Translate(string.format("Étape %d / %d", index, #g.steps)))
    win.text:SetText(NS.Translate(G.Describe(step)))
    local spot = step["goto"] or G.QuestSpot(step)
    if spot then
        NS.Waypoint.SetGuide({ map = spot[1] or spot.map, x = spot[2] or spot.x, y = spot[3] or spot.y,
            title = G.Describe(step):match("^[^\n]*"), guideStep = index })
    else
        NS.Waypoint.SetGuide(nil)
    end
    win:Show()
end

function G.Start(idOrIndex)
    local g = find(idOrIndex)
    if not g then NS.Log("Parcours introuvable. /aq parcours pour la liste.") return false end
    local _, all = run()
    all[charKey()] = { id = g.id, step = 1 }
    NS.Log("Parcours lancé : " .. (g.title or g.id))
    G.Check()
    G.Show()
    return true
end

function G.Stop()
    local _, all = run()
    all[charKey()] = nil
    G.Show()
    NS.Log("Parcours arrêté.")
end

function G.Step(delta)
    local r = run()
    local g = G.Current()
    if not r or not g then return end
    r.step = math.max(1, math.min(#g.steps + 1, r.step + delta))
    local dir = delta < 0 and -1 or 1
    while g.steps[r.step] and g.steps[r.step].only and not G.Allowed(g.steps[r.step].only)
        and r.step + dir >= 1 and r.step + dir <= #g.steps + 1 do
        r.step = r.step + dir
    end
    G.Show()
end

-- Passe toutes les étapes déjà faites (ex. : quête rendue pendant qu'on lisait autre chose).
function G.Check()
    local r = run()
    local g, _, step = G.Current()
    local moved = false
    while g and step and G.StepDone(step) == true do
        r.step = r.step + 1
        step = g.steps[r.step]
        moved = true
    end
    if moved then G.Show() end
    return moved
end

-- Appelé par le GPS à l'arrivée sur le point d'une étape.
function G.Arrived(point)
    local r = run()
    local _, index, step = G.Current()
    if not step or (point and point.guideStep and point.guideStep ~= index) then return end
    if G.StepDone(step) == nil then
        r.step = r.step + 1
        if not G.Check() then G.Show() end
    end
end

---------------------------------------------------------------------------
-- L'enregistreur : on joue, Aether Quest écrit le parcours
---------------------------------------------------------------------------
G.recording = nil

local function here()
    local mapID, x, y = NS.Waypoint.PlayerPosition()
    if not mapID then return nil end
    return { mapID, math.floor(x * 10 + 0.5) / 10, math.floor(y * 10 + 0.5) / 10 }
end

function G.Record(kind, value)
    local rec = G.recording
    if not rec then return end
    local step = { ["goto"] = here() }
    step[kind] = value
    table.insert(rec.steps, step)
end

function G.RecStart(name)
    name = (name and name ~= "") and name or ("Parcours " .. date("%d/%m %H:%M"))
    G.recording = { id = name, title = name, flavor = NS.Flavor(), steps = {}, author = charKey(), draft = true }
    NS.Log("Enregistrement du parcours « " .. name .. " » — /aq parcours note <texte>, puis /aq parcours fin.")
end

function G.RecStop()
    local rec = G.recording
    if not rec then NS.Log("Aucun enregistrement en cours.") return end
    G.recording = nil
    if #rec.steps == 0 then NS.Log("Parcours vide : rien de rangé.") return end
    drafts()[rec.id] = rec
    NS.Log(string.format("Parcours « %s » rangé (%d étapes).", rec.id, #rec.steps))
end

---------------------------------------------------------------------------
-- Commandes et événements
---------------------------------------------------------------------------
function G.Command(arg)
    arg = (arg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word, rest = arg:match("^(%S*)%s*(.*)$")
    word = (word or ""):lower()
    if word == "" or word == "list" or word == "liste" then
        local list = G.Available()
        for i, g in ipairs(list) do
            NS.Log(string.format("%d. %s (%d étapes)%s", i, g.title or g.id, #g.steps, g.draft and " — brouillon" or ""))
        end
        NS.Log("/aq parcours <n°> pour lancer — /aq parcours rec [nom] pour enregistrer le vôtre.")
    elseif word == "stop" then G.Stop()
    elseif word == "suivant" or word == "next" then G.Step(1)
    elseif word == "precedent" or word == "précédent" or word == "prev" then G.Step(-1)
    elseif word == "rec" then G.RecStart(rest)
    elseif word == "fin" or word == "end" then G.RecStop()
    elseif word == "note" then
        if G.recording then G.Record("note", rest) NS.Log("Note ajoutée.") else NS.Log("Aucun enregistrement en cours.") end
    else
        G.Start(arg)
    end
end
for _, word in ipairs({ "parcours", "guide" }) do
    NS.commands[word] = G.Command
    AQ.commands[word] = G.Command
end

local ev = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_ENTERING_WORLD", "QUEST_ACCEPTED", "QUEST_TURNED_IN", "QUEST_LOG_UPDATE", "PLAYER_LEVEL_UP",
                    "QUEST_DATA_LOAD_RESULT" }) do
    pcall(ev.RegisterEvent, ev, e)
end
ev:SetScript("OnEvent", function(_, event, a1, a2)
    if event == "PLAYER_ENTERING_WORLD" then
        C_Timer.After(3, function() G.Check() G.Show() end)
        return
    end
    if event == "QUEST_DATA_LOAD_RESULT" then          -- un nom de quête demandé vient d'arriver
        if asked[tonumber(a1) or 0] then G.Show() end
        return
    end
    if G.recording then
        -- QUEST_ACCEPTED donne (index, id) sur les anciens clients et (id) sur Retail
        if event == "QUEST_ACCEPTED" then G.Record("accept", tonumber(a2) or tonumber(a1)) end
        if event == "QUEST_TURNED_IN" then G.Record("turnin", tonumber(a1)) end
    end
    C_Timer.After(0.6, G.Check)
end)
