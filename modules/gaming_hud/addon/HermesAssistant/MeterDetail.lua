-- MeterDetail.lua : analyse complète d'un combat, dans le jeu (comme les sites d'analyse de raid, sans rien envoyer).
--   Joueur    camembert des sorts (part des dégâts ou des soins) + tableau trié : total, part, utilisations,
--             critiques, ratés, parés, esquivés ; en-tête : DPS / HPS, activité, sorts lancés
--   Cycle     « partition » : une portée par sort, les icônes du jeu posées au moment où le sort a été lancé
--   Rapport   tout le combat : boss / zone, date, durée, totaux, chaque joueur (dégâts, DPS, soins, HPS, activité)
--   Exporter  texte prêt à copier (Ctrl+C) : rapport, tableau des sorts, cycle du joueur
-- Ctrl + clic sur un bord : redimensionner. Combats : le dernier, puis ceux gardés (mode Raid : tous).
local ADDON_NAME, NS = ...
local T = NS.Theme
local MT = NS.Meter
local D = { state = { index = 1, player = nil, tab = "player", kind = "damage", zoom = 24 } }
NS.MeterDetail = D
local try, plain = NS.try, NS.Plain

local SPELL_ROWS, REPORT_ROWS, LANES, ICONS = 18, 25, 14, 900
local PIE_LINES = 160
local COLORS = {
    { 0.96, 0.66, 0.20 }, { 0.32, 0.64, 0.96 }, { 0.88, 0.32, 0.30 }, { 0.46, 0.82, 0.42 }, { 0.72, 0.46, 0.92 },
    { 0.98, 0.86, 0.36 }, { 0.30, 0.84, 0.80 }, { 0.92, 0.52, 0.72 }, { 0.55, 0.55, 0.60 },
}
local QUESTION = "Interface\\Icons\\INV_Misc_QuestionMark"

---------------------------------------------------------------------------
-- Données
---------------------------------------------------------------------------
function D.SpellInfo(key)
    if key == MT.MELEE then return NS.Translate("Mêlée (attaque auto)"), "Interface\\Icons\\INV_Sword_04" end
    if type(key) == "string" then
        if key:sub(1, 2) == "p:" then return key:sub(3) .. NS.Translate(" (familier)"), "Interface\\Icons\\Ability_Hunter_Pet_Wolf" end
        local name = key:sub(1, 2) == "n:" and key:sub(3) or key
        local icon = GetSpellTexture and try(GetSpellTexture, name)
        return name, icon or QUESTION
    end
    if C_Spell and C_Spell.GetSpellInfo then
        local info = try(C_Spell.GetSpellInfo, key)
        if type(info) == "table" and info.name then return info.name, info.iconID or QUESTION end
    end
    if GetSpellInfo then
        local name, _, icon = try(GetSpellInfo, key)
        if name then return name, icon or QUESTION end
    end
    return NS.Translate("Sort ") .. tostring(key), QUESTION
end

