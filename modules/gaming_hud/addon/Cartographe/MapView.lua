-- MapView.lua : nos cartes, dessinées à partir des trajets enregistrés et des cases explorées.
-- Une carte par endroit (carte du jeu ou instance) : les trajets en traits de couleur, les repères du trajet
-- (boss, victoires, morts, notes), les cases explorées en fond, et votre position si vous y êtes.
-- Molette : zoom ; glisser : déplacer ; « < » et « > » : endroit précédent / suivant ; « Ici » : là où vous êtes.
local C = CartographeNS
if not C then return end
local NS = C.NS
local Th = NS.Theme
local V = { index = 1, zoom = 1, dx = 0, dy = 0 }
C.MapView = V
V.MAX_LINES = 2500
V.MAX_CELLS = 1500
V.COLORS = { { 1, 0.82, 0.3 }, { 0.45, 0.8, 1 }, { 0.6, 1, 0.5 }, { 1, 0.5, 0.75 }, { 0.8, 0.65, 1 }, { 1, 0.6, 0.35 } }
V.MARKS = {
    boss = { "Boss", { 1, 0.4, 0.3 } }, victoire = { "Victoire", { 1, 0.85, 0.2 } },
    mort = { "Mort", { 0.75, 0.75, 0.75 } }, note = { "Note", { 0.5, 0.9, 1 } },
}

-- Coordonnées d'écran (u vers la droite, v vers le bas) : carte du jeu en %, monde en mètres (nord en haut).
function V.Project(space, x, y)
    if space == "world" then return -x, -y end      -- UnitPosition : x vers l'ouest, y vers le nord
    return x * 1.5, y                                -- les cartes du jeu sont 1,5 fois plus larges que hautes
end

