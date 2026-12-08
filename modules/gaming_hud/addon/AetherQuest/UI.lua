-- UI.lua : fenêtre et bouton de minicarte d'Aether Quest (visage de Fuma, le chat tigré d'Ov3rLoRd).
-- Tout ce que la fenêtre fait passe par les commandes existantes (/aq suivant, plan, quetes, parcours) :
-- rien de nouveau côté données, seulement des boutons à la place des lignes à taper.
--   /aq fenetre   ouvre ou ferme la fenêtre        /aq icone   cache ou remontre le bouton de la minicarte
local _, AQ = ...
local NS = AQ.NS
if not NS then return end
local T = NS.Theme
local MEDIA = "Interface\\AddOns\\AetherQuest\\Media\\"
local WIDTH, INNER = 430, 400
local MAX_GUIDES = 6

local UI = {}
AQ.UI = UI

local function yes(v) return v and "oui" or "non" end

local function minimapSettings()
    local s = NS.QuestDB().settings
    s.minimap = s.minimap or { angle = 225, hidden = false }
    return s.minimap
end

local function questSettings()             -- mêmes valeurs par défaut que Quests.lua (absent = affiché)
    local s = NS.AccountDB().settings
    for _, key in ipairs({ "questMap", "questMinimap", "gpsQuest" }) do
        if s[key] == nil then s[key] = true end
    end
    return s
end

local function header(parent, text, y)
    local fs = T.Title(parent, 13)
    fs:SetPoint("TOPLEFT", 16, y)
    fs:SetText(NS.Translate(text))
    return fs
end

local function body(parent, y)
    local fs = T.Text(parent, 12)
    fs:SetPoint("TOPLEFT", 18, y)
    fs:SetWidth(INNER - 4)
    fs:SetWordWrap(true)
    return fs
end

