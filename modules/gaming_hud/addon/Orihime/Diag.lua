-- Diag.lua : ce que le jeu permet à Orihime sur cette version (Classic, TBC, Mists, Forever, Retail Midnight).
--
-- On teste la présence des API et des événements, jamais le seul nom de la version. Sur Retail Midnight (et les
-- versions qui ont C_DamageMeter), le journal de combat est fermé aux addons et certaines valeurs sont « secrètes »
-- pendant les combats : les alertes qui en dépendent sont alors signalées limitées ou indisponibles.
local O = OrihimeNS
if not O then return end
local NS = O.NS
local D = {}
O.Diag = D

local probe = CreateFrame("Frame")
local function event(name)
    local ok = pcall(probe.RegisterEvent, probe, name)
    if ok then pcall(probe.UnregisterEvent, probe, name) end
    return ok
end

function D.Caps()
    if D.caps then return D.caps end
    local c = {}
    c.flavor = NS.Flavor()
    c.secrets = type(issecretvalue) == "function"
    c.combatLog = type(CombatLogGetCurrentEventInfo) == "function"
        and (C_DamageMeter == nil or (c.flavor ~= "retail" and c.flavor ~= "forever"))   -- MoP compris (04/12)
    c.health = type(UnitHealth) == "function" and type(UnitHealthMax) == "function"
    c.power = type(UnitPower) == "function" and type(UnitPowerMax) == "function"
    c.cast = type(UnitCastingInfo) == "function" and event("UNIT_SPELLCAST_START")
    c.channel = type(UnitChannelInfo) == "function"
    c.overlay = event("SPELL_ACTIVATION_OVERLAY_GLOW_SHOW")
    c.threat = type(UnitThreatSituation) == "function" and event("UNIT_THREAT_SITUATION_UPDATE")
    c.auras = (C_UnitAuras and type(C_UnitAuras.GetAuraDataByIndex) == "function") or type(UnitDebuff) == "function"
    c.dead = type(UnitIsDeadOrGhost) == "function"
    c.encounter = event("ENCOUNTER_START")
    c.timeline = C_EncounterTimeline ~= nil
    c.spellbook = (C_SpellBook ~= nil and type(C_SpellBook.GetSpellBookItemInfo) == "function")
        or type(GetSpellBookItemName) == "function"
    c.cooldown = (C_Spell and type(C_Spell.GetSpellCooldown) == "function") or type(GetSpellCooldown) == "function"
    c.sound = type(PlaySoundFile) == "function"
    c.chatLog = type(LoggingChat) == "function"
    c.whisper = type(SendChatMessage) == "function" or (C_ChatInfo ~= nil and C_ChatInfo.SendChatMessage ~= nil)
    D.caps = c
    return c
end

-- Pour chaque alerte : ce qu'il faut, et ce que les valeurs secrètes limitent (true = marche, "limité", false)
local NEEDS = {
    interruption = { "cast", secret = "incantations ennemies parfois secrètes en combat" },
    pv_bas = { "health", secret = "PV secrets en combat : l'alerte peut se taire" },
    ressource_basse = { "power", secret = "ressource secrète en combat : l'alerte peut se taire" },
    proc = { "overlay" },
    aggro = { "threat" },
    dissipation = { "auras", secret = "effets des alliés secrets en combat" },
    allie_mort = { "dead" },
    regle = { "cast", secret = "incantations et effets parfois secrets en combat" },
    timer = { "encounter", note = function(c) return c.timeline and "frise du jeu écoutée (/ori frise)" or nil end },
    avertissement = { "timeline", note = function() return "avertissements du boss : voix et ligne pour Hermes" end },
    fin_combat = {},
}
D.NEEDS = NEEDS

function D.Alert(id)
    local c, need = D.Caps(), NEEDS[id]
    if not need then return nil end
    for _, cap in ipairs(need) do if not c[cap] then return false end end
    if need.secret and c.secrets then return "limité", need.secret end
    local note = type(need.note) == "function" and need.note(c) or nil
    return true, note
end

local function yes(v) return v and "|cff66dd66oui|r" or "|cffff5555non|r" end

function D.Report()
    local c = D.Caps()
    local F = NS.Chat and NS.Chat.Field
    NS.Chat.Header("ori", "Diagnostic (" .. tostring(c.flavor) .. ")")
    F("ori", "Journal de combat", c.combatLog and "lisible par les addons" or
        "fermé aux addons (WoW Assistant lit le fichier du jeu)", c.combatLog and "ok" or "warn")
    F("ori", "Valeurs secrètes", c.secrets and "oui, pendant les combats" or "non", c.secrets and "warn" or "ok")
    for _, e in ipairs(O.EVENTS) do
        local state, why = D.Alert(e.id)
        local label = (state == true and "|cff66dd66marche|r") or (state == "limité" and "|cffffcc33limité|r")
            or "|cffff5555indisponible|r"
        F("ori", e.label, label .. (why and (" — " .. why) or ""))
    end
    F("ori", "Lien Hermes", "journal de discussion " .. yes(c.chatLog) .. ", chuchotement " .. yes(c.whisper)
        .. " — /ori diag canal pour l'essai")
    F("ori", "Sons", "fichiers " .. yes(c.sound))
end

O.commands.diag = function(arg)
    local word = (arg or ""):lower():match("^(%S+)")
    if word == "canal" or word == "lien" then
        if O.Bridge then O.Bridge.TestChannels() end
        return
    end
    D.caps = nil
    D.Report()
end