function D.Record()
    local list = MT.Records()
    D.state.index = math.max(1, math.min(D.state.index, math.max(1, #list)))
    return list[D.state.index], #list, list
end

-- Joueurs du combat, triés par dégâts (ou soins)
function D.Players(record, kind)
    local out = {}
    for name, d in pairs(record and record.details or {}) do out[#out + 1] = { name = name, d = d } end
    local field = (kind == "healing") and "h" or "d"
    table.sort(out, function(a, b)
        if a.d[field] ~= b.d[field] then return a.d[field] > b.d[field] end
        return a.name < b.name
    end)
    return out
end

-- Sorts d'un joueur, triés par total (dégâts ou soins), avec part en %
function D.Spells(detail, kind)
    local field = (kind == "healing") and "h" or "d"
    local out, total = {}, 0
    for key, s in pairs(detail and detail.spells or {}) do
        local amount = s[field] or 0
        local used = (s.ca or 0) > 0 and s.ca or ((s.n or 0) + (s.ms or 0) + (s.pa or 0) + (s.dg or 0) + (s.bl or 0)
            + (s.rs or 0) + (s.ab or 0) + (s.im or 0))
        if amount > 0 or (field == "d" and ((s.ca or 0) > 0 or (s.ms or 0) + (s.pa or 0) + (s.dg or 0) > 0) and (s.h or 0) == 0) then
            out[#out + 1] = { key = key, amount = amount, used = used, hits = s.n or 0, crit = s.cr or 0,
                miss = (s.ms or 0) + (s.rs or 0) + (s.im or 0), parry = s.pa or 0, dodge = s.dg or 0,
                block = s.bl or 0, casts = s.ca or 0 }
            total = total + amount
        end
    end
    table.sort(out, function(a, b)
        if a.amount ~= b.amount then return a.amount > b.amount end
        return a.used > b.used
    end)
    for _, s in ipairs(out) do s.share = total > 0 and s.amount / total or 0 end
    return out, total
end

local function clock(seconds)
    seconds = math.floor((seconds or 0) + 0.5)
    return string.format("%d:%02d", math.floor(seconds / 60), seconds % 60)
end
D.Clock = clock

local function fightLabel(record)
    if not record then return NS.Translate("Aucun combat") end
    local where = record.boss or record.zone or "?"
    local when = record.t and date and date("%d/%m %H:%M", record.t) or ""
    return string.format("%s%s — %s — %s", record.raid and "|cffff5544[Raid]|r " or "",
        record.label and NS.Translate(record.label) or where, clock(record.duration), when)
end

---------------------------------------------------------------------------
-- Export texte
---------------------------------------------------------------------------
function D.ExportText(record, player)
    if not record then return "" end
    local lines = {}
    local function add(s) lines[#lines + 1] = s end
    local dur = record.duration and record.duration > 0 and record.duration or 1
    add("Hermes Assistant — rapport de combat")
    add(string.format("Combat ; %s ; zone %s ; %s ; durée %s ; dégâts %d ; soins %d", record.boss or "-",
        record.zone or "-", record.t and date and date("%Y-%m-%d %H:%M", record.t) or "-", clock(record.duration),
        record.damage or 0, record.healing or 0))
    add("")
    add("joueur;classe;degats;dps;soins;hps;activite_s;sorts_lances")
    for _, p in ipairs(D.Players(record, "damage")) do
        add(string.format("%s;%s;%d;%d;%d;%d;%d;%d", p.name, p.d.c or "", p.d.d or 0, math.floor((p.d.d or 0) / dur),
            p.d.h or 0, math.floor((p.d.h or 0) / dur), p.d.act or 0, p.d.casts or 0))
    end
    add("")
    add("sorts;joueur;sort;id;degats;soins;utilisations;touches;critiques;rates;pares;esquives;bloques")
    for _, p in ipairs(D.Players(record, "damage")) do
        if not player or player == p.name then
            for key, s in pairs(p.d.spells or {}) do
                local name = D.SpellInfo(key)
                add(string.format("sorts;%s;%s;%s;%d;%d;%d;%d;%d;%d;%d;%d;%d", p.name, name, tostring(key), s.d or 0,
                    s.h or 0, s.ca or 0, s.n or 0, s.cr or 0, (s.ms or 0) + (s.rs or 0) + (s.im or 0), s.pa or 0,
                    s.dg or 0, s.bl or 0))
            end
        end
    end
    if player and record.details and record.details[player] then
        add("")
        add("cycle;joueur;temps_s;sort")
        for _, e in ipairs(MT.DecodeTimeline(record.details[player].tl)) do
            add(string.format("cycle;%s;%.1f;%s", player, e.t, (D.SpellInfo(e.k))))
        end
    end
    return table.concat(lines, "\n")
end

---------------------------------------------------------------------------
-- Fenêtre
---------------------------------------------------------------------------
local win

local function colorOf(classFile)
    local c = classFile and RAID_CLASS_COLORS and RAID_CLASS_COLORS[classFile]
    if c then return c.r, c.g, c.b end
    return 0.85, 0.75, 0.55
end

local function cell(parent, size, justify)
    local fs = T.Text(parent, size or 11)
    fs:SetJustifyH(justify or "RIGHT")
    return fs
end

local function panel(parent)
    local f = CreateFrame("Frame", nil, parent)
    local bg = f:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0, 0, 0, 0.28)
    return f
end

-- Camembert (anneau) dessiné avec des traits : pas de texture à fournir, net à toutes les tailles.
local function buildPie(parent)
    local pie = CreateFrame("Frame", nil, parent)
    pie:SetSize(180, 180)
    pie.lines = {}
    if pie.CreateLine then
        for i = 1, PIE_LINES do
            local l = pie:CreateLine(nil, "ARTWORK")
            if not l then break end
            pie.lines[i] = l
        end
    end
    pie.center = T.Title(pie, 15)
    pie.center:SetPoint("CENTER", 0, 6)
    pie.sub = T.Text(pie, 10)
    pie.sub:SetPoint("TOP", pie.center, "BOTTOM", 0, -2)
    pie.sub:SetJustifyH("CENTER")
    return pie
end

local function drawPie(pie, slices)
    local n = #pie.lines
    if n == 0 then return end
    local outer, inner = 86, 50
    local edges, acc = {}, 0
    for i, s in ipairs(slices) do acc = acc + s.share edges[i] = acc end
    for i = 1, n do
        local frac = (i - 0.5) / n
        local index = #slices + 1
        for j, e in ipairs(edges) do if frac <= e + 1e-9 then index = j break end end
        local c = slices[index] and slices[index].color or { 0.2, 0.2, 0.2 }
        local a = math.pi / 2 - frac * 2 * math.pi             -- départ en haut, sens des aiguilles d'une montre
        local l = pie.lines[i]
        l:SetThickness(4.2)
        l:SetColorTexture(c[1], c[2], c[3], 0.95)
        l:SetStartPoint("CENTER", pie, math.cos(a) * inner, math.sin(a) * inner)
        l:SetEndPoint("CENTER", pie, math.cos(a) * outer, math.sin(a) * outer)
        l:Show()
    end
end

local function tabButton(id, label, width)
    local b = T.Button(win, label, width, function()
        if D.state.tab == id then return end
        D.state.tab = id
        D.Refresh()
    end)
    win.tabs[id] = b
    return b
end

local function buildPlayerTab(body)
    local p = CreateFrame("Frame", nil, body)
    p:SetAllPoints()
    p.head = T.Title(p, 16)
    p.head:SetPoint("TOPLEFT", 4, -2)
    p.stats = T.Text(p, 11)
    p.stats:SetPoint("TOPLEFT", p.head, "BOTTOMLEFT", 0, -4)
    p.kinds = {}
    local function kind(id, label, x)
        local b = T.Button(p, label, 70, function()
            if D.state.kind == id then return end
            D.state.kind = id
            D.Refresh()
        end)
        b:SetPoint("TOPRIGHT", x, 0)
        p.kinds[id] = b
    end
    kind("healing", "Soins", 0)
    kind("damage", "Dégâts", -76)
    p.pie = buildPie(p)
    p.pie:SetPoint("TOPLEFT", 4, -46)
    p.legend = {}
    for i = 1, #COLORS do
        local sw = p:CreateTexture(nil, "ARTWORK")
        sw:SetSize(10, 10)
        local fs = T.Text(p, 10)
        sw:SetPoint("TOPLEFT", p.pie, "BOTTOMLEFT", 8, -6 - (i - 1) * 14)
        fs:SetPoint("LEFT", sw, "RIGHT", 6, 0)
        fs:SetWidth(170)
        p.legend[i] = { sw = sw, fs = fs }
    end
    -- tableau des sorts
    local t = panel(p)
    t:SetPoint("TOPLEFT", 200, -46)
    t:SetPoint("BOTTOMRIGHT", 0, 0)
    p.table = t
    local headers = { "Total", "%", "Util.", "Crit.", "Raté", "Paré", "Esq." }
    local widths = { 70, 46, 44, 46, 40, 40, 40 }
    p.widths = widths
    t.header = {}
    local hname = T.Text(t, 10)
    hname:SetPoint("TOPLEFT", 26, -4)
    hname:SetText(NS.Translate("Sort"))
    hname:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3])
    local x = -4
    for i = #headers, 1, -1 do
        local fs = cell(t, 10)
        fs:SetWidth(widths[i])
        fs:SetPoint("TOPRIGHT", x, -4)
        fs:SetText(NS.Translate(headers[i]))
        fs:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3])
        x = x - widths[i]
        t.header[i] = fs
    end
    t.rows = {}
    for r = 1, SPELL_ROWS do
        local row = CreateFrame("Frame", nil, t)
        row:SetHeight(18)
        row:SetPoint("TOPLEFT", 2, -20 - (r - 1) * 19)
        row:SetPoint("TOPRIGHT", -2, -20 - (r - 1) * 19)
        row.bar = row:CreateTexture(nil, "BACKGROUND")
        row.bar:SetPoint("TOPLEFT", 22, 0)
        row.bar:SetPoint("BOTTOMLEFT", 22, 0)
        row.icon = row:CreateTexture(nil, "ARTWORK")
        row.icon:SetSize(16, 16)
        row.icon:SetPoint("LEFT", 2, 0)
        row.icon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
        row.name = T.Text(row, 11)
        row.name:SetPoint("LEFT", 26, 0)
        row.cells = {}
        local cx = -2
        for i = #widths, 1, -1 do
            local fs = cell(row, 11)
            fs:SetWidth(widths[i])
            fs:SetPoint("RIGHT", cx, 0)
            cx = cx - widths[i]
            row.cells[i] = fs
        end
        row:EnableMouse(true)
        row:SetScript("OnEnter", function(self) D.SpellTooltip(self) end)
        row:SetScript("OnLeave", function() GameTooltip:Hide() end)
        row:Hide()
        t.rows[r] = row
    end
    return p
