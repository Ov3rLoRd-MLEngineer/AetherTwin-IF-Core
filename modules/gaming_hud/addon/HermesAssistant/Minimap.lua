-- Minimap.lua : bouton rond au logo AetherTwin, déplaçable tout autour de la minicarte (glisser avec le clic gauche).
-- Clic gauche : carnet des rencontres. Clic droit : menu (GPS, hôtel des ventes, compteur, sauvegarde…).
-- Position (angle) gardée pour tout le compte. /ha icon pour le cacher ou le remontrer.
local ADDON_NAME, NS = ...
local T = NS.Theme
local M = {}
NS.Minimap = M

local function settings()
    local s = NS.AccountDB().settings
    s.minimap = s.minimap or { angle = 200, hidden = false }
    return s.minimap
end

-- Minicarte carrée (certaines interfaces) : on suit le bord du carré au lieu du cercle.
local function place(button)
    local angle = math.rad(settings().angle or 200)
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
    settings().angle = math.deg(math.atan2(cy - my, cx - mx)) % 360
    place(button)
end

-- Petit menu maison (le système de menus du jeu change selon la version : on n'en dépend pas).
local menu
local function showMenu(anchor)
    if not menu then
        menu = CreateFrame("Frame", "HermesAssistantMinimapMenu", UIParent)
        menu:SetFrameStrata("DIALOG")
        menu:SetClampedToScreen(true)
        menu:EnableMouse(true)
        local bg = menu:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints()
        bg:SetTexture(NS.media .. "panel.tga")
        T.Border(menu, 0)
        local title = T.Title(menu, 14)
        title:SetPoint("TOP", 0, -8)
        title:SetText("Hermes Assistant")
        local entries = {
            { "Carnet des rencontres", function() if NS.Notebook then NS.Notebook.Toggle() end end },
            { "GPS : guider vers la quête suivie", function() if NS.Waypoint then NS.Waypoint.Command("quest") end end },
            { "GPS : effacer les points", function() if NS.Waypoint then NS.Waypoint.Command("clear") end end },
            { "Hôtel des ventes : prix connus", function() if NS.Auction then NS.Auction.Summary() end end },
            { "Compteur de dégâts", function() if NS.Meter then NS.Meter.Toggle() end end },
            { "Cuir du carnet (changer)", function() if NS.Notebook then NS.Notebook.CycleLeather() end end },
            { "Métal : or / bronze / argent", function() NS.commands.theme("") end },
            { "Envoyer à l'application (/ha save)", function() SlashCmdList["HERMESASSISTANT"]("save") end },
            { "Cacher cette icône", function() M.SetHidden(true) end },
        }
        local y = -32
        for _, e in ipairs(entries) do
            local b = T.Button(menu, e[1], 230, function() menu:Hide() e[2]() end)
            b:SetPoint("TOP", 0, y)
            y = y - 22
        end
        menu:SetSize(250, -y + 8)
        menu:SetScript("OnUpdate", function(self)
            -- se ferme quand la souris s'en va (après un court délai) : comme les menus du jeu
            if self:IsMouseOver() or (anchor and anchor:IsMouseOver()) then self.away = nil return end
            self.away = self.away or GetTime()
            if GetTime() - self.away > 1.2 then self:Hide() end
        end)
    end
    menu:ClearAllPoints()
    menu:SetPoint("TOPRIGHT", anchor, "BOTTOMLEFT", 4, 4)
    menu.away = nil
    menu:Show()
end

function M.Create()
    if M.button or not Minimap then return end
    local b = CreateFrame("Button", "HermesAssistantMinimapButton", Minimap)
    b:SetSize(31, 31)
    b:SetFrameStrata("MEDIUM")
    b:SetFrameLevel(8)
    b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    b:RegisterForDrag("LeftButton")
    b:SetMovable(true)
    local icon = b:CreateTexture(nil, "ARTWORK")
    icon:SetAllPoints()
    icon:SetTexture(NS.media .. "icon.tga")
    T.TintGold(icon)
    local glow = b:CreateTexture(nil, "HIGHLIGHT")
    glow:SetPoint("CENTER")
    glow:SetSize(38, 38)
    glow:SetTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
    glow:SetBlendMode("ADD")
    b:SetScript("OnDragStart", function(self) self:SetScript("OnUpdate", dragUpdate) end)
    b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    b:SetScript("OnClick", function(self, button)
        if button == "RightButton" then showMenu(self)
        elseif NS.Notebook then NS.Notebook.Toggle() end
    end)
    b:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_LEFT")
        GameTooltip:AddLine("Hermes Assistant", 1, 0.82, 0.38)
        GameTooltip:AddLine(NS.Translate("Clic gauche : carnet des rencontres"), 0.9, 0.9, 0.9)
        GameTooltip:AddLine(NS.Translate("Clic droit : menu"), 0.9, 0.9, 0.9)
        GameTooltip:AddLine(NS.Translate("Glisser : déplacer autour de la minicarte"), 0.6, 0.6, 0.6)
        GameTooltip:Show()
    end)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    M.button = b
    place(b)
    if settings().hidden then b:Hide() end
end

function M.SetHidden(hidden)
    settings().hidden = hidden and true or false
    if not M.button then return end
    if hidden then
        M.button:Hide()
        NS.Log("Icône cachée : /ha icon pour la remontrer.")
    else
        M.button:Show()
        place(M.button)
    end
end

-- Menu « compartiment des addons » de Retail (## AddonCompartmentFunc dans le .toc) : même effet que l'icône.
function HermesAssistant_OnCompartmentClick(_, button)
    if button == "RightButton" and M.button then showMenu(M.button)
    elseif NS.Notebook then NS.Notebook.Toggle() end
end

NS.commands.icon = function() M.SetHidden(not settings().hidden) end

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
