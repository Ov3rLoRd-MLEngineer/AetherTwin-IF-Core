-- Notebook.lua : carnet des rencontres, commun à tout le compte (les deux factions, tous les personnages).
--
-- * Clic droit sur un portrait (cible, groupe, raid, nom dans la discussion) : « Ajouter au carnet ».
--   La fiche se remplit seule avec ce que le jeu donne à cet instant (niveau, classe, race, faction, guilde, lieu,
--   contexte), puis se met à jour à chaque nouvelle rencontre. La note s'écrit tout de suite ou plus tard.
-- * Un joueur noté qui rejoint votre groupe, votre raid ou votre champ de bataille : alerte à l'écran.
-- * Infobulle d'un joueur noté : sa note et votre appréciation.
-- * /ha note [nom]  /ha carnet  /ha carnet auto groupe|bg on|off
-- Données : HermesAssistantDB.players (lu par WoW Assistant après /reload). Les noms des autres joueurs restent
-- sur votre PC : l'application les masque en mode Showcase et ne les publie jamais.
local ADDON_NAME, NS = ...
local T = NS.Theme
local N = {}
NS.Notebook = N

local MAX_HISTORY = 20          -- rencontres gardées par joueur
local MAX_AUTO = 3000           -- joueurs enregistrés automatiquement (les notés ne sont jamais supprimés)
local SAME_MEETING = 30 * 60    -- deux vues à moins de 30 min dans le même contexte = une seule rencontre
local RATINGS = { [1] = { "Sympa", "|cff2e8b2e" }, [0] = { "Neutre", "|cff6b5233" }, [-1] = { "À éviter", "|cffb22222" } }

local plain, try = NS.Plain, NS.try

local function store()
    local db = NS.AccountDB()
    db.players = db.players or {}
    local s = db.settings
    if s.notebookGroup == nil then s.notebookGroup = true end      -- membres de vos groupes : notés seuls
    if s.notebookBG == nil then s.notebookBG = false end           -- joueurs des champs de bataille : non (volume)
    return db.players, s
end

local function myRealm()
    local r = (GetNormalizedRealmName and try(GetNormalizedRealmName)) or (GetRealmName and try(GetRealmName)) or "?"
    return (tostring(r):gsub("[%s%-']", ""))
end

function N.Key(name, realm)
    if type(name) ~= "string" or name == "" then return nil end
    local n, r = name:match("^([^%-]+)%-(.+)$")
    if n then name, realm = n, r end
    realm = (realm and realm ~= "") and tostring(realm):gsub("[%s']", "") or myRealm()
    return name .. "-" .. realm, name, realm
end

local function zoneAndContext()
    local zone = try(GetRealZoneText) or try(GetZoneText) or ""
    local _, kind = try(IsInInstance)
    local ctx = "monde"
    if kind == "pvp" then ctx = "champ de bataille"
    elseif kind == "arena" then ctx = "arène"
    elseif kind == "party" then ctx = "donjon"
    elseif kind == "raid" then ctx = "raid"
    elseif kind == "scenario" then ctx = "scénario" end
    return plain(zone) or "", ctx
end

local function me()
    return (plain(try(UnitName, "player")) or "?") .. "-" .. myRealm()
end

-- Tout ce que le jeu donne sur une unité joueur, valeurs « secrètes » écartées.
function N.UnitInfo(unit)
    if not unit or not try(UnitExists, unit) or not try(UnitIsPlayer, unit) then return nil end
    if try(UnitIsUnit, unit, "player") then return nil end
    local name, realm = try(UnitName, unit)
    name, realm = plain(name), plain(realm)
    if not name or name == "" or name == UNKNOWNOBJECT then return nil end
    local info = { name = name, realm = realm }
    local level = plain(try(UnitLevel, unit))
    if type(level) == "number" and level > 0 then info.level = level end
    local className, classFile = try(UnitClass, unit)
    info.class, info.classFile = plain(className), plain(classFile)
    info.race = plain((try(UnitRace, unit)))
    info.faction = plain((try(UnitFactionGroup, unit)))
    local guild, rank = try(GetGuildInfo, unit)
    info.guild, info.guildRank = plain(guild), plain(rank)
    info.guid = plain(try(UnitGUID, unit))
    return info