end

function D.SpellTooltip(row)
    local s = row.spell
    if not s then return end
    GameTooltip:SetOwner(row, "ANCHOR_RIGHT")
    if type(s.key) == "number" and s.key ~= MT.MELEE and GameTooltip.SetSpellByID then
        pcall(GameTooltip.SetSpellByID, GameTooltip, s.key)
    else
        GameTooltip:AddLine((D.SpellInfo(s.key)), 1, 0.82, 0.38)
    end
    GameTooltip:AddLine(" ")
    GameTooltip:AddDoubleLine(NS.Translate("Total"), MT.Short(s.amount), 0.8, 0.8, 0.8, 1, 1, 1)
    GameTooltip:AddDoubleLine(NS.Translate("Lancés / touches"), s.casts .. " / " .. s.hits, 0.8, 0.8, 0.8, 1, 1, 1)
    if s.hits > 0 then
        GameTooltip:AddDoubleLine(NS.Translate("Moyenne par touche"), MT.Short(s.amount / s.hits), 0.8, 0.8, 0.8, 1, 1, 1)
    end
    GameTooltip:AddDoubleLine(NS.Translate("Raté / paré / esquivé / bloqué"),
        string.format("%d / %d / %d / %d", s.miss, s.parry, s.dodge, s.block), 0.8, 0.8, 0.8, 1, 1, 1)
    GameTooltip:Show()
