-- Timers.lua : les timers de boss appris de VOS journaux de combat (WoW Assistant les calcule après coup dans
-- Logs/WoWCombatLog.txt et les écrit dans Orihime_Regles). Aucun timer n'est écrit à la main ni copié d'un autre addon.
--
--   timers = { [identifiant de la rencontre] = { name = "…", n = 3,
--              spells = { { id = 12345, name = "…", first = 12.5, every = 30.2 } } } }
-- Au début de la rencontre (ENCOUNTER_START), Orihime affiche un compte à rebours et prévient 5 s avant chaque sort.
local O = OrihimeNS
local NS = HermesAssistantNS
if not O then return end
local T = {}
O.Timers = T
T.WARN = 5
T.running = nil

local panel
local function ensurePanel()
    if panel then return panel end
    panel = CreateFrame("Frame", "OrihimeTimersFrame", UIParent)
    panel:SetSize(260, 100)
    panel:SetPoint("TOPRIGHT", UIParent, "TOPRIGHT", -260, -220)
    panel.text = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
    panel.text:SetPoint("TOPLEFT")
    if panel.text.SetJustifyH then panel.text:SetJustifyH("LEFT") end
    panel:Hide()
    return panel
end

-- Prochain lancement de chaque sort à l'instant `elapsed` (secondes depuis le début)
function T.Next(spell, elapsed)
    local first, every = tonumber(spell.first), tonumber(spell.every)
    if not first then return nil end
    if elapsed <= first then return first end
    if not every or every <= 0 then return nil end
    return first + math.ceil((elapsed - first) / every) * every
end

function T.Lines(run, elapsed)
    local list = {}
    for _, spell in ipairs(run.data.spells or {}) do
        local at = T.Next(spell, elapsed)
        if at then list[#list + 1] = { spell = spell, left = at - elapsed } end
    end
    table.sort(list, function(a, b) return a.left < b.left end)
    return list
end

function T.Tick()
    local run = T.running
    if not run then return end
    local elapsed = GetTime() - run.start
    local list = T.Lines(run, elapsed)
    local lines = { "|cffffaa55" .. (run.data.name or "Boss") .. "|r" }
    for i = 1, math.min(5, #list) do
        local item = list[i]
        lines[#lines + 1] = string.format("%s — %d s", item.spell.name or tostring(item.spell.id), math.ceil(item.left))
        local key = (item.spell.id or item.spell.name) .. ":" .. math.floor(elapsed + item.left)
        if item.left <= T.WARN and not run.warned[key] then
            run.warned[key] = true
            O.Emit("timer", { text = string.format("Dans %d s : %s", math.ceil(item.left), item.spell.name or "?"),
                              sort = item.spell.name, id = item.spell.id, boss = run.data.name,
                              dans = string.format("%d", math.ceil(item.left)), key = "timer:" .. key, cooldown = 0 })
        end
    end
    local p = ensurePanel()
    p.text:SetText(NS.Translate(table.concat(lines, "\n")))
    p:Show()
end

function T.Start(encounterID, name)
    local data = O.Rules and O.Rules.timers[encounterID]
    if not data or O.Settings().alerts.timer == false then return false end
    T.Stop()
    T.running = { id = encounterID, data = data, start = GetTime(), warned = {} }
    if not data.name then data.name = name end
    if C_Timer and C_Timer.NewTicker then T.ticker = C_Timer.NewTicker(0.5, T.Tick) end
    T.Tick()
    return true
end

function T.Stop()
    if T.ticker and T.ticker.Cancel then T.ticker:Cancel() end
    T.ticker, T.running = nil, nil
    if panel then panel:Hide() end
end

local ev = CreateFrame("Frame")
pcall(ev.RegisterEvent, ev, "ENCOUNTER_START")
pcall(ev.RegisterEvent, ev, "ENCOUNTER_END")
ev:SetScript("OnEvent", function(_, event, encounterID, name)
    if event == "ENCOUNTER_START" then pcall(T.Start, encounterID, name) else T.Stop() end
end)

O.commands.timers = function()
    local n = 0
    for id, data in pairs(O.Rules and O.Rules.timers or {}) do
        n = n + 1
        O.Log(string.format("%s (rencontre %s) : %d sorts, appris sur %d combats", data.name or "?", tostring(id),
            #(data.spells or {}), data.n or 0))
    end
    if n == 0 then O.Log("Aucun timer appris : WoW Assistant, onglet Orihime, « Apprendre les timers ».") end
    if O.Diag and O.Diag.Caps().timeline then
        O.Log("Cette version du jeu a sa propre frise de boss : Orihime l'écoute (/ori frise).")
    end
end
