-- UI.lua : fenêtre de l'Artisan (rentables, fabricables, recherche) et bouton de la minicarte.
local Art = ArtisanNS
if not Art then return end
local NS = Art.NS
local Th = NS.Theme
local B = Art.Book
local UI = { tab = "rentable", page = 1, query = "" }
Art.UI = UI
UI.ROWS = 14
local MEDIA = "Interface\\AddOns\\Artisan\\Media\\"

-- Lignes affichées selon l'onglet : { e = { who, prof, r }, a = analyse }
function UI.Rows()
    local rows = {}
    if UI.tab == "recherche" then
        for _, hit in ipairs(B.Find(UI.query)) do
            rows[#rows + 1] = { e = hit.crafters[1], a = B.Analyze(hit.r, 1), hit = hit }
        end
        return rows
    end
    for _, x in ipairs(B.Ranked()) do
        if UI.tab == "fabricable" and x.a.craftable > 0 then rows[#rows + 1] = x
        elseif UI.tab == "rentable" and x.a.margin then rows[#rows + 1] = x end
    end
    return rows
end

local frame
local function rowText(x)
    local a = x.a
    local right = a.margin and ((a.margin >= 0 and "|cff66dd66" or "|cffff7755") .. B.Money(a.margin) .. "|r")
        or "|cff999999?|r"
    local count = a.craftable > 0 and string.format(" |cffc8a2ff×%d|r", a.craftable) or ""
    return string.format("%s%s |cff999999· %s|r", x.e.r.name, count, B.Short(x.e.who)), right
end

function UI.Refresh()
    if not frame or not frame:IsShown() then return 0 end
    local rows = UI.Rows()
    UI.rows = rows
    local pages = math.max(1, math.ceil(#rows / UI.ROWS))
    UI.page = math.max(1, math.min(UI.page, pages))
    for i = 1, UI.ROWS do
        local b = frame.lines[i]
        local x = rows[(UI.page - 1) * UI.ROWS + i]
        b.x = x
        if x then
            local left, right = rowText(x)
            b.left:SetText(left)
            b.right:SetText(right)
            b:Show()
        else
            b:Hide()
        end
    end
    frame.page:SetText(string.format("%d / %d", UI.page, pages))
    for key, btn in pairs(frame.tabs) do if btn.SetSelected then btn:SetSelected(key == UI.tab) end end
    local chars, recipes = B.Count()
    frame.info:SetText(NS.Translate(#rows == 0 and (recipes == 0
        and "Aucune recette : ouvrez la fenêtre d'un métier pour l'enregistrer."
        or "Rien ici : il faut des prix relevés (/ha hv scan) ou des composants.")
        or string.format("%d artisan(s), %d recette(s) — marge après la part de l'HV (5 %%)", chars, recipes)))
    return #rows
end

local function rowTooltip(self)
    local x = self.x
    if not x then return end
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:AddLine(x.e.r.name, 1, 0.82, 0.38)
    for _, m in ipairs(x.a.mats) do
        local c = m.missing > 0 and { 1, 0.47, 0.33 } or { 0.4, 0.87, 0.4 }
        GameTooltip:AddDoubleLine(string.format("%s %d/%d", m.name or "?", m.have, m.need),
            m.unit and B.Money(m.unit) or "?", c[1], c[2], c[3], 1, 1, 1)
    end
    GameTooltip:AddLine(NS.Translate("Clic : le détail dans la discussion — clic droit : manquants dans la liste d'achats"),
        0.6, 0.6, 0.6, true)
    GameTooltip:Show()
end

local function build()
    if frame then return frame end
    frame = Th.Window("ArtisanFrame", 560, 470, "Artisan")
    frame.tabs = {}
    local prev
    for _, t in ipairs({ { "rentable", "Rentables" }, { "fabricable", "Fabricables" }, { "recherche", "Recherche" } }) do
        local key = t[1]
        local b = Th.Button(frame, t[2], 110, function() UI.tab, UI.page = key, 1 UI.Refresh() end)
        if prev then b:SetPoint("LEFT", prev, "RIGHT", 6, 0) else b:SetPoint("TOPLEFT", 16, -38) end
        frame.tabs[key] = b
        prev = b
    end
    local search = Th.EditBox(frame, 170)
    search:SetPoint("LEFT", prev, "RIGHT", 10, 0)
    search:SetScript("OnTextChanged", function(self)
        UI.query = self:GetText() or ""
        if UI.query ~= "" then UI.tab, UI.page = "recherche", 1 end
        UI.Refresh()
    end)
    frame.search = search
    frame.lines = {}
    for i = 1, UI.ROWS do
        local b = CreateFrame("Button", nil, frame)
        b:SetSize(528, 22)
        b:SetPoint("TOPLEFT", 16, -68 - (i - 1) * 24)
        b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
        local hl = b:CreateTexture(nil, "HIGHLIGHT")
        hl:SetAllPoints()
        hl:SetColorTexture(1, 0.82, 0.38, 0.08)
        b.left = Th.Text(b, 12)
        b.left:SetPoint("LEFT", 4, 0)
        b.left:SetWidth(400)
        b.left:SetJustifyH("LEFT")
        b.right = Th.Text(b, 12)
        b.right:SetPoint("RIGHT", -4, 0)
        b:SetScript("OnEnter", rowTooltip)
        b:SetScript("OnLeave", function() GameTooltip:Hide() end)
        b:SetScript("OnClick", function(self, mouse)
            if not self.x then return end
            if mouse == "RightButton" then Art.commands.achats(self.x.e.r.name)
            else B.Explain(self.x.hit or { r = self.x.e.r, crafters = { self.x.e } }, 1) end
        end)
        frame.lines[i] = b
    end
    frame.info = Th.Text(frame, 11)
    frame.info:SetPoint("BOTTOMLEFT", 18, 44)
    frame.info:SetPoint("BOTTOMRIGHT", -18, 44)
    local back = Th.Button(frame, "<", 34, function() UI.page = UI.page - 1 UI.Refresh() end)
    back:SetPoint("BOTTOMLEFT", 16, 14)
    frame.page = Th.Text(frame, 12)
    frame.page:SetPoint("LEFT", back, "RIGHT", 10, 0)
    local fwd = Th.Button(frame, ">", 34, function() UI.page = UI.page + 1 UI.Refresh() end)
    fwd:SetPoint("LEFT", back, "RIGHT", 60, 0)
    frame:SetScript("OnShow", function() UI.Refresh() end)
    return frame
end

function UI.Toggle()
    build()
    if frame:IsShown() then frame:Hide() else frame:Show() end
end
UI.Frame = function() return frame end
Art.commands.fenetre = UI.Toggle

-- Bouton de la minicarte
local button
local function minimapSettings()
    local s = Art.Settings()
    s.minimap = s.minimap or {}
    return s.minimap
end
local function menu()
    return {
        { "Ouvrir l'Artisan", UI.Toggle },
        { "Recettes rentables (discussion)", function() Art.commands.rentable("") end },
        { "Ce que je peux fabriquer", Art.commands.fabricable },
        { "Mes artisans", function() Art.commands.artisans("") end },
        { "Infobulle : " .. (Art.Settings().tooltip and "oui" or "non"), function() Art.commands.infobulle("") end },
    }
end
local function create()
    if button or not (NS.Minimap and NS.Minimap.AddButton) then return end
    button = NS.Minimap.AddButton({
        name = "ArtisanMinimapButton", title = "Artisan", icon = MEDIA .. "icon", tint = false,
        angle = 330, settings = minimapSettings, menu = menu, onLeft = UI.Toggle, hiddenHint = "/art icone",
        tooltip = { "Clic gauche : le livre de fabrication du compte" },
    })
end
Art.commands.icone = function()
    create()
    if button then NS.Minimap.Toggle(button) end
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() create() end)