end

local function buildCycleTab(body)
    local c = CreateFrame("Frame", nil, body)
    c:SetAllPoints()
    c.head = T.Title(c, 15)
    c.head:SetPoint("TOPLEFT", 4, -2)
    c.note = T.Text(c, 10)
    c.note:SetPoint("TOPLEFT", c.head, "BOTTOMLEFT", 0, -4)
    c.zoomOut = T.Button(c, "-", 26, function() D.state.zoom = math.max(6, D.state.zoom / 1.5) D.Refresh() end)
    c.zoomOut:SetPoint("TOPRIGHT", -32, 0)
    c.zoomIn = T.Button(c, "+", 26, function() D.state.zoom = math.min(120, D.state.zoom * 1.5) D.Refresh() end)
    c.zoomIn:SetPoint("TOPRIGHT", 0, 0)
    -- colonne des sorts (clé de la partition)
    local keys = panel(c)
    keys:SetPoint("TOPLEFT", 0, -44)
    keys:SetPoint("BOTTOMLEFT", 0, 0)
    keys:SetWidth(170)
    c.keys = keys
    c.lanes = {}
    for i = 1, LANES do
        local icon = keys:CreateTexture(nil, "ARTWORK")
        icon:SetSize(18, 18)
        icon:SetPoint("TOPLEFT", 4, -22 - (i - 1) * 24)
        icon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
        local fs = T.Text(keys, 10)
        fs:SetPoint("LEFT", icon, "RIGHT", 6, 0)
        fs:SetWidth(140)
        c.lanes[i] = { icon = icon, fs = fs }
    end
    -- la partition, défilable horizontalement (molette)
    local sf = CreateFrame("ScrollFrame", nil, c)
    sf:SetPoint("TOPLEFT", keys, "TOPRIGHT", 4, 0)
    sf:SetPoint("BOTTOMRIGHT", 0, 0)
    local bg = sf:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0.06, 0.05, 0.04, 0.85)
    local child = CreateFrame("Frame", nil, sf)
    child:SetSize(400, 22 + LANES * 24)
    sf:SetScrollChild(child)
    sf:EnableMouseWheel(true)
    sf:SetScript("OnMouseWheel", function(self, delta)
        local max = math.max(0, child:GetWidth() - self:GetWidth())
        local x = (self:GetHorizontalScroll() or 0) - delta * 80
        self:SetHorizontalScroll(math.max(0, math.min(max, x)))
    end)
    c.scroll, c.child = sf, child
    c.staff, c.ticks, c.icons = {}, {}, {}
    for i = 1, LANES do
        local line = child:CreateTexture(nil, "BORDER")
        line:SetHeight(1)
        line:SetColorTexture(T.GOLD_DARK[1], T.GOLD_DARK[2], T.GOLD_DARK[3], 0.55)
        line:SetPoint("TOPLEFT", 0, -31 - (i - 1) * 24)
        line:SetPoint("TOPRIGHT", 0, -31 - (i - 1) * 24)
        c.staff[i] = line
    end
    return c
end

local function tick(c, i)
    local t = c.ticks[i]
    if t then return t end
    t = { line = c.child:CreateTexture(nil, "BACKGROUND"), label = T.Text(c.child, 9) }
    t.line:SetWidth(1)
    t.line:SetColorTexture(1, 1, 1, 0.08)
    c.ticks[i] = t
    return t
end

