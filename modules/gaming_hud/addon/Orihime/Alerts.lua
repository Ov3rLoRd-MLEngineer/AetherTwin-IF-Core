-- Alerts.lua : les alertes intégrées d'Orihime. Chacune vérifie que l'API existe et ignore les valeurs secrètes.
--
--   interruption      la cible (ou le focus) incante un sort interruptible ; dit si votre interruption est prête
--   pv_bas            vos PV passent sous le seuil (35 % par défaut)
--   ressource_basse   votre mana passe sous le seuil (20 %), seulement pour les classes à mana
--   proc              un sort s'illumine (proc) dans vos barres
--   aggro             vous prenez l'aggro en groupe sans être tank
--   dissipation       un membre du groupe porte un effet que vous savez dissiper
--   allie_mort        un membre du groupe meurt
-- Aucun identifiant de sort n'est écrit ici : le sort d'interruption est choisi par vous dans votre grimoire.
local O = OrihimeNS
if not O then return end
local NS = O.NS
local A = {}
O.Alerts = A
local plain, try, tryAll = NS.Plain, NS.try, NS.tryAll

---------------------------------------------------------------------------
-- Sorts : nom, description, temps de recharge (API récente C_Spell, sinon l'ancienne)
---------------------------------------------------------------------------
local function spellName(id)
    if C_Spell and C_Spell.GetSpellName then return plain(try(C_Spell.GetSpellName, id)) end
    return plain(try(GetSpellInfo, id))
end
A.SpellName = spellName

local function spellDescription(id)
    if C_Spell and C_Spell.GetSpellDescription then return plain(try(C_Spell.GetSpellDescription, id)) end
    return plain(try(GetSpellDescription, id))
end

-- Prêt : vrai, faux, ou nil si le jeu ne le dit pas (valeur secrète)
function A.SpellReady(id)
    if not id then return nil end
    local start, duration
    if C_Spell and C_Spell.GetSpellCooldown then
        local info = try(C_Spell.GetSpellCooldown, id)
        if type(info) == "table" then start, duration = plain(info.startTime), plain(info.duration) end
    else
        start, duration = try(GetSpellCooldown, id)
        start, duration = plain(start), plain(duration)
    end
    if start == nil or duration == nil then return nil end
    if start == 0 or duration <= 1.5 then return true end
    return GetTime() >= start + duration
end

-- Sorts du grimoire dont la description parle d'interrompre (aucune liste d'identifiants écrite à la main)
function A.InterruptCandidates()
    local out, seen = {}, {}
    local function consider(id)
        if not id or seen[id] then return end
        seen[id] = true
        local desc = spellDescription(id)
        if type(desc) == "string" and (desc:find("nterromp") or desc:find("nterrupt")) then
            out[#out + 1] = { id = id, name = spellName(id) or tostring(id) }
        end
    end
    if C_SpellBook and C_SpellBook.GetNumSpellBookSkillLines and C_SpellBook.GetSpellBookItemInfo then
        local bank = (Enum and Enum.SpellBookSpellBank and Enum.SpellBookSpellBank.Player) or 0
        for line = 1, (try(C_SpellBook.GetNumSpellBookSkillLines) or 0) do
            local info = try(C_SpellBook.GetSpellBookSkillLineInfo, line)
            if type(info) == "table" and not info.shouldHide then
                for slot = info.itemIndexOffset + 1, info.itemIndexOffset + info.numSpellBookItems do
                    local item = try(C_SpellBook.GetSpellBookItemInfo, slot, bank)
                    if type(item) == "table" and item.spellID and not item.isPassive then consider(item.spellID) end
                end
            end
        end
    elseif type(GetNumSpellTabs) == "function" then
        for tab = 1, (try(GetNumSpellTabs) or 0) do
            local _, _, offset, count = try(GetSpellTabInfo, tab)
            for slot = (offset or 0) + 1, (offset or 0) + (count or 0) do
                local kind, id = try(GetSpellBookItemInfo, slot, BOOKTYPE_SPELL or "spell")
                if kind == "SPELL" then consider(id) end
            end
        end
    end
    table.sort(out, function(a, b) return tostring(a.name) < tostring(b.name) end)
    return out
end

O.commands.interruption = function(arg)
    local n = tonumber((arg or ""):match("^(%d+)"))
    local list = A.InterruptCandidates()
    local s = O.Settings()
    if n and list[n] then
        s.interrupt = { id = list[n].id, name = list[n].name }
        O.Log("Interruption surveillée : " .. list[n].name, "ok")
        return
    end
    if (arg or ""):lower():match("^off") then s.interrupt = nil O.Log("Plus de sort d'interruption surveillé.") return end
    if #list == 0 then
        O.Log("Aucun sort du grimoire ne dit « interrompt ». L'alerte prévient quand même des incantations.", "warn")
        return
    end
    for i, c in ipairs(list) do O.Log(string.format("%d. %s", i, c.name)) end
    O.Log("/ori interruption <n°> pour choisir (actuel : " .. (s.interrupt and s.interrupt.name or "aucun") .. ")")
end

---------------------------------------------------------------------------
-- Interruption : une incantation interruptible chez une cible hostile
---------------------------------------------------------------------------
local WATCH = { target = true, focus = true }
A.casting = {}

function A.OnCast(unit, channel)
    if not WATCH[unit] or not (UnitExists and UnitExists(unit)) then return end
    if UnitCanAttack and not try(UnitCanAttack, "player", unit) then return end
    local name, notInterruptible, spellId, _
    if channel then
        name, _, _, _, _, _, notInterruptible, spellId = tryAll(UnitChannelInfo, unit)
    else
        name, _, _, _, _, _, _, notInterruptible, spellId = tryAll(UnitCastingInfo, unit)
    end
    name, notInterruptible, spellId = plain(name), plain(notInterruptible), plain(spellId)
    if not name or notInterruptible ~= false then return end      -- inconnu (secret) ou non interruptible
    local s = O.Settings()
    local ready = s.interrupt and A.SpellReady(s.interrupt.id)
    local text = "Interromps : " .. name
    if s.interrupt and ready == false then text = name .. " — " .. s.interrupt.name .. " pas prêt" end
    A.casting[unit] = { name = name, id = spellId, channel = channel }
    O.Emit("interruption", { text = text, sort = name, id = spellId, cible = unit,
                             pret = (ready == true and 1) or (ready == false and 0) or nil, key = "int:" .. name })
    if O.Rules then O.Rules.OnCast(unit, name, spellId) end
end

-- L'incantation est allée au bout : interruption ratée
function A.OnCastSucceeded(unit, spellId)
    local c = A.casting[unit]
    if not c then return end
    if c.channel then return end                        -- une canalisation « réussit » dès son début
    A.casting[unit] = nil
    if c.id and spellId and plain(spellId) ~= c.id then return end
    if O.Bridge and O.Settings().alerts.interruption then
        O.Bridge.Write("interruption", { sort = c.name, id = c.id, cible = unit, rate = 1,
                                         urgent = (O.Rules and O.Rules.Dangerous(c.name, c.id)) and 1 or nil })
    end
end

function A.OnCastStopped(unit) A.casting[unit] = nil end

---------------------------------------------------------------------------
-- PV et ressource : une alerte en passant sous le seuil, de nouveau seulement après être remonté de 10 points
---------------------------------------------------------------------------
A.low = {}
local function pct(cur, max)
    cur, max = plain(cur), plain(max)
    if not cur or not max or max <= 0 then return nil end
    return cur * 100 / max
end
A.Pct = pct

function A.CheckHealth()
    local p = pct(try(UnitHealth, "player"), try(UnitHealthMax, "player"))
    local s = O.Settings()
    if not p or (UnitIsDeadOrGhost and try(UnitIsDeadOrGhost, "player")) then return end
    if p < s.pvBas and not A.low.hp then
        A.low.hp = true
        O.Emit("pv_bas", { text = string.format("PV bas : %d %%", p), pv = string.format("%d", p), urgent = true })
    elseif p >= s.pvBas + 10 then
        A.low.hp = nil
    end
end

function A.CheckPower()
    if (plain(try(UnitPowerType, "player")) or -1) ~= 0 then return end          -- 0 : mana
    local p = pct(try(UnitPower, "player", 0), try(UnitPowerMax, "player", 0))
    local s = O.Settings()
    if not p then return end
    if p < s.ressourceBasse and not A.low.power then
        A.low.power = true
        O.Emit("ressource_basse", { text = string.format("Mana basse : %d %%", p), pv = string.format("%d", p) })
    elseif p >= s.ressourceBasse + 10 then
        A.low.power = nil
    end
end

---------------------------------------------------------------------------
-- Proc, aggro
---------------------------------------------------------------------------
function A.OnProc(spellId)
    local name = spellName(plain(spellId))
    if not name then return end
    O.Emit("proc", { text = "Proc : " .. name, sort = name, id = plain(spellId), key = "proc:" .. name, cooldown = 2 })
end

local function myRole()
    local role = plain(try(UnitGroupRolesAssigned, "player"))
    if (not role or role == "NONE") and type(GetSpecialization) == "function" and type(GetSpecializationRole) == "function" then
        local spec = try(GetSpecialization)
        role = spec and plain(try(GetSpecializationRole, spec)) or role
    end
    return role or "NONE"
end
A.Role = myRole

function A.CheckThreat()
    if not (IsInGroup and IsInGroup()) or myRole() == "TANK" then A.aggro = nil return end
    local status = plain(try(UnitThreatSituation, "player"))
    if status and status >= 2 then
        if not A.aggro then
            A.aggro = true
            O.Emit("aggro", { text = "Aggro sur vous !", role = myRole() })
        end
    elseif status ~= nil then
        A.aggro = nil
    end
end

---------------------------------------------------------------------------
-- Groupe : dissipation, allié mort (désigné par son emplacement et son rôle, jamais par son nom pour Hermes)
---------------------------------------------------------------------------
local DISPEL_FR = { magie = "Magic", poison = "Poison", maladie = "Disease", ["malédiction"] = "Curse",
                    malediction = "Curse" }
local DISPEL_LABEL = { Magic = "Magie", Poison = "Poison", Disease = "Maladie", Curse = "Malédiction" }

-- Valeurs par défaut par classe (les règles changent selon la version et la spécialisation : /ori dissipation)
local function defaultDispels()
    local _, class = try(UnitClass, "player")
    local old = NS.Flavor() == "classic" or NS.Flavor() == "tbc"
    local map = {
        PRIEST = { "Magic", "Disease" }, PALADIN = { "Magic", "Poison", "Disease" },
        DRUID = { "Curse", "Poison" }, MAGE = { "Curse" }, MONK = { "Poison", "Disease" },
        SHAMAN = old and { "Poison", "Disease" } or { "Curse" }, EVOKER = { "Poison" },
    }
    return map[class or ""] or {}
end

function A.Dispels()
    local s = O.Settings()
    local list = s.dispels or defaultDispels()
    local set = {}
    for _, t in ipairs(list) do set[t] = true end
    return set, list
end

O.commands.dissipation = function(arg)
    local s = O.Settings()
    local list = {}
    for word in (arg or ""):lower():gmatch("[^ ,]+") do
        if DISPEL_FR[word] then list[#list + 1] = DISPEL_FR[word] end
    end
    if (arg or ""):lower():match("^aucun") then s.dispels = {} elseif #list > 0 then s.dispels = list end
    local _, now = A.Dispels()
    local labels = {}
    for _, t in ipairs(now) do labels[#labels + 1] = DISPEL_LABEL[t] or t end
    O.Log("Dissipation : " .. (#labels > 0 and table.concat(labels, ", ") or "aucune") ..
        " — /ori dissipation magie poison maladie malédiction | aucun")
end

local function groupUnits()
    local out = { "player" }
    if IsInRaid and IsInRaid() then
        for i = 1, (try(GetNumGroupMembers) or 0) do out[#out + 1] = "raid" .. i end
    elseif IsInGroup and IsInGroup() then
        for i = 1, 4 do out[#out + 1] = "party" .. i end
    end
    return out
end
A.GroupUnits = groupUnits

local function harmful(unit, i)
    if C_UnitAuras and C_UnitAuras.GetAuraDataByIndex then
        local a = try(C_UnitAuras.GetAuraDataByIndex, unit, i, "HARMFUL")
        if type(a) ~= "table" then return nil end
        return plain(a.name) or false, plain(a.dispelName)
    end
    local name, _, _, kind = try(UnitDebuff, unit, i)
    if name == nil then return nil end
    return plain(name) or false, plain(kind)
end

function A.CheckAuras(unit)
    if not (UnitExists and UnitExists(unit)) then return end
    local set = A.Dispels()
    if not next(set) then return end
    for i = 1, 40 do
        local name, kind = harmful(unit, i)
        if name == nil then break end
        if name and kind and set[kind] then
            local who = UnitIsUnit and UnitIsUnit(unit, "player") and "vous" or (try(UnitName, unit) or unit)
            O.Emit("dissipation", { text = string.format("Dissipe %s : %s (%s)", who, name, DISPEL_LABEL[kind] or kind),
                                    sort = name, unite = unit, role = plain(try(UnitGroupRolesAssigned, unit)),
                                    key = "disp:" .. unit .. ":" .. name, cooldown = 5 })
            return
        end
    end
end

-- Membres du groupe seulement : UNIT_HEALTH arrive aussi pour la cible et les barres d'ennemis (target,
-- nameplateN...), et un monstre tué ne doit pas devenir un « allié mort ».
local function isGroupMember(unit)
    if type(unit) ~= "string" then return false end
    if not (unit:match("^party%d+$") or unit:match("^raid%d+$")) then return false end
    if UnitIsUnit and UnitIsUnit(unit, "player") then return false end
    return true
end
A.IsGroupMember = isGroupMember

A.dead = {}
function A.CheckDeath(unit)
    if not isGroupMember(unit) or not (UnitExists and UnitExists(unit)) then return end
    local dead = plain(try(UnitIsDeadOrGhost, unit))
    if dead == nil then return end
    if dead and not A.dead[unit] then
        A.dead[unit] = true
        local role = plain(try(UnitGroupRolesAssigned, unit))
        O.Emit("allie_mort", { text = "Allié mort : " .. (try(UnitName, unit) or unit),
                               unite = unit, role = role, urgent = true, key = "mort:" .. unit, cooldown = 1 })
    elseif not dead then
        A.dead[unit] = nil
    end
end

---------------------------------------------------------------------------
-- Événements
---------------------------------------------------------------------------
local ev = CreateFrame("Frame")
local EVENTS = { "UNIT_SPELLCAST_START", "UNIT_SPELLCAST_CHANNEL_START", "UNIT_SPELLCAST_SUCCEEDED",
    "UNIT_SPELLCAST_INTERRUPTED", "UNIT_SPELLCAST_STOP", "UNIT_SPELLCAST_FAILED", "UNIT_SPELLCAST_CHANNEL_STOP",
    "UNIT_HEALTH", "UNIT_HEALTH_FREQUENT", "UNIT_POWER_UPDATE", "UNIT_POWER_FREQUENT",
    "SPELL_ACTIVATION_OVERLAY_GLOW_SHOW", "UNIT_THREAT_SITUATION_UPDATE", "UNIT_AURA", "GROUP_ROSTER_UPDATE" }
for _, e in ipairs(EVENTS) do pcall(ev.RegisterEvent, ev, e) end

local handlers = {
    UNIT_SPELLCAST_START = function(unit) A.OnCast(unit, false) end,
    UNIT_SPELLCAST_CHANNEL_START = function(unit) A.OnCast(unit, true) end,
    UNIT_SPELLCAST_SUCCEEDED = function(unit, _, spellId) A.OnCastSucceeded(unit, spellId) end,
    UNIT_SPELLCAST_INTERRUPTED = function(unit) A.OnCastStopped(unit) end,
    UNIT_SPELLCAST_FAILED = function(unit) A.OnCastStopped(unit) end,
    UNIT_SPELLCAST_CHANNEL_STOP = function(unit) A.OnCastStopped(unit) end,
    UNIT_HEALTH = function(unit)
        if unit == "player" then A.CheckHealth() else A.CheckDeath(unit) end
        if O.Rules then O.Rules.OnHealth(unit) end
    end,
    UNIT_POWER_UPDATE = function(unit) if unit == "player" then A.CheckPower() end end,
    SPELL_ACTIVATION_OVERLAY_GLOW_SHOW = function(spellId) A.OnProc(spellId) end,
    UNIT_THREAT_SITUATION_UPDATE = function(unit) if unit == "player" then A.CheckThreat() end end,
    UNIT_AURA = function(unit)
        if unit == "player" or (unit and (unit:find("^party") or unit:find("^raid"))) then A.CheckAuras(unit) end
        if O.Rules then O.Rules.OnAura(unit) end
    end,
    GROUP_ROSTER_UPDATE = function() wipe(A.dead) end,
}
handlers.UNIT_HEALTH_FREQUENT = handlers.UNIT_HEALTH
handlers.UNIT_POWER_FREQUENT = handlers.UNIT_POWER_UPDATE
A.handlers = handlers

ev:SetScript("OnEvent", function(_, event, ...)
    local fn = handlers[event]
    if fn and O.Settings().enabled then
        local ok, err = pcall(fn, ...)
        if not ok and O.debug then O.Log("erreur " .. event .. " : " .. tostring(err), "err") end
    end
end)
