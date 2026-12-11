-- Vault.lua : le coffre des personnages. Ce que chacun de vos personnages porte (sacs) et a laissé en banque,
-- lu par le jeu quand vous jouez ce personnage (sacs) ou ouvrez sa banque ; rien n'est deviné.
--   infobulle des objets : « Coffre : Lyra 12 (sacs), Brok 40 (banque) — 52 »
--   /ha coffre <nom>      : où se trouve un objet, tous personnages confondus
--   /ha coffre oublier <personnage> | off | on
--
--   HermesAssistantDB.coffre = { chars = { ["Nom - Royaume"] = { class, faction, updated, bags = { [id] = n },
--                                bank = { [id] = n } } }, names = { [id] = "nom" }, warband = { [id] = n } }
local _, NS = ...
local A, T = NS.A, NS.Theme
local try, plain = NS.try, NS.Plain
local V = {}
NS.Vault = V

function V.Book()
    local db = NS.AccountDB()
    db.coffre = db.coffre or {}
    local c = db.coffre
    c.chars = c.chars or {}
    c.names = c.names or {}
    return c
end

function V.Enabled() return NS.AccountDB().settings.vault ~= false end

function V.Me()
    local name = plain(try(UnitName, "player")) or "?"
    return name .. " - " .. ((NS.RealmName and NS.RealmName()) or "?")
end

local function entry()
    local book = V.Book()
    local key = V.Me()
    local e = book.chars[key] or {}
    book.chars[key] = e
    local _, classFile = try(UnitClass, "player")
    e.class = plain(classFile) or e.class
    e.faction = plain(try(UnitFactionGroup, "player")) or e.faction
    e.updated = time and time() or 0
    return e
end

local function counts(items, names)
    local out = {}
    for _, it in ipairs(items or {}) do
        if it.id then
            out[it.id] = (out[it.id] or 0) + (it.count or 1)
            if it.name and it.name ~= "" then names[it.id] = it.name end
        end
    end
    return out
end

-- Sacs : l'inventaire que Hermes vient de lire (A:Snapshot)
function V.SaveBags(inv)
    if not V.Enabled() or not inv or (inv.capacity or 0) == 0 then return end
    entry().bags = counts(inv.items, V.Book().names)
end