local function noteIcon(c, i)
    local b = c.icons[i]
    if b then return b end
    b = CreateFrame("Frame", nil, c.child)
    b:SetSize(18, 18)
    b.tex = b:CreateTexture(nil, "ARTWORK")
    b.tex:SetAllPoints()
    b.tex:SetTexCoord(0.08, 0.92, 0.08, 0.92)
    b:EnableMouse(true)
    b:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_TOP")
        GameTooltip:AddLine((D.SpellInfo(self.key)), 1, 0.82, 0.38)
        GameTooltip:AddLine(clock(self.t) .. string.format(" (%.1f s)", self.t), 0.85, 0.85, 0.85)
        GameTooltip:Show()
    end)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    c.icons[i] = b
    return b
end

local function buildReportTab(body)
    local r = CreateFrame("Frame", nil, body)
    r:SetAllPoints()
    r.head = T.Title(r, 16)
    r.head:SetPoint("TOPLEFT", 4, -2)
    r.lines = T.Text(r, 11)
    r.lines:SetPoint("TOPLEFT", r.head, "BOTTOMLEFT", 0, -6)
    r.lines:SetSpacing(3)
    local t = panel(r)
    t:SetPoint("TOPLEFT", 0, -78)
    t:SetPoint("BOTTOMRIGHT", 0, 0)
    r.table = t
    local headers = { "Dégâts", "DPS", "%", "Soins", "HPS", "Activité", "Sorts" }
    local widths = { 76, 64, 46, 76, 60, 60, 50 }
    local hname = T.Text(t, 10)
    hname:SetPoint("TOPLEFT", 8, -4)
    hname:SetText(NS.Translate("Joueur"))
    hname:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3])
    local x = -4
    for i = #headers, 1, -1 do
        local fs = cell(t, 10)
        fs:SetWidth(widths[i])
        fs:SetPoint("TOPRIGHT", x, -4)
        fs:SetText(NS.Translate(headers[i]))
        fs:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3])
        x = x - widths[i]
    end
    t.rows = {}
    for i = 1, REPORT_ROWS do
        local row = CreateFrame("Button", nil, t)
        row:SetHeight(17)
        row:SetPoint("TOPLEFT", 2, -20 - (i - 1) * 18)
        row:SetPoint("TOPRIGHT", -2, -20 - (i - 1) * 18)
        row.bar = row:CreateTexture(nil, "BACKGROUND")
        row.bar:SetPoint("TOPLEFT")
        row.bar:SetPoint("BOTTOMLEFT")
        row.name = T.Text(row, 11)
        row.name:SetPoint("LEFT", 6, 0)
        row.cells = {}
        local cx = -2
        for j = #widths, 1, -1 do
            local fs = cell(row, 11)
            fs:SetWidth(widths[j])
            fs:SetPoint("RIGHT", cx, 0)
            cx = cx - widths[j]
            row.cells[j] = fs
        end
        row:SetScript("OnClick", function(self)
            if not self.who then return end
            D.state.player, D.state.tab = self.who, "player"
            D.Refresh()
        end)
        row:Hide()
        t.rows[i] = row
    end
    return r
end

local function buildExportTab(body)
    local e = CreateFrame("Frame", nil, body)
    e:SetAllPoints()
    e.head = T.Title(e, 15)
    e.head:SetPoint("TOPLEFT", 4, -2)
    e.head:SetText(NS.Translate("Exporter"))
    e.note = T.Text(e, 10)
    e.note:SetPoint("TOPLEFT", e.head, "BOTTOMLEFT", 0, -4)
    e.note:SetText(NS.Translate("Texte prêt à copier : cliquez dedans, Ctrl+A puis Ctrl+C. Aussi enregistré dans "
        .. "HermesAssistantDB (lu par WoW Assistant après /reload ou /ha save)."))
    local sf = CreateFrame("ScrollFrame", nil, e)
    sf:SetPoint("TOPLEFT", 0, -44)
    sf:SetPoint("BOTTOMRIGHT", 0, 0)
    local bg = sf:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0, 0, 0, 0.5)
    local box = CreateFrame("EditBox", nil, sf)
    box:SetMultiLine(true)
    box:SetAutoFocus(false)
    box:SetFont(T.BodyFont(), 11, "")
    box:SetTextColor(0.92, 0.9, 0.84)
    box:SetWidth(600)
    box:SetText("")
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    box:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
    sf:SetScrollChild(box)
    sf:EnableMouseWheel(true)
    sf:SetScript("OnMouseWheel", function(self, delta)
        local max = math.max(0, (box:GetHeight() or 0) - (self:GetHeight() or 0))
        self:SetVerticalScroll(math.max(0, math.min(max, (self:GetVerticalScroll() or 0) - delta * 40)))
    end)
    e.scroll, e.box = sf, box
    return e
