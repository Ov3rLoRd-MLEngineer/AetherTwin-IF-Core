-- Timeline.lua : la frise de rencontre du jeu lui-même (Retail 12.x : C_EncounterTimeline et C_EncounterWarnings).
--
-- Sur ces versions, le journal de combat est fermé aux addons : les timers ne peuvent plus être appris par
-- WoW Assistant. Le jeu fournit en revanche sa propre frise des sorts de boss à venir et ses avertissements ;
-- Orihime les écoute (événements du jeu, rien d'écrit à la main) pour :
--   * prévenir 5 s avant chaque sort (voix du pack, ligne pour Hermes), comme ses timers appris ;
--   * donner une voix aux avertissements du boss (le jeu les affiche déjà : Orihime ne les répète pas à l'écran) ;
--   * garder, rencontre par rencontre, le moment de chaque sort (premier lancement, intervalle médian), lisible
--     par WoW Assistant et `/ori frise`.
-- Une valeur « secrète » (combat sur Midnight) est ignorée : on ne devine jamais un nom ni une durée.
local O = OrihimeNS
local NS = HermesAssistantNS
if not O then return end
local L = {}
O.Timeline = L
L.WARN = 5
L.events = {}         -- id d'événement de la frise -> { name, spellID, at (instant prévu), warned }
L.encounter = nil     -- { id, name, start, seen = { [clé] = { name, spellID, times = { … } } } }
L.stats = { added = 0, warnings = 0, secret = 0 }

local function plain(v)
    if v == nil then return nil end
    if type(issecretvalue) == "function" and issecretvalue(v) then
        L.stats.secret = L.stats.secret + 1
        return nil
    end
    return v
end

local function call(fn, ...)
    if type(fn) ~= "function" then return nil end
    local ok, a, b = pcall(fn, ...)
    if ok then return a, b end
    return nil
end

function L.Available()
    local T = C_EncounterTimeline
    if not T then return false, false end
    local available = call(T.IsFeatureAvailable) == true
    local enabled = call(T.IsFeatureEnabled) == true
    return available, enabled
end

local function sourceIsScript(source)
    local enum = Enum and Enum.EncounterTimelineEventSource
    return enum ~= nil and source ~= nil and source == enum.Script
end

local function remember(name, spellID, at)
    local enc = L.encounter
    if not enc or not at then return end
    local key = spellID and ("s" .. spellID) or (name and ("n" .. name)) or nil
    if not key then return end
    local item = enc.seen[key] or { name = name, spellID = spellID, times = {} }
    enc.seen[key] = item
    local offset = at - enc.start
    local last = item.times[#item.times]
    if not last or offset - last > 1.5 then item.times[#item.times + 1] = math.floor(offset * 10 + 0.5) / 10 end
end

-- Premier lancement et intervalle médian d'une liste d'instants (en secondes depuis le début de la rencontre)
function L.Summarize(times)
    if type(times) ~= "table" or #times == 0 then return nil end
    local gaps = {}
    for i = 2, #times do gaps[#gaps + 1] = times[i] - times[i - 1] end
    table.sort(gaps)
    local every
    if #gaps > 0 then
        local m = math.floor((#gaps + 1) / 2)
        every = (#gaps % 2 == 1) and gaps[m] or (gaps[m] + gaps[m + 1]) / 2
        every = math.floor(every * 10 + 0.5) / 10
    end
    return { first = times[1], every = every, n = #times }
end

function L.OnAdded(info)
    if type(info) ~= "table" then return end
    if sourceIsScript(plain(info.source)) then return end           -- nos propres ajouts éventuels
    local id = plain(info.id)
    if id == nil then return end
    L.stats.added = L.stats.added + 1
    local duration = tonumber(plain(info.duration))
    local item = { name = plain(info.spellName), spellID = plain(info.spellID), warned = false }
    if duration then item.at = GetTime() + duration end
    L.events[id] = item
    remember(item.name, item.spellID, item.at)
end

function L.Remaining(id, item)
    local T = C_EncounterTimeline
    local left = T and tonumber(plain(call(T.GetEventTimeRemaining, id)))
    if left then return left end
    if item.at then return item.at - GetTime() end
    return nil
end

function L.Tick()
    for id, item in pairs(L.events) do
        local left = L.Remaining(id, item)
        if left and left <= L.WARN and left > -1 and not item.warned then
            item.warned = true
            local name = item.name or "sort du boss"
            O.Emit("timer", { text = string.format("Dans %d s : %s", math.max(0, math.ceil(left)), name),
                              sort = item.name, id = item.spellID, dans = string.format("%d", math.max(0, math.ceil(left))),
                              boss = L.encounter and L.encounter.name, source = "frise", key = "frise:" .. tostring(id),
                              cooldown = 0 })
        elseif left and left < -2 then
            L.events[id] = nil
        end
    end
end

function L.OnWarning(info)
    if type(info) ~= "table" then return end
    L.stats.warnings = L.stats.warnings + 1
    local text = plain(info.text) or plain(info.casterName)
    local deadly = plain(info.isDeadly) == true
    local W = C_EncounterWarnings
    local shownByGame = W and call(W.GetWarningsShown) == true
    O.Emit("avertissement", { text = text or "Avertissement du boss", silent = shownByGame, urgent = deadly,
                              cible = plain(info.targetName), boss = L.encounter and L.encounter.name,
                              key = "avert:" .. tostring(text), cooldown = 2 })
end

-- Fin de rencontre : on range ce qu'on a vu (pour WoW Assistant et /ori frise)
function L.Finish(success)
    local enc = L.encounter
    L.encounter, L.events = nil, {}
    if L.ticker and L.ticker.Cancel then L.ticker:Cancel() end
    L.ticker = nil
    if not enc then return end
    local db = O.DB()
    db.frise = db.frise or {}
    local book = db.frise[enc.id] or { name = enc.name, pulls = 0, kills = 0, spells = {} }
    db.frise[enc.id] = book
    book.name = book.name or enc.name
    book.pulls = (book.pulls or 0) + 1
    if success then book.kills = (book.kills or 0) + 1 end
    book.updated = time and time() or 0
    for key, item in pairs(enc.seen) do
        local s = L.Summarize(item.times)
        if s then
            local old = book.spells[key]
            if not old or (s.n or 0) >= (old.n or 0) then
                book.spells[key] = { name = item.name or (old and old.name), id = item.spellID,
                                     first = s.first, every = s.every, n = s.n }
            end
        end
    end
end

function L.Start(encounterID, name)
    local available = L.Available()
    if not available then return false end
    L.encounter = { id = encounterID, name = name, start = GetTime(), seen = {} }
    L.events = {}
    if C_Timer and C_Timer.NewTicker then L.ticker = C_Timer.NewTicker(0.25, L.Tick) end
    return true
end

local ev = CreateFrame("Frame")
for _, name in ipairs({ "ENCOUNTER_START", "ENCOUNTER_END", "ENCOUNTER_TIMELINE_EVENT_ADDED",
                        "ENCOUNTER_TIMELINE_EVENT_REMOVED", "ENCOUNTER_WARNING" }) do
    pcall(ev.RegisterEvent, ev, name)
end
ev:SetScript("OnEvent", function(_, event, a, b, _, _, success)
    if event == "ENCOUNTER_START" then pcall(L.Start, a, b)
    elseif event == "ENCOUNTER_END" then pcall(L.Finish, success == 1 or success == true)
    elseif event == "ENCOUNTER_TIMELINE_EVENT_ADDED" then pcall(L.OnAdded, a)
    elseif event == "ENCOUNTER_TIMELINE_EVENT_REMOVED" then local id = plain(a) if id ~= nil then L.events[id] = nil end
    elseif event == "ENCOUNTER_WARNING" then pcall(L.OnWarning, a) end
end)

O.commands.frise = function()
    local available, enabled = L.Available()
    if not C_EncounterTimeline then
        O.Log("Cette version du jeu n'a pas de frise de rencontre : Orihime utilise vos timers appris (/ori timers).")
        return
    end
    O.Log(available and "La frise du jeu est disponible ici." or "La frise du jeu n'est pas disponible ici.")
    O.Log(enabled and "La frise est affichée dans le jeu." or "La frise est masquée dans les options du jeu.")
    O.Log(string.format("Orihime prévient %d s avant chaque sort et donne une voix aux avertissements.", L.WARN))
    local n = 0
    for id, book in pairs(O.DB().frise or {}) do
        n = n + 1
        local count = 0
        for _ in pairs(book.spells or {}) do count = count + 1 end
        O.Log(string.format("%s (rencontre %s) : %d sorts notés, %d essais, %d victoires", book.name or "?", tostring(id),
            count, book.pulls or 0, book.kills or 0))
    end
    if n == 0 then O.Log("Aucune rencontre notée pour l'instant : la frise se remplit au premier combat de boss.") end
    if L.stats.secret > 0 then
        O.Log(string.format("%d valeurs secrètes ignorées (le jeu les cache en combat).", L.stats.secret), "warn")
    end
end
