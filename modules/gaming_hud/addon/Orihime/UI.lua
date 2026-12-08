-- UI.lua : fenêtre et bouton de minicarte d'Orihime (visage d'Inoue, la chatte calico d'Ov3rLoRd).
-- Chaque bouton appelle une commande /ori existante : la fenêtre ne fait rien que le chat ne sache déjà faire.
--   /ori fenetre   ouvre ou ferme la fenêtre        /ori icone   cache ou remontre le bouton de la minicarte
local _, O = ...
local NS = O and O.NS
if not NS then return end
local T = NS.Theme
local MEDIA = "Interface\\AddOns\\Orihime\\Media\\"
local WIDTH = 450
local LINKS = { "off", "print", "chuchoter" }
local LINK_LABELS = { off = "coupé", print = "print", chuchoter = "chuchoter" }

local UI = {}
O.UI = UI

local function yes(v) return v and "oui" or "non" end

local function minimapSettings()
    local s = O.Settings()
    s.minimap = s.minimap or { angle = 175, hidden = false }
    return s.minimap
end

local function header(parent, text, y)
    local fs = T.Title(parent, 13)
    fs:SetPoint("TOPLEFT", 16, y)
    fs:SetText(NS.Translate(text))
    return fs
end

local function run(name, arg)
    local fn = O.commands[name]
    if fn then
        local ok, err = pcall(fn, arg or "")
        if not ok then O.Log("erreur : " .. tostring(err), "err") end
    end
    UI.Refresh()
end