end

local function build()
    if win then return end
    win = T.Window("HermesAssistantMeterDetail", 800, 520, "Analyse du combat")
    win:SetFrameStrata("HIGH")
    win.tabs = {}
    -- choix du combat
    win.prevFight = T.Button(win, "<", 26, function() D.state.index = D.state.index + 1 D.state.player = nil D.Refresh() end)
    win.prevFight:SetPoint("TOPLEFT", 14, -36)
    win.fight = T.Text(win, 12)
    win.fight:SetPoint("LEFT", win.prevFight, "RIGHT", 8, 0)
    win.fight:SetWidth(330)
    win.nextFight = T.Button(win, ">", 26, function() D.state.index = D.state.index - 1 D.state.player = nil D.Refresh() end)
    win.nextFight:SetPoint("LEFT", win.fight, "RIGHT", 6, 0)
    -- choix du joueur
    win.nextPlayer = T.Button(win, ">", 26, function() D.StepPlayer(1) end)
    win.nextPlayer:SetPoint("TOPRIGHT", -14, -36)
    win.player = T.Text(win, 12)
    win.player:SetPoint("RIGHT", win.nextPlayer, "LEFT", -8, 0)
    win.player:SetWidth(150)
    win.player:SetJustifyH("CENTER")
    win.prevPlayer = T.Button(win, "<", 26, function() D.StepPlayer(-1) end)
    win.prevPlayer:SetPoint("RIGHT", win.player, "LEFT", -8, 0)
    -- onglets
    local t1 = tabButton("player", "Joueur", 96)
    t1:SetPoint("TOPLEFT", 14, -66)
    local t2 = tabButton("cycle", "Cycle (partition)", 130)
    t2:SetPoint("LEFT", t1, "RIGHT", 6, 0)
    local t3 = tabButton("report", "Rapport complet", 130)
    t3:SetPoint("LEFT", t2, "RIGHT", 6, 0)
    local t4 = tabButton("export", "Exporter", 96)
    t4:SetPoint("LEFT", t3, "RIGHT", 6, 0)
    local sep = win:CreateTexture(nil, "ARTWORK")
    sep:SetHeight(1)
    sep:SetColorTexture(T.GOLD_DARK[1], T.GOLD_DARK[2], T.GOLD_DARK[3], 0.9)
    sep:SetPoint("TOPLEFT", 14, -94)
    sep:SetPoint("TOPRIGHT", -14, -94)
    local body = CreateFrame("Frame", nil, win)
    body:SetPoint("TOPLEFT", 14, -102)
    body:SetPoint("BOTTOMRIGHT", -14, 14)
    win.body = body
    win.pages = { player = buildPlayerTab(body), cycle = buildCycleTab(body), report = buildReportTab(body),
                  export = buildExportTab(body) }
    T.Resizable(win, { minW = 700, minH = 440, maxW = 1600, maxH = 1100, onResize = function() D.Refresh() end })
end

function D.StepPlayer(delta)
    local record = D.Record()
    local players = D.Players(record, D.state.kind)
    if #players == 0 then return end
    local index = 1
    for i, p in ipairs(players) do if p.name == D.state.player then index = i end end
    index = (index - 1 + delta) % #players + 1
    D.state.player = players[index].name
    D.Refresh()
end

