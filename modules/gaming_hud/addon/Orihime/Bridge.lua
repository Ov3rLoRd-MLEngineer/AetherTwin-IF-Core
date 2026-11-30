-- Bridge.lua : les lignes « [Ori] … » que WoW Assistant lit dans le journal de discussion du jeu (Logs/WoWChatLog.txt).
--
-- Format, une ligne par message : « [Ori] événement ; clé=valeur ; clé=valeur ». Jamais de nom de joueur : un allié
-- est désigné par son rôle et son emplacement (party2, raid14). Une ligne toutes les 2 s au plus ; en mode raid,
-- rien pendant le combat, un seul résumé à la fin. La lecture du fichier se fait côté Hub, en lecture seule.
local O = OrihimeNS
if not O then return end
local B = {}
O.Bridge = B

B.INTERVAL = 2
B.MAX_QUEUE = 20
B.queue = {}
B.combat = {}            -- comptes de la bataille en cours (pour le résumé)
B.sent = 0

local CHANNELS = { off = true, print = true, chuchoter = true }
B.CHANNELS = CHANNELS

local function clean(v)
    v = tostring(v == nil and "" or v)
    v = v:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("[;=|\r\n]", " ")
    return (v:gsub("%s+", " "):gsub("^ ", ""):gsub(" $", ""))
end
B.Clean = clean

-- Les champs écrits ; l'ordre est fixe pour que les lignes soient faciles à lire
local FIELDS = { "sort", "id", "cible", "unite", "role", "pv", "pret", "rate", "urgent", "boss", "dans", "texte",
                 "raid", "duree", "resume", "canal", "n" }

function B.Format(event, info)
    local parts = { "[Ori] " .. clean(event) }
    for _, k in ipairs(FIELDS) do
        local v = info and info[k]
        if v ~= nil and v ~= "" then parts[#parts + 1] = k .. "=" .. clean(v) end
    end
    local line = table.concat(parts, " ; ")
    if #line > 240 then line = line:sub(1, 240) end
    return line
end

local function chatLogOn()
    if type(LoggingChat) == "function" then
        local ok, on = pcall(LoggingChat)
        if ok and not on then pcall(LoggingChat, true) end
    end
end

local function whisperSelf(line)
    local me = UnitName and UnitName("player")
    if not me then return false end
    local send = (C_ChatInfo and C_ChatInfo.SendChatMessage) or SendChatMessage
    if type(send) ~= "function" then return false end
    return (pcall(send, line, "WHISPER", nil, me))
end

-- Écrit une ligne tout de suite par le canal donné ; rend vrai si l'appel a été accepté
function B.Emit(line, channel)
    channel = channel or O.Settings().link
    if channel == "print" then
        local f = DEFAULT_CHAT_FRAME
        if f and f.AddMessage then f:AddMessage(line) else print(line) end
        return true
    elseif channel == "chuchoter" then
        return whisperSelf(line)
    end
    return false
end

-- Nos chuchotements à nous-même restent hors de la fenêtre de discussion (le fichier du jeu les garde)
local function hideOwn(_, _, message)
    return type(message) == "string" and message:sub(1, 6) == "[Ori] "
end
if type(ChatFrame_AddMessageEventFilter) == "function" then
    pcall(ChatFrame_AddMessageEventFilter, "CHAT_MSG_WHISPER", hideOwn)
    pcall(ChatFrame_AddMessageEventFilter, "CHAT_MSG_WHISPER_INFORM", hideOwn)
end

function B.Write(event, info)
    local s = O.Settings()
    info = info or {}
    if O.inCombat then B.combat[event] = (B.combat[event] or 0) + 1 end
    if s.link == "off" or not CHANNELS[s.link] then return false end
    if O.inCombat and not s.hermesCombat and not info.force then return false end   -- mode raid
    local copy = {}
    for k, v in pairs(info) do copy[k] = v end
    if copy.text and not copy.texte then copy.texte = copy.text end
    if not s.hermesCombat then copy.raid = copy.raid or 1 end
    if copy.urgent == true then copy.urgent = 1 end
    if #B.queue >= B.MAX_QUEUE then table.remove(B.queue, 1) end
    B.queue[#B.queue + 1] = B.Format(event, copy)
    B.Pump()
    return true
end

-- Une ligne toutes les B.INTERVAL secondes au plus
function B.Pump()
    local now = GetTime()
    if #B.queue == 0 or (B.lastSent and now - B.lastSent < B.INTERVAL) then
        if #B.queue > 0 and not B.waiting and C_Timer and C_Timer.After then
            B.waiting = true
            C_Timer.After(B.INTERVAL, function() B.waiting = false B.Pump() end)
        end
        return
    end
    local line = table.remove(B.queue, 1)
    if B.Emit(line) then
        B.lastSent, B.sent = now, B.sent + 1
    else
        table.insert(B.queue, 1, line)            -- refusé (combat sur Midnight ?) : on réessaie plus tard
        B.lastSent = now
    end
    if #B.queue > 0 then B.Pump() end
end

function B.CombatStart()
    wipe(B.combat)
end

function B.CombatEnd(duration)
    local parts = {}
    for _, e in ipairs(O.EVENTS) do
        if B.combat[e.id] then parts[#parts + 1] = e.id .. ":" .. B.combat[e.id] end
    end
    if #parts == 0 then return end
    O.Emit("fin_combat", { duree = string.format("%d", duration or 0), resume = table.concat(parts, ","),
                           force = true })
    wipe(B.combat)
end

-- /ori lien off|print|chuchoter
O.commands.lien = function(arg)
    local want = (arg or ""):lower():match("^(%S+)")
    local s = O.Settings()
    if want and CHANNELS[want] then
        s.link = want
        if want ~= "off" then chatLogOn() end
        O.Log("Lien Hermes : " .. want .. (want ~= "off" and " (journal de discussion du jeu activé)" or ""), "ok")
    else
        O.Log("Lien Hermes : " .. tostring(s.link) .. " — /ori lien off|print|chuchoter (essai : /ori diag canal)")
    end
end

-- Essai des canaux (hors combat) : une ligne par façon d'écrire, avec un numéro ; WoW Assistant dit lesquelles
-- sont arrivées dans Logs/WoWChatLog.txt.
function B.TestChannels()
    if O.inCombat then O.Log("Essai impossible en combat.", "warn") return end
    chatLogOn()
    local n = math.random and math.random(1000, 9999) or 1234
    local results = {}
    for _, channel in ipairs({ "print", "chuchoter" }) do
        local ok = B.Emit(B.Format("test", { canal = channel, n = n }), channel)
        results[#results + 1] = channel .. (ok and " écrit" or " refusé")
    end
    O.Log("Essai " .. n .. " : " .. table.concat(results, ", ") ..
        ". Dans WoW Assistant, onglet Orihime : « Vérifier le lien ».")
    return n
end
