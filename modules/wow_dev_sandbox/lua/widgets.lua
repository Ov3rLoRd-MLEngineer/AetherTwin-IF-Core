-- WowDevSandbox : fenêtres de l'interface du jeu (CreateFrame et ses objets), mise en page par ancres,
-- événements, minuteries et commandes. Écrit pour le bac à sable d'AetherTwin : seul ce que nos addons utilisent
-- est fidèle ; une méthode inconnue ne plante pas (elle ne fait rien) et est notée dans le rapport des API manquantes.
-- Coordonnées comme dans le jeu : origine en bas à gauche de l'écran, unités d'interface.

local WDS = WDS            -- fonctions Python (print, mesure du texte, horloge, rapport des manques)
local frames, byName, events, timers = {}, {}, {}, {}
local nextId, nextTimer = 0, 0
WDS_Frames, WDS_Events = frames, events

local function missing(kind, name) WDS.missing(kind, name) end

---------------------------------------------------------------------------
-- Classes d'objets
---------------------------------------------------------------------------
local Classes = {}
local function class(name, parent)
    local c = { __name = name, __parent = parent, methods = {} }
    if parent then setmetatable(c.methods, { __index = Classes[parent].methods }) end
    Classes[name] = c
    return c.methods
end

local function newObject(kind, name, parent)
    nextId = nextId + 1
    local cls = Classes[kind] or Classes.Frame
    local o = {
        _kind = kind, _id = nextId, _name = name, _parent = parent, _children = {}, _regions = {},
        _points = {}, _shown = true, _alpha = 1, _scale = 1, _scripts = {}, _hooks = {}, _strata = nil,
        _level = parent and ((parent._level or 0) + 1) or 0, _layer = "ARTWORK", _sub = 0,
    }
    setmetatable(o, { __index = function(t, k)
        local m = cls.methods[k]
        if m ~= nil then return m end
        if type(k) == "string" and k:match("^[A-Z]") then
            missing("méthode", kind .. ":" .. k)
            return function() return nil end
        end
        return nil
    end })
    if name then
        local resolved = name:gsub("%$parent", parent and parent._name or "")
        o._name = resolved
        _G[resolved] = o
        byName[resolved] = o
    end
    frames[#frames + 1] = o
    return o
end

---------------------------------------------------------------------------
-- Région (commun aux fenêtres, textures et textes)
---------------------------------------------------------------------------
local R = class("Region")
function R:GetName() return self._name end
function R:GetObjectType() return self._kind end
function R:IsObjectType(t) local c = Classes[self._kind]; while c do if c.__name == t then return true end; c = Classes[c.__parent or ""] end return false end
function R:GetParent() return self._parent end
function R:SetParent(p)
    if self._parent and self._parent._children then
        for i, c in ipairs(self._parent._children) do if c == self then table.remove(self._parent._children, i) break end end
    end
    self._parent = p
    if p and p._children then p._children[#p._children + 1] = self end
end
function R:IsForbidden() return false end
function R:SetPoint(point, rel, relPoint, x, y)
    point = string.upper(point or "CENTER")
    if type(rel) == "number" then rel, relPoint, x, y = nil, nil, rel, relPoint end
    if type(rel) == "string" then rel = _G[rel] end
    if type(relPoint) == "number" then x, y, relPoint = relPoint, x, nil end
    rel = rel or self._parent or UIParent
    relPoint = string.upper(relPoint or point)
    for i, p in ipairs(self._points) do if p[1] == point then table.remove(self._points, i) break end end
    self._points[#self._points + 1] = { point, rel, relPoint, x or 0, y or 0 }
end
function R:ClearAllPoints() self._points = {} end
function R:SetAllPoints(rel)
    rel = rel or self._parent or UIParent
    if type(rel) == "string" then rel = _G[rel] end
    self._points = { { "TOPLEFT", rel, "TOPLEFT", 0, 0 }, { "BOTTOMRIGHT", rel, "BOTTOMRIGHT", 0, 0 } }
end
function R:GetNumPoints() return #self._points end
function R:GetPoint(i)
    local p = self._points[i or 1]
    if not p then return nil end
    return p[1], p[2], p[3], p[4], p[5]
end
function R:SetSize(w, h) self._w, self._h = w, h or w end
function R:SetWidth(w) self._w = w end
function R:SetHeight(h) self._h = h end
function R:GetSize() return self:GetWidth(), self:GetHeight() end
function R:GetWidth() local _, _, w = WDS_Rect(self) return w or self._w or 0 end
function R:GetHeight() local _, _, _, h = WDS_Rect(self) return h or self._h or 0 end
function R:GetRect() return WDS_Rect(self) end
function R:GetLeft() local l = WDS_Rect(self) return l end
function R:GetBottom() local _, b = WDS_Rect(self) return b end
function R:GetRight() local l, _, w = WDS_Rect(self) return l and l + w end
function R:GetTop() local _, b, _, h = WDS_Rect(self) return b and b + h end
function R:GetCenter() local l, b, w, h = WDS_Rect(self) if not l then return nil end return l + w / 2, b + h / 2 end
function R:Show()
    if self._shown then return end
    self._shown = true
    if WDS_IsVisible(self) then WDS_RunScript(self, "OnShow") end
end
function R:Hide()
    if not self._shown then return end
    local was = WDS_IsVisible(self)
    self._shown = false
    if was then WDS_RunScript(self, "OnHide") end
end
function R:SetShown(on) if on then self:Show() else self:Hide() end end
function R:IsShown() return self._shown end
function R:IsVisible() return WDS_IsVisible(self) end
function R:SetAlpha(a) self._alpha = a or 1 end
function R:GetAlpha() return self._alpha end
function R:SetScale(s) self._scale = s or 1 end
function R:GetScale() return self._scale end
function R:GetEffectiveScale() local s, f = 1, self while f do s = s * (f._scale or 1) f = f._parent end return s end
function R:SetDrawLayer(layer, sub) self._layer, self._sub = layer or self._layer, sub or 0 end
function R:GetDrawLayer() return self._layer, self._sub end
function R:SetIgnoreParentAlpha() end
function R:SetIgnoreParentScale() end
function R:IsMouseOver() return WDS.mouseOver(self._id) end
function R:SetVertexColor(r, g, b, a) self._vc = { r or 1, g or 1, b or 1, a or 1 } end
function R:GetVertexColor() local c = self._vc or { 1, 1, 1, 1 } return c[1], c[2], c[3], c[4] end

---------------------------------------------------------------------------
-- Texture, ligne, texte
---------------------------------------------------------------------------
local T = class("Texture", "Region")
function T:SetTexture(path, wrapH, wrapV) self._tex, self._color, self._atlas = path, nil, nil return true end
function T:GetTexture() return self._tex end
function T:SetColorTexture(r, g, b, a) self._color, self._tex = { r or 1, g or 1, b or 1, a or 1 }, nil end
function T:SetAtlas(name) self._atlas = name self._tex = nil return true end
function T:GetAtlas() return self._atlas end
function T:SetTexCoord(...) self._coord = { ... } end
function T:SetDesaturated(on) self._desat = on and true or false end
function T:SetBlendMode(m) self._blend = m end
function T:SetRotation(r) self._rot = r end
function T:SetGradient() end
function T:SetHorizTile() end
function T:SetVertTile() end
function T:SetMask() end
function T:AddMaskTexture() end
function T:SetSnapToPixelGrid() end
function T:SetTexelSnappingBias() end
class("MaskTexture", "Texture")
local L = class("Line", "Texture")
function L:SetStartPoint(point, rel, x, y) self._start = { string.upper(point or "CENTER"), rel or self._parent, x or 0, y or 0 } end
function L:SetEndPoint(point, rel, x, y) self._end = { string.upper(point or "CENTER"), rel or self._parent, x or 0, y or 0 } end
function L:SetThickness(t) self._thick = t end

local FS = class("FontString", "Region")
function FS:SetText(t) self._text = t ~= nil and tostring(t) or nil end
function FS:SetFormattedText(fmt, ...) self._text = string.format(fmt, ...) end
function FS:GetText() return self._text end
function FS:SetFont(path, size, flags) self._font = { path, size or 12, flags or "" } return true end
function FS:GetFont() local f = self._font or { "Fonts\\FRIZQT__.TTF", 12, "" } return f[1], f[2], f[3] end
function FS:SetFontObject(obj)
    if type(obj) == "string" then obj = _G[obj] end
    if type(obj) == "table" and obj._font then self._font = { obj._font[1], obj._font[2], obj._font[3] } end
    if type(obj) == "table" and obj._color then self._tc = { obj._color[1], obj._color[2], obj._color[3], 1 } end
end
function FS:GetFontObject() return nil end
function FS:SetTextColor(r, g, b, a) self._tc = { r or 1, g or 1, b or 1, a or 1 } end
function FS:GetTextColor() local c = self._tc or { 1, 0.82, 0, 1 } return c[1], c[2], c[3], c[4] end
function FS:SetJustifyH(j) self._jh = string.upper(j or "CENTER") end
function FS:SetJustifyV(j) self._jv = string.upper(j or "MIDDLE") end
function FS:GetJustifyH() return self._jh or "CENTER" end
function FS:SetWordWrap(on) self._wrap = on and true or false end
function FS:SetNonSpaceWrap() end
function FS:SetMaxLines(n) self._maxLines = n end
function FS:SetSpacing(s) self._spacing = s end
function FS:SetShadowColor() end
function FS:SetShadowOffset() end
function FS:SetIndentedWordWrap() end
function FS:GetStringWidth() local f = self._font or { nil, 12 } return WDS.measure(self._text or "", f[2], 0) end
function FS:GetUnboundedStringWidth() return self:GetStringWidth() end
function FS:GetStringHeight()
    local f = self._font or { nil, 12 }
    local w = self._w or (self._points[2] and select(3, WDS_Rect(self))) or 0
    return WDS.measure(self._text or "", f[2], w or 0, 1)
end
function FS:IsTruncated() return false end
function FS:GetNumLines() return 1 end

---------------------------------------------------------------------------
-- Fenêtre
---------------------------------------------------------------------------
local F = class("Frame", "Region")
function F:SetScript(name, fn) self._scripts[name] = fn self._hooks[name] = nil end
function F:GetScript(name) return self._scripts[name] end
function F:HookScript(name, fn) local h = self._hooks[name] or {} h[#h + 1] = fn self._hooks[name] = h end
function F:HasScript(name) return true end
function F:RegisterEvent(e)
    if type(e) ~= "string" then return false end
    events[e] = events[e] or {}
    events[e][self] = true
    return true
end
F.RegisterUnitEvent = F.RegisterEvent
function F:UnregisterEvent(e) if events[e] then events[e][self] = nil end end
function F:UnregisterAllEvents() for _, set in pairs(events) do set[self] = nil end end
function F:IsEventRegistered(e) return events[e] and events[e][self] and true or false end
function F:RegisterAllEvents() self._allEvents = true end
function F:SetFrameStrata(s) self._strata = s end
function F:GetFrameStrata() return self._strata or (self._parent and self._parent.GetFrameStrata and self._parent:GetFrameStrata()) or "MEDIUM" end
function F:SetFrameLevel(l) self._level = l end
function F:GetFrameLevel() return self._level or 0 end
function F:SetToplevel() end
function F:Raise() self._level = (self._level or 0) + 1 end
function F:Lower() end
function F:EnableMouse(on) self._mouse = on ~= false end
function F:IsMouseEnabled() return self._mouse and true or false end
function F:EnableMouseWheel(on) self._wheel = on ~= false end
function F:EnableKeyboard(on) self._keyboard = on ~= false end
function F:SetPropagateKeyboardInput() end
function F:SetMovable(on) self._movable = on end
function F:IsMovable() return self._movable end
function F:SetResizable(on) self._resizable = on end
function F:SetResizeBounds() end
function F:SetMinResize() end
function F:SetMaxResize() end
function F:SetClampedToScreen() end
function F:SetClampRectInsets() end
function F:RegisterForDrag(...) self._drag = { ... } end
function F:StartMoving() WDS.startMoving(self._id) end
function F:StartSizing() end
function F:StopMovingOrSizing() WDS.stopMoving(self._id) end
function F:SetUserPlaced() end
function F:IsUserPlaced() return false end
function F:SetHitRectInsets() end
function F:SetID(id) self._fid = id end
function F:GetID() return self._fid or 0 end
function F:SetAttribute(k, v) self._attr = self._attr or {} self._attr[k] = v end
function F:GetAttribute(k) return self._attr and self._attr[k] end
function F:GetChildren() return unpack(self._children) end
function F:GetNumChildren() return #self._children end
function F:GetRegions() return unpack(self._regions) end
function F:CreateTexture(name, layer, template, sub)
    local t = newObject("Texture", name, self)
    t._layer, t._sub = layer or "ARTWORK", sub or 0
    self._regions[#self._regions + 1] = t
    return t
end
function F:CreateMaskTexture(name) local t = self:CreateTexture(name, "ARTWORK") t._kind = "MaskTexture" t._mask = true return t end
function F:CreateLine(name, layer)
    local t = newObject("Line", name, self)
    t._layer = layer or "ARTWORK"
    self._regions[#self._regions + 1] = t
    return t
end
function F:CreateFontString(name, layer, template)
    local t = newObject("FontString", name, self)
    t._layer = layer or "ARTWORK"
    if template then t:SetFontObject(template) end
    self._regions[#self._regions + 1] = t
    return t
end
function F:CreateAnimationGroup()
    local g = { _anims = {} }
    function g:CreateAnimation() local a = {} setmetatable(a, { __index = function() return function() end end }) return a end
    function g:Play() end
    function g:Stop() end
    function g:IsPlaying() return false end
    function g:SetLooping() end
    function g:SetScript() end
    return g
end
-- fond et bordure (BackdropTemplate)
function F:SetBackdrop(b) self._backdrop = b end
function F:GetBackdrop() return self._backdrop end
function F:SetBackdropColor(r, g, b, a) self._bdColor = { r or 0, g or 0, b or 0, a or 1 } end
function F:SetBackdropBorderColor(r, g, b, a) self._bdBorder = { r or 1, g or 1, b or 1, a or 1 } end
function F:ApplyBackdrop() end

-- Bouton
local B = class("Button", "Frame")
local function buttonText(self)
    if not self._fs then
        self._fs = self:CreateFontString(nil, "OVERLAY", "GameFontNormal")
        self._fs:SetPoint("CENTER")
    end
    return self._fs
end
function B:SetText(t) buttonText(self):SetText(t) end
function B:GetText() return self._fs and self._fs:GetText() end
function B:SetFormattedText(...) buttonText(self):SetFormattedText(...) end
function B:GetFontString() return buttonText(self) end
function B:SetFontString(fs) self._fs = fs end
function B:SetNormalFontObject(o) buttonText(self):SetFontObject(o) end
function B:SetHighlightFontObject() end
function B:SetDisabledFontObject() end
local function buttonTex(self, key, tex, layer)
    if type(tex) == "table" then self[key] = tex return end
    local t = self[key]
    if not t then t = self:CreateTexture(nil, layer) t:SetAllPoints(self) self[key] = t end
    t:SetTexture(tex)
end
function B:SetNormalTexture(t) buttonTex(self, "_normal", t, "ARTWORK") end
function B:SetPushedTexture(t) buttonTex(self, "_pushed", t, "ARTWORK") if self._pushed then self._pushed._onlyPushed = true end end
function B:SetHighlightTexture(t) buttonTex(self, "_highlight", t, "HIGHLIGHT") if self._highlight then self._highlight._layer = "HIGHLIGHT" end end
function B:SetDisabledTexture(t) buttonTex(self, "_disabled", t, "ARTWORK") if self._disabled then self._disabled._onlyDisabled = true end end
function B:GetNormalTexture() return self._normal end
function B:GetPushedTexture() return self._pushed end
function B:GetHighlightTexture() return self._highlight end
function B:GetDisabledTexture() return self._disabled end
function B:Enable() self._disabledState = false end
function B:Disable() self._disabledState = true end
function B:SetEnabled(on) self._disabledState = not on end
function B:IsEnabled() return not self._disabledState end
function B:RegisterForClicks(...) self._clicks = { ... } end
function B:Click(button) WDS_Click(self, button or "LeftButton") end
function B:LockHighlight() end
function B:UnlockHighlight() end
function B:SetButtonState() end
function B:SetMotionScriptsWhileDisabled() end
local CB = class("CheckButton", "Button")
function CB:SetChecked(on) self._checked = on and true or false end
function CB:GetChecked() return self._checked or false end
function CB:SetCheckedTexture(t) buttonTex(self, "_checkedTex", t, "OVERLAY") end

-- Zone de saisie
local E = class("EditBox", "Frame")
function E:SetText(t) self._etext = tostring(t or "") WDS_RunScript(self, "OnTextChanged", false) end
function E:GetText() return self._etext or "" end
function E:Insert(t) self:SetText(self:GetText() .. tostring(t or "")) end
function E:GetNumber() return tonumber(self._etext) or 0 end
function E:SetNumber(n) self:SetText(tostring(n)) end
function E:SetFocus() WDS_Focus = self end
function E:ClearFocus() if WDS_Focus == self then WDS_Focus = nil end end
function E:HasFocus() return WDS_Focus == self end
function E:SetAutoFocus(on) self._autofocus = on end
function E:SetMultiLine(on) self._multi = on end
function E:IsMultiLine() return self._multi end
function E:SetMaxLetters(n) self._maxLetters = n end
function E:SetNumeric() end
function E:HighlightText() end
function E:SetCursorPosition() end
function E:GetCursorPosition() return #(self._etext or "") end
function E:SetTextInsets() end
function E:SetFont(...) FS.SetFont(self, ...) end
function E:SetFontObject(o) FS.SetFontObject(self, o) end
function E:SetTextColor(...) FS.SetTextColor(self, ...) end
function E:SetJustifyH(j) self._jh = j end
function E:SetSpacing() end
function E:AddHistoryLine() end
function E:SetHistoryLines() end
function E:SetCountInvisibleLetters() end

-- Défilement
local S = class("ScrollFrame", "Frame")
function S:SetScrollChild(c) self._scrollChild = c c:SetParent(self) end
function S:GetScrollChild() return self._scrollChild end
function S:SetVerticalScroll(v) self._vs = v or 0 end
function S:GetVerticalScroll() return self._vs or 0 end
function S:SetHorizontalScroll(v) self._hs = v or 0 end
function S:GetHorizontalScroll() return self._hs or 0 end
function S:GetVerticalScrollRange()
    local c = self._scrollChild
    if not c then return 0 end
    return math.max(0, (c._h or 0) - self:GetHeight())
end
function S:GetHorizontalScrollRange() return 0 end
function S:UpdateScrollChildRect() end

local SL = class("Slider", "Frame")
function SL:SetMinMaxValues(a, b) self._min, self._max = a, b end
function SL:GetMinMaxValues() return self._min or 0, self._max or 0 end
function SL:SetValue(v) local old = self._value self._value = v if old ~= v then WDS_RunScript(self, "OnValueChanged", v, true) end end
function SL:GetValue() return self._value or 0 end
function SL:SetValueStep(s) self._step = s end
function SL:SetObeyStepOnDrag() end
function SL:SetOrientation() end
function SL:SetThumbTexture(t) buttonTex(self, "_thumb", t, "OVERLAY") end
function SL:GetThumbTexture() return self._thumb end
function SL:SetStepsPerPage() end
local SB = class("StatusBar", "Frame")
function SB:SetMinMaxValues(a, b) self._min, self._max = a, b end
function SB:GetMinMaxValues() return self._min or 0, self._max or 1 end
function SB:SetValue(v) self._value = v end
function SB:GetValue() return self._value or 0 end
function SB:SetStatusBarTexture(t) buttonTex(self, "_bar", t, "ARTWORK") self._bar._statusbar = self end
function SB:GetStatusBarTexture() if not self._bar then self:SetStatusBarTexture("Interface\\Buttons\\WHITE8X8") end return self._bar end
function SB:SetStatusBarColor(r, g, b, a) self:GetStatusBarTexture():SetVertexColor(r, g, b, a) end
function SB:SetOrientation() end
function SB:SetReverseFill() end
function SB:SetFillStyle() end
class("Cooldown", "Frame").SetCooldown = function() end
class("Model", "Frame")
class("PlayerModel", "Model")
class("DressUpModel", "PlayerModel")
class("ModelScene", "Frame")
class("ColorSelect", "Frame")
class("SimpleHTML", "Frame")
class("MessageFrame", "Frame")
class("Minimap", "Frame")

-- Messages (cadre de discussion)
local M = class("ScrollingMessageFrame", "Frame")
function M:AddMessage(text, r, g, b) WDS.chat(tostring(text or ""), r or 1, g or 1, b or 1, self._name or "") end
function M:Clear() end
function M:SetMaxLines() end
function M:SetFading() end
function M:SetInsertMode() end
function M:ScrollToBottom() end
function M:GetNumMessages() return 0 end

-- Infobulle
local G = class("GameTooltip", "Frame")
function G:SetOwner(owner, anchor) self._owner, self._anchor, self._lines = owner, anchor, {} end
function G:GetOwner() return self._owner end
function G:ClearLines() self._lines = {} end
function G:AddLine(t, r, g, b, wrap) self._lines = self._lines or {} self._lines[#self._lines + 1] = { tostring(t or ""), r or 1, g or 0.82, b or 0, "" } end
function G:AddDoubleLine(l, rt, r, g, b, r2, g2, b2) self._lines = self._lines or {} self._lines[#self._lines + 1] = { tostring(l or ""), r or 1, g or 0.82, b or 0, tostring(rt or "") } end
function G:SetText(t, r, g, b) self._lines = { { tostring(t or ""), r or 1, g or 1, b or 1, "" } } end
function G:NumLines() return #(self._lines or {}) end
function G:SetMinimumWidth() end
function G:SetPadding() end
function G:SetHyperlink(link) self:AddLine(link) WDS_RunScript(self, "OnTooltipSetItem") end
function G:SetItemByID(id) self._item = id self:AddLine(WDS_ItemName(id) or ("Objet " .. tostring(id))) WDS_RunScript(self, "OnTooltipSetItem") end
function G:SetSpellByID(id) self:AddLine("Sort " .. tostring(id)) end
function G:SetInventoryItem(unit, slot) local id = GetInventoryItemID(unit, slot) if id then self:SetItemByID(id) end end
function G:SetBagItem() end
function G:SetUnit(unit) self:AddLine(UnitName(unit) or unit) end
function G:GetItem() if self._item then return WDS_ItemName(self._item), "item:" .. self._item end end
function G:GetUnit() return nil end
function G:GetSpell() return nil end
function G:FadeOut() self:Hide() end
function G:IsOwned(f) return self._owner == f end
function G:AppendText() end

---------------------------------------------------------------------------
-- CreateFrame et modèles (templates)
---------------------------------------------------------------------------
local TEMPLATES = {}
TEMPLATES.UIPanelButtonTemplate = function(f)
    f:SetNormalTexture("Interface\\Buttons\\UI-Panel-Button-Up")
    f:SetHighlightTexture("Interface\\Buttons\\UI-Panel-Button-Highlight")
    f.Text = f:GetFontString()
end
TEMPLATES.UIPanelCloseButton = function(f) f:SetSize(24, 24) f:SetNormalTexture("Interface\\Buttons\\UI-Panel-MinimizeButton-Up") f:SetScript("OnClick", function(self) if self._parent then self._parent:Hide() end end) end
TEMPLATES.UICheckButtonTemplate = function(f)
    f:SetSize(26, 26)
    f:SetNormalTexture("Interface\\Buttons\\UI-CheckBox-Up")
    f:SetCheckedTexture("Interface\\Buttons\\UI-CheckBox-Check")
    f.Text = f:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    f.Text:SetPoint("LEFT", f, "RIGHT", 2, 0)
    f.text = f.Text
end
TEMPLATES.InputBoxTemplate = function(f) f:SetBackdropColor(0, 0, 0, 0.6) f._inputBox = true end
TEMPLATES.BackdropTemplate = function(f) end
TEMPLATES.GameTooltipTemplate = function(f) end
TEMPLATES.UIPanelScrollFrameTemplate = function(f)
    f.ScrollBar = CreateFrame("Slider", nil, f)
    f.ScrollBar:SetPoint("TOPLEFT", f, "TOPRIGHT", 4, -16)
    f.ScrollBar:SetPoint("BOTTOMLEFT", f, "BOTTOMRIGHT", 4, 16)
    f.ScrollBar:SetWidth(16)
end
TEMPLATES.SecureActionButtonTemplate = function(f) end
TEMPLATES.SecureHandlerStateTemplate = function(f) end

function CreateFrame(kind, name, parent, template, id)
    kind = kind or "Frame"
    if type(parent) == "string" then parent = _G[parent] end
    if not Classes[kind] then missing("type de fenêtre", kind) end
    local f = newObject(Classes[kind] and kind or "Frame", name, parent or nil)
    if parent then parent._children[#parent._children + 1] = f end
    if kind == "Button" or kind == "CheckButton" then f._mouse = true end
    if id then f:SetID(id) end
    if type(template) == "string" then
        for t in template:gmatch("[^,%s]+") do
            if TEMPLATES[t] then TEMPLATES[t](f) else missing("modèle", t) end
        end
    end
    return f
end

---------------------------------------------------------------------------
-- Mise en page (ancres -> rectangle à l'écran)
---------------------------------------------------------------------------
local H = { TOPLEFT = 0, LEFT = 0, BOTTOMLEFT = 0, TOP = 0.5, CENTER = 0.5, BOTTOM = 0.5, TOPRIGHT = 1, RIGHT = 1, BOTTOMRIGHT = 1 }
local V = { TOPLEFT = 1, TOP = 1, TOPRIGHT = 1, LEFT = 0.5, CENTER = 0.5, RIGHT = 0.5, BOTTOMLEFT = 0, BOTTOM = 0, BOTTOMRIGHT = 0 }
local cache, computing = {}, {}
function WDS_ResetLayout() cache = {} end

local function fontSize(f) return (f._font and f._font[2]) or 12 end

function WDS_Rect(f)
    if f == UIParent or f == WorldFrame then return 0, 0, WDS_W, WDS_H end
    local c = cache[f]
    if c then return c[1], c[2], c[3], c[4] end
    if computing[f] then return nil end
    computing[f] = true
    local left, right, cx, top, bottom, cy
    for _, p in ipairs(f._points) do
        local point, rel, relPoint, x, y = p[1], p[2], p[3], p[4], p[5]
        local rl, rb, rw, rh = WDS_Rect(rel or UIParent)
        if rl then
            local s = 1 / ((f._scale or 1))
            local ax = rl + rw * (H[relPoint] or 0.5) + x
            local ay = rb + rh * (V[relPoint] or 0.5) + y
            local h, v = H[point] or 0.5, V[point] or 0.5
            if h == 0 then left = ax elseif h == 1 then right = ax else cx = ax end
            if v == 0 then bottom = ay elseif v == 1 then top = ay else cy = ay end
        end
    end
    computing[f] = nil
    local w, h = f._w, f._h
    if f._kind == "FontString" then
        local size = fontSize(f)
        if not w or w == 0 then
            if not (left and right) then w = WDS.measure(f._text or "", size, 0) end
        end
        if not h or h == 0 then
            local width = (left and right) and (right - left) or w or 0
            h = (top and bottom) and (top - bottom) or WDS.measure(f._text or "", size, (f._wrap ~= false and f._w) and width or 0, 1)
        end
    end
    local l, b
    if left and right then w = right - left l = left
    elseif left then l = left
    elseif right then l = right - (w or 0)
    elseif cx then l = cx - (w or 0) / 2 end
    if top and bottom then h = top - bottom b = bottom
    elseif bottom then b = bottom
    elseif top then b = top - (h or 0)
    elseif cy then b = cy - (h or 0) / 2 end
    if not l or not b then return nil end
    w, h = w or 0, h or 0
    cache[f] = { l, b, w, h }
    return l, b, w, h
end

function WDS_IsVisible(f)
    while f do
        if not f._shown then return false end
        if f == UIParent then return true end
        f = f._parent
    end
    return true
end

---------------------------------------------------------------------------
-- Scripts, événements, clics
---------------------------------------------------------------------------
function WDS_RunScript(f, name, ...)
    local fn = f._scripts and f._scripts[name]
    if fn then
        local ok, err = pcall(fn, f, ...)
        if not ok then WDS.error(name, tostring(err)) end
    end
    local hooks = f._hooks and f._hooks[name]
    if hooks then
        for _, h in ipairs(hooks) do
            local ok, err = pcall(h, f, ...)
            if not ok then WDS.error(name, tostring(err)) end
        end
    end
end

function WDS_FireEvent(event, ...)
    WDS.event(event)
    local set = events[event]
    local list = {}
    if set then for f in pairs(set) do list[#list + 1] = f end end
    for _, f in ipairs(frames) do if f._allEvents then list[#list + 1] = f end end
    table.sort(list, function(a, b) return a._id < b._id end)
    for _, f in ipairs(list) do WDS_RunScript(f, "OnEvent", event, ...) end
    return #list
end

function WDS_Click(f, button)
    if f._disabledState then return end
    if f._kind == "CheckButton" then f._checked = not f._checked end
    WDS_RunScript(f, "PreClick", button or "LeftButton", false)
    WDS_RunScript(f, "OnClick", button or "LeftButton", false)
    WDS_RunScript(f, "PostClick", button or "LeftButton", false)
end

function WDS_ById(id) for _, f in ipairs(frames) do if f._id == id then return f end end end

---------------------------------------------------------------------------
-- Minuteries (C_Timer) et OnUpdate : avancées par WDS_Tick(maintenant)
---------------------------------------------------------------------------
WDS_Now = 0
local function addTimer(delay, fn, iterations)
    nextTimer = nextTimer + 1
    local t = { id = nextTimer, at = WDS_Now + math.max(0, delay or 0), delay = math.max(0.01, delay or 0), fn = fn,
                left = iterations, cancelled = false }
    function t:Cancel() self.cancelled = true end
    function t:IsCancelled() return self.cancelled end
    timers[#timers + 1] = t
    return t
end
C_Timer = {}
function C_Timer.After(d, fn) addTimer(d, fn, 1) end
function C_Timer.NewTimer(d, fn) return addTimer(d, fn, 1) end
function C_Timer.NewTicker(d, fn, n) return addTimer(d, fn, n) end

function WDS_Tick(now, elapsed)
    WDS_Now = now
    local due = {}
    for i = #timers, 1, -1 do
        local t = timers[i]
        if t.cancelled then table.remove(timers, i)
        elseif t.at <= now then due[#due + 1] = t end
    end
    table.sort(due, function(a, b) return a.id < b.id end)
    for _, t in ipairs(due) do
        if not t.cancelled then
            local ok, err = pcall(t.fn, t)
            if not ok then WDS.error("C_Timer", tostring(err)) end
            if t.left then t.left = t.left - 1 end
            if t.left and t.left <= 0 then t.cancelled = true else t.at = now + t.delay end
        end
    end
    for _, f in ipairs(frames) do
        if f._scripts.OnUpdate or f._hooks.OnUpdate then
            if WDS_IsVisible(f) then WDS_RunScript(f, "OnUpdate", elapsed or 0) end
        end
    end
end

---------------------------------------------------------------------------
-- Liste de dessin : ce que la fenêtre du bac à sable affiche
---------------------------------------------------------------------------
local STRATA = { WORLD = 0, BACKGROUND = 1, LOW = 2, MEDIUM = 3, HIGH = 4, DIALOG = 5, FULLSCREEN = 6,
                 FULLSCREEN_DIALOG = 7, TOOLTIP = 8 }
local LAYERS = { BACKGROUND = 1, BORDER = 2, ARTWORK = 3, OVERLAY = 4, HIGHLIGHT = 5 }

local function alphaOf(f) local a, x = 1, f while x do a = a * (x._alpha or 1) x = x._parent end return a end

local function frameKey(f)
    local strata = f.GetFrameStrata and f:GetFrameStrata() or "MEDIUM"
    return (STRATA[strata] or 3) * 100000 + (f._level or 0)
end

function WDS_DrawList(hover)
    WDS_ResetLayout()
    local out, order = {}, {}
    local function visit(f)
        if not f._shown then return end
        if f._kind ~= "Texture" and f._kind ~= "FontString" and f._kind ~= "Line" and f._kind ~= "MaskTexture" then
            order[#order + 1] = f
            for _, c in ipairs(f._children) do visit(c) end
            if f._scrollChild then f._scrollChild._scrolledBy = f end
        end
    end
    visit(UIParent)
    for i, f in ipairs(order) do f._order = i end
    table.sort(order, function(a, b)
        local ka, kb = frameKey(a), frameKey(b)
        if ka ~= kb then return ka < kb end
        return a._order < b._order
    end)
    for _, f in ipairs(order) do
        local l, b, w, h = WDS_Rect(f)
        if l and w > 0 and h > 0 then
            local clip = nil
            local p = f
            while p do
                if p._scrolledBy then
                    local sl, sb, sw, sh = WDS_Rect(p._scrolledBy)
                    if sl then clip = { sl, sb, sw, sh } end
                    break
                end
                p = p._parent
            end
            local a = alphaOf(f)
            if f._backdrop or f._bdColor then
                out[#out + 1] = { kind = "backdrop", x = l, y = b, w = w, h = h, color = f._bdColor, border = f._bdBorder,
                                  edge = f._backdrop and f._backdrop.edgeFile, bg = f._backdrop and f._backdrop.bgFile,
                                  alpha = a, clip = clip }
            end
            local regions = {}
            for _, r in ipairs(f._regions) do if r._shown then regions[#regions + 1] = r end end
            table.sort(regions, function(x, y)
                local lx, ly = LAYERS[x._layer] or 3, LAYERS[y._layer] or 3
                if lx ~= ly then return lx < ly end
                if (x._sub or 0) ~= (y._sub or 0) then return (x._sub or 0) < (y._sub or 0) end
                return x._id < y._id
            end)
            for _, r in ipairs(regions) do
                local skip = (r._layer == "HIGHLIGHT" and hover ~= f._id) or r._onlyPushed or r._onlyDisabled and not f._disabledState
                    or r._mask
                if not skip then
                    local rl, rb, rw, rh = WDS_Rect(r)
                    if r._kind == "Line" and r._start and r._end then
                        local function pos(pt)
                            local x0, y0, x1, y1 = WDS_Rect(pt[2] or f)
                            if not x0 then return nil end
                            return x0 + x1 * (H[pt[1]] or 0.5) + pt[3], y0 + y1 * (V[pt[1]] or 0.5) + pt[4]
                        end
                        local ax, ay = pos(r._start)
                        local bx, by = pos(r._end)
                        if ax and bx then
                            out[#out + 1] = { kind = "line", x = ax, y = ay, x2 = bx, y2 = by, thick = r._thick or 1,
                                              color = r._color or r._vc, alpha = a * (r._alpha or 1), clip = clip }
                        end
                    elseif rl and rw > 0 and rh > 0 then
                        if r._kind == "FontString" then
                            if r._text and r._text ~= "" then
                                out[#out + 1] = { kind = "text", x = rl, y = rb, w = rw, h = rh, text = r._text,
                                                  size = fontSize(r), font = r._font and r._font[1], flags = r._font and r._font[3],
                                                  color = r._tc, jh = r._jh or "CENTER", jv = r._jv or "MIDDLE",
                                                  alpha = a * (r._alpha or 1), clip = clip }
                            end
                        else
                            local fill = r._statusbar
                            local rw2 = rw
                            if fill then
                                local mn, mx = fill:GetMinMaxValues()
                                local v = fill:GetValue()
                                rw2 = (mx > mn) and rw * math.max(0, math.min(1, (v - mn) / (mx - mn))) or 0
                            end
                            if rw2 > 0 then
                                out[#out + 1] = { kind = "texture", x = rl, y = rb, w = rw2, h = rh, tex = r._tex, atlas = r._atlas,
                                                  color = r._color, vc = r._vc, coord = r._coord, desat = r._desat,
                                                  alpha = a * (r._alpha or 1), rot = r._rot, clip = clip }
                            end
                        end
                    end
                end
            end
            if f._kind == "EditBox" then
                out[#out + 1] = { kind = "edit", x = l, y = b, w = w, h = h, text = f._etext or "", focus = WDS_Focus == f,
                                  size = fontSize(f), color = f._tc, alpha = a, clip = clip, id = f._id }
            end
            if f._kind == "GameTooltip" and f._lines and #f._lines > 0 then
                out[#out + 1] = { kind = "tooltip", lines = f._lines, owner = f._owner and f._owner._id }
            end
            local interactive = f._mouse or f._kind == "EditBox" or f._scripts.OnClick or f._scripts.OnEnter
                or f._scripts.OnMouseDown or f._scripts.OnMouseUp or f._wheel
            if interactive then
                out[#out + 1] = { kind = "hit", x = l, y = b, w = w, h = h, id = f._id, clip = clip }
            end
        end
    end
    return out
end

---------------------------------------------------------------------------
-- Commandes de discussion (/ha, /aq…) et commandes du jeu (/reload, /run, /dump)
---------------------------------------------------------------------------
SlashCmdList = {}
hash_SlashCmdList = {}

function WDS_SlashCommand(text)
    local cmd, rest = text:match("^(/%S+)%s*(.*)$")
    if not cmd then return false end
    local lower = cmd:lower()
    if lower == "/reload" or lower == "/rl" then WDS.reload() return true end
    if lower == "/run" or lower == "/script" then
        local fn, err = loadstring(rest)
        if not fn then WDS.error("/run", err) return true end
        local ok, e = pcall(fn)
        if not ok then WDS.error("/run", tostring(e)) end
        return true
    end
    if lower == "/dump" then
        local fn = loadstring("return " .. rest)
        local ok, v = pcall(fn or function() end)
        WDS.chat("Dump : " .. rest .. " = " .. tostring(v), 1, 1, 0.4, "dump")
        return true
    end
    for key, fn in pairs(SlashCmdList) do
        local i = 1
        while true do
            local alias = _G["SLASH_" .. key .. i]
            if not alias then break end
            if alias:lower() == lower then
                local ok, err = pcall(fn, rest, DEFAULT_CHAT_FRAME)
                if not ok then WDS.error(cmd, tostring(err)) end
                return true
            end
            i = i + 1
        end
    end
    WDS.chat("Commande inconnue : " .. cmd .. " (tapez /help).", 1, 0.3, 0.3, "system")
    return true
end