local win
local function build()
    if win then return win end
    win = T.Window("AetherQuestWindow", WIDTH, 520, "Aether Quest")
    local portrait = win:CreateTexture(nil, "ARTWORK")
    portrait:SetSize(54, 54)
    portrait:SetPoint("TOPLEFT", 10, -6)
    portrait:SetTexture(MEDIA .. "portrait")
    local sub = T.Text(win, 11)
    sub:SetPoint("TOP", 0, -32)
    sub:SetText(NS.Translate("Assistant de quêtes — Fuma veille sur votre parcours"))

    local y = -66
    header(win, "Prochaine étape", y)
    win.next = body(win, y - 20)
    y = y - 62
    win.go = T.Button(win, "Y aller (GPS)", 130, function() if NS.Planner then NS.Planner.Go() end UI.Refresh() end)
    win.go:SetPoint("TOPLEFT", 16, y)
    win.plan = T.Button(win, "", 250, function()
        AQ.commands.plan(NS.QuestDB().settings.plan and "off" or "on")
        UI.Refresh()
    end)
    win.plan:SetPoint("LEFT", win.go, "RIGHT", 8, 0)

    y = y - 36
    header(win, "Quêtes", y)
    win.quests = body(win, y - 20)
    y = y - 44
    win.toggles = {}
    local x = 16
    for _, t in ipairs({ { "carte", "questMap", "Carte" }, { "minicarte", "questMinimap", "Minicarte" },
                         { "gps", "gpsQuest", "GPS des quêtes" } }) do
        local word, key, label = t[1], t[2], t[3]
        local b = T.Button(win, "", 128, function()
            AQ.commands.quetes(word .. " " .. (questSettings()[key] and "off" or "on"))
            UI.Refresh()
        end)
        b:SetPoint("TOPLEFT", x, y)
        b.key, b.caption = key, label
        win.toggles[#win.toggles + 1] = b
        x = x + 134
    end
    y = y - 28
    win.base = T.Button(win, "Détail de la base et des paquets", INNER, function() AQ.commands.quetes("") end)
    win.base:SetPoint("TOPLEFT", 16, y)

    y = y - 36
    header(win, "Parcours", y)
    win.guide = body(win, y - 20)
    y = y - 44
    win.prev = T.Button(win, "< Étape", 96, function() if NS.Guides then NS.Guides.Step(-1) end UI.Refresh() end)
    win.prev:SetPoint("TOPLEFT", 16, y)
    win.nextStep = T.Button(win, "Étape >", 96, function() if NS.Guides then NS.Guides.Step(1) end UI.Refresh() end)
    win.nextStep:SetPoint("LEFT", win.prev, "RIGHT", 6, 0)
    win.stop = T.Button(win, "Arrêter", 90, function() if NS.Guides then NS.Guides.Stop() end UI.Refresh() end)
    win.stop:SetPoint("LEFT", win.nextStep, "RIGHT", 6, 0)
    win.rec = T.Button(win, "", 100, function()
        local G = NS.Guides
        if not G then return end
        if G.recording then G.RecStop() else G.RecStart("") end
        UI.Refresh()
    end)
    win.rec:SetPoint("LEFT", win.stop, "RIGHT", 6, 0)
    y = y - 28
    win.listTop = y
    win.list = {}
    for i = 1, MAX_GUIDES do
        local b = T.Button(win, "", INNER, function(self)
            if self.index and NS.Guides then NS.Guides.Start(self.index) end
            UI.Refresh()
        end)
        b:SetPoint("TOPLEFT", 16, y - (i - 1) * 24)
        win.list[i] = b
    end
    win.more = T.Text(win, 11)
    win.more:SetPoint("TOPLEFT", 18, y - MAX_GUIDES * 24 - 2)

    local help = T.Button(win, "Aide (/aq aide)", 130, function() AQ.Command("aide") end)
    help:SetPoint("BOTTOMRIGHT", -14, 12)
    win:SetScript("OnShow", function() UI.Refresh() end)
    win.elapsed = 0
    win:SetScript("OnUpdate", function(self, dt)        -- la prochaine étape bouge avec le joueur
        self.elapsed = self.elapsed + (dt or 0)
        if self.elapsed > 2 then self.elapsed = 0 UI.Refresh() end
    end)
    return win
end

function UI.Refresh()
    if not win or not win:IsShown() then return end
    local P, G, Q = NS.Planner, NS.Guides, NS.Quests
    win.next:SetText(NS.Translate(P and P.Describe() or "Planificateur indisponible."))
    win.plan:SetLabel("Le GPS suit le planificateur : " .. yes(NS.QuestDB().settings.plan))
    local s = questSettings()
    for _, b in ipairs(win.toggles) do
        b:SetLabel(b.caption .. " : " .. yes(s[b.key]))
        b:SetSelected(s[b.key])
    end
    local n = 0
    if Q and Q.Store then for _ in pairs(Q.Store().quests) do n = n + 1 end end
    local packs = 0
    if NS.QuestData then for _ in ipairs(NS.QuestData.For(NS.Flavor())) do packs = packs + 1 end end
    win.quests:SetText(NS.Translate(string.format("%d quêtes apprises en jouant (%s), %d paquet(s) de données.", n,
        tostring(NS.Flavor()), packs)))

    local g, index, step = nil, nil, nil
    if G and G.Current then g, index, step = G.Current() end
    if G and G.recording then
        win.guide:SetText(NS.Translate("Enregistrement en cours : " .. #(G.recording.steps or {}) .. " étape(s). "
            .. "Jouez normalement ; « Terminer » le range dans la liste."))
    elseif g then
        win.guide:SetText(NS.Translate(string.format("%s — étape %d / %d%s", g.title or g.id, index or 0, #g.steps,
            (step and G.Describe) and (" : " .. tostring(G.Describe(step))) or "")))
    else
        win.guide:SetText(NS.Translate("Aucun parcours lancé. Choisissez-en un ci-dessous, ou enregistrez le vôtre."))
    end
    for _, b in ipairs({ win.prev, win.nextStep, win.stop }) do b:SetAlpha(g and 1 or 0.45) end
    win.rec:SetLabel((G and G.recording) and "Terminer" or "Enregistrer")
    win.rec:SetSelected(G and G.recording)

    local list = (G and G.Available) and G.Available() or {}
    for i, b in ipairs(win.list) do
        local guide = list[i]
        if guide then
            b.index = i
            b:SetLabel(string.format("%d. %s (%d étapes)%s", i, guide.title or guide.id, #guide.steps,
                guide.draft and " — brouillon" or ""))
            b:SetSelected(g and guide.id == g.id)
            b:Show()
        else
            b.index = nil
            b:Hide()
        end
    end
    if #list == 0 then
        win.more:SetText(NS.Translate("Aucun parcours pour ce personnage (version du jeu, faction)."))
    elseif #list > MAX_GUIDES then
        win.more:SetText(string.format(NS.Translate("… et %d autre(s) : /aq parcours pour la liste complète."), #list - MAX_GUIDES))
    else
        win.more:SetText("")
    end
end

function UI.Toggle()
    build()
    if win:IsShown() then win:Hide() else win:Show() end
end

local function menu()
    local s = questSettings()
    local G = NS.Guides
    return {
        { "Ouvrir la fenêtre", UI.Toggle },
        { "Prochaine étape (GPS)", function() if NS.Planner then NS.Planner.Go() end end },
        { "Le GPS suit le planificateur : " .. yes(NS.QuestDB().settings.plan),
          function() AQ.commands.plan(NS.QuestDB().settings.plan and "off" or "on") end },
        { "Quêtes sur la carte : " .. yes(s.questMap),
          function() AQ.commands.quetes("carte " .. (s.questMap and "off" or "on")) end },
        { "Quêtes sur la minicarte : " .. yes(s.questMinimap),
          function() AQ.commands.quetes("minicarte " .. (s.questMinimap and "off" or "on")) end },
        { "Parcours : étape suivante", function() if G then G.Step(1) end end },
        { "Parcours : arrêter", function() if G then G.Stop() end end },
    }
end

local button
local function create()
    if button or not (NS.Minimap and NS.Minimap.AddButton) then return end
    button = NS.Minimap.AddButton({
        name = "AetherQuestMinimapButton", title = "Aether Quest", icon = MEDIA .. "icon", tint = false,
        angle = 225, settings = minimapSettings, menu = menu, onLeft = UI.Toggle, hiddenHint = "/aq icone",
        tooltip = { "Clic gauche : fenêtre des quêtes et parcours" },
    })
end

AQ.commands.fenetre = UI.Toggle
AQ.commands["fenêtre"] = UI.Toggle
AQ.commands.icone = function()
    create()
    if button then NS.Minimap.Toggle(button) end
end
AQ.commands["icône"] = AQ.commands.icone

if NS.Chat then
    NS.Chat.Register("aq", { name = "fenetre", aliases = { "fenêtre" }, group = "Interface",
        summary = "ouvre ou ferme la fenêtre d'Aether Quest (aussi : clic gauche sur Fuma, près de la minicarte)" })
    NS.Chat.Register("aq", { name = "icone", aliases = { "icône" }, group = "Interface",
        summary = "cache ou remontre le bouton de la minicarte" })
end

-- Compartiment des addons de Retail (## AddonCompartmentFunc) : même effet que le bouton.
function AetherQuest_OnCompartmentClick(_, mouse)
    if mouse == "RightButton" and button then NS.Minimap.ShowMenu(button) else UI.Toggle() end
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() create() end)