-- Banque du personnage (tous ses onglets) et banque de bataillon (Retail)
function V.SaveBank(bank)
    if not V.Enabled() or not bank then return end
    local all = {}
    for _, tab in ipairs(bank.tabs or {}) do
        for _, it in ipairs(tab.items or {}) do all[#all + 1] = it end
    end
    entry().bank = counts(all, V.Book().names)
end
function V.SaveWarband(bank)
    if not V.Enabled() or not bank then return end
    local all = {}
    for _, tab in ipairs(bank.tabs or {}) do
        for _, it in ipairs(tab.items or {}) do all[#all + 1] = it end
    end
    V.Book().warband = counts(all, V.Book().names)
end

-- Qui possède l'objet : { { who, bags, bank, class, me } }, total
function V.Owners(itemID)
    local book = V.Book()
    local me = V.Me()
    local list, total = {}, 0
    for who, e in pairs(book.chars) do
        local bags, bank = (e.bags or {})[itemID] or 0, (e.bank or {})[itemID] or 0
        if bags + bank > 0 then
            list[#list + 1] = { who = who, bags = bags, bank = bank, class = e.class, me = who == me }
            total = total + bags + bank
        end
    end
    local wb = (book.warband or {})[itemID] or 0
    if wb > 0 then
        list[#list + 1] = { who = "Bataillon", bags = 0, bank = wb }
        total = total + wb
    end
    table.sort(list, function(a, b)
        if a.me ~= b.me then return a.me == true end
        return (a.bags + a.bank) > (b.bags + b.bank)
    end)
    return list, total
end

function V.Line(o)
    local short = o.who:match("^(.-) %- ") or o.who
    local where = {}
    if o.bags > 0 then where[#where + 1] = o.bags .. " " .. NS.Translate("sacs") end
    if o.bank > 0 then where[#where + 1] = o.bank .. " " .. NS.Translate("banque") end
    return (o.class and NS.ClassColor(o.class) or "|cffbbbbbb") .. short .. "|r " .. table.concat(where, ", ")
end

-- guard : Classic peut appeler OnTooltipSetItem deux fois pour la même infobulle
local function addOwners(tooltip, itemID, guard)
    if not itemID or not V.Enabled() or (guard and tooltip.hermesVault == itemID) then return end
    local list, total = V.Owners(itemID)
    if #list == 0 or (#list == 1 and list[1].me and list[1].bank == 0) then return end   -- seulement mes sacs : rien
    tooltip.hermesVault = itemID
    local parts = {}
    for i, o in ipairs(list) do
        if i > 4 then parts[#parts + 1] = string.format("+%d", #list - 4) break end
        parts[#parts + 1] = V.Line(o)
    end
    tooltip:AddDoubleLine("|T" .. NS.media .. "icon:12|t " .. NS.Translate("Coffre") .. " (" .. total .. ")",
        table.concat(parts, "  "), 1, 0.82, 0.38, 1, 1, 1)
    tooltip:Show()
end
V.AddOwners = addOwners

local function hookTooltips()
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
        TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tt, data)
            if tt == GameTooltip or tt == ItemRefTooltip then pcall(addOwners, tt, data and plain(data.id)) end
        end)
        return
    end
    for _, tt in ipairs({ GameTooltip, ItemRefTooltip }) do
        if tt and tt.HookScript then
            tt:HookScript("OnTooltipSetItem", function(self)
                local _, link = self:GetItem()
                pcall(addOwners, self, link and tonumber(link:match("item:(%d+)")), true)
            end)
            tt:HookScript("OnTooltipCleared", function(self) self.hermesVault = nil end)
        end
    end
end

function V.Search(text)
    local book = V.Book()
    local lower = (text or ""):lower()
    local found = {}
    for id, name in pairs(book.names) do
        if name:lower():find(lower, 1, true) then
            local list, total = V.Owners(id)
            if total > 0 then found[#found + 1] = { id = id, name = name, list = list, total = total } end
        end
    end
    table.sort(found, function(a, b) return a.total > b.total end)
    return found
end

NS.commands.coffre = function(arg)
    arg = (arg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    local word, rest = arg:match("^(%S*)%s*(.*)$")
    local s = NS.AccountDB().settings
    if word == "off" or word == "on" then
        s.vault = word == "on"
        NS.Log(s.vault and "Coffre des personnages activé." or "Coffre des personnages arrêté.")
        return
    end
    if word == "oublier" then
        local book = V.Book()
        for who in pairs(book.chars) do
            if who:lower():find(rest:lower(), 1, true) == 1 then
                book.chars[who] = nil
                NS.Log("Coffre : « " .. who .. " » oublié.")
                return
            end
        end
        NS.Log("Coffre : aucun personnage « " .. rest .. " ».")
        return
    end
    if arg == "" then
        local book = V.Book()
        local n = 0
        for who, e in pairs(book.chars) do
            n = n + 1
            local items = 0
            for _ in pairs(e.bags or {}) do items = items + 1 end
            for _ in pairs(e.bank or {}) do items = items + 1 end
            NS.Log(string.format("Coffre : %s — %d objets différents%s, vu %s", who, items,
                e.bank and "" or " (banque pas encore ouverte)", T.Ago(e.updated)))
        end
        if n == 0 then NS.Log("Coffre vide : il se remplit à chaque connexion d'un personnage.") end
        return
    end
    local found = V.Search(arg)
    if #found == 0 then NS.Log("Coffre : « " .. arg .. " » n'est chez aucun de vos personnages connus.") return end
    for i, f in ipairs(found) do
        if i > 6 then break end
        local parts = {}
        for _, o in ipairs(f.list) do parts[#parts + 1] = V.Line(o) end
        NS.Log(string.format("%s (%d) : %s", f.name, f.total, table.concat(parts, ", ")))
    end
end

if NS.Chat then
    NS.Chat.Register("ha", { name = "coffre", args = "[objet|oublier <perso>|on|off]", group = "Personnages",
        summary = "où sont vos objets : sacs et banques de tous vos personnages (aussi dans l'infobulle)" })
end

-- Branché sur les lectures de Hermes (A est notre table, pas une fonction du jeu) : rien de plus n'est demandé au jeu
local function after(name, fn)
    local old = A and A[name]
    if type(old) ~= "function" then return end
    A[name] = function(...)
        local r = old(...)
        local db = HermesAssistantCharDB
        if db then pcall(fn, db) end
        return r
    end
end
after("Snapshot", function(db) V.SaveBags(db.inventory) end)
after("ScanCharacterBank", function(db) V.SaveBank(db.characterBank) end)
after("ScanWarbandBank", function(db) V.SaveWarband(db.warbandBank) end)

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() hookTooltips() end)
