-- Theme.lua : style « premium » de l'addon, le même que l'application (or, fond sombre, titres gravés).
-- Uniquement des textures dessinées par scripts/gen_addon_media.py et les polices livrées avec le jeu
-- (Morpheus pour les titres, la police standard pour le texte). Fonctionne de Classic Era à Retail :
-- pas de BackdropTemplate, pas de modèles XML, seulement des textures et des FontString.
local ADDON_NAME, NS = ...
local T = {}
NS.Theme = T

T.GOLD = { 1.0, 0.82, 0.38 }
T.GOLD_DARK = { 0.55, 0.38, 0.12 }

-- Métal du thème : or (par défaut), bronze ou argent, pour les titres, les cadres, les ornements et l'icône.
-- Lu au chargement (ADDON_LOADED), avant la construction des fenêtres : changer de métal demande un /reload.
T.METALS = {
    { id = "or", label = "Or", gold = { 1.0, 0.82, 0.38 }, dark = { 0.55, 0.38, 0.12 } },
    { id = "bronze", label = "Bronze", gold = { 0.93, 0.60, 0.34 }, dark = { 0.50, 0.29, 0.14 },
      tint = { 1.0, 0.70, 0.45 } },
    { id = "argent", label = "Argent", gold = { 0.86, 0.89, 0.94 }, dark = { 0.42, 0.45, 0.50 },
      tint = { 0.93, 0.95, 1.0 } },
}
T.METAL = "or"

function T.MetalInfo(id)
    for _, m in ipairs(T.METALS) do if m.id == (id or T.METAL) then return m end end
    return T.METALS[1]
end

function T.SetMetal(id)
    local m = T.MetalInfo(id)
    T.METAL = m.id
    for i = 1, 3 do T.GOLD[i], T.GOLD_DARK[i] = m.gold[i], m.dark[i] end
    return m
end

-- Texture dessinée en or (ornements, icône, flèche) : passée au bronze ou à l'argent selon le thème.
function T.TintGold(tex)
    local m = T.MetalInfo()
    if not m.tint then return tex end
    if tex.SetDesaturated then tex:SetDesaturated(true) end
    tex:SetVertexColor(m.tint[1], m.tint[2], m.tint[3])
    return tex
end

local metalFrame = CreateFrame("Frame")
metalFrame:RegisterEvent("ADDON_LOADED")
metalFrame:SetScript("OnEvent", function(self, _, name)
    if name ~= ADDON_NAME then return end
    T.SetMetal(NS.AccountDB().settings.metal)
    self:UnregisterEvent("ADDON_LOADED")
end)
T.INK = { 0.23, 0.14, 0.06 }         -- encre brune sur le papier du carnet
T.INK_SOFT = { 0.38, 0.27, 0.15 }
T.RED = { 0.75, 0.16, 0.12 }

-- Morpheus n'a pas les alphabets cyrillique, coréen ni chinois : police standard du client dans ce cas.
local LATIN = { frFR = true, enUS = true, enGB = true, deDE = true, esES = true, esMX = true, itIT = true, ptBR = true }

function T.TitleFont()
    local locale = type(GetLocale) == "function" and GetLocale() or "enUS"
    if LATIN[locale] then return "Fonts\\MORPHEUS.TTF" end
    return STANDARD_TEXT_FONT or "Fonts\\FRIZQT__.TTF"
end

function T.BodyFont()
    return STANDARD_TEXT_FONT or "Fonts\\FRIZQT__.TTF"
end

-- Texte doré gravé (titres) : contour + ombre, comme les titres de l'application.
function T.Title(parent, size, layer)
    local fs = parent:CreateFontString(nil, layer or "OVERLAY")
    fs:SetFont(T.TitleFont(), size or 18, "OUTLINE")
    fs:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3])
    fs:SetShadowColor(0, 0, 0, 0.9)
    fs:SetShadowOffset(1, -1)
    return fs