local function nextLink()
    local current = O.Settings().link or "off"
    for i, v in ipairs(LINKS) do if v == current then return LINKS[i % #LINKS + 1] end end
    return "print"
end

local function nextVoice()
    local V = O.Voice
    if not V or #V.order == 0 then return nil end
    local current = O.Settings().voice
    if current == nil or current == "off" then return V.order[1] end
    for i, name in ipairs(V.order) do
        if name == current then return V.order[i + 1] or "off" end
    end
    return V.order[1]
end

local win
local function build()
    if win then return win end
    win = T.Window("OrihimeWindow", WIDTH, 500, "Orihime")
    local portrait = win:CreateTexture(nil, "ARTWORK")
    portrait:SetSize(54, 54)
    portrait:SetPoint("TOPLEFT", 10, -6)
    portrait:SetTexture(MEDIA .. "portrait")
    local sub = T.Text(win, 11)
    sub:SetPoint("TOP", 0, -32)
    sub:SetText(NS.Translate("Alertes de combat — Inoue garde un œil sur le combat"))

    local y = -66
    header(win, "État", y)
    y = y - 22
    win.enabled = T.Button(win, "", 132, function() run(O.Settings().enabled and "off" or "on") end)
    win.enabled:SetPoint("TOPLEFT", 16, y)
    win.raid = T.Button(win, "", 150, function() run("raid") end)
    win.raid:SetPoint("LEFT", win.enabled, "RIGHT", 6, 0)
    win.link = T.Button(win, "", 130, function() run("lien", nextLink()) end)
    win.link:SetPoint("LEFT", win.raid, "RIGHT", 6, 0)
    y = y - 26
    win.linkTest = T.Button(win, "Tester le lien avec WoW Assistant", 300, function() run("diag", "canal") end)
    win.linkTest:SetPoint("TOPLEFT", 16, y)

    y = y - 34
    header(win, "Alertes (clic : on/off — > : essai)", y)
    y = y - 22
    win.alerts = {}
    for i, e in ipairs(O.EVENTS) do
        local col, row = (i - 1) % 2, math.floor((i - 1) / 2)
        local b = T.Button(win, "", 168, function(self)
            run("alertes", self.id .. " " .. (O.Settings().alerts[self.id] and "off" or "on"))
        end)
        b.id, b.caption = e.id, e.label
        b:SetPoint("TOPLEFT", 16 + col * 212, y - row * 24)
        local t = T.Button(win, ">", 32, function() run("test", e.id) end)
        t:SetPoint("LEFT", b, "RIGHT", 4, 0)
        b.test = t
        win.alerts[#win.alerts + 1] = b
    end
    y = y - math.ceil(#O.EVENTS / 2) * 24 - 10

    header(win, "Seuils", y)
    y = y - 22
    local function stepper(x, label, key, word)
        local fs = T.Text(win, 12)
        fs:SetPoint("TOPLEFT", x, y - 4)
        fs:SetWidth(130)
        local minus = T.Button(win, "-", 28, function()
            run("seuil", word .. " " .. math.max(5, (O.Settings()[key] or 0) - 5))
        end)
        minus:SetPoint("TOPLEFT", x + 132, y)
        local plus = T.Button(win, "+", 28, function()
            run("seuil", word .. " " .. math.min(95, (O.Settings()[key] or 0) + 5))
        end)
        plus:SetPoint("LEFT", minus, "RIGHT", 4, 0)
        fs.key, fs.label, fs.minus, fs.plus = key, label, minus, plus
        return fs
    end
    win.pv = stepper(18, "PV bas", "pvBas", "pv")
    win.res = stepper(228, "Ressource", "ressourceBasse", "ressource")

    y = y - 34
    header(win, "Voix", y)
    win.voice = T.Text(win, 12)
    win.voice:SetPoint("TOPLEFT", 18, y - 20)
    win.voice:SetWidth(WIDTH - 40)
    y = y - 42
    win.voiceNext = T.Button(win, "Changer de voix", 150, function()
        local want = nextVoice()
        if want then run("voix", want) else run("voix", "") end
    end)
    win.voiceNext:SetPoint("TOPLEFT", 16, y)
    win.voiceTest = T.Button(win, "Essai de la voix", 150, function() run("voix", "test") end)
    win.voiceTest:SetPoint("LEFT", win.voiceNext, "RIGHT", 6, 0)

    local x = 16
    for _, b in ipairs({ { "Diagnostic", "diag" }, { "Timers appris", "timers" }, { "Vos alertes", "regles" },
                         { "Aide", "aide" } }) do
        local word = b[2]
        local btn = T.Button(win, b[1], 98, function()
            if word == "aide" then O.Command("aide") else run(word) end
        end)
        btn:SetPoint("BOTTOMLEFT", x, 12)
        x = x + 104
    end

    win:SetScript("OnShow", function() UI.Refresh() end)
    return win
end

function UI.Refresh()
    if not win or not win:IsShown() then return end
    local s = O.Settings()
    win.enabled:SetLabel(s.enabled and "Active" or "En pause")
    win.enabled:SetSelected(s.enabled)
    win.raid:SetLabel("Mode raid : " .. yes(not s.hermesCombat))
    win.raid:SetSelected(not s.hermesCombat)
    win.link:SetLabel("Lien : " .. (LINK_LABELS[s.link] or tostring(s.link)))
    win.link:SetSelected(s.link ~= "off")
    for _, b in ipairs(win.alerts) do
        local available = not (O.Diag and O.Diag.Alert and O.Diag.Alert(b.id) == false)
        b:SetLabel(b.caption .. (available and "" or " (n/d)") .. " : " .. (s.alerts[b.id] and "on" or "off"))
        b:SetSelected(s.alerts[b.id])
        b:SetAlpha(available and 1 or 0.5)
        b.test:SetAlpha(available and 1 or 0.5)
    end
    for _, fs in ipairs({ win.pv, win.res }) do
        fs:SetText(NS.Translate(string.format("%s : %d %%", fs.label, s[fs.key] or 0)))
    end
    win.voice:SetText(NS.Translate("Voix : " .. ((O.Voice and O.Voice.Describe()) or "aucun pack installé")
        .. " — canal " .. tostring(s.soundChannel)))
end

function UI.Toggle()
    build()
    if win:IsShown() then win:Hide() else win:Show() end
end

local function menu()
    local s = O.Settings()
    return {
        { "Ouvrir la fenêtre", UI.Toggle },
        { s.enabled and "Mettre en pause" or "Activer", function() run(s.enabled and "off" or "on") end },
        { "Mode raid : " .. yes(not s.hermesCombat), function() run("raid") end },
        { "Lien Hermes : " .. (LINK_LABELS[s.link] or tostring(s.link)) .. " (changer)",
          function() run("lien", nextLink()) end },
        { "Alerte d'essai", function() run("test", "interruption") end },
        { "Diagnostic", function() run("diag") end },
    }
end

local button
local function create()
    if button or not (NS.Minimap and NS.Minimap.AddButton) then return end
    button = NS.Minimap.AddButton({
        name = "OrihimeMinimapButton", title = "Orihime", icon = MEDIA .. "icon", tint = false,
        angle = 175, settings = minimapSettings, menu = menu, onLeft = UI.Toggle, hiddenHint = "/ori icone",
        tooltip = { "Clic gauche : alertes, voix et lien Hermes" },
    })
end

O.commands.fenetre = UI.Toggle
O.commands["fenêtre"] = UI.Toggle
O.commands.icone = function()
    create()
    if button then NS.Minimap.Toggle(button) end
end
O.commands["icône"] = O.commands.icone

if NS.Chat then
    NS.Chat.Register("ori", { name = "fenetre", aliases = { "fenêtre" }, group = "Interface",
        summary = "ouvre ou ferme la fenêtre d'Orihime (aussi : clic gauche sur Inoue, près de la minicarte)" })
    NS.Chat.Register("ori", { name = "icone", aliases = { "icône" }, group = "Interface",
        summary = "cache ou remontre le bouton de la minicarte" })
end

-- Compartiment des addons de Retail (## AddonCompartmentFunc) : même effet que le bouton.
function Orihime_OnCompartmentClick(_, mouse)
    if mouse == "RightButton" and button then NS.Minimap.ShowMenu(button) else UI.Toggle() end
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() create() end)
