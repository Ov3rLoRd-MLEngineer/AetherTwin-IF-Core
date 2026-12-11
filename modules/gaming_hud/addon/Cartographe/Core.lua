-- Core.lua : socle du Cartographe (écrit pour AetherTwin, aucun code ni donnée d'un autre addon).
--
-- Le Cartographe dessine NOS cartes à partir de ce que le joueur parcourt : un vrai traceur GPS qu'il met en marche
-- lui-même, des cartes générées pour chaque zone ou instance traversée, et des repères appris en jouant (maîtres
-- de vol, marchands, banques, points de récolte, rares et trésors aperçus). Il ne lit que ce que le jeu donne à un
-- addon : là où le jeu ferme la position (beaucoup d'instances), il le dit et ne devine rien.
--
--   /carto                       état et aide
--   /carto rec [nom] | stop       démarre / arrête l'enregistrement d'un trajet
--   /carto note <texte>           repère à votre position dans le trajet en cours
--   /carto carte                  la fenêtre des cartes générées
--   /carto exploration on|off     note en continu les zones parcourues (brouillard levé sur nos cartes)
--   /carto reperes [type]         repères appris près de vous ; /carto vol : maître de vol connu le plus proche
--   /carto coord on|off           coordonnées du joueur et du curseur sur la carte du monde
--   /carto diag                   ce que le jeu donne ici (position sur la carte, position du monde, rien)
local _, C = ...
local NS = HermesAssistantNS
if not NS then
    print("|cffff5555Cartographe|r : l'addon Hermes Assistant est nécessaire (dossier Interface/AddOns/HermesAssistant).")
    return
end
CartographeNS = C
NS.Carto = C
C.NS = NS
C.version = "0.1.0"
C.commands = {}
C.try, C.plain = NS.try, NS.Plain

local DEFAULTS = { coords = true, exploration = false, landmarks = true, mapPins = true, step = 3 }

function C.DB()
    CartographeDB = CartographeDB or {}
    local db = CartographeDB
    db.version = 1
    db.settings = db.settings or {}
    for k, v in pairs(DEFAULTS) do if db.settings[k] == nil then db.settings[k] = v end end
    db.traces = db.traces or {}
    db.landmarks = db.landmarks or {}
    db.explored = db.explored or {}
    return db
end
function C.Settings() return C.DB().settings end

-- Les cartes et repères sont rangés par version du jeu : un identifiant de carte n'a pas le même sens partout.
function C.Flavor() return (NS.Flavor and NS.Flavor()) or "unknown" end

function C.Log(text, level)
    if NS.Chat then NS.Chat.Say("carto", text, level) else NS.Log("|cffd8b26eCartographe|r — " .. tostring(text)) end
end

local function onoff(arg, current)
    arg = (arg or ""):lower()
    if arg == "on" or arg == "oui" then return true end
    if arg == "off" or arg == "non" then return false end
    return not current
end
C.OnOff = onoff

local Chat = NS.Chat
if Chat then
    Chat.AddAddon("carto", {
        label = "Cartographe", color = "d8b26e", slash = "/carto", version = C.version,
        tagline = "Traceur GPS, cartes générées à partir de vos trajets, repères appris en jouant.",
    })
    local R = function(spec) Chat.Register("carto", spec) end
    R({ name = "rec", aliases = { "enregistrer", "start" }, args = "[nom]", group = "Traceur",
        summary = "démarre l'enregistrement de votre trajet (vrai traceur GPS)",
        details = { "Exemple : /carto rec Mines de la Mort — puis jouez ; /carto stop pour finir.",
                    "La carte de chaque zone ou instance traversée se dessine à partir du trajet." } })
    R({ name = "stop", aliases = { "fin" }, group = "Traceur", summary = "arrête l'enregistrement en cours" })
    R({ name = "note", args = "<texte>", group = "Traceur", summary = "pose un repère nommé à votre position" })
    R({ name = "trajets", aliases = { "traces" }, args = "[oublier <n°>]", group = "Traceur",
        summary = "la liste des trajets enregistrés",
        details = { "/carto trajets oublier 3 : supprime le trajet n° 3 (définitif)." } })
    R({ name = "carte", aliases = { "fenetre", "fenêtre", "map" }, group = "Cartes",
        summary = "ouvre la fenêtre des cartes générées" })
    R({ name = "exploration", args = "on|off", group = "Cartes",
        summary = "note en continu les endroits parcourus, même sans trajet en cours" })
    R({ name = "coord", aliases = { "coords" }, args = "on|off", group = "Cartes",
        summary = "coordonnées du joueur et du curseur sur la carte du monde" })
    R({ name = "reperes", aliases = { "repères", "poi" }, args = "[type|carte on|off]", group = "Repères",
        summary = "les repères appris près de vous (maîtres de vol, marchands, récolte…)",
        details = { "Types : vol, marchand, reparation, entraineur, banque, courrier, hv, auberge, herbe, minerai, rare,",
                    "tresor. Exemple : /carto reperes herbe — les points d'herbes connus de cette zone." } })
    R({ name = "vol", aliases = { "taxi" }, group = "Repères",
        summary = "le GPS va au maître de vol connu le plus proche (utile quand la cible est loin)" })
    R({ name = "diag", group = "Aide", summary = "ce que le jeu donne ici : position sur la carte, du monde, ou rien" })
    R({ name = "icone", aliases = { "icône" }, group = "Aide", summary = "cache ou remontre l'icône de la minicarte" })
    R({ name = "aide", aliases = { "help", "?" }, args = "[commande|tout]", group = "Aide", summary = "l'aide détaillée" })
end

function C.Command(msg)
    msg = (msg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word, rest = msg:match("^(%S*)%s*(.*)$")
    word = (word or ""):lower()
    if Chat and (word == "aide" or word == "help" or word == "?") then Chat.Help("carto", rest) return end
    local aliases = { enregistrer = "rec", start = "rec", fin = "stop", traces = "trajets", fenetre = "carte",
                      ["fenêtre"] = "carte", map = "carte", coords = "coord", ["repères"] = "reperes", poi = "reperes",
                      taxi = "vol", ["icône"] = "icone" }
    word = aliases[word] or word
    local fn = C.commands[word]
    if fn then
        local ok, err = pcall(fn, rest or "")
        if not ok then C.Log("erreur : " .. tostring(err), "err") end
        return
    end
    if word ~= "" and Chat then Chat.Unknown("carto", word) return end
    local function status()
        local F = Chat and Chat.Field or function(_, k, v) C.Log(k .. " : " .. v) end
        local T = C.Tracker
        F("carto", "Traceur", T and T.Describe() or "—")
        F("carto", "Ici", C.Position and C.Position.Describe() or "—")
        F("carto", "Exploration continue", C.Settings().exploration and "oui" or "non")
        F("carto", "Repères connus", tostring(C.Landmarks and C.Landmarks.Count() or 0))
    end
    if Chat then Chat.Dashboard("carto", status) else status() end
end

if Chat then
    local ev = CreateFrame("Frame")
    ev:RegisterEvent("PLAYER_LOGIN")
    ev:SetScript("OnEvent", function()
        C.DB()
        if C_Timer and C_Timer.After then C_Timer.After(1.4, function() Chat.LoadLine("carto") end)
        else Chat.LoadLine("carto") end
    end)
end

function Cartographe_OnCompartmentClick()
    if C.MapView then C.MapView.Toggle() end
end

SLASH_CARTOGRAPHE1 = "/carto"
SLASH_CARTOGRAPHE2 = "/cartographe"
SlashCmdList = SlashCmdList or {}
SlashCmdList.CARTOGRAPHE = C.Command
