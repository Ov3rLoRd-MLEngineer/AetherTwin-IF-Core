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

function AQ.Log(text) NS.Log("|cff9fd3ffAether Quest|r — " .. text) end

local function help()
    AQ.Log("/aq suivant — prochaine étape conseillée   ·   /aq plan on|off — le GPS suit le planificateur")
    AQ.Log("/aq quetes [carte|minicarte|gps on|off]   ·   /aq parcours [n°|stop|rec|fin]")
end

function AQ.Command(msg)
    msg = (msg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word, rest = msg:match("^(%S*)%s*(.*)$")
    word = (word or ""):lower()
    local fn = AQ.commands[word]
    if fn then
        local ok, err = pcall(fn, rest or "")
        if not ok then AQ.Log("erreur : " .. tostring(err)) end
        return
    end
    if NS.Quests and NS.Quests.Command then NS.Quests.Command("") end
    if NS.Planner and NS.Planner.Describe then AQ.Log(NS.Planner.Describe()) end
    help()
end

SLASH_AETHERQUEST1 = "/aq"
SLASH_AETHERQUEST2 = "/aetherquest"
SlashCmdList = SlashCmdList or {}
SlashCmdList.AETHERQUEST = AQ.Command
