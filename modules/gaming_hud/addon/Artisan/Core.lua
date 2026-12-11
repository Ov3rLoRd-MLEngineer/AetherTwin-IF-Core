-- Core.lua : socle de l'Artisan (écrit pour AetherTwin, aucun code ni donnée d'un autre addon).
--
-- Le livre de fabrication de tout le compte : les recettes que Hermes lit quand vous ouvrez la fenêtre d'un métier
-- sont gardées pour chaque personnage. L'Artisan dit ensuite qui fabrique quoi, ce que vous possédez déjà des
-- composants (sacs et banques de tous vos personnages, via le coffre de Hermes), le coût et la marge aux prix de
-- l'hôtel des ventes que VOUS avez relevés, et met les composants manquants dans la liste d'achats. Il ne fabrique
-- rien, n'achète rien : il renseigne.
--
--   /art <objet>              recette, artisans, composants possédés et manquants, coût, marge
--   /art rentable [n]          les recettes connues les plus rentables aux prix relevés
--   /art fabricable            ce que vos composants permettent déjà de fabriquer
--   /art achats <objet> [xN]   ajoute les composants manquants à la liste d'achats de l'HV (/ha hv achats)
--   /art artisans              qui connaît quel métier ; /art oublier <personnage>
--   /art fenetre | icone | aide
local _, Art = ...
local NS = HermesAssistantNS
if not NS then
    print("|cffff5555Artisan|r : l'addon Hermes Assistant est nécessaire (dossier Interface/AddOns/HermesAssistant).")
    return
end
ArtisanNS = Art
NS.Artisan = Art
Art.NS = NS
Art.version = "0.1.0"
Art.commands = {}
Art.try, Art.plain = NS.try, NS.Plain
Art.AH_CUT = 0.05          -- part prélevée par l'hôtel des ventes sur une vente

function Art.DB()
    ArtisanDB = ArtisanDB or {}
    local db = ArtisanDB
    db.version = 1
    db.settings = db.settings or {}
    if db.settings.tooltip == nil then db.settings.tooltip = true end
    db.book = db.book or {}
    return db
end
function Art.Settings() return Art.DB().settings end

function Art.Log(text, level)
    if NS.Chat then NS.Chat.Say("art", text, level) else NS.Log("|cffc8a2ffArtisan|r — " .. tostring(text)) end
end

local Chat = NS.Chat
if Chat then
    Chat.AddAddon("art", {
        label = "Artisan", color = "c8a2ff", slash = "/art", version = Art.version,
        tagline = "Livre de fabrication du compte : qui fabrique quoi, composants, coût et marge.",
    })
    local R = function(spec) Chat.Register("art", spec) end
    R({ name = "recette", aliases = { "recipe" }, args = "<objet>", group = "Fabrication",
        summary = "recette d'un objet : artisans, composants possédés et manquants, coût, marge",
        details = { "Exemple : /art Potion de soins — « /art » suivi d'un nom suffit aussi.",
                    "Coût et prix viennent de vos relevés de l'hôtel des ventes (/ha hv scan)." } })
    R({ name = "rentable", aliases = { "profit" }, args = "[n]", group = "Fabrication",
        summary = "les recettes connues les plus rentables aux prix relevés" })
    R({ name = "fabricable", aliases = { "craftable" }, group = "Fabrication",
        summary = "ce que vos composants (tous personnages) permettent déjà de fabriquer" })
    R({ name = "achats", aliases = { "shopping" }, args = "<objet> [xN]", group = "Fabrication",
        summary = "ajoute les composants manquants à la liste d'achats de l'HV",
        details = { "Exemple : /art achats Potion de soins x5 — puis /ha hv achats pour la liste." } })
    R({ name = "artisans", aliases = { "crafters" }, args = "[oublier <perso>]", group = "Fabrication",
        summary = "vos personnages et leurs métiers lus",
        details = { "Les recettes s'enregistrent quand vous ouvrez la fenêtre d'un métier." } })
    R({ name = "infobulle", aliases = { "tooltip" }, args = "on|off", group = "Fabrication",
        summary = "« fabriqué par » et « composant de » dans l'infobulle des objets" })
    R({ name = "fenetre", aliases = { "fenêtre", "window" }, group = "Aide", summary = "la fenêtre de l'Artisan" })
    R({ name = "icone", aliases = { "icon", "icône" }, group = "Aide", summary = "cache ou remontre l'icône de la minicarte" })
    R({ name = "aide", aliases = { "help", "?" }, args = "[commande|tout]", group = "Aide", summary = "l'aide détaillée" })
end

function Art.Command(msg)
    msg = (msg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word, rest = msg:match("^(%S*)%s*(.*)$")
    word = (word or ""):lower()
    if Chat and Chat.Canonical then word = Chat.Canonical("art", word) end
    if Chat and word == "aide" then Chat.Help("art", rest) return end
    local fn = Art.commands[word]
    if fn then
        local ok, err = pcall(fn, rest or "")
        if not ok then Art.Log("erreur : " .. tostring(err), "err") end
        return
    end
    if word ~= "" then                                         -- « /art Potion de soins » : une recherche
        local ok, err = pcall(Art.commands.recette, msg)
        if not ok then Art.Log("erreur : " .. tostring(err), "err") end
        return
    end
    local function status()
        local F = Chat and Chat.Field or function(_, k, v) Art.Log(k .. " : " .. v) end
        local chars, recipes = Art.Book.Count()
        F("art", "Artisans connus", tostring(chars))
        F("art", "Recettes apprises", tostring(recipes))
        F("art", "Prix de l'HV", (NS.Auction and NS.Auction.Store().scanned) and NS.Theme.Ago(NS.Auction.Store().scanned)
            or "aucun relevé (/ha hv scan à l'hôtel des ventes)")
    end
    if Chat then Chat.Dashboard("art", status) else status() end
end

if Chat then
    local ev = CreateFrame("Frame")
    ev:RegisterEvent("PLAYER_LOGIN")
    ev:SetScript("OnEvent", function()
        Art.DB()
        if C_Timer and C_Timer.After then C_Timer.After(1.6, function() Chat.LoadLine("art") end)
        else Chat.LoadLine("art") end
    end)
end

function Artisan_OnCompartmentClick()
    if Art.UI then Art.UI.Toggle() end
end

SLASH_ARTISAN1 = "/art"
SLASH_ARTISAN2 = "/artisan"
SlashCmdList = SlashCmdList or {}
SlashCmdList.ARTISAN = Art.Command