end

-- Texte courant. ink = true : encre brune pour le papier (sinon clair, pour les fonds sombres).
function T.Text(parent, size, ink, flags)
    local fs = parent:CreateFontString(nil, "OVERLAY")
    fs:SetFont(T.BodyFont(), size or 12, flags or "")
    if ink then
        fs:SetTextColor(T.INK[1], T.INK[2], T.INK[3])
    else
        fs:SetTextColor(0.92, 0.88, 0.80)
        fs:SetShadowColor(0, 0, 0, 0.8)
        fs:SetShadowOffset(1, -1)
    end
    fs:SetJustifyH("LEFT")
    return fs
end

-- Titre gravé à l'encre (sur papier) : Morpheus brun profond.
function T.InkTitle(parent, size)
    local fs = parent:CreateFontString(nil, "OVERLAY")
    fs:SetFont(T.TitleFont(), size or 20, "")
    fs:SetTextColor(0.42, 0.20, 0.06)
    fs:SetShadowColor(1, 0.95, 0.8, 0.35)
    fs:SetShadowOffset(1, -1)
    return fs
end

-- Ornements d'angle (une seule texture, retournée par coordonnées pour chaque coin) reliés par un filet du même
-- or, posé sur le trait extérieur de l'ornement : le cadre entoure la fenêtre sans rien couvrir de son contenu.
-- size : côté d'un ornement ; out : débord vers l'extérieur ; layer : couche des textures.
local CORNER_FLIP = {
    TOPLEFT = { 0, 1, 0, 1 }, TOPRIGHT = { 1, 0, 0, 1 },
    BOTTOMLEFT = { 0, 1, 1, 0 }, BOTTOMRIGHT = { 1, 0, 1, 0 },
}

function T.CornerFrame(frame, size, out, layer)
    local c = {}
    for _, point in ipairs({ "TOPLEFT", "TOPRIGHT", "BOTTOMLEFT", "BOTTOMRIGHT" }) do
        local t = frame:CreateTexture(nil, layer or "ARTWORK")
        t:SetTexture(NS.media .. "corner.tga")
        T.TintGold(t)
        t:SetSize(size, size)
        local f = CORNER_FLIP[point]
        t:SetTexCoord(f[1], f[2], f[3], f[4])
        t:SetPoint(point, point:find("LEFT") and -out or out, point:find("TOP") and out or -out)
        c[point] = t
    end
    -- trait extérieur de l'ornement : à ~1/16 du bord pour le montant, ~1/10 pour la traverse (dessin de corner.tga)
    local thick = math.max(1, math.floor(size / 22 + 0.5))
    local side, head = math.floor(size / 16 + 0.5), math.floor(size / 10 + 0.5)
    local top = frame:CreateTexture(nil, layer or "ARTWORK")
    local bottom = frame:CreateTexture(nil, layer or "ARTWORK")
    local left = frame:CreateTexture(nil, layer or "ARTWORK")
    local right = frame:CreateTexture(nil, layer or "ARTWORK")
    for _, l in ipairs({ top, bottom, left, right }) do l:SetColorTexture(T.GOLD[1], T.GOLD[2], T.GOLD[3], 0.95) end
    top:SetPoint("TOPLEFT", c.TOPLEFT, "TOPRIGHT", 0, -head)
    top:SetPoint("TOPRIGHT", c.TOPRIGHT, "TOPLEFT", 0, -head)
    top:SetHeight(thick)
    bottom:SetPoint("BOTTOMLEFT", c.BOTTOMLEFT, "BOTTOMRIGHT", 0, head)
    bottom:SetPoint("BOTTOMRIGHT", c.BOTTOMRIGHT, "BOTTOMLEFT", 0, head)
    bottom:SetHeight(thick)
    left:SetPoint("TOPLEFT", c.TOPLEFT, "BOTTOMLEFT", side, 0)
    left:SetPoint("BOTTOMLEFT", c.BOTTOMLEFT, "TOPLEFT", side, 0)
    left:SetWidth(thick)
    right:SetPoint("TOPRIGHT", c.TOPRIGHT, "BOTTOMRIGHT", -side, 0)
    right:SetPoint("BOTTOMRIGHT", c.BOTTOMRIGHT, "TOPRIGHT", -side, 0)
    right:SetWidth(thick)
    c.rules = { top = top, bottom = bottom, left = left, right = right }
    return c
