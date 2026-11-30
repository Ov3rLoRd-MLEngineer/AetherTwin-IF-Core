-- Rules.lua : vos alertes à vous, écrites dans WoW Assistant (onglet Orihime) et installées en petit addon
-- « Orihime_Regles », qui appelle OrihimeNS.LoadRules({ rules = {…}, timers = {…} }).
--
-- Une règle :
--   { id = "ombre", label = "Trait de l'ombre", kind = "incantation", spell = "Trait de l'ombre",
--     texte = "Interromps le trait !", danger = true }
--   kind = "incantation" : une cible hostile commence ce sort (nom ou identifiant lu dans vos journaux)
--          "aura"        : vous recevez cet effet (aura = nom)
--          "pv"          : l'unité (player, target, focus) passe sous seuil %
-- Les propositions d'Hermes passent par vous dans WoW Assistant : rien n'arrive ici sans votre validation.
local O = OrihimeNS
if not O then return end
local NS = O.NS
local R = {}
O.Rules = R
R.rules, R.timers = {}, {}
local plain, try = NS.Plain, NS.try

local KINDS = { incantation = true, aura = true, pv = true }

function O.LoadRules(data)
    if type(data) ~= "table" then return 0 end
    wipe(R.rules)
    for _, r in ipairs(data.rules or {}) do
        if type(r) == "table" and KINDS[r.kind] and (r.spell or r.aura or r.seuil) then
            R.rules[#R.rules + 1] = r
        end
    end
    R.timers = type(data.timers) == "table" and data.timers or {}
    R.source = data.source
    return #R.rules
end

function R.Describe()
    local n = 0
    for _ in pairs(R.timers) do n = n + 1 end
    if #R.rules == 0 and n == 0 then return "aucune (WoW Assistant, onglet Orihime)" end
    return string.format("%d alertes, timers de %d boss", #R.rules, n)
end

local function matches(r, name, id)
    if r.spell == nil then return false end
    if type(r.spell) == "number" then return id ~= nil and r.spell == id end
    return name ~= nil and tostring(r.spell):lower() == tostring(name):lower()
end

-- Un sort marqué « danger » rend urgente une interruption ratée (Hermes le dit tout de suite)
function R.Dangerous(name, id)
    for _, r in ipairs(R.rules) do
        if r.kind == "incantation" and r.danger and matches(r, name, id) then return true end
    end
    return false
end

local function fire(r, extra)
    local info = { text = r.texte or r.label or r.id, texte = r.texte, sort = r.spell, key = "regle:" .. tostring(r.id),
                   urgent = r.danger and true or nil, voice = r.voix, cooldown = r.delai }
    for k, v in pairs(extra or {}) do info[k] = v end
    O.Emit("regle", info)
end

function R.OnCast(unit, name, id)
    for _, r in ipairs(R.rules) do
        if r.kind == "incantation" and matches(r, name, id) then fire(r, { cible = unit, id = id }) end
    end
end

local function hasAura(unit, wanted)
    wanted = tostring(wanted):lower()
    for _, filter in ipairs({ "HELPFUL", "HARMFUL" }) do
        for i = 1, 40 do
            local name
            if C_UnitAuras and C_UnitAuras.GetAuraDataByIndex then
                local a = try(C_UnitAuras.GetAuraDataByIndex, unit, i, filter)
                if type(a) ~= "table" then break end
                name = plain(a.name)
            else
                name = try(UnitAura, unit, i, filter)
                if name == nil then break end
                name = plain(name)
            end
            if name and name:lower() == wanted then return true end
        end
    end
    return false
end
R.HasAura = hasAura

R.active = {}
function R.OnAura(unit)
    if unit ~= "player" then return end
    for _, r in ipairs(R.rules) do
        if r.kind == "aura" and r.aura then
            local on = hasAura("player", r.aura)
            if on and not R.active[r.id] then fire(r) end
            R.active[r.id] = on or nil
        end
    end
end

R.below = {}
function R.OnHealth(unit)
    for _, r in ipairs(R.rules) do
        if r.kind == "pv" and (r.unit or "player") == unit and r.seuil then
            local p = O.Alerts and O.Alerts.Pct(try(UnitHealth, unit), try(UnitHealthMax, unit))
            if p and p < r.seuil and not R.below[r.id] then
                R.below[r.id] = true
                fire(r, { pv = string.format("%d", p), unite = unit })
            elseif p and p >= r.seuil + 5 then
                R.below[r.id] = nil
            end
        end
    end
end

O.commands.regles = function()
    if #R.rules == 0 then
        O.Log("Aucune alerte à vous : WoW Assistant, onglet Orihime, puis /reload ou relancer le jeu.")
        return
    end
    for i, r in ipairs(R.rules) do
        O.Log(string.format("%d. %s — %s%s", i, r.label or r.id, r.kind, r.danger and " (danger)" or ""))
    end
end
O.commands["règles"] = O.commands.regles
