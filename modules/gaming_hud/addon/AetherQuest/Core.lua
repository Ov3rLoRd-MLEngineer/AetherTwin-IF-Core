-- Core.lua : socle d'Aether Quest, l'assistant de quêtes (écrit pour AetherTwin, aucun code ni donnée d'un autre addon).
--
-- Aether Quest s'appuie sur Hermes Assistant (thème, GPS, journal) via son espace de noms partagé HermesAssistantNS :
-- les modules gardent leur nom (NS.Quests, NS.Guides, NS.Planner) pour que le GPS de Hermes continue de les trouver.
-- Ses données vont dans AetherQuestDB : la base apprise en jouant, vos parcours enregistrés et l'avancée de chacun.
--
--   /aq                                 état et aide
--   /aq suivant                         la prochaine étape conseillée (le GPS y va)
--   /aq plan on|off                     le GPS suit le planificateur quand aucune quête n'est suivie
--   /aq quetes …   /aq parcours …       (les mêmes commandes restent sous /ha quetes et /ha parcours)
local _, AQ = ...
local NS = HermesAssistantNS
if not NS then
    print("|cffff5555Aether Quest|r : l'addon Hermes Assistant est nécessaire (dossier Interface/AddOns/HermesAssistant).")
    return
end
NS.AQ = AQ
AQ.NS = NS
AQ.commands = AQ.commands or {}

local MIGRATED = { "questdb", "guideDrafts", "guideRun" }

-- Base propre à Aether Quest (tout le compte). La première fois, on reprend ce que Hermes avait déjà appris.
function NS.QuestDB()
    AetherQuestDB = AetherQuestDB or {}
    local db = AetherQuestDB
    if not db.migrated then
        local old = HermesAssistantDB
        if type(old) == "table" then
            for _, key in ipairs(MIGRATED) do
                if old[key] ~= nil then
                    if db[key] == nil then db[key] = old[key] end
                    old[key] = nil
                end
            end
        end
        db.migrated = 1
    end
    db.version = 1
    db.settings = db.settings or {}
    if db.settings.plan == nil then db.settings.plan = true end
    return db
end

function AQ.Log(text)
    if NS.Chat then NS.Chat.Say("aq", text) else NS.Log("|cff9fd3ffAether Quest|r — " .. text) end
end

local Chat = NS.Chat
if Chat then
    Chat.AddAddon("aq", {
        label = "Aether Quest", color = "9fd3ff", slash = "/aq", version = "1.0.0",
        tagline = "Quêtes apprises en jouant, paquets de données locaux, prochaine étape et parcours.",
    })
    local R = function(spec) Chat.Register("aq", spec) end
    R({ name = "suivant", aliases = { "next" }, group = "Planificateur",
        summary = "la prochaine étape conseillée ; le GPS y va",
        details = { "Le planificateur choisit parmi vos quêtes en cours celle qui rapporte le plus près d'ici." } })
    R({ name = "plan", args = "on|off", group = "Planificateur",
        summary = "le GPS suit le planificateur quand aucune quête n'est suivie" })
    R({ name = "quetes", aliases = { "quêtes", "quests" }, args = "[carte|minicarte|gps on|off]", group = "Quêtes",
        summary = "ce que la base a appris, les paquets chargés et leurs crédits",
        details = { "Exemple : /aq quetes carte off — cache les marques de quêtes sur la carte.",
                    "Les paquets (bases d'émulateurs, GPL) ne vont jamais dans votre base apprise." } })
    R({ name = "parcours", aliases = { "guide" }, args = "[n°|suivant|precedent|stop|rec [nom]|note|fin]",
        group = "Parcours", summary = "lance, suit ou enregistre un parcours de montée de niveau",
        details = { "/aq parcours : la liste ; /aq parcours 2 : lance le n° 2.",
                    "/aq parcours rec Mon parcours : enregistre le vôtre en jouant ; /aq parcours fin : termine." } })
    R({ name = "fenetre", aliases = { "fenêtre", "window" }, group = "Aide", summary = "la fenêtre des quêtes et parcours" })
    R({ name = "icone", aliases = { "icon", "icône" }, group = "Aide", summary = "cache ou remontre l'icône de la minicarte" })
    R({ name = "aide", aliases = { "help", "?" }, args = "[commande|tout]", group = "Aide",
        summary = "l'aide détaillée" })
end

function AQ.Command(msg)
    msg = (msg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word, rest = msg:match("^(%S*)%s*(.*)$")
    word = (word or ""):lower()
    if Chat and Chat.Canonical then word = Chat.Canonical("aq", word) end     -- alias et mots communs (icon, help…)
    if Chat and word == "aide" then Chat.Help("aq", rest) return end
    local fn = AQ.commands[word]
    if fn then
        local ok, err = pcall(fn, rest or "")
        if not ok then AQ.Log("erreur : " .. tostring(err)) end
        return
    end
    if word ~= "" and Chat then Chat.Unknown("aq", word) return end
    local function status()
        if NS.Quests and NS.Quests.Command then NS.Quests.Command("") end
        if NS.Planner and NS.Planner.Describe then Chat.Field("aq", "Prochaine étape", NS.Planner.Describe()) end
    end
    if Chat then Chat.Dashboard("aq", status) else status() end
end

if Chat then
    local ev = CreateFrame("Frame")
    ev:RegisterEvent("PLAYER_LOGIN")
    ev:SetScript("OnEvent", function()
        if C_Timer and C_Timer.After then C_Timer.After(1.2, function() Chat.LoadLine("aq") end)
        else Chat.LoadLine("aq") end
    end)
end

SLASH_AETHERQUEST1 = "/aq"
SLASH_AETHERQUEST2 = "/aetherquest"
SlashCmdList = SlashCmdList or {}
SlashCmdList.AETHERQUEST = AQ.Command