end

-- Cadre doré des fenêtres : ornements d'angle reliés par le filet (inset : retrait du cadre vers l'intérieur).
function T.Border(frame, inset)
    return T.CornerFrame(frame, 22, 3 - (inset or 0))
end

-- Texture découpée en trois (bouts arrondis gardés, milieu étiré) : boutons de toutes largeurs sans déformer
-- les arrondis. Renvoie un objet avec SetColor(r, g, b, a).
local function slice3(b, file, layer, sub)
    local h = b:GetHeight() or 22
    local cap = h / 2
    local l, m, r = b:CreateTexture(nil, layer, nil, sub), b:CreateTexture(nil, layer, nil, sub),
        b:CreateTexture(nil, layer, nil, sub)
    for _, t in ipairs({ l, m, r }) do t:SetTexture(NS.media .. file) end
    l:SetTexCoord(0, 0.25, 0, 1) m:SetTexCoord(0.25, 0.75, 0, 1) r:SetTexCoord(0.75, 1, 0, 1)
    l:SetPoint("TOPLEFT") l:SetPoint("BOTTOMLEFT") l:SetWidth(cap)
    r:SetPoint("TOPRIGHT") r:SetPoint("BOTTOMRIGHT") r:SetWidth(cap)
    m:SetPoint("TOPLEFT", l, "TOPRIGHT") m:SetPoint("BOTTOMRIGHT", r, "BOTTOMLEFT")
    return { l, m, r, SetColor = function(self, cr, cg, cb, ca)
        for i = 1, 3 do self[i]:SetVertexColor(cr, cg, cb, ca or 1) end
    end }
end
T.Slice3 = slice3

-- Bouton de fermeture rond : disque rouge sombre, croix dorée, contour de la couleur de la fenêtre
-- (edge = { r, g, b } ; or par défaut, cuir brun pour le carnet).
function T.CloseButton(frame, onClose, edge)
    edge = edge or T.GOLD_DARK
    local b = CreateFrame("Button", nil, frame)
    b:SetSize(22, 22)
    local bg = b:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetTexture(NS.media .. "round.tga")
    local ring = b:CreateTexture(nil, "BORDER")
    ring:SetAllPoints()
    ring:SetTexture(NS.media .. "ring.tga")
    local x = b:CreateTexture(nil, "ARTWORK")
    x:SetSize(18, 18)
    x:SetPoint("CENTER")
    x:SetTexture(NS.media .. "cross.tga")
    local function paint(hover)
        local k = hover and 1 or 0.62
        bg:SetVertexColor(T.RED[1] * k, T.RED[2] * k, T.RED[3] * k, 0.95)
        local e = hover and T.GOLD or edge
        ring:SetVertexColor(e[1], e[2], e[3], 1)
        x:SetVertexColor(T.GOLD[1], T.GOLD[2], T.GOLD[3], 1)
    end
    paint(false)
    b.ring, b.cross = ring, x
    b:SetScript("OnEnter", function() paint(true) end)
    b:SetScript("OnLeave", function() paint(false) end)
    b:SetScript("OnClick", function() if onClose then onClose() else frame:Hide() end end)
    return b
end

