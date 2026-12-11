-- Minimap.lua : boutons ronds autour de la minicarte, déplaçables tout autour (glisser avec le clic gauche).
-- Hermes Assistant pose le sien (logo AetherTwin) ; Aether Quest et Orihime posent le leur avec NS.Minimap.AddButton.
-- Clic gauche : la fenêtre principale de l'addon. Clic droit : son menu. Position (angle) gardée pour tout le compte.
-- /ha icon (ou /aq icone, /ori icone) pour cacher ou remontrer un bouton.
local ADDON_NAME, NS = ...
local T = NS.Theme
local M = {}
NS.Minimap = M
M.buttons = {}
M.menus = {}          -- bouton -> son menu (ouvert au premier clic droit)

-- Minicarte carrée (certaines interfaces) : on suit le bord du carré au lieu du cercle.
local function place(button)
    local angle = math.rad(button.spec.settings().angle or button.spec.angle or 200)
    local x, y = math.cos(angle), math.sin(angle)
    local radius = (Minimap:GetWidth() / 2) + 6
    local shape = type(GetMinimapShape) == "function" and GetMinimapShape() or "ROUND"
    if shape == "SQUARE" then
        local m = math.max(math.abs(x), math.abs(y))
        x, y = x / m, y / m
        radius = radius * 0.98
    end
    button:ClearAllPoints()
    button:SetPoint("CENTER", Minimap, "CENTER", x * radius, y * radius)
end

local function dragUpdate(button)
    local mx, my = Minimap:GetCenter()
    local scale = Minimap:GetEffectiveScale()
    local cx, cy = GetCursorPosition()
    cx, cy = cx / scale, cy / scale
    button.spec.settings().angle = math.deg(math.atan2(cy - my, cx - mx)) % 360
    place(button)
end