end

-- Fusionne les infos connues dans la fiche et note la rencontre. Retourne la fiche (ou nil).
function N.Record(info, ctx, force)
    if not info or not info.name then return nil end
    local players = store()
    local key, name, realm = N.Key(info.name, info.realm)
    if not key then return nil end
    local e = players[key]
    if not e then
        if not force then
            local n = 0
            for _ in pairs(players) do n = n + 1 end
            if n >= MAX_AUTO then N.Prune(players) end
        end
        e = { name = name, realm = realm, firstSeen = time(), seen = 0, history = {} }
        players[key] = e
    end
    for _, field in ipairs({ "level", "class", "classFile", "race", "faction", "guild", "guildRank", "guid" }) do
        if info[field] ~= nil and info[field] ~= "" then e[field] = info[field] end
    end
    if info.guild == nil and info.guildKnown then e.guild = nil end
    local zone, where = zoneAndContext()
    ctx = ctx or where
    local now = time()
    local last = e.history[#e.history]
    if not last or now - (last.t or 0) > SAME_MEETING or last.ctx ~= ctx then
        e.seen = (e.seen or 0) + 1
        e.history[#e.history + 1] = { t = now, zone = zone, ctx = ctx, by = me() }
        while #e.history > MAX_HISTORY do table.remove(e.history, 1) end
    else
        last.zone = zone ~= "" and zone or last.zone
    end
    e.lastSeen, e.lastZone, e.lastCtx = now, zone, ctx
    if force then e.noted = true end
    N.dirtyList = true
    return e, key
end

-- Retire les fiches automatiques les plus anciennes (jamais une fiche notée ni une fiche avec note).
function N.Prune(players)
    local auto = {}
    for key, e in pairs(players) do
        if not e.noted and (e.note or "") == "" then auto[#auto + 1] = { key, e.lastSeen or 0 } end
    end
    table.sort(auto, function(a, b) return a[2] < b[2] end)
    for i = 1, math.max(0, math.floor(#auto / 10)) do players[auto[i][1]] = nil end
end

function N.Get(name, realm)
    local players = store()
    local key = N.Key(name, realm)
    return key and players[key], key
end

-- Ajout manuel (clic droit, /ha note) : fiche complète si l'unité est là, sinon nom seul complété plus tard.
function N.Add(unit, name, realm)
    local info = unit and N.UnitInfo(unit)
    if not info and name then info = { name = plain(name), realm = plain(realm) } end
    if not info or not info.name then
        NS.Log("Carnet : ciblez un joueur, ou /ha note Nom-Royaume")
        return
    end
    local e, key = N.Record(info, nil, true)
    if e then
        NS.Log("Carnet : " .. key .. " ajouté. Écrivez la note maintenant ou plus tard (clic sur l'icône).")
        N.Open(key)
    end
end

---------------------------------------------------------------------------
-- Groupe, raid et champ de bataille : enregistrement et alertes
---------------------------------------------------------------------------
N.alerted = {}
N.inGroup = {}

local function alert(e, key, where)
    if N.alerted[key] then return end
    N.alerted[key] = true
    if not (e.noted or (e.note or "") ~= "") then return end
    local r = RATINGS[e.rating or 0]
    local note = (e.note or ""):gsub("[\r\n]+", " ")
    if #note > 90 then note = note:sub(1, 88) .. "…" end
    T.Alert(string.format("Carnet : %s%s|r (%s) est %s%s", NS.ClassColor(e.classFile), e.name, r[2] .. r[1] .. "|r",
        where, note ~= "" and (" — " .. note) or ""), (e.rating or 0) ~= 1)
end

function N.ScanGroup()
    local _, s = store()
    local units = {}
    if try(IsInRaid) then
        for i = 1, 40 do units[#units + 1] = "raid" .. i end
    else
        for i = 1, 4 do units[#units + 1] = "party" .. i end
    end
    local present = {}
    local _, kind = try(IsInInstance)
    local where = (kind == "pvp" or kind == "arena") and "dans votre équipe" or "dans votre groupe"
    for _, unit in ipairs(units) do
        local info = N.UnitInfo(unit)
        if info then
            local key = N.Key(info.name, info.realm)
            present[key] = true
            local existing = store()[key]
            if existing or s.notebookGroup then
                local e = N.Record(info, kind == "pvp" and "champ de bataille" or "groupe")
                if e then alert(e, key, where) end
            end
        end
    end
    N.inGroup = present
    -- le groupe s'est vidé : les alertes pourront revenir au prochain groupe
    if not try(IsInGroup) then N.alerted = {} end
end

-- Tableau des scores du champ de bataille : alliés ET adversaires. Seuls les joueurs déjà dans le carnet sont
-- mis à jour (sauf si /ha carnet auto bg on).
local function scoreRow(i)
    if C_PvP and C_PvP.GetScoreInfo then
        local info = try(C_PvP.GetScoreInfo, i)
        if info then
            return plain(info.name), plain(info.faction), plain(info.raceName), plain(info.className), plain(info.classToken)
        end
    end
    local row = { NS.tryAll(GetBattlefieldScore, i) }
    if not row[1] then return nil end
    local classToken, className, race
    for k = 6, #row do
        local v = row[k]
        if type(v) == "string" and RAID_CLASS_COLORS and RAID_CLASS_COLORS[v] then
            classToken, className, race = v, row[k - 1], row[k - 2]
            break
        end
    end
    return plain(row[1]), plain(row[6]), type(race) == "string" and plain(race) or nil, plain(className), classToken
end

function N.ScanBattlefield()
    local _, s = store()
    local n = try(GetNumBattlefieldScores) or 0
    local players = store()
    local myFaction = plain((try(UnitFactionGroup, "player")))
    for i = 1, n do
        local name, faction, race, className, classToken = scoreRow(i)
        if name then
            local key = N.Key(name)
            if players[key] or s.notebookBG then
                local factionName = (faction == 0 and "Horde") or (faction == 1 and "Alliance") or nil
                local e = N.Record({ name = name, race = race, class = className, classFile = classToken,
                                     faction = factionName }, "champ de bataille")
                if e then
                    local side = (factionName and myFaction and factionName ~= myFaction) and "chez l'adversaire"
                                 or "sur ce champ de bataille"
                    alert(e, key, side)
                end
            end
        end
    end
end

---------------------------------------------------------------------------
-- Infobulle : note des joueurs du carnet
---------------------------------------------------------------------------
local function tooltipUnit(tooltip)
    if not tooltip or not tooltip.GetUnit then return end
    local _, unit = tooltip:GetUnit()
    unit = plain(unit)
    if not unit or not try(UnitIsPlayer, unit) then return end
    local info = N.UnitInfo(unit)
    if not info then return end
    local e = N.Get(info.name, info.realm)
    if not e then return end
    if e.noted or (e.note or "") ~= "" then N.Record(info) end      -- fiche tenue à jour au survol
    local r = RATINGS[e.rating or 0]
    local tipColor = ({ [1] = "|cff5fd35f", [0] = "|cffd8c9a8", [-1] = "|cffff5a4a" })[e.rating or 0]
    tooltip:AddLine("|T" .. NS.media .. "icon:14|t " .. NS.Translate("Carnet") .. " : "
        .. tipColor .. NS.Translate(r[1]) .. "|r"
        .. string.format("  |cff999999(%d×, %s)|r", e.seen or 1, T.Ago(e.lastSeen)))
    if (e.note or "") ~= "" then
        local note = e.note:gsub("[\r\n]+", " ")
        if #note > 140 then note = note:sub(1, 138) .. "…" end
        tooltip:AddLine(note, 1, 0.82, 0.38, true)
    end
    tooltip:Show()
end

local function hookTooltip()
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
        TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Unit, function(tt)
            if tt == GameTooltip then pcall(tooltipUnit, tt) end
        end)
    elseif GameTooltip and GameTooltip.HookScript then
        GameTooltip:HookScript("OnTooltipSetUnit", function(tt) pcall(tooltipUnit, tt) end)
    end
end

---------------------------------------------------------------------------
-- Clic droit sur un portrait ou un nom : « Ajouter au carnet »
---------------------------------------------------------------------------
local MENU_TAGS = { "MENU_UNIT_TARGET", "MENU_UNIT_PLAYER", "MENU_UNIT_PARTY", "MENU_UNIT_RAID_PLAYER",
                    "MENU_UNIT_RAID", "MENU_UNIT_FOCUS", "MENU_UNIT_FRIEND", "MENU_UNIT_ENEMY_PLAYER",
                    "MENU_UNIT_COMMUNITIES_GUILD_MEMBER", "MENU_UNIT_GUILD" }
local LEGACY_WHICH = { TARGET = true, PLAYER = true, PARTY = true, RAID_PLAYER = true, RAID = true, FOCUS = true,
                       FRIEND = true, ENEMY_PLAYER = true, GUILD = true, COMMUNITIES_GUILD_MEMBER = true }

local function menuLabel(name, realm)
    local e = name and N.Get(name, realm)
    return NS.Translate(e and "Ouvrir dans le carnet" or "Ajouter au carnet")
end

local function fromMenu(unit, name, realm)
    local e, key = nil, nil
    if name then e, key = N.Get(name, realm) end
    if e and not (unit and try(UnitExists, unit)) then N.Open(key) return end
    if unit and try(UnitIsPlayer, unit) then N.Add(unit) else N.Add(nil, name, realm) end
end

local function hookMenus()
    if Menu and Menu.ModifyMenu then
        for _, tag in ipairs(MENU_TAGS) do
            pcall(Menu.ModifyMenu, tag, function(_, root, ctx)
                if not ctx then return end
                local unit, name, realm = ctx.unit, plain(ctx.name), plain(ctx.server)
                if unit and not try(UnitIsPlayer, unit) then return end
                if unit and not name then name, realm = plain((try(UnitName, unit))), plain(select(2, try(UnitName, unit))) end
                if not name or (unit and try(UnitIsUnit, unit, "player")) then return end
                root:CreateDivider()
                root:CreateTitle("Hermes Assistant")
                root:CreateButton(menuLabel(name, realm), function() fromMenu(unit, name, realm) end)
            end)
        end
        return "Menu"
    end
    if type(hooksecurefunc) == "function" and UnitPopup_ShowMenu and UIDropDownMenu_AddButton then
        hooksecurefunc("UnitPopup_ShowMenu", function(dropdown, which, unit, name)
            if UIDROPDOWNMENU_MENU_LEVEL ~= 1 or not LEGACY_WHICH[which or ""] then return end
            name = name or (dropdown and dropdown.name)
            local realm = dropdown and dropdown.server
            if unit and not try(UnitIsPlayer, unit) then return end
            if not name or (unit and try(UnitIsUnit, unit, "player")) then return end
            local info = UIDropDownMenu_CreateInfo()
            info.text = "|cffffd160" .. menuLabel(name, realm) .. "|r"
            info.notCheckable = true
            info.func = function() fromMenu(unit, name, realm) end
            UIDropDownMenu_AddButton(info, 1)
        end)
        return "UnitPopup"
    end
    return nil
end

---------------------------------------------------------------------------
-- Le livre
---------------------------------------------------------------------------
local ROWS = 15
local book, rows, selectedKey, filter, offset, results = nil, {}, nil, "all", 0, {}

local function matches(e, key, query)
    if filter == "noted" and not (e.noted or (e.note or "") ~= "") then return false end
    if filter == "group" and not N.inGroup[key] then return false end
    if filter == "recent" and (time() - (e.lastSeen or 0)) > 7 * 86400 then return false end
    if query == "" then return true end
    local hay = (key .. " " .. (e.guild or "") .. " " .. (e.class or "") .. " " .. (e.note or "")):lower()
    return hay:find(query, 1, true) ~= nil
end

function N.Search(query)
    local list = {}
    query = (query or ""):lower()
    for key, e in pairs(store()) do
        if matches(e, key, query) then list[#list + 1] = key end
    end
    local players = store()
    table.sort(list, function(a, b)
        local ea, eb = players[a], players[b]
        local na, nb = (ea.noted and 1 or 0), (eb.noted and 1 or 0)
        if na ~= nb then return na > nb end
        return (ea.lastSeen or 0) > (eb.lastSeen or 0)
    end)
    return list
end

local function factionTag(f)
    if f == "Horde" then return "|cffa01818H|r" elseif f == "Alliance" then return "|cff1840a0A|r" end
    return ""
end

local function refreshList()
    if not book then return end
    results = N.Search(book.search:GetText())
    offset = math.max(0, math.min(offset, #results - ROWS))
    local players = store()
    for i = 1, ROWS do
        local row, key = rows[i], results[offset + i]
        local e = key and players[key]
        if e then
            local c = e.classFile and RAID_CLASS_COLORS and RAID_CLASS_COLORS[e.classFile]
            row.dot:SetColorTexture(c and c.r or 0.5, c and c.g or 0.5, c and c.b or 0.5, 1)
            local rating = (e.rating == 1 and " |cff2e8b2e+|r") or (e.rating == -1 and " |cffb22222–|r") or ""
            row.name:SetText(key .. rating .. ((e.note or "") ~= "" and " |cff8a6a3a¶|r" or ""))
            row.info:SetText(string.format("%s %s", e.level and tostring(e.level) or "", factionTag(e.faction)))
            row.key = key
            row.sel:SetShown(key == selectedKey)
            row:Show()
        else
            row.key = nil
            row:Hide()
        end
    end
    book.count:SetText(#results == 0 and NS.Translate("aucune fiche")
        or string.format("%d–%d / %d", offset + 1, math.min(offset + ROWS, #results), #results))
    N.dirtyList = false
end

local function showEntry(key)
    selectedKey = key
    local e = key and store()[key]
    local p = book.page
    if not e then
        p.name:SetText(NS.Translate("Choisissez une fiche"))
        p.lines:SetText(NS.Translate("Clic droit sur le portrait d'un joueur, puis « Ajouter au carnet ». "
            .. "Les membres de vos groupes s'inscrivent seuls ; un joueur noté qui revient dans votre groupe "
            .. "ou votre champ de bataille est signalé."))
        p.history:SetText("")
        p.noteBox:SetText("")
        p.noteBox:EnableMouse(false)
        for _, b in pairs(p.rate) do b:Hide() end
        p.whisper:Hide() p.remove:Hide()
        refreshList()
        return
    end
    p.noteBox:EnableMouse(true)
    for _, b in pairs(p.rate) do b:Show() end
    p.whisper:Show() p.remove:Show()
    p.name:SetText(e.name .. (e.realm and ("|cff6b5233-" .. e.realm .. "|r") or ""))
    local c = e.classFile and RAID_CLASS_COLORS and RAID_CLASS_COLORS[e.classFile]
    p.crest:SetColorTexture(c and c.r or 0.5, c and c.g or 0.5, c and c.b or 0.5, 1)
    local lines = {}
    local who = {}
    for _, part in ipairs({ e.level and (NS.Translate("Niveau") .. " " .. e.level) or false, e.race or false,
                            e.class or false, e.faction and ("— " .. NS.Translate(e.faction)) or false }) do
        if part then who[#who + 1] = part end
    end
    lines[#lines + 1] = table.concat(who, " ")
    if e.guild then lines[#lines + 1] = NS.Translate("Guilde") .. " : <" .. e.guild .. ">"
        .. (e.guildRank and (" (" .. e.guildRank .. ")") or "") end
    lines[#lines + 1] = string.format(NS.Translate("Rencontré %d fois — première fois %s, dernière %s"),
        e.seen or 1, T.Ago(e.firstSeen), T.Ago(e.lastSeen))
    if e.lastZone and e.lastZone ~= "" then
        lines[#lines + 1] = NS.Translate("Dernier lieu") .. " : " .. e.lastZone .. " (" .. NS.Translate(e.lastCtx or "?") .. ")"
    end
    if N.inGroup[key] then lines[#lines + 1] = "|cff2e6b2e" .. NS.Translate("Dans votre groupe en ce moment") .. "|r" end
    p.lines:SetText(table.concat(lines, "\n"))
    local hist = {}
    for i = #e.history, math.max(1, #e.history - 4), -1 do
        local h = e.history[i]
        hist[#hist + 1] = string.format("• %s — %s (%s)", date("%d/%m %H:%M", h.t), h.zone ~= "" and h.zone or "?",
            NS.Translate(h.ctx or "?"))
    end
    p.history:SetText(table.concat(hist, "\n"))
    p.noteBox:SetText(e.note or "")
    for value, b in pairs(p.rate) do b:SetSelected((e.rating or 0) == value) end
    refreshList()
end

local function build()
    if book then return end
    local W, H = 880, 440
    local f = CreateFrame("Frame", "HermesAssistantNotebook", UIParent)
    f:SetSize(W, H)
    f:SetPoint("CENTER", 0, 40)
    f:SetFrameStrata("HIGH")
    f:SetClampedToScreen(true)
    f:SetMovable(true)
    f:EnableMouse(true)
    f:RegisterForDrag("LeftButton")
    f:SetScript("OnDragStart", f.StartMoving)
    f:SetScript("OnDragStop", f.StopMovingOrSizing)
    local tex = f:CreateTexture(nil, "BACKGROUND")
    tex:SetAllPoints()
    tex:SetTexture(NS.media .. "book.tga")
    if UISpecialFrames then table.insert(UISpecialFrames, "HermesAssistantNotebook") end
    local close = T.CloseButton(f)
    close:SetPoint("TOPRIGHT", -2, -2)
    book = f

    -- page de gauche : recherche, filtres, liste (zone utile x 44..413)
    local title = T.InkTitle(f, 22)
    title:SetPoint("TOPLEFT", 48, -34)
    title:SetText(NS.Translate("Carnet des rencontres"))
    local search = T.EditBox(f, 200, true)
    search:SetPoint("TOPLEFT", 48, -66)
    search:SetScript("OnTextChanged", function() offset = 0 refreshList() end)
    local hint = T.Text(search, 11, true)
    hint:SetPoint("LEFT", 6, 0)
    hint:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3], 0.7)
    hint:SetText(NS.Translate("Rechercher (nom, guilde, note)…"))
    search:SetScript("OnEditFocusGained", function() hint:Hide() end)
    search:SetScript("OnEditFocusLost", function(self) hint:SetShown(self:GetText() == "") end)
    f.search = search
    local filters, x = {}, 48
    for _, def in ipairs({ { "all", "Tous" }, { "noted", "Notés" }, { "group", "Groupe" }, { "recent", "7 jours" } }) do
        local b = T.Button(f, def[2], 82, nil, true)
        b:SetPoint("TOPLEFT", x, -92)
        b:SetScript("OnClick", function()
            filter, offset = def[1], 0
            for k, other in pairs(filters) do other:SetSelected(k == filter) end
            refreshList()
        end)
        filters[def[1]] = b
        x = x + 88
    end
    filters.all:SetSelected(true)
    for i = 1, ROWS do
        local row = CreateFrame("Button", nil, f)
        row:SetSize(360, 18)
        row:SetPoint("TOPLEFT", 48, -118 - (i - 1) * 18)
        row.sel = row:CreateTexture(nil, "BACKGROUND")
        row.sel:SetAllPoints()
        row.sel:SetColorTexture(0.6, 0.42, 0.15, 0.25)
        row.sel:Hide()
        local hl = row:CreateTexture(nil, "HIGHLIGHT")
        hl:SetAllPoints()
        hl:SetColorTexture(0.6, 0.42, 0.15, 0.15)
        row.dot = row:CreateTexture(nil, "ARTWORK")
        row.dot:SetSize(8, 8)
        row.dot:SetPoint("LEFT", 4, 0)
        row.name = T.Text(row, 12, true)
        row.name:SetPoint("LEFT", 18, 0)
        row.name:SetWidth(280)
        row.info = T.Text(row, 11, true)
        row.info:SetPoint("RIGHT", -4, 0)
        row.info:SetJustifyH("RIGHT")
        row:SetScript("OnClick", function(self) if self.key then showEntry(self.key) end end)
        rows[i] = row
    end
    f:EnableMouseWheel(true)
    f:SetScript("OnMouseWheel", function(_, delta)
        offset = math.max(0, offset - delta * 3)
        refreshList()
    end)
    f.count = T.Text(f, 11, true)
    f.count:SetPoint("TOPLEFT", 52, -394)
    local addTarget = T.Button(f, "Ajouter ma cible", 130, function() N.Add("target") end, true)
    addTarget:SetPoint("TOPLEFT", 280, -390)

    -- page de droite : la fiche (zone utile x 467..838)
    local p = CreateFrame("Frame", nil, f)
    p:SetPoint("TOPLEFT", 470, -30)
    p:SetSize(372, 375)
    f.page = p
    p.crest = p:CreateTexture(nil, "ARTWORK")
    p.crest:SetSize(10, 10)
    p.crest:SetPoint("TOPLEFT", 0, -10)
    p.name = T.InkTitle(p, 21)
    p.name:SetPoint("TOPLEFT", 16, -2)
    p.name:SetJustifyH("LEFT")
    p.lines = T.Text(p, 12, true)
    p.lines:SetPoint("TOPLEFT", 0, -34)
    p.lines:SetWidth(370)
    p.lines:SetSpacing(3)
    p.history = T.Text(p, 11, true)
    p.history:SetPoint("TOPLEFT", p.lines, "BOTTOMLEFT", 0, -8)
    p.history:SetWidth(370)
    p.history:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    p.rate = {}
    local rx = 0
    for _, value in ipairs({ 1, 0, -1 }) do
        local b = T.Button(p, RATINGS[value][1], 84, function()
            local e = selectedKey and store()[selectedKey]
            if e then e.rating, e.noted = value, true showEntry(selectedKey) end
        end, true)
        b:SetPoint("TOPLEFT", rx, -196)
        p.rate[value] = b
        rx = rx + 90
    end
    local noteTitle = T.InkTitle(p, 15)
    noteTitle:SetPoint("TOPLEFT", 0, -224)
    noteTitle:SetText(NS.Translate("Note"))
    -- note sur plusieurs lignes, défilante, écrite à l'encre directement sur la page
    local scroll = CreateFrame("ScrollFrame", nil, p)
    scroll:SetPoint("TOPLEFT", 0, -244)
    scroll:SetSize(370, 104)
    local lined = p:CreateTexture(nil, "BACKGROUND")
    lined:SetAllPoints(scroll)
    lined:SetColorTexture(0.45, 0.30, 0.12, 0.08)
    local box = CreateFrame("EditBox", nil, scroll)
    box:SetMultiLine(true)
    box:SetAutoFocus(false)
    box:SetMaxLetters(2000)
    box:SetWidth(366)
    box:SetFont(T.BodyFont(), 12, "")
    box:SetTextColor(T.INK[1], T.INK[2], T.INK[3])
    box:SetTextInsets(4, 4, 4, 4)
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    box:SetScript("OnTextChanged", function(self, userInput)
        if not userInput or not selectedKey then return end
        local e = store()[selectedKey]
        if e then
            e.note, e.noteEdited = self:GetText(), time()
            if e.note ~= "" then e.noted = true end
        end
        N.dirtyList = true
    end)
    box:SetScript("OnCursorChanged", function(_, _, y, _, h)
        local top = scroll:GetVerticalScroll()
        if -y < top then scroll:SetVerticalScroll(-y)
        elseif -y + h > top + scroll:GetHeight() then scroll:SetVerticalScroll(-y + h - scroll:GetHeight()) end
    end)
    scroll:SetScrollChild(box)
    scroll:EnableMouse(true)
    scroll:SetScript("OnMouseDown", function() box:SetFocus() end)
    scroll:EnableMouseWheel(true)
    scroll:SetScript("OnMouseWheel", function(self, delta)
        local max = math.max(0, box:GetHeight() - self:GetHeight())
        self:SetVerticalScroll(math.max(0, math.min(max, self:GetVerticalScroll() - delta * 18)))
    end)
    p.noteBox = box
    p.whisper = T.Button(p, "Chuchoter", 100, function()
        local e = selectedKey and store()[selectedKey]
        if not e then return end
        local target = e.name .. (e.realm and e.realm ~= myRealm() and ("-" .. e.realm) or "")
        if ChatFrame_SendTell then ChatFrame_SendTell(target)
        elseif ChatFrameUtil and ChatFrameUtil.SendTell then ChatFrameUtil.SendTell(target) end
    end, true)
    p.whisper:SetPoint("TOPLEFT", 0, -356)
    p.remove = T.Button(p, "Retirer du carnet", 130, function()
        if not selectedKey then return end
        if p.remove.armed then
            store()[selectedKey] = nil
            p.remove.armed = nil
            p.remove:SetLabel("Retirer du carnet")
            showEntry(nil)
        else
            p.remove.armed = true                 -- second clic pour confirmer : rien ne s'efface par mégarde
            p.remove:SetLabel("Confirmer ?")
            C_Timer.After(3, function() p.remove.armed = nil p.remove:SetLabel("Retirer du carnet") end)
        end
    end, true)
    p.remove:SetPoint("TOPRIGHT", -4, -356)
    f:SetScript("OnShow", function() refreshList() showEntry(selectedKey) end)
    f:Hide()
end

function N.Open(key)
    build()
    if key then
        local e = store()[key]
        if e then
            filter = "all"
            book.search:SetText("")
        end
        selectedKey = key
    end
    book:Show()
    showEntry(selectedKey)
    if key then
        for i, k in ipairs(results) do
            if k == key then offset = math.max(0, i - math.floor(ROWS / 2)) break end
        end
        refreshList()
    end
end

function N.Toggle()
    build()
    if book:IsShown() then book:Hide() else N.Open() end
end

---------------------------------------------------------------------------
-- Commandes et événements
---------------------------------------------------------------------------
NS.commands.note = function(arg)
    arg = (arg or ""):gsub("^%s+", ""):gsub("%s+$", "")
    if arg ~= "" then
        local e, key = N.Get(arg)
        if e then N.Open(key) else N.Add(nil, arg) end
    elseif try(UnitIsPlayer, "target") then
        N.Add("target")
    else
        N.Toggle()
    end
end

NS.commands.carnet = function(arg)
    local what, value = (arg or ""):lower():match("^auto%s+(%S+)%s+(%S+)")
    local _, s = store()
    if what == "groupe" or what == "group" then
        s.notebookGroup = (value == "on")
        NS.Log("Carnet : membres de groupe enregistrés seuls : " .. (s.notebookGroup and "activé" or "désactivé"))
    elseif what == "bg" then
        s.notebookBG = (value == "on")
        NS.Log("Carnet : joueurs des champs de bataille enregistrés seuls : " .. (s.notebookBG and "activé" or "désactivé"))
    else
        N.Toggle()
    end
end

local ev = CreateFrame("Frame")
for _, name in ipairs({ "PLAYER_LOGIN", "GROUP_ROSTER_UPDATE", "PLAYER_ENTERING_WORLD", "UPDATE_BATTLEFIELD_SCORE",
                        "PLAYER_TARGET_CHANGED", "ZONE_CHANGED_NEW_AREA" }) do
    pcall(ev.RegisterEvent, ev, name)
end
local pendingGroup = false
ev:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_LOGIN" then
        store()
        hookTooltip()
        N.menuHook = hookMenus()
    elseif event == "GROUP_ROSTER_UPDATE" or event == "PLAYER_ENTERING_WORLD" then
        if not pendingGroup then          -- les mises à jour du groupe arrivent en rafale : une analyse par seconde
            pendingGroup = true
            C_Timer.After(1, function() pendingGroup = false pcall(N.ScanGroup) end)
        end
        if event == "PLAYER_ENTERING_WORLD" then N.alerted = {} end
    elseif event == "ZONE_CHANGED_NEW_AREA" then
        local _, kind = try(IsInInstance)
        if kind == "pvp" and type(RequestBattlefieldScoreData) == "function" then
            if not N.bgTicker and C_Timer.NewTicker then
                N.bgTicker = C_Timer.NewTicker(20, function()
                    local _, k = try(IsInInstance)
                    if k ~= "pvp" then N.bgTicker:Cancel() N.bgTicker = nil return end
                    pcall(RequestBattlefieldScoreData)
                end)
            end
            pcall(RequestBattlefieldScoreData)
        end
    elseif event == "UPDATE_BATTLEFIELD_SCORE" then
        pcall(N.ScanBattlefield)
    elseif event == "PLAYER_TARGET_CHANGED" then
        -- une fiche du carnet se complète à chaque fois que vous ciblez ce joueur
        local info = N.UnitInfo("target")
        if info and N.Get(info.name, info.realm) then N.Record(info) end
    end
    if book and book:IsShown() and N.dirtyList then refreshList() end
end)