-- État d'un bouton à deux positions d'après son libellé (« … : oui », « … : non », « Overlay On »…) :
-- true (allumé, vert), false (éteint, rouge) ou nil (bouton ordinaire).
local ON_ENDS = { ": oui", ": activé", ": activée", ": activés", ": activées", ": on", " on" }
local OFF_ENDS = { ": non", ": désactivé", ": désactivée", ": désactivés", ": désactivées", ": coupé", ": off", " off" }
function T.SwitchState(text)
    local low = string.lower(tostring(text or ""))
    for _, e in ipairs(ON_ENDS) do if low:sub(-#e) == e then return true end end
    for _, e in ipairs(OFF_ENDS) do if low:sub(-#e) == e then return false end end
    return nil
end
T.ON = { 0.30, 0.85, 0.38 }
T.OFF = { 0.88, 0.30, 0.26 }

-- Bouton texte aux bouts arrondis. Fond sombre et texte doré ; ink = true : variante pour le papier du carnet
-- (fond ocre léger, texte brun). Sélectionné ou survolé : contour doré vif.
function T.Button(parent, label, width, onClick, ink)
    local b = CreateFrame("Button", nil, parent)
    b:SetSize(width or 90, ink and 20 or 22)
    local fill = slice3(b, "btn.tga", "BACKGROUND")
    local edge = slice3(b, "btnedge.tga", "BORDER")
    local selected, hover, state = false, false, T.SwitchState(label)
    local fs
    local function paint()
        local c = (selected or hover) and T.GOLD or T.GOLD_DARK
        if state ~= nil then c = state and T.ON or T.OFF end       -- oui / non : liseré vert ou rouge
        edge:SetColor(c[1], c[2], c[3], ink and 0.85 or 1)
        if fs and state ~= nil and not selected then
            local t = state and T.ON or T.OFF
            local k = hover and 1 or 0.85
            fs:SetTextColor(t[1] * k + 0.15, t[2] * k + 0.15, t[3] * k + 0.15)
        end
        if ink then
            fill:SetColor(0.80, 0.60, 0.26, (selected and 0.45) or (hover and 0.34) or 0.22)
        elseif selected then
            fill:SetColor(0.50, 0.31, 0.10, 0.97)
        elseif hover then
            fill:SetColor(0.36, 0.25, 0.12, 0.97)
        else
            fill:SetColor(0.21, 0.16, 0.12, 0.95)
        end
    end
    fs = b:CreateFontString(nil, "OVERLAY")
    fs:SetFont(T.BodyFont(), 11, ink and "" or "OUTLINE")
    fs:SetPoint("CENTER", 0, 0)
    fs:SetText(NS.Translate(label))
    if ink then fs:SetTextColor(T.INK[1], T.INK[2], T.INK[3]) else fs:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3]) end
    b.label = fs
    paint()
    b:SetScript("OnEnter", function() hover = true paint() end)
    b:SetScript("OnLeave", function() hover = false paint() end)
    b:SetScript("OnClick", function(self, button) if onClick then onClick(self, button) end end)
    function b:SetLabel(text)
        fs:SetText(NS.Translate(text))
        local was = state
        state = T.SwitchState(text)
        if was ~= nil and state == nil and not selected then
            if ink then fs:SetTextColor(T.INK[1], T.INK[2], T.INK[3]) else fs:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3]) end
        end
        paint()
    end
    function b:SetSelected(on)
        selected = on and true or false
        paint()
        if on then fs:SetTextColor(ink and 0.55 or 1, ink and 0.12 or 0.95, ink and 0.05 or 0.75)
        elseif ink then fs:SetTextColor(T.INK[1], T.INK[2], T.INK[3])
        else fs:SetTextColor(T.GOLD[1], T.GOLD[2], T.GOLD[3]) end
    end
    return b
end

