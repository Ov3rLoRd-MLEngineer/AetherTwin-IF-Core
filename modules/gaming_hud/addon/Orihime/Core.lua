-- Core.lua : socle d'Orihime, les alertes de combat d'AetherTwin (écrit pour AetherTwin, aucun code d'un autre addon).
--
-- Orihime regroupe des alertes façon DBM / WeakAuras : elle ne voit que ce que l'API du jeu permet sur chaque
-- version (/ori diag le dit), affiche l'alerte, joue la réplique du pack de voix choisi et, si le lien est activé,
-- écrit une ligne « [Ori] … » dans la discussion pour que WoW Assistant la lise dans le journal du jeu (Logs) et la
-- passe à Hermes. Rien n'est jamais envoyé au jeu depuis l'extérieur : le Hub ne fait que lire les fichiers.
--
--   /ori                    état et commandes          /ori raid      Hermes se tait pendant les combats
--   /ori diag [canal]       ce qui marche ici          /ori voix …    pack de voix
local _, O = ...
local NS = HermesAssistantNS
if not NS then
    print("|cffff5555Orihime|r : l'addon Hermes Assistant est nécessaire (dossier Interface/AddOns/HermesAssistant).")
    return
end
OrihimeNS = O
O.NS = NS
O.version = "0.1.0"
O.commands = {}

-- Catalogue des événements : nom court (lignes [Ori], répliques des packs de voix), libellé, couleur, urgence
O.EVENTS = {
    { id = "interruption", label = "Interruption", color = "ffcc33" },
    { id = "pv_bas", label = "PV bas", color = "ff5555", urgent = true },
    { id = "ressource_basse", label = "Ressource basse", color = "66aaff" },
    { id = "proc", label = "Proc", color = "ffd27f" },
    { id = "aggro", label = "Aggro", color = "ff8844" },
    { id = "dissipation", label = "Dissipation", color = "cc88ff" },
    { id = "allie_mort", label = "Allié mort", color = "ff3333", urgent = true },
    { id = "regle", label = "Vos alertes", color = "9fd3ff" },
    { id = "timer", label = "Timers de boss", color = "ffaa55" },
    { id = "avertissement", label = "Avertissements du boss", color = "ff7744" },
    { id = "fin_combat", label = "Fin de combat", color = "9d9d9d" },
}
O.EVENT = {}
for _, e in ipairs(O.EVENTS) do O.EVENT[e.id] = e end

local DEFAULTS = {
    enabled = true, display = true, sound = true, hermesCombat = true, link = "off", soundChannel = "Dialog",
    pvBas = 35, ressourceBasse = 20, cooldown = 3,
}

function O.DB()
    OrihimeDB = OrihimeDB or {}
    local db = OrihimeDB
    db.version = 1
    db.settings = db.settings or {}
    local s = db.settings
    for k, v in pairs(DEFAULTS) do if s[k] == nil then s[k] = v end end
    s.alerts = s.alerts or {}
    for _, e in ipairs(O.EVENTS) do if s.alerts[e.id] == nil then s.alerts[e.id] = true end end
    db.charKey = db.charKey or {}
    return db
end
function O.Settings() return O.DB().settings end

function O.Log(text, level)
    if NS.Chat then NS.Chat.Say("ori", text, level) else print("|cffff9966Orihime|r · " .. tostring(text)) end
end

O.inCombat = false
O.last = {}           -- événement (ou clé) -> dernier instant affiché
O.history = {}        -- les 30 dernières alertes (pour /ori et le test)

---------------------------------------------------------------------------
-- Affichage : une ligne au milieu de l'écran qui s'efface
---------------------------------------------------------------------------
local frame, text
local function ensureFrame()
    if frame then return frame end
    frame = CreateFrame("Frame", "OrihimeAlertFrame", UIParent)
    frame:SetSize(800, 60)
    frame:SetPoint("TOP", UIParent, "TOP", 0, -170)
    if frame.SetFrameStrata then frame:SetFrameStrata("HIGH") end
    text = frame:CreateFontString(nil, "OVERLAY", "GameFontNormalHuge")
    text:SetPoint("CENTER")
    frame.text = text
    frame:SetScript("OnUpdate", function(self)
        local left = (self.until_ or 0) - GetTime()
        if left <= 0 then self:Hide() elseif left < 0.6 and self.SetAlpha then self:SetAlpha(left / 0.6) end
    end)
    frame:Hide()
    return frame
end

function O.Show(message, color)
    if not O.Settings().display then return end
    local f = ensureFrame()
    f.text:SetText(NS.Translate("|cff" .. (color or "ffffff") .. message .. "|r"))
    f.until_ = GetTime() + 2.5
    if f.SetAlpha then f:SetAlpha(1) end
    f:Show()
end

---------------------------------------------------------------------------
-- Émettre une alerte : affichage, voix, ligne pour Hermes
--   O.Emit("interruption", { text = "Interromps : Trait de l'ombre", spell = "Trait de l'ombre", key = "…" })
---------------------------------------------------------------------------
-- Cohabitation : si DBM ou BigWigs est chargé, les timers et avertissements de boss restent à lui (pas de double
-- annonce) ; Orihime les note quand même pour Hermes. /ori cohabitation off les rend à Orihime.
local BOSS_EVENTS = { timer = true, avertissement = true }
function O.LeftToBossMod(event)
    if not BOSS_EVENTS[event] or O.Settings().withBossMods then return false end
    local other = NS.OtherAddon and NS.OtherAddon("bossmods")
    if not other then return false end
    if not O.bossModNoted then
        O.bossModNoted = true
        O.Log(other .. " " .. NS.Translate("est actif : Orihime lui laisse les timers et avertissements de boss (/ori cohabitation off pour les garder aussi)."))
    end
    return true
end

function O.Emit(event, info)
    local s = O.Settings()
    info = info or {}
    if not s.enabled or s.alerts[event] == false then return false end
    local key = info.key or event
    local now = GetTime()
    if not info.force and O.last[key] and now - O.last[key] < (info.cooldown or s.cooldown) then return false end
    O.last[key] = now
    local e = O.EVENT[event] or { label = event, color = "ffffff" }
    local quiet = O.LeftToBossMod(event)    -- cohabitation : DBM ou BigWigs annonce déjà les sorts du boss
    if info.text and not info.silent and not quiet then O.Show(info.text, info.color or e.color) end
    if O.Voice and not quiet then O.Voice.Play(info.voice or event, e.urgent or info.urgent) end
    if O.Bridge then O.Bridge.Write(event, info) end
    table.insert(O.history, 1, { event = event, text = info.text, t = now })
    if #O.history > 30 then table.remove(O.history) end
    return true
end

---------------------------------------------------------------------------
-- Commandes : /ori, /orihime (registre partagé avec Hermes et Aether Quest)
---------------------------------------------------------------------------
local Chat = NS.Chat
if Chat then
    Chat.AddAddon("ori", {
        label = "Orihime", color = "ff9966", slash = "/ori", version = O.version,
        tagline = "Alertes de combat, voix et lien vers Hermes ; seulement ce que le jeu permet ici.",
    })
    local R = function(spec) Chat.Register("ori", spec) end
    R({ name = "on", group = "Alertes", summary = "active Orihime" })
    R({ name = "cohabitation", args = "[on|off]", group = "Alertes",
        summary = "laisse les timers de boss à DBM ou BigWigs s'ils sont là (on, par défaut) ou les garde aussi (off)" })
    R({ name = "off", group = "Alertes", summary = "met Orihime en pause (plus d'alerte ni de ligne pour Hermes)" })
    R({ name = "alertes", aliases = { "alerte" }, args = "[nom on|off]", group = "Alertes",
        summary = "la liste des alertes et leur état",
        details = { "Exemple : /ori alerte aggro off — plus d'alerte d'aggro.",
                    "Noms : interruption, pv_bas, ressource_basse, proc, aggro, dissipation, allie_mort, regle, timer,",
                    "avertissement." } })
    R({ name = "seuil", args = "pv|ressource <pourcentage>", group = "Alertes",
        summary = "seuils des alertes PV bas (35 %) et ressource basse (20 %)" })
    R({ name = "interruption", args = "[n°]", group = "Alertes",
        summary = "choisit votre sort d'interruption parmi ceux du grimoire",
        details = { "Sans numéro : la liste des sorts du grimoire qui interrompent (d'après leur description).",
                    "Avec un numéro : ce sort est surveillé ; l'alerte dit s'il est prêt." } })
    R({ name = "dissipation", args = "[magie poison maladie malédiction]", group = "Alertes",
        summary = "les types d'effets que vous savez dissiper" })
    R({ name = "test", args = "[événement]", group = "Alertes", summary = "joue une alerte d'essai" })
    R({ name = "raid", group = "Hermes",
        summary = "Hermes se tait pendant les combats (ou reprend) ; un résumé à la fin",
        details = { "Mode raid actif : aucune ligne pour Hermes pendant le combat, un seul résumé quand il se termine.",
                    "Hermes ne parle alors qu'entre deux combats de boss." } })
    R({ name = "lien", args = "off|print|chuchoter", group = "Hermes",
        summary = "la façon d'écrire les lignes [Ori] que WoW Assistant lit",
        details = { "/ori diag canal écrit une ligne d'essai par façon ; WoW Assistant dit laquelle arrive.",
                    "Le journal de discussion du jeu (/chatlog) est activé avec le lien." } })
    R({ name = "voix", args = "[nom|off|test|canal <Master|Dialog|SFX>]", group = "Voix",
        summary = "pack de voix des alertes (installé par WoW Assistant)" })
    R({ name = "regles", aliases = { "règles" }, group = "Vos alertes",
        summary = "les alertes écrites dans WoW Assistant (Orihime_Regles)" })
    R({ name = "timers", group = "Vos alertes", summary = "les timers de boss appris de vos journaux de combat" })
    R({ name = "frise", aliases = { "timeline" }, group = "Vos alertes",
        summary = "la frise de boss du jeu (Retail) : état et rencontres notées",
        details = { "Sur Retail, le jeu fournit sa propre frise des sorts de boss : Orihime prévient 5 s avant chacun",
                    "et donne une voix aux avertissements, sans rien répéter à l'écran." } })
    R({ name = "diag", args = "[canal]", group = "Diagnostic",
        summary = "ce que chaque alerte peut voir sur cette version du jeu" })
    R({ name = "fenetre", aliases = { "fenêtre", "window" }, group = "Aide", summary = "la fenêtre des réglages d'Orihime" })
    R({ name = "icone", aliases = { "icon", "icône" }, group = "Aide", summary = "cache ou remontre l'icône de la minicarte" })
    R({ name = "aide", aliases = { "help", "?" }, args = "[commande|tout]", group = "Aide", summary = "l'aide détaillée" })
end

local function onoff(v) return v and "|cff66dd66on|r" or "|cff9d9d9doff|r" end
O.OnOff = onoff

O.commands.cohabitation = function(arg)
    local s = O.Settings()
    local word = (arg or ""):lower()
    if word == "off" then s.withBossMods = true elseif word == "on" then s.withBossMods = false end
    local other = NS.OtherAddon and NS.OtherAddon("bossmods")
    O.Log(s.withBossMods and "Timers et avertissements de boss : Orihime les annonce aussi."
          or "Timers et avertissements de boss : laissés à DBM ou BigWigs quand l'un d'eux est chargé.")
    O.Log(other and (other .. " " .. NS.Translate("est chargé.")) or "Ni DBM ni BigWigs n'est chargé.")
end

O.commands.on = function() O.Settings().enabled = true O.Log("Orihime active.", "ok") end
O.commands.off = function() O.Settings().enabled = false O.Log("Orihime en pause (/ori on pour reprendre).", "warn") end

O.commands.alertes = function(arg)
    local name, value = (arg or ""):lower():match("^(%S+)%s+(%S+)")
    local s = O.Settings()
    if name and O.EVENT[name] and (value == "on" or value == "off") then
        s.alerts[name] = (value == "on")
        O.Log(O.EVENT[name].label .. " : " .. onoff(s.alerts[name]))
        return
    end
    local parts = {}
    for _, e in ipairs(O.EVENTS) do
        local ok = O.Diag and O.Diag.Alert(e.id)
        parts[#parts + 1] = e.id .. " " .. onoff(s.alerts[e.id]) .. ((ok == false) and " (indisponible ici)" or "")
    end
    O.Log("Alertes : " .. table.concat(parts, " · "))
end
O.commands.alerte = O.commands.alertes

O.commands.seuil = function(arg)
    local what, value = (arg or ""):lower():match("^(%S+)%s+(%d+)")
    local s = O.Settings()
    value = tonumber(value)
    if what == "pv" and value and value > 0 and value < 100 then s.pvBas = value
    elseif (what == "ressource" or what == "mana") and value and value > 0 and value < 100 then s.ressourceBasse = value
    else O.Log("Usage : /ori seuil pv 35   ou   /ori seuil ressource 20", "warn") return end
    O.Log(string.format("Seuils : PV bas %d %%, ressource basse %d %%", s.pvBas, s.ressourceBasse), "ok")
end

O.commands.test = function(arg)
    local id = (arg or ""):lower():match("^(%S+)") or "interruption"
    local e = O.EVENT[id]
    if not e then O.Log("Événement inconnu : " .. id .. " (voir /ori alertes)", "warn") return end
    O.Emit(id, { text = "Essai : " .. e.label, force = true, test = true })
end

O.commands.raid = function()
    local s = O.Settings()
    s.hermesCombat = not s.hermesCombat
    O.Log(s.hermesCombat and "Mode raid arrêté : Hermes peut parler pendant les combats."
        or "Mode raid : Hermes se tait pendant les combats ; un résumé à la fin de chacun.", "ok")
    if O.Bridge then O.Bridge.Write("reglage", { raid = s.hermesCombat and 0 or 1, force = true }) end
end

local function dashboard()
    local s = O.Settings()
    local F = Chat.Field
    F("ori", "État", s.enabled and "active" or "en pause (/ori on)", s.enabled and "ok" or "warn")
    local on, off = 0, 0
    for _, e in ipairs(O.EVENTS) do if s.alerts[e.id] then on = on + 1 else off = off + 1 end end
    F("ori", "Alertes", string.format("%d actives, %d coupées — PV bas %d %%, ressource %d %%", on, off,
        s.pvBas, s.ressourceBasse))
    F("ori", "Hermes", (s.hermesCombat and "peut parler en combat" or "mode raid : se tait en combat")
        .. " — lien " .. tostring(s.link), (s.link == "off") and "warn" or nil)
    F("ori", "Voix", (O.Voice and O.Voice.Describe()) or "aucune")
    if s.interrupt then F("ori", "Interruption", s.interrupt.name or "?") end
    if O.Rules then F("ori", "Vos alertes", O.Rules.Describe()) end
end

function O.Command(msg)
    msg = (msg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word, rest = msg:match("^(%S*)%s*(.*)$")
    word = (word or ""):lower()
    if Chat and Chat.Canonical then word = Chat.Canonical("ori", word) end     -- alias et mots communs (icon, help…)
    if Chat and word == "aide" then Chat.Help("ori", rest) return end
    local fn = O.commands[word]
    if fn then
        local ok, err = pcall(fn, rest or "")
        if not ok then O.Log("erreur : " .. tostring(err), "err") end
        return
    end
    if word ~= "" and Chat then Chat.Unknown("ori", word) return end
    if Chat then Chat.Dashboard("ori", dashboard) else dashboard() end
end

SLASH_ORIHIME1 = "/ori"
SLASH_ORIHIME2 = "/orihime"
SlashCmdList = SlashCmdList or {}
SlashCmdList.ORIHIME = O.Command

local ev = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED" }) do pcall(ev.RegisterEvent, ev, e) end
ev:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_LOGIN" then
        O.DB()
        if Chat then
            if C_Timer and C_Timer.After then C_Timer.After(1.4, function() Chat.LoadLine("ori") end)
            else Chat.LoadLine("ori") end
        end
    elseif event == "PLAYER_REGEN_DISABLED" then
        O.inCombat, O.combatStart = true, GetTime()
        if O.Bridge then O.Bridge.CombatStart() end
    elseif event == "PLAYER_REGEN_ENABLED" then
        O.inCombat = false
        local duration = GetTime() - (O.combatStart or GetTime())
        if O.Bridge then O.Bridge.CombatEnd(duration) end
    end
end)