-- Petit menu maison (le système de menus du jeu change selon la version : on n'en dépend pas).
-- Les entrées sont relues à chaque ouverture : un libellé peut dire l'état (« Mode raid : oui »).
local function showMenu(button)
    local spec = button.spec
    local menu = M.menus[button]
    if not menu then
        menu = CreateFrame("Frame", spec.name .. "Menu", UIParent)
        menu:SetFrameStrata("DIALOG")
        menu:SetClampedToScreen(true)
        menu:EnableMouse(true)
        local bg = menu:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints()
        bg:SetTexture(NS.media .. "panel.tga")
        T.Border(menu, 0)
        local title = T.Title(menu, 14)
        title:SetPoint("TOP", 0, -8)
        title:SetText(NS.Translate(spec.title))
        menu.items = {}
        menu:SetScript("OnUpdate", function(self)
            -- se ferme quand la souris s'en va (après un court délai) : comme les menus du jeu
            if self:IsMouseOver() or button:IsMouseOver() then self.away = nil return end
            self.away = self.away or GetTime()
            if GetTime() - self.away > 1.2 then self:Hide() end
        end)
        M.menus[button] = menu
    end
    local entries = spec.menu()
    entries[#entries + 1] = { "Cacher cette icône", function() M.SetHidden(button, true) end }
    local y = -32
    for i, e in ipairs(entries) do
        local b = menu.items[i]
        if not b then
            b = T.Button(menu, "", 230, function(self) menu:Hide() if self.run then self.run() end end)
            menu.items[i] = b
        end
        b:SetLabel(e[1])
        b.run = e[2]
        b:ClearAllPoints()
        b:SetPoint("TOP", 0, y)
        b:Show()
        y = y - 22
    end
    for i = #entries + 1, #menu.items do menu.items[i]:Hide() end
    menu:SetSize(250, -y + 8)
    menu:ClearAllPoints()
    menu:SetPoint("TOPRIGHT", button, "BOTTOMLEFT", 4, 4)
    menu.away = nil
    menu:Show()
end
M.ShowMenu = showMenu

-- spec = { name = "NomGlobalDuBouton", title = "Titre", icon = "chemin\\icon", tint = true|false,
--          angle = position par défaut (degrés), settings = function() return table { angle, hidden } end,
--          onLeft = function(), menu = function() return { { libellé, fonction }, … } end,
--          tooltip = { "ligne", … }, hiddenHint = "/xx icone" }
function M.AddButton(spec)
    if not Minimap then return nil end
    if M.buttons[spec.name] then return M.buttons[spec.name] end
    local b = CreateFrame("Button", spec.name, Minimap)
    b.spec = spec
    b:SetSize(31, 31)
    b:SetFrameStrata("MEDIUM")
    b:SetFrameLevel(8)
    b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    b:RegisterForDrag("LeftButton")
    b:SetMovable(true)
    local icon = b:CreateTexture(nil, "ARTWORK")
    icon:SetAllPoints()
    icon:SetTexture(spec.icon)
    if spec.tint then T.TintGold(icon) end
    b.icon = icon
    local glow = b:CreateTexture(nil, "HIGHLIGHT")
    glow:SetPoint("CENTER")
    glow:SetSize(38, 38)
    glow:SetTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
    glow:SetBlendMode("ADD")
    b:SetScript("OnDragStart", function(self) self:SetScript("OnUpdate", dragUpdate) end)
    b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    b:SetScript("OnClick", function(self, button)
        if button == "RightButton" then showMenu(self) elseif spec.onLeft then spec.onLeft() end
    end)
    b:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_LEFT")
        GameTooltip:AddLine(NS.Translate(spec.title), 1, 0.82, 0.38)
        for _, line in ipairs(spec.tooltip or {}) do GameTooltip:AddLine(NS.Translate(line), 0.9, 0.9, 0.9) end
        GameTooltip:AddLine(NS.Translate("Clic droit : menu"), 0.9, 0.9, 0.9)
        GameTooltip:AddLine(NS.Translate("Glisser : déplacer autour de la minicarte"), 0.6, 0.6, 0.6)
        GameTooltip:Show()
    end)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    M.buttons[spec.name] = b
    place(b)
    if spec.settings().hidden then b:Hide() end
    return b
end

function M.SetHidden(button, hidden)
    if not button then return end
    button.spec.settings().hidden = hidden and true or false
    if hidden then
        button:Hide()
        NS.Log("Icône « " .. button.spec.title .. " » cachée : " .. (button.spec.hiddenHint or "") .. " pour la remontrer.")
    else
        button:Show()
        place(button)
    end
end

function M.Toggle(button)
    if button then M.SetHidden(button, not button.spec.settings().hidden) end
end

-- Bouton de Hermes Assistant ------------------------------------------------------------------------------
local function settings()
    local s = NS.AccountDB().settings
    s.minimap = s.minimap or { angle = 200, hidden = false }
    return s.minimap
end

local function hermesMenu()
    return {
        { "Carnet des rencontres", function() if NS.Notebook then NS.Notebook.Toggle() end end },
        { "GPS : guider vers la quête suivie", function() if NS.Waypoint then NS.Waypoint.Command("quest") end end },
        { "GPS : effacer les points", function() if NS.Waypoint then NS.Waypoint.Command("clear") end end },
        { "Hôtel des ventes : prix connus", function() if NS.Auction then NS.Auction.Summary() end end },
        { "Compteur de dégâts", function() if NS.Meter then NS.Meter.Toggle() end end },
        { "Cuir du carnet (changer)", function() if NS.Notebook then NS.Notebook.CycleLeather() end end },
        { "Métal : or / bronze / argent", function() NS.commands.theme("") end },
        { "Envoyer à l'application (/ha save)", function() SlashCmdList["HERMESASSISTANT"]("save") end },
    }
end

function M.Create()
    if M.button then return end
    M.button = M.AddButton({
        name = "HermesAssistantMinimapButton", title = "Hermes Assistant", icon = NS.media .. "icon.tga",
        tint = true, angle = 200, settings = settings, menu = hermesMenu, hiddenHint = "/ha icone",
        onLeft = function() if NS.Notebook then NS.Notebook.Toggle() end end,
        tooltip = { "Clic gauche : carnet des rencontres" },
    })
end

-- Menu « compartiment des addons » de Retail (## AddonCompartmentFunc dans le .toc) : même effet que l'icône.
function HermesAssistant_OnCompartmentClick(_, button)
    if button == "RightButton" and M.button then showMenu(M.button)
    elseif NS.Notebook then NS.Notebook.Toggle() end
end

NS.commands.icone = function() M.Toggle(M.button) end

local f = CreateFrame("Frame")
f:RegisterEvent("PLAYER_LOGIN")
f:SetScript("OnEvent", function() M.Create() end)

-- /ha theme [or|bronze|argent] : métal des titres, cadres et ornements (sans argument : le suivant)
NS.commands.theme = function(arg)
    local want = (arg or ""):lower():match("^%s*(%S+)")
    local settings = NS.AccountDB().settings
    if not want or not T.MetalInfo(want) or T.MetalInfo(want).id ~= want then
        local current, list = settings.metal or "or", T.METALS
        for i, m in ipairs(list) do if m.id == current then want = list[i % #list + 1].id end end
        want = want or "or"
    end
    settings.metal = want
    NS.Log("Thème : " .. T.MetalInfo(want).label .. ". Tapez /reload pour l'appliquer à toutes les fenêtres.")
end