-- Fenêtre redimensionnable : Ctrl + clic gauche sur un bord, puis glisser. scale = true : on agrandit l'ensemble
-- (pour les fenêtres dessinées d'une pièce, comme le livre du carnet). La taille est gardée pour le compte.
local EDGE = 10

local function edgeAt(f)
    if not (f.GetRect and GetCursorPosition) then return nil end
    local l, b, w, h = f:GetRect()
    if not (l and w) then return nil end
    local scale = f:GetEffectiveScale() or 1
    local x, y = GetCursorPosition()
    x, y = x / scale, y / scale
    local v = (b + h - y <= EDGE and "TOP") or (y - b <= EDGE and "BOTTOM") or ""
    local hside = (x - l <= EDGE and "LEFT") or (l + w - x <= EDGE and "RIGHT") or ""
    local point = v .. hside
    return point ~= "" and point or nil
end

function T.Resizable(f, opts)
    opts = opts or {}
    local key = opts.key or (f.GetName and f:GetName()) or "?"
    local settings = NS.AccountDB().settings
    settings.sizes = settings.sizes or {}
    local saved = settings.sizes[key]
    if opts.scale then
        if saved and saved.scale then f:SetScale(saved.scale) end
    else
        if f.SetResizable then f:SetResizable(true) end
        local minW, minH = opts.minW or 200, opts.minH or 120
        local maxW, maxH = opts.maxW or 1600, opts.maxH or 1200
        if f.SetResizeBounds then f:SetResizeBounds(minW, minH, maxW, maxH)
        elseif f.SetMinResize then f:SetMinResize(minW, minH) if f.SetMaxResize then f:SetMaxResize(maxW, maxH) end end
        if saved and saved.w then f:SetSize(saved.w, saved.h) end
    end
    local sizing
    local ticker = CreateFrame("Frame", nil, f)
    ticker:SetScript("OnUpdate", function()
        if not (sizing and sizing.scale) then return end
        local x = GetCursorPosition() / (UIParent:GetEffectiveScale() or 1)
        local dx = (x - sizing.x) * (sizing.edge:find("LEFT") and -1 or 1)
        local s = math.max(0.5, math.min(1.8, sizing.s * (1 + dx / sizing.w)))
        f:SetScale(s)
    end)
    f:HookScript("OnMouseDown", function(self, button)
        if button ~= "LeftButton" or not (IsControlKeyDown and IsControlKeyDown()) then return end
        local edge = edgeAt(self)
        if not edge then return end
        if opts.scale then
            local x = GetCursorPosition() / (UIParent:GetEffectiveScale() or 1)
            sizing = { scale = true, edge = edge, x = x, s = self:GetScale() or 1, w = (self:GetWidth() or 400) * (self:GetScale() or 1) }
        else
            sizing = { edge = edge }
            self:StartSizing(edge)
        end
    end)
    f:HookScript("OnMouseUp", function(self)
        if not sizing then return end
        local wasScale = sizing.scale
        sizing = nil
        self:StopMovingOrSizing()
        if wasScale then settings.sizes[key] = { scale = self:GetScale() }
        else settings.sizes[key] = { w = math.floor(self:GetWidth() + 0.5), h = math.floor(self:GetHeight() + 0.5) } end
        if opts.onResize then opts.onResize(self) end
    end)
    if opts.onResize then f:HookScript("OnSizeChanged", function(self) opts.onResize(self) end) end
    f.hermesResizable = true
end

-- Glisser pour déplacer, sauf avec Ctrl (Ctrl + clic sur le bord = redimensionner)
function T.DragStart(self)
    if IsControlKeyDown and IsControlKeyDown() then return end
    self:StartMoving()
end

-- Champ de saisie sur une ligne. ink = true : écrit à l'encre sur le papier.
function T.EditBox(parent, width, ink)
    local e = CreateFrame("EditBox", nil, parent)
    e:SetSize(width or 160, 20)
    e:SetAutoFocus(false)
    e:SetFont(T.BodyFont(), 12, "")
    e:SetTextInsets(6, 6, 2, 2)
    local bg = e:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    if ink then
        bg:SetColorTexture(0.45, 0.30, 0.12, 0.12)
        e:SetTextColor(T.INK[1], T.INK[2], T.INK[3])
    else
        bg:SetColorTexture(0, 0, 0, 0.5)
        e:SetTextColor(0.95, 0.92, 0.85)
    end
    local under = e:CreateTexture(nil, "BORDER")
    under:SetPoint("BOTTOMLEFT") under:SetPoint("BOTTOMRIGHT") under:SetHeight(1)
    under:SetColorTexture(T.GOLD_DARK[1], T.GOLD_DARK[2], T.GOLD_DARK[3], 0.9)
    e:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    e:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    return e
end

-- Fenêtre premium déplaçable : fond sombre, bordure dorée, titre Morpheus, croix rouge, Échap pour fermer.
function T.Window(name, width, height, title)
    local f = CreateFrame("Frame", name, UIParent)
    f:SetSize(width, height)
    f:SetPoint("CENTER")
    f:SetFrameStrata("HIGH")
    f:SetClampedToScreen(true)
    f:SetMovable(true)
    f:EnableMouse(true)
    f:RegisterForDrag("LeftButton")
    f:SetScript("OnDragStart", T.DragStart)
    f:SetScript("OnDragStop", f.StopMovingOrSizing)
    local bg = f:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetTexture(NS.media .. "panel.tga")
    bg:SetVertexColor(1, 1, 1, 0.96)
    T.Border(f, 0)
    f.title = T.Title(f, 17)
    f.title:SetPoint("TOP", 0, -10)
    f.title:SetText(NS.Translate(title or ""))
    f.close = T.CloseButton(f)
    f.close:SetPoint("TOPRIGHT", -6, -6)
    if name and UISpecialFrames then table.insert(UISpecialFrames, name) end
    f:Hide()
    return f
end

-- Montant en pièces : 12g 34s 56c avec les couleurs du jeu (or, argent, cuivre).
function T.Money(copper)
    copper = math.floor(tonumber(copper) or 0)
    local g, s, c = math.floor(copper / 10000), math.floor(copper / 100) % 100, copper % 100
    local parts = {}
    if g > 0 then parts[#parts + 1] = string.format("|cffffd700%d|rg", g) end
    if s > 0 or g > 0 then parts[#parts + 1] = string.format("|cffc7c7cf%d|rs", s) end
    parts[#parts + 1] = string.format("|cffeda55f%d|rc", c)
    return table.concat(parts, " ")
end

-- « il y a 3 h », « il y a 2 j »…
function T.Ago(t)
    if type(t) ~= "number" or type(time) ~= "function" then return "?" end
    local d = math.max(0, time() - t)
    if d < 90 then return NS.Translate("à l'instant") end
    if d < 5400 then return string.format(NS.Translate("il y a %d min"), math.floor(d / 60 + 0.5)) end
    if d < 129600 then return string.format(NS.Translate("il y a %d h"), math.floor(d / 3600 + 0.5)) end
    return string.format(NS.Translate("il y a %d j"), math.floor(d / 86400 + 0.5))
end

-- Message centré à l'écran (alerte du carnet, arrivée du GPS…) + ligne dans la discussion.
function T.Alert(text, sound)
    NS.Log(text)
    if RaidNotice_AddMessage and RaidWarningFrame and ChatTypeInfo and ChatTypeInfo["RAID_WARNING"] then
        pcall(RaidNotice_AddMessage, RaidWarningFrame, NS.Translate(text), ChatTypeInfo["RAID_WARNING"])
    elseif UIErrorsFrame then
        pcall(UIErrorsFrame.AddMessage, UIErrorsFrame, NS.Translate(text), 1, 0.82, 0.38)
    end
    if sound ~= false and type(PlaySound) == "function" and SOUNDKIT then
        pcall(PlaySound, SOUNDKIT.RAID_WARNING or SOUNDKIT.READY_CHECK or 8959)
    end
end
