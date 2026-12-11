-- WorldMap.lua : sur la carte du monde du jeu, les coordonnées (vous et le curseur) et nos repères appris.
local C = CartographeNS
if not C then return end
local NS = C.NS
local try, plain = C.try, C.plain
local M = {}
C.WorldMap = M

-- Position du curseur sur la carte affichée, en % (nil hors de la carte)
function M.CursorPercent()
    local frame = WorldMapFrame
    local sc = frame and frame.ScrollContainer
    if not sc then return nil end
    local x, y
    if sc.GetNormalizedCursorPosition then
        x, y = try(sc.GetNormalizedCursorPosition, sc)
    else
        local child = sc.Child
        if not child or not GetCursorPosition then return nil end
        local cx, cy = GetCursorPosition()
        local s = child:GetEffectiveScale()
        local left, top = child:GetLeft(), child:GetTop()
        if not left then return nil end
        x, y = (cx / s - left) / child:GetWidth(), (top - cy / s) / child:GetHeight()
    end
    if type(x) ~= "number" or type(y) ~= "number" or x < 0 or x > 1 or y < 0 or y > 1 then return nil end
    return x * 100, y * 100
end

function M.Text()
    local parts = {}
    local mapID = WorldMapFrame and WorldMapFrame.GetMapID and WorldMapFrame:GetMapID()
    local p = C.Position.Get()
    if p and p.space == "map" and (not mapID or mapID == p.map) then
        parts[#parts + 1] = string.format("Vous : %.1f, %.1f", p.x, p.y)
    elseif p and p.space == "map" and mapID and C_Map and C_Map.GetPlayerMapPosition then
        local pos = try(C_Map.GetPlayerMapPosition, mapID, "player")       -- la carte affichée n'est pas la vôtre
        local x, y = pos and plain(pos.x), pos and plain(pos.y)
        if type(x) == "number" and type(y) == "number" and (x > 0 or y > 0) then
            parts[#parts + 1] = string.format("Vous : %.1f, %.1f", x * 100, y * 100)
        end
    end
    if #parts == 0 then parts[1] = "Vous : —" end
    local cx, cy = M.CursorPercent()
    parts[#parts + 1] = cx and string.format("Curseur : %.1f, %.1f", cx, cy) or "Curseur : —"
    return table.concat(parts, "     ")
end

local label, pins = nil, {}
local function ensureLabel()
    if label or not WorldMapFrame then return label end
    local holder = CreateFrame("Frame", nil, WorldMapFrame)
    holder:SetFrameStrata("HIGH")
    holder:SetSize(320, 16)
    local anchor = WorldMapFrame.ScrollContainer or WorldMapFrame
    holder:SetPoint("BOTTOM", anchor, "BOTTOM", 0, 4)
    label = holder:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    label:SetPoint("CENTER")
    label.holder = holder
    holder:SetScript("OnUpdate", function(self, elapsed)
        self.t = (self.t or 0) + (elapsed or 0)
        if self.t < 0.1 then return end
        self.t = 0
        label:SetText(NS.Translate(M.Text()))
    end)
    return label
end

local function pinTooltip(self)
    local r = self.r
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:AddLine(NS.Translate(C.Landmarks.Label(r)))
    GameTooltip:AddLine(string.format("%.1f, %.1f", r.x, r.y), 0.8, 0.8, 0.8)
    GameTooltip:AddLine(NS.Translate("Clic : envoyer au GPS"), 0.6, 0.6, 0.6)
    GameTooltip:Show()
end

function M.Refresh()
    local s = C.Settings()
    if label and label.holder then label.holder:SetShown(s.coords) end
    for _, b in ipairs(pins) do b:Hide() end
    local frame = WorldMapFrame
    local child = frame and frame.ScrollContainer and frame.ScrollContainer.Child
    if not child or not frame:IsShown() or not s.mapPins then return 0 end
    local mapID = frame.GetMapID and frame:GetMapID()
    local w, h = child:GetWidth(), child:GetHeight()
    if not mapID or not w or w <= 0 then return 0 end
    local n = 0
    for _, r in ipairs(C.Landmarks.Book()) do
        if r.map == mapID and n < 400 then
            n = n + 1
            local b = pins[n]
            if not b then
                b = CreateFrame("Button", nil, child)
                b.tex = b:CreateTexture(nil, "OVERLAY")
                b.tex:SetAllPoints()
                b:SetScript("OnEnter", pinTooltip)
                b:SetScript("OnLeave", function() GameTooltip:Hide() end)
                b:SetScript("OnClick", function(self)
                    NS.Waypoint.Add(self.r.map, self.r.x, self.r.y, C.Landmarks.KINDS[self.r.kind].label ..
                        (self.r.name and (" — " .. self.r.name) or ""), true)
                end)
                pins[n] = b
            end
            b.r = r
            local size = math.max(10, w * 0.013)
            b:SetSize(size, size)
            b:SetFrameLevel((child:GetFrameLevel() or 1) + 18)
            b.tex:SetTexture(C.Landmarks.KINDS[r.kind].icon)
            b:ClearAllPoints()
            b:SetPoint("CENTER", child, "TOPLEFT", w * r.x / 100, -h * r.y / 100)
            b:Show()
        end
    end
    return n
end

C.commands.coord = function(arg)
    local s = C.Settings()
    s.coords = C.OnOff(arg, s.coords)
    ensureLabel()
    M.Refresh()
    C.Log(s.coords and "Coordonnées affichées sur la carte du monde." or "Coordonnées masquées sur la carte du monde.")
    C.Log("Ici : " .. C.Position.Describe())
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function()
    if not WorldMapFrame then return end
    ensureLabel()
    WorldMapFrame:HookScript("OnShow", function() M.Refresh() end)
    if type(WorldMapFrame.OnMapChanged) == "function" then
        hooksecurefunc(WorldMapFrame, "OnMapChanged", function() M.Refresh() end)
    end
    M.Refresh()
end)