-- Tous les endroits connus pour cette version : { key, zone, space, traces, points, marks, cells, last }
function V.Places()
    local db = C.DB()
    local flavor = C.Flavor()
    local byKey, list = {}, {}
    local function place(key, space, zone)
        local p = byKey[key]
        if not p then
            p = { key = key, space = space, zone = zone, segs = {}, marks = {}, cells = nil, last = 0, traces = {} }
            byKey[key] = p
            list[#list + 1] = p
        end
        p.zone = p.zone or zone
        return p
    end
    for ti, t in ipairs(db.traces) do
        if (t.flavor or flavor) == flavor then
            for _, s in ipairs(t.segments) do
                if #s.pts >= 2 then
                    local p = place(s.key, s.space, s.zone)
                    p.segs[#p.segs + 1] = { pts = s.pts, trace = ti }
                    p.traces[ti] = true
                    p.last = math.max(p.last, t.ended or t.started or 0)
                end
            end
            for _, m in ipairs(t.marks) do
                if m.key and byKey[m.key] then
                    local p = byKey[m.key]
                    p.marks[#p.marks + 1] = m
                end
            end
        end
    end
    for key, book in pairs((db.explored or {})[flavor] or {}) do
        local p = place(key, book.space, book.zone)
        p.cells = book.cells
    end
    for _, p in ipairs(list) do
        local n = 0
        for _, s in ipairs(p.segs) do n = n + #s.pts / 2 end
        p.points = n
        local k = 0
        for _ in pairs(p.traces) do k = k + 1 end
        p.ntraces = k
    end
    table.sort(list, function(a, b)
        if a.last ~= b.last then return a.last > b.last end
        return tostring(a.zone) < tostring(b.zone)
    end)
    return list
end

-- Cadre qui contient tout l'endroit (u, v)
function V.Bounds(p)
    local minU, minV, maxU, maxV
    local function add(u, v)
        minU, maxU = math.min(minU or u, u), math.max(maxU or u, u)
        minV, maxV = math.min(minV or v, v), math.max(maxV or v, v)
    end
    for _, s in ipairs(p.segs) do
        for i = 1, #s.pts - 1, 2 do add(V.Project(p.space, s.pts[i], s.pts[i + 1])) end
    end
    for _, m in ipairs(p.marks) do if m.x then add(V.Project(p.space, m.x, m.y)) end end
    if p.cells then
        local size = C.Tracker.CELL[p.space] or 2
        for cell in pairs(p.cells) do
            local cx, cy = cell:match("^(%-?%d+):(%-?%d+)$")
            if cx then add(V.Project(p.space, (tonumber(cx) + 0.5) * size, (tonumber(cy) + 0.5) * size)) end
        end
    end
    if not minU then return nil end
    local pad = math.max(maxU - minU, maxV - minV, p.space == "world" and 20 or 2) * 0.08
    return minU - pad, minV - pad, maxU + pad, maxV + pad
end

-- Fonction qui place (u, v) dans un cadre w × h (zoom et déplacement compris)
function V.Fit(p, w, h, zoom, dx, dy)
    local u0, v0, u1, v1 = V.Bounds(p)
    if not u0 then return nil end
    local du, dv = math.max(u1 - u0, 1e-3), math.max(v1 - v0, 1e-3)
    local scale = math.min(w / du, h / dv) * (zoom or 1)
    local cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    return function(x, y)
        local u, v = V.Project(p.space, x, y)
        return w / 2 + (u - cu) * scale + (dx or 0), h / 2 + (v - cv) * scale + (dy or 0)
    end, scale
end

---------------------------------------------------------------------------
-- La fenêtre
---------------------------------------------------------------------------
local frame, canvas, pools
local function pool(kind)
    pools[kind] = pools[kind] or { used = 0 }
    return pools[kind]
end
local function take(kind, make)
    local p = pool(kind)
    p.used = p.used + 1
    local o = p[p.used]
    if not o then o = make() p[p.used] = o end
    o:Show()
    return o
end
local function resetPools()
    for _, p in pairs(pools) do
        for i = 1, #p do p[i]:Hide() end
        p.used = 0
    end
end

local function line(x1, y1, x2, y2, color, thick)
    if canvas.CreateLine then
        local l = take("line", function() return canvas:CreateLine(nil, "ARTWORK") end)
        l:SetThickness(thick or 2)
        l:SetColorTexture(color[1], color[2], color[3], color[4] or 0.95)
        l:SetStartPoint("TOPLEFT", canvas, x1, -y1)
        l:SetEndPoint("TOPLEFT", canvas, x2, -y2)
        return l
    end
    local d = take("dot", function() return canvas:CreateTexture(nil, "ARTWORK") end)   -- sans CreateLine : des points
    d:SetColorTexture(color[1], color[2], color[3], 0.95)
    d:SetSize(thick or 2, thick or 2)
    d:ClearAllPoints()
    d:SetPoint("CENTER", canvas, "TOPLEFT", x2, -y2)
    return d
end

local function markTooltip(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    local m = self.mark
    local spec = V.MARKS[m.kind] or V.MARKS.note
    GameTooltip:AddLine(NS.Translate(m.text or spec[1]), spec[2][1], spec[2][2], spec[2][3])
    if m.t and date then GameTooltip:AddLine(date("%d/%m %H:%M", m.t), 0.7, 0.7, 0.7) end
    GameTooltip:Show()
end

function V.Draw()
    if not frame or not frame:IsShown() then return 0 end
    resetPools()
    local places = V.Places()
    V.places = places
    if V.index > #places then V.index = math.max(1, #places) end
    local p = places[V.index]
    if not p then
        frame.place:SetText(NS.Translate("Aucune carte pour l'instant"))
        frame.info:SetText(NS.Translate("/carto rec pour enregistrer un trajet, ou /carto exploration on."))
        return 0
    end
    local w, h = canvas:GetWidth(), canvas:GetHeight()
    local at, scale = V.Fit(p, w, h, V.zoom, V.dx, V.dy)
    frame.place:SetText(string.format("%s  |cff999999(%d/%d)|r", p.zone or "?", V.index, #places))
    local drawn = 0
    if p.cells and at then                                             -- fond : cases explorées
        local size = C.Tracker.CELL[p.space] or 2
        local n = 0
        for cell in pairs(p.cells) do
            n = n + 1
            if n > V.MAX_CELLS then break end
            local cx, cy = cell:match("^(%-?%d+):(%-?%d+)$")
            if cx then
                local sx, sy = at((tonumber(cx) + 0.5) * size, (tonumber(cy) + 0.5) * size)
                local t = take("cell", function() return canvas:CreateTexture(nil, "BACKGROUND", nil, 1) end)
                local px = math.max(2, size * scale * (p.space == "map" and 1.5 or 1))
                t:SetColorTexture(0.85, 0.75, 0.5, 0.16)
                t:SetSize(px, math.max(2, size * scale))
                t:ClearAllPoints()
                t:SetPoint("CENTER", canvas, "TOPLEFT", sx, -sy)
            end
        end
    end
    local total = 0
    for _, s in ipairs(p.segs) do total = total + #s.pts / 2 end
    local step = math.max(1, math.ceil(total / V.MAX_LINES))
    for _, s in ipairs(p.segs) do                                      -- les trajets
        local color = V.COLORS[(s.trace - 1) % #V.COLORS + 1]
        local px, py
        for i = 1, #s.pts - 1, 2 * step do
            local x, y = at(s.pts[i], s.pts[i + 1])
            if px then line(px, py, x, y, color, 2) drawn = drawn + 1 end
            px, py = x, y
        end
        local lx, ly = at(s.pts[#s.pts - 1], s.pts[#s.pts])            -- toujours jusqu'au dernier point
        if px and (lx ~= px or ly ~= py) then line(px, py, lx, ly, color, 2) drawn = drawn + 1 end
    end
    for _, m in ipairs(p.marks) do                                     -- les repères du trajet
        local spec = V.MARKS[m.kind] or V.MARKS.note
        local x, y = at(m.x, m.y)
        local b = take("mark", function()
            local btn = CreateFrame("Button", nil, canvas)
            btn:SetSize(10, 10)
            btn.tex = btn:CreateTexture(nil, "OVERLAY")
            btn.tex:SetAllPoints()
            btn:SetScript("OnEnter", markTooltip)
            btn:SetScript("OnLeave", function() GameTooltip:Hide() end)
            return btn
        end)
        b.mark = m
        b.tex:SetColorTexture(spec[2][1], spec[2][2], spec[2][3], 1)
        b:ClearAllPoints()
        b:SetPoint("CENTER", canvas, "TOPLEFT", x, -y)
    end
    local here = C.Position.Get()                                      -- vous
    if here and C.Position.Key(here) == p.key then
        local x, y = at(here.x, here.y)
        local d = take("me", function() return canvas:CreateTexture(nil, "OVERLAY", nil, 7) end)
        d:SetColorTexture(1, 1, 1, 1)
        d:SetSize(7, 7)
        d:ClearAllPoints()
        d:SetPoint("CENTER", canvas, "TOPLEFT", x, -y)
    end
    frame.info:SetText(NS.Translate(string.format("%d trajets, %d positions, %d repères%s — molette : zoom, glisser : déplacer",
        p.ntraces, p.points, #p.marks, p.space == "world" and ", coordonnées du monde" or "")))
    V.drawn = drawn
    return drawn
end

V.Refresh = function() if frame and frame:IsShown() then V.Draw() end end

function V.Here()
    local here = C.Position.Get()
    if not here then C.Log("Position indisponible ici.") return false end
    for i, p in ipairs(V.Places()) do
        if p.key == C.Position.Key(here) then
            V.index, V.zoom, V.dx, V.dy = i, 1, 0, 0
            V.Refresh()
            return true
        end
    end
    C.Log("Pas encore de carte pour cet endroit : /carto rec pour la dessiner en marchant.")
    return false
end

local function step(d)
    local n = #(V.places or V.Places())
    if n == 0 then return end
    V.index = (V.index - 1 + d) % n + 1
    V.zoom, V.dx, V.dy = 1, 0, 0
    V.Draw()
end

local function build()
    if frame then return frame end
    frame = Th.Window("CartographeMapFrame", 640, 540, "Cartographe")
    pools = {}
    frame.place = Th.Text(frame, 13)
    frame.place:SetPoint("TOP", 0, -34)
    canvas = CreateFrame("Frame", nil, frame)
    canvas:SetPoint("TOPLEFT", 16, -56)
    canvas:SetPoint("BOTTOMRIGHT", -16, 64)
    if canvas.SetClipsChildren then canvas:SetClipsChildren(true) end
    local bg = canvas:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0.05, 0.045, 0.035, 0.85)
    canvas:EnableMouse(true)
    canvas:EnableMouseWheel(true)
    canvas:SetScript("OnMouseWheel", function(_, delta)
        V.zoom = math.max(0.5, math.min(16, V.zoom * (delta > 0 and 1.25 or 0.8)))
        V.Draw()
    end)
    canvas:SetScript("OnMouseDown", function(self)
        local x, y = GetCursorPosition()
        self.drag = { x = x, y = y, dx = V.dx, dy = V.dy, s = self:GetEffectiveScale() }
    end)
    canvas:SetScript("OnMouseUp", function(self)
        local d = self.drag
        self.drag = nil
        if not d then return end
        local x, y = GetCursorPosition()
        V.dx, V.dy = d.dx + (x - d.x) / d.s, d.dy - (y - d.y) / d.s
        V.Draw()
    end)
    frame.canvas = canvas
    frame.info = Th.Text(frame, 11)
    frame.info:SetPoint("BOTTOMLEFT", 18, 44)
    frame.info:SetPoint("BOTTOMRIGHT", -18, 44)
    local prev = Th.Button(frame, "<", 34, function() step(-1) end)
    prev:SetPoint("BOTTOMLEFT", 16, 14)
    local nextB = Th.Button(frame, ">", 34, function() step(1) end)
    nextB:SetPoint("LEFT", prev, "RIGHT", 6, 0)
    local here = Th.Button(frame, "Ici", 60, function() V.Here() end)
    here:SetPoint("LEFT", nextB, "RIGHT", 6, 0)
    frame.rec = Th.Button(frame, "Enregistrer", 120, function()
        if C.Tracker.Current() then C.Tracker.Stop() else C.Tracker.Start() end
        V.UpdateButtons()
        V.Draw()
    end)
    frame.rec:SetPoint("LEFT", here, "RIGHT", 6, 0)
    local reset = Th.Button(frame, "Recentrer", 90, function() V.zoom, V.dx, V.dy = 1, 0, 0 V.Draw() end)
    reset:SetPoint("LEFT", frame.rec, "RIGHT", 6, 0)
    frame:SetScript("OnShow", function() V.UpdateButtons() V.Draw() end)
    frame.ticker = nil
    return frame
end

function V.UpdateButtons()
    if frame and frame.rec and frame.rec.SetLabel then
        frame.rec:SetLabel(C.Tracker.Current() and "Arrêter" or "Enregistrer")
    end
end

function V.Toggle()
    build()
    if frame:IsShown() then frame:Hide() else frame:Show() end
end
function V.Show() build() frame:Show() end
V.Frame = function() return frame end

-- Pendant un trajet, la carte ouverte suit le joueur (toutes les 2 s, pas plus)
if C_Timer and C_Timer.NewTicker then
    C_Timer.NewTicker(2, function()
        if frame and frame:IsShown() and C.Tracker.Current() then V.Draw() end
    end)
end

C.commands.carte = function() V.Toggle() end