---------------------------------------------------------------------------
-- Dessin des onglets
---------------------------------------------------------------------------
local function drawPlayer(page, record, detail)
    local kind = D.state.kind
    for id, b in pairs(page.kinds) do b:SetSelected(id == kind) end
    local dur = record.duration and record.duration > 0 and record.duration or 0
    local r, g, b = colorOf(detail.c)
    page.head:SetText(D.state.player or "")
    page.head:SetTextColor(r, g, b)
    local amount = kind == "healing" and (detail.h or 0) or (detail.d or 0)
    page.stats:SetText(string.format("%s %s   ·   %s %s/s   ·   %s %s   ·   %s %d",
        NS.Translate(kind == "healing" and "Soins" or "Dégâts"), MT.Short(amount),
        NS.Translate(kind == "healing" and "HPS" or "DPS"), dur > 0 and MT.Short(amount / dur) or "—",
        NS.Translate("Activité"), dur > 0 and string.format("%d %%", math.floor(math.min(100, (detail.act or 0) / dur * 100))) or "—",
        NS.Translate("Sorts lancés"), detail.casts or 0))
    local spells, total = D.Spells(detail, kind)
    -- camembert : 8 premiers sorts + « autres »
    local slices, other = {}, 0
    for i, s in ipairs(spells) do
        if i <= #COLORS - 1 then slices[#slices + 1] = { share = s.share, color = COLORS[i], key = s.key }
        else other = other + s.share end
    end
    if other > 0 then slices[#slices + 1] = { share = other, color = COLORS[#COLORS], other = true } end
    drawPie(page.pie, slices)
    page.pie.center:SetText(MT.Short(total))
    page.pie.sub:SetText(NS.Translate(kind == "healing" and "soins" or "dégâts"))
    for i, l in ipairs(page.legend) do
        local s = slices[i]
        if s then
            l.sw:SetColorTexture(s.color[1], s.color[2], s.color[3], 1)
            l.fs:SetText(string.format("%s  |cffbbbbbb%d %%|r", s.other and NS.Translate("Autres") or (D.SpellInfo(s.key)),
                math.floor(s.share * 100 + 0.5)))
            l.sw:Show() l.fs:Show()
        else
            l.sw:Hide() l.fs:Hide()
        end
    end
    -- tableau
    local t = page.table
    local width = (t:GetWidth() or 500) - 26
    local top = spells[1] and spells[1].amount or 1
    for i, row in ipairs(t.rows) do
        local s = spells[i]
        row.spell = s
        if s then
            local name, icon = D.SpellInfo(s.key)
            row.icon:SetTexture(icon)
            row.name:SetText(name)
            row.name:SetWidth(math.max(60, width - 330))
            local c = COLORS[math.min(i, #COLORS)]
            row.bar:SetColorTexture(c[1], c[2], c[3], 0.22)
            row.bar:SetWidth(math.max(1, width * (top > 0 and s.amount / top or 0)))
            row.cells[1]:SetText(MT.Short(s.amount))
            row.cells[2]:SetText(string.format("%.1f", s.share * 100))
            row.cells[3]:SetText(tostring(s.casts > 0 and s.casts or s.used))
            row.cells[4]:SetText(s.hits > 0 and string.format("%d %%", math.floor(s.crit / s.hits * 100 + 0.5)) or "—")
            local noAvoid = record.mode == "blizzard"
            row.cells[5]:SetText(noAvoid and "—" or tostring(s.miss))
            row.cells[6]:SetText(noAvoid and "—" or tostring(s.parry))
            row.cells[7]:SetText(noAvoid and "—" or tostring(s.dodge))
            row:Show()
        else
            row:Hide()
        end
    end
end

local function drawCycle(page, record, detail)
    local events = MT.DecodeTimeline(detail.tl)
    local r, g, b = colorOf(detail.c)
    page.head:SetText((D.state.player or "") .. NS.Translate(" — cycle des sorts"))
    page.head:SetTextColor(r, g, b)
    -- une portée par sort, dans l'ordre de première utilisation
    local order, lane = {}, {}
    for _, e in ipairs(events) do
        if not lane[e.k] and #order < LANES then order[#order + 1] = e.k lane[e.k] = #order end
    end
    local dur = math.max(record.duration or 0, events[#events] and events[#events].t or 0, 1)
    page.note:SetText(#events == 0 and NS.Translate("Aucun sort lancé enregistré pour ce joueur.")
        or string.format(NS.Translate("%d sorts lancés en %s — molette : défiler, + et - : zoom"), #events, clock(dur)))
    for i, l in ipairs(page.lanes) do
        local key = order[i]
        if key then
            local name, icon = D.SpellInfo(key)
            l.icon:SetTexture(icon)
            l.fs:SetText(name)
            l.icon:Show() l.fs:Show()
            page.staff[i]:Show()
        else
            l.icon:Hide() l.fs:Hide()
            page.staff[i]:Hide()
        end
    end
    local zoom = D.state.zoom
    local width = math.max((page.scroll:GetWidth() or 400), dur * zoom + 40)
    page.child:SetWidth(width)
    -- règle du temps
    local step = (zoom >= 40 and 2) or (zoom >= 16 and 5) or (zoom >= 8 and 10) or 30
    local n = 0
    for s = 0, dur, step do
        n = n + 1
        local tk = tick(page, n)
        tk.line:ClearAllPoints()
        tk.line:SetPoint("TOPLEFT", page.child, "TOPLEFT", 10 + s * zoom, -16)
        tk.line:SetPoint("BOTTOMLEFT", page.child, "BOTTOMLEFT", 10 + s * zoom, 0)
        tk.label:ClearAllPoints()
        tk.label:SetPoint("TOP", page.child, "TOPLEFT", 10 + s * zoom, -2)
        tk.label:SetText(clock(s))
        tk.line:Show() tk.label:Show()
    end
    for i = n + 1, #page.ticks do page.ticks[i].line:Hide() page.ticks[i].label:Hide() end
    -- les notes : une icône par sort lancé
    local shown = 0
    for _, e in ipairs(events) do
        local li = lane[e.k]
        if li and shown < ICONS then
            shown = shown + 1
            local ic = noteIcon(page, shown)
            ic.key, ic.t = e.k, e.t
            ic.tex:SetTexture(select(2, D.SpellInfo(e.k)))
            ic:ClearAllPoints()
            ic:SetPoint("CENTER", page.child, "TOPLEFT", 10 + e.t * zoom, -31 - (li - 1) * 24)
            ic:Show()
        end
    end
    for i = shown + 1, #page.icons do page.icons[i]:Hide() end
    return shown
end

local function drawReport(page, record)
    local dur = record.duration and record.duration > 0 and record.duration or 0
    page.head:SetText(record.boss or record.zone or NS.Translate("Combat"))
    local players = D.Players(record, "damage")
    local lines = {
        string.format("%s %s   ·   %s %s   ·   %s %s   ·   %s %d",
            NS.Translate("Date"), record.t and date and date("%d/%m/%Y %H:%M", record.t) or "—",
            NS.Translate("Durée"), clock(dur), NS.Translate("Zone"), record.zone or "—",
            NS.Translate("Joueurs"), #players),
        string.format("%s %s (%s/s)   ·   %s %s (%s/s)   ·   %s",
            NS.Translate("Dégâts du groupe"), MT.Short(record.damage or 0), dur > 0 and MT.Short((record.damage or 0) / dur) or "—",
            NS.Translate("Soins"), MT.Short(record.healing or 0), dur > 0 and MT.Short((record.healing or 0) / dur) or "—",
            record.mode == "blizzard" and NS.Translate("source : compteur du jeu") or NS.Translate("source : journal de combat")),
    }
    page.lines:SetText(NS.Translate(table.concat(lines, "\n")))
    local top = players[1] and players[1].d.d or 1
    local width = (page.table:GetWidth() or 600) - 4
    for i, row in ipairs(page.table.rows) do
        local p = players[i]
        if p then
            local d = p.d
            local r, g, b = colorOf(d.c)
            row.who = p.name
            row.name:SetText(p.name)
            row.name:SetTextColor(r, g, b)
            row.bar:SetColorTexture(r, g, b, 0.16)
            row.bar:SetWidth(math.max(1, width * (top > 0 and (d.d or 0) / top or 0)))
            row.cells[1]:SetText(MT.Short(d.d or 0))
            row.cells[2]:SetText(dur > 0 and MT.Short((d.d or 0) / dur) or "—")
            row.cells[3]:SetText(string.format("%.1f", (record.damage or 0) > 0 and (d.d or 0) / record.damage * 100 or 0))
            row.cells[4]:SetText(MT.Short(d.h or 0))
            row.cells[5]:SetText(dur > 0 and MT.Short((d.h or 0) / dur) or "—")
            row.cells[6]:SetText(dur > 0 and string.format("%d %%", math.floor(math.min(100, (d.act or 0) / dur * 100))) or "—")
            row.cells[7]:SetText(tostring(d.casts or 0))
            row:Show()
        else
            row.who = nil
            row:Hide()
        end
    end
end

function D.Refresh()
    if not win then return end
    local record, total = D.Record()
    win.fight:SetText(NS.Translate(fightLabel(record) .. string.format("  |cff999999(%d/%d)|r", total > 0 and D.state.index or 0, total)))
    local players = D.Players(record, D.state.kind)
    if record and not (D.state.player and record.details and record.details[D.state.player]) then
        local me = record.me
        D.state.player = (me and record.details and record.details[me]) and me or (players[1] and players[1].name)
    end
    local detail = record and record.details and D.state.player and record.details[D.state.player]
    win.player:SetText(D.state.player or "—")
    if detail then win.player:SetTextColor(colorOf(detail.c)) end
    for id, b in pairs(win.tabs) do b:SetSelected(id == D.state.tab) end
    for id, page in pairs(win.pages) do if id == D.state.tab then page:Show() else page:Hide() end end
    local page = win.pages[D.state.tab]
    if not record or not detail then
        if D.state.tab == "export" then page.box:SetText("") end
        return
    end
    if D.state.tab == "player" then drawPlayer(page, record, detail)
    elseif D.state.tab == "cycle" then drawCycle(page, record, detail)
    elseif D.state.tab == "report" then drawReport(page, record)
    else
        page.box:SetWidth(math.max(300, (page.scroll:GetWidth() or 600) - 10))
        page.box:SetText(D.ExportText(record, D.state.player))
    end
end

function D.Open(player)
    build()
    if player then D.state.index, D.state.player, D.state.tab = 1, player, "player" end
    win:Show()
    D.Refresh()
end

function D.Toggle()
    build()
    if win:IsShown() then win:Hide() else D.Open() end
end
