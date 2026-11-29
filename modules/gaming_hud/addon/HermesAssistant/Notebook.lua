-- Notebook.lua : carnet des rencontres, commun à tout le compte (les deux factions, tous les personnages).
--
-- * Clic droit sur un portrait (cible, groupe, raid, nom dans la discussion) : « Ajouter au carnet ».
--   La fiche se remplit seule avec ce que le jeu donne à cet instant (niveau, classe, race, faction, guilde, lieu,
--   contexte), puis se met à jour à chaque nouvelle rencontre. La note s'écrit tout de suite ou plus tard.
-- * Un joueur noté qui rejoint votre groupe, votre raid ou votre champ de bataille : alerte à l'écran.
-- * Infobulle d'un joueur noté : sa note et votre appréciation.
-- * /ha note [nom]  /ha carnet  /ha carnet auto groupe|bg on|off  /ha carnet blason grand|filigrane
-- * /ha carnet cuir sellier|patine|bordeaux  /ha theme or|bronze|argent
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
--   Double page d'accueil : à gauche le SOMMAIRE (Toutes / Notées / 7 jours / Groupe, puis les trois chapitres
--   Factions / Races / Classes toujours ouverts, construits à partir des fiches ; chaque liste défile à la molette et
--   chaque entrée se coche ou se décoche) ; à droite la LISTE ALPHABÉTIQUE de ce qui est coché, avec lettrines,
--   recherche rapide et pages à tourner.
--   Double page d'un joueur : à gauche son PROFIL (portrait 3D s'il est à portée, sinon blason de classe), à droite
--   la partie à renseigner (appréciation, note sur papier ligné, actions).
--   Bas de page : « Précédent » / « Suivant » = fiche précédente / suivante de la liste ; après la dernière, une
--   double page de fin (vierge à gauche) avec « Retour à la liste des chapitres ».
---------------------------------------------------------------------------
local LIST_ROWS = 16
local CHAPTER_ROWS = 4            -- lignes visibles par chapitre (deux colonnes) ; la molette fait défiler le reste
local ui = { view = "home", special = "all", filters = { faction = {}, race = {}, class = {} },
             offsets = { faction = 0, race = 0, class = 0 }, page = 1, query = "", key = nil }
local book

local SPECIAL = {
    { kind = "all", label = "Toutes", title = "Toutes les fiches" },
    { kind = "noted", label = "Notées", title = "Joueurs notés" },
    { kind = "recent", label = "7 jours", title = "Vus ces 7 derniers jours" },
    { kind = "group", label = "Groupe", title = "Dans mon groupe" },
}
local CHAPTERS = {
    { id = "faction", roman = "I", label = "Factions", field = "faction" },
    { id = "race", roman = "II", label = "Races", field = "race" },
    { id = "class", roman = "III", label = "Classes", field = "class" },
}

local function special(e, key, kind)
    if kind == "noted" then return e.noted or (e.note or "") ~= "" end
    if kind == "recent" then return (time() - (e.lastSeen or 0)) <= 7 * 86400 end
    if kind == "group" then return N.inGroup[key] and true or false end
    return true
end

-- Une fiche passe si elle est dans la sélection de CHAQUE chapitre (chapitre sans sélection : tout passe).
local function matches(e, key, filters, kind)
    if not special(e, key, kind or "all") then return false end
    for field, set in pairs(filters or {}) do
        if next(set) and not set[e[field] or "?"] then return false end
    end
    return true
end

-- Fiches retenues par les filtres et la recherche (nom, royaume, guilde, classe, note), en ordre alphabétique.
function N.Search(query, filters, kind)
    query = (query or ""):lower()
    local list = {}
    for key, e in pairs(store()) do
        if matches(e, key, filters, kind) then
            local hay = (key .. " " .. (e.guild or "") .. " " .. (e.class or "") .. " " .. (e.note or "")):lower()
            if query == "" or hay:find(query, 1, true) then list[#list + 1] = key end
        end
    end
    table.sort(list, function(a, b) return a:lower() < b:lower() end)
    return list
end

local function currentList() return N.Search(ui.query, ui.filters, ui.special) end

-- {valeur, nombre} d'un champ (faction, race, classe) parmi toutes les fiches : le sommaire se construit seul.
function N.Counts(field)
    local counts = {}
    for _, e in pairs(store()) do
        local v = e[field] or "?"
        counts[v] = (counts[v] or 0) + 1
    end
    local out = {}
    for v, n in pairs(counts) do out[#out + 1] = { v, n } end
    table.sort(out, function(a, b) return a[1] < b[1] end)
    return out
end

local function countSpecial(kind)
    local n = 0
    for key, e in pairs(store()) do if special(e, key, kind) then n = n + 1 end end
    return n
end

local function firstLetter(name)
    local c = (name or "?"):match("^[%z\1-\127\194-\244][\128-\191]*") or "?"
    return c:upper()
end

local function factionTag(f)
    if f == "Horde" then return "|cffa01818H|r" elseif f == "Alliance" then return "|cff1840a0A|r" end
    return ""
end

local function classRGB(classFile)
    local c = classFile and RAID_CLASS_COLORS and RAID_CLASS_COLORS[classFile]
    if c then return c.r, c.g, c.b end
    return 0.45, 0.35, 0.22
end

-- Une ligne cliquable écrite à l'encre (sommaire, liste).
local function inkRow(parent, width)
    local b = CreateFrame("Button", nil, parent)
    b:SetSize(width, 17)
    local hl = b:CreateTexture(nil, "HIGHLIGHT")
    hl:SetAllPoints()
    hl:SetColorTexture(0.62, 0.42, 0.14, 0.16)
    b.sel = b:CreateTexture(nil, "BACKGROUND")
    b.sel:SetAllPoints()
    b.sel:SetColorTexture(0.62, 0.42, 0.14, 0.28)
    b.sel:Hide()
    b.dot = b:CreateTexture(nil, "ARTWORK")
    b.dot:SetSize(7, 7)
    b.dot:SetPoint("LEFT", 3, 0)
    b.text = T.Text(b, 12, true)
    b.text:SetPoint("LEFT", 14, 0)
    b.text:SetPoint("RIGHT", -28, 0)
    b.text:SetWordWrap(false)
    b.right = T.Text(b, 11, true)
    b.right:SetPoint("RIGHT", -3, 0)
    b.right:SetJustifyH("RIGHT")
    b.right:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    return b
end

local function pool(list, parent, width, maker)
    return function(i)
        if not list[i] then list[i] = maker(parent, width) end
        return list[i]
    end
end

local function hideFrom(list, i)
    for k = i, #list do list[k]:Hide() end
end

-- Séparateur orné sous un titre.
local function divider(parent, width)
    local t = parent:CreateTexture(nil, "ARTWORK")
    t:SetTexture(NS.media .. "divider.tga")
    t:SetSize(width or 220, 18)
    t:SetVertexColor(0.55, 0.36, 0.14, 0.9)
    return t
end

-- Bouton « tourner la page » : coin de page du grimoire du jeu (présent dans toutes les versions).
local function pageTurn(parent, nextPage, onClick, tip)
    local b = CreateFrame("Button", nil, parent)
    b:SetSize(26, 26)
    local base = "Interface\\Buttons\\UI-SpellbookIcon-" .. (nextPage and "NextPage" or "PrevPage")
    b:SetNormalTexture(base .. "-Up")
    b:SetPushedTexture(base .. "-Down")
    b:SetDisabledTexture(base .. "-Disabled")
    b:SetHighlightTexture("Interface\\Buttons\\UI-Common-MouseHilight", "ADD")
    b:SetScript("OnClick", onClick)
    if tip then
        b:SetScript("OnEnter", function(self)
            GameTooltip:SetOwner(self, "ANCHOR_TOP")
            GameTooltip:AddLine(NS.Translate(type(tip) == "function" and tip() or tip), 1, 0.82, 0.38)
            GameTooltip:Show()
        end)
        b:SetScript("OnLeave", function() GameTooltip:Hide() end)
    end
    return b
end

local refresh, openPlayer, stepPlayer

---------------------------------------------------------------------------
-- Double page d'accueil : le sommaire (filtres) et la liste
---------------------------------------------------------------------------
local function selectionCount(set)
    local n = 0
    for _ in pairs(set) do n = n + 1 end
    return n
end

local function classColorOf(value)
    for _, e in pairs(store()) do
        if e.class == value and e.classFile then return classRGB(e.classFile) end
    end
end

local function drawChapter(p, ch, index)
    local box = p.chapters[index]
    local entries = N.Counts(ch.field)
    local set = ui.filters[ch.field]
    local perPage = CHAPTER_ROWS * 2
    local maxOffset = math.max(0, math.ceil((#entries - perPage) / 2) * 2)
    ui.offsets[ch.id] = math.max(0, math.min(ui.offsets[ch.id] or 0, maxOffset))
    local offset = ui.offsets[ch.id]
    local chosen = selectionCount(set)
    box.head.text:SetText(ch.roman .. ". " .. NS.Translate(ch.label))
    box.head.mark:SetText(chosen > 0 and string.format(NS.Translate("%d choisi(s) - effacer"), chosen) or "")
    box.up:SetShown(offset > 0)
    box.down:SetShown(offset < maxOffset)
    local row = pool(box.rows, box, 168, inkRow)
    local shown = 0
    for k = offset + 1, math.min(#entries, offset + perPage) do
        local entry = entries[k]
        shown = shown + 1
        local btn = row(shown)
        local col, line = (shown - 1) % 2, math.floor((shown - 1) / 2)
        btn:ClearAllPoints()
        btn:SetPoint("TOPLEFT", 8 + col * 172, -22 - line * 16)
        btn.text:SetText(NS.Translate(entry[1]))
        btn.right:SetText(tostring(entry[2]))
        local r, g, b
        if ch.field == "class" then r, g, b = classColorOf(entry[1]) end
        btn.dot:SetColorTexture(r or 0.45, g or 0.32, b or 0.15, (r and 1) or 0.5)
        local on = set[entry[1]] and true or false
        btn.sel:SetShown(on)
        btn.text:SetTextColor(on and 0.55 or T.INK[1], on and 0.16 or T.INK[2], on and 0.05 or T.INK[3])
        btn.value = entry[1]
        btn:SetScript("OnClick", function()
            set[entry[1]] = (not set[entry[1]]) and true or nil      -- clic : choisir / retirer
            ui.page, ui.view = 1, "home"
            refresh()
        end)
        btn:Show()
    end
    hideFrom(box.rows, shown + 1)
    box.empty:SetShown(#entries == 0)
end

local function drawSummary(p)
    for kind, b in pairs(p.special) do b:SetSelected(ui.special == kind) end
    for i, ch in ipairs(CHAPTERS) do drawChapter(p, ch, i) end
end

local function listTitle()
    local parts = {}
    for _, ch in ipairs(CHAPTERS) do
        local values = {}
        for v in pairs(ui.filters[ch.field]) do values[#values + 1] = NS.Translate(v) end
        table.sort(values)
        if #values > 0 then parts[#parts + 1] = table.concat(values, ", ") end
    end
    local base
    for _, s in ipairs(SPECIAL) do if s.kind == ui.special then base = NS.Translate(s.title) end end
    if #parts == 0 then return base or "" end
    local text = table.concat(parts, " · ")
    if ui.special ~= "all" then text = base .. " · " .. text end
    return text
end

local function drawList(p)
    local keys = currentList()
    -- suite de lignes : lettrine à chaque nouvelle initiale, puis les joueurs
    local items, last = {}, nil
    local players = store()
    for _, key in ipairs(keys) do
        local letter = firstLetter(players[key].name)
        if letter ~= last then items[#items + 1] = { letter = letter } last = letter end
        items[#items + 1] = { key = key }
    end
    local pages = math.max(1, math.ceil(#items / LIST_ROWS))
    ui.page = math.max(1, math.min(ui.page, pages))
    p.heading:SetText(listTitle())
    p.count:SetText(string.format(NS.Translate("%d fiche(s)"), #keys))
    local row = pool(p.rows, p, 340, inkRow)
    local first = (ui.page - 1) * LIST_ROWS
    local shown = 0
    for k = first + 1, math.min(#items, first + LIST_ROWS) do
        local item = items[k]
        shown = shown + 1
        local btn = row(shown)
        btn:ClearAllPoints()
        btn:SetPoint("TOPLEFT", 0, -78 - (shown - 1) * 17)
        btn.text:SetPoint("RIGHT", -60, 0)
        if item.letter then
            btn.text:SetFont(T.TitleFont(), 15, "")
            btn.text:SetTextColor(0.55, 0.22, 0.06)
            btn.text:SetText(item.letter)
            btn.right:SetText("")
            btn.dot:SetColorTexture(0, 0, 0, 0)
            btn.sel:Hide()
            btn:SetScript("OnClick", nil)
            btn:EnableMouse(false)
        else
            local e = players[item.key]
            btn.text:SetFont(T.BodyFont(), 12, "")
            btn.text:SetTextColor(T.INK[1], T.INK[2], T.INK[3])
            local mark = (e.rating == 1 and " |cff2e8b2e+|r") or (e.rating == -1 and " |cffb22222-|r") or ""
            btn.text:SetText(e.name .. " |cff7a6040" .. (e.realm or "") .. "|r" .. mark
                .. ((e.note or "") ~= "" and " |TInterface\\Buttons\\UI-GuildButton-PublicNote-Up:12|t" or ""))
            btn.right:SetText((e.level and (e.level .. " ") or "") .. factionTag(e.faction))
            btn.dot:SetColorTexture(classRGB(e.classFile))
            btn.sel:SetShown(item.key == ui.key)
            btn:EnableMouse(true)
            btn:SetScript("OnClick", function() openPlayer(item.key) end)
        end
        btn:Show()
    end
    hideFrom(p.rows, shown + 1)
    p.empty:SetShown(#keys == 0)
    p.prev:SetEnabled(ui.page > 1)
    p.next:SetEnabled(ui.page < pages)
    p.pageText:SetText(string.format("%d / %d", ui.page, pages))
end

---------------------------------------------------------------------------
-- Double page d'un joueur
---------------------------------------------------------------------------
-- Unité en jeu correspondant à la fiche (pour le portrait 3D) : cible, survol, focus, groupe, raid.
local function liveUnit(key)
    local units = { "target", "mouseover", "focus" }
    for i = 1, 4 do units[#units + 1] = "party" .. i end
    for i = 1, 40 do units[#units + 1] = "raid" .. i end
    for _, unit in ipairs(units) do
        local info = N.UnitInfo(unit)
        if info and N.Key(info.name, info.realm) == key then return unit end
    end
    return nil
end

local function drawProfile(p, key, e)
    p.name:SetText(e.name)
    p.realm:SetText(e.realm and ("— " .. e.realm .. " —") or "")
    local who = {}
    for _, part in ipairs({ e.level and (NS.Translate("Niveau") .. " " .. e.level) or false, e.race or false,
                            e.class or false }) do
        if part then who[#who + 1] = part end
    end
    p.who:SetText(table.concat(who, " "))
    p.who:SetTextColor(classRGB(e.classFile))
    -- portrait : modèle 3D si le joueur est à portée, sinon blason de sa classe
    local unit = liveUnit(key)
    if unit and p.model then
        p.model:Show()
        p.crest:Hide()
        p.crestNote:Hide()
        pcall(p.model.SetUnit, p.model, unit)
        pcall(p.model.SetFacing, p.model, 0.35)
    else
        if p.model then p.model:Hide() end
        p.crest:Show()
        p.crestNote:Show()
        local coords = e.classFile and CLASS_ICON_TCOORDS and CLASS_ICON_TCOORDS[e.classFile]
        if coords then
            p.crest:SetTexture("Interface\\TargetingFrame\\UI-Classes-Circles")
            p.crest:SetTexCoord(coords[1], coords[2], coords[3], coords[4])
        else
            p.crest:SetTexture(NS.media .. "icon.tga")
            p.crest:SetTexCoord(0, 1, 0, 1)
        end
    end
    -- blason de faction : « grand » (dans le coin, agrandi) ou « filigrane » (en transparence sur toute la page)
    local style = NS.AccountDB().settings.crestStyle or "grand"
    if e.faction == "Horde" or e.faction == "Alliance" then
        for _, t in ipairs({ p.faction, p.factionBig }) do
            t:SetTexture("Interface\\TargetingFrame\\UI-PVP-" .. e.faction)
            t:SetTexCoord(0, 0.62, 0, 0.62)
        end
        p.faction:SetShown(style ~= "filigrane")
        p.factionBig:SetShown(style == "filigrane")
    else
        p.faction:Hide()
        p.factionBig:Hide()
    end
    local lines = {}
    lines[#lines + 1] = NS.Translate("Faction") .. " : " .. (e.faction and NS.Translate(e.faction) or "?")
    lines[#lines + 1] = NS.Translate("Guilde") .. " : " .. (e.guild and ("<" .. e.guild .. ">") or "—")
    if e.guildRank then lines[#lines + 1] = NS.Translate("Rang") .. " : " .. e.guildRank end
    lines[#lines + 1] = string.format(NS.Translate("Rencontré %d fois"), e.seen or 1)
    lines[#lines + 1] = NS.Translate("Première fois") .. " : " .. (e.firstSeen and date("%d/%m/%Y", e.firstSeen) or "?")
    lines[#lines + 1] = NS.Translate("Dernière fois") .. " : " .. T.Ago(e.lastSeen)
    if e.lastZone and e.lastZone ~= "" then
        lines[#lines + 1] = NS.Translate("Lieu") .. " : " .. e.lastZone
    end
    if N.inGroup[key] then lines[#lines + 1] = "|cff2e6b2e" .. NS.Translate("Dans votre groupe") .. "|r" end
    p.details:SetText(table.concat(lines, "\n"))
    local hist = {}
    for i = #(e.history or {}), math.max(1, #(e.history or {}) - 5), -1 do
        local h = e.history[i]
        hist[#hist + 1] = string.format("%s — %s (%s)", date("%d/%m %H:%M", h.t), (h.zone ~= "" and h.zone) or "?",
            NS.Translate(h.ctx or "?"))
    end
    p.history:SetText(#hist > 0 and table.concat(hist, "\n") or NS.Translate("Aucune rencontre notée."))
end

local function drawNotes(p, key, e)
    p.noteBox:SetText(e.note or "")
    for value, b in pairs(p.rate) do b:SetSelected((e.rating or 0) == value) end
    p.edited:SetText(e.noteEdited and (NS.Translate("Écrit") .. " " .. T.Ago(e.noteEdited)) or "")
    p.remove.armed = nil
    p.remove:SetLabel("Retirer du carnet")
end

---------------------------------------------------------------------------
-- Construction
---------------------------------------------------------------------------
local function pageFrame(parent, left)
    local p = CreateFrame("Frame", nil, parent)
    p:SetSize(352, 372)
    p:SetPoint("TOPLEFT", left and 52 or 476, -30)
    return p
end

local function footer(p, number)
    local n = T.Text(p, 11, true)
    n:SetPoint("BOTTOM", 0, 6)
    n:SetJustifyH("CENTER")
    n:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    n:SetText("— " .. number .. " —")
    return n
end

-- Cuir de la couverture : trois au choix (réglage du compte, /ha carnet cuir, menu de l'icône).
N.LEATHERS = {
    { id = "sellier", label = "Grainé, couture sellier or" },
    { id = "patine", label = "Patiné, filets estampés, fil ivoire" },
    { id = "bordeaux", label = "Bordeaux ancien, couture or" },
}

function N.Leather()
    local id = NS.AccountDB().settings.leather
    for _, l in ipairs(N.LEATHERS) do if l.id == id then return l end end
    return N.LEATHERS[1]
end

function N.LeatherFile()
    return NS.media .. "book_" .. N.Leather().id .. ".tga"
end

function N.SetLeather(id)
    local found
    for _, l in ipairs(N.LEATHERS) do if l.id == id then found = l end end
    if not found then return false end
    NS.AccountDB().settings.leather = found.id
    if book then book.leather:SetTexture(N.LeatherFile()) end
    NS.Log("Carnet : cuir « " .. found.label .. " ».")
    return true
end

function N.CycleLeather()
    local current = N.Leather().id
    for i, l in ipairs(N.LEATHERS) do
        if l.id == current then return N.SetLeather(N.LEATHERS[i % #N.LEATHERS + 1].id) end
    end
end

local function build()
    if book then return end
    local f = CreateFrame("Frame", "HermesAssistantNotebook", UIParent)
    f:SetSize(880, 440)
    f:SetPoint("CENTER", 0, 40)
    f:SetFrameStrata("HIGH")
    f:SetClampedToScreen(true)
    f:SetMovable(true)
    f:EnableMouse(true)
    f:RegisterForDrag("LeftButton")
    f:SetScript("OnDragStart", T.DragStart)
    f:SetScript("OnDragStop", f.StopMovingOrSizing)
    T.Resizable(f, { scale = true })
    local tex = f:CreateTexture(nil, "BACKGROUND")
    tex:SetAllPoints()
    tex:SetTexture(N.LeatherFile())
    f.leather = tex
    -- coins d'ornement de la couverture (teintés selon le métal du thème)
    local corners = { TOPLEFT = { 0, 1, 0, 1 }, TOPRIGHT = { 1, 0, 0, 1 },
                      BOTTOMLEFT = { 0, 1, 1, 0 }, BOTTOMRIGHT = { 1, 0, 1, 0 } }
    for point, c in pairs(corners) do
        local t = f:CreateTexture(nil, "BORDER")
        t:SetTexture(NS.media .. "corner.tga")
        T.TintGold(t)
        t:SetSize(45, 45)
        t:SetTexCoord(c[1], c[2], c[3], c[4])
        t:SetPoint(point, point:find("LEFT") and 2 or -2, point:find("TOP") and -2 or 2)
    end
    local ribbon = f:CreateTexture(nil, "OVERLAY")           -- signet rouge qui dépasse en haut de la reliure
    ribbon:SetTexture(NS.media .. "ribbon.tga")
    ribbon:SetSize(22, 88)
    ribbon:SetPoint("TOP", f, "TOP", 18, 10)
    if UISpecialFrames then table.insert(UISpecialFrames, "HermesAssistantNotebook") end
    local close = T.CloseButton(f, nil, { 0.42, 0.20, 0.10 })   -- contour couleur du cuir
    close:SetPoint("TOPRIGHT", -2, -2)
    book = f

    -- accueil, page de gauche : le sommaire
    local hl = pageFrame(f, true)
    hl.title = T.InkTitle(hl, 22)
    hl.title:SetPoint("TOP", 0, -4)
    hl.title:SetText(NS.Translate("Carnet des rencontres"))
    local d1 = divider(hl, 230)
    d1:SetPoint("TOP", 0, -30)
    hl.special = {}
    for i, sp in ipairs(SPECIAL) do
        local b = T.Button(hl, sp.label, 82, function()
            if ui.special == sp.kind then return end
            ui.special, ui.page, ui.view = sp.kind, 1, "home"
            refresh()
        end, true)
        b:SetPoint("TOPLEFT", (i - 1) * 90, -42)
        b:SetScript("OnEnter", function(self)
            GameTooltip:SetOwner(self, "ANCHOR_TOP")
            GameTooltip:AddLine(NS.Translate(sp.title), 1, 0.82, 0.38)
            GameTooltip:AddLine(string.format(NS.Translate("%d fiche(s)"), countSpecial(sp.kind)), 0.9, 0.9, 0.9)
            GameTooltip:Show()
        end)
        b:SetScript("OnLeave", function() GameTooltip:Hide() end)
        hl.special[sp.kind] = b
    end
    -- les trois chapitres, toujours ouverts, se partagent la page à parts égales
    hl.chapters = {}
    local top, height = -70, 90
    for i, ch in ipairs(CHAPTERS) do
        local box = CreateFrame("Frame", nil, hl)
        box:SetSize(352, height)
        box:SetPoint("TOPLEFT", 0, top - (i - 1) * height)
        box.head = CreateFrame("Button", nil, box)
        box.head:SetSize(300, 20)
        box.head:SetPoint("TOPLEFT")
        box.head.text = T.InkTitle(box.head, 15)
        box.head.text:SetPoint("LEFT", 0, 0)
        box.head.mark = T.Text(box.head, 10, true)
        box.head.mark:SetPoint("LEFT", box.head.text, "RIGHT", 10, -1)
        box.head.mark:SetTextColor(0.55, 0.20, 0.08)
        box.head:SetScript("OnClick", function()
            wipe(ui.filters[ch.field])                            -- clic sur le titre : tout décocher
            ui.page = 1
            refresh()
        end)
        local function arrow(dir, x)
            local b = CreateFrame("Button", nil, box)
            b:SetSize(18, 18)
            b:SetPoint("TOPRIGHT", x, -1)
            b:SetNormalTexture("Interface\\Buttons\\Arrow-" .. dir .. "-Up")
            b:SetPushedTexture("Interface\\Buttons\\Arrow-" .. dir .. "-Down")
            b:SetScript("OnClick", function()
                ui.offsets[ch.id] = (ui.offsets[ch.id] or 0) + (dir == "Up" and -2 or 2)
                refresh()
            end)
            return b
        end
        box.up, box.down = arrow("Up", -20), arrow("Down", 0)
        box.rows = {}
        box.empty = T.Text(box, 11, true)
        box.empty:SetPoint("TOPLEFT", 14, -24)
        box.empty:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
        box.empty:SetText(NS.Translate("(aucune fiche)"))
        box:EnableMouseWheel(true)
        box:SetScript("OnMouseWheel", function(_, delta)
            ui.offsets[ch.id] = (ui.offsets[ch.id] or 0) - delta * 2
            refresh()
        end)
        hl.chapters[i] = box
    end
    footer(hl, 1)
    f.homeLeft = hl

    -- accueil, page de droite : la liste alphabétique
    local hr = pageFrame(f, false)
    hr.heading = T.InkTitle(hr, 18)
    hr.heading:SetPoint("TOPLEFT", 0, -4)
    hr.heading:SetWidth(240)
    hr.heading:SetJustifyH("LEFT")
    hr.count = T.Text(hr, 11, true)
    hr.count:SetPoint("TOPRIGHT", 0, -8)
    hr.count:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    local search = T.EditBox(hr, 352, true)
    search:SetPoint("TOPLEFT", 0, -34)
    local hint = T.Text(search, 11, true)
    hint:SetPoint("LEFT", 6, 0)
    hint:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3], 0.75)
    hint:SetText(NS.Translate("Recherche rapide : pseudo, guilde, note..."))
    search:SetScript("OnTextChanged", function(self, userInput)
        hint:SetShown(self:GetText() == "" and not self:HasFocus())
        if userInput then
            ui.query, ui.page = self:GetText(), 1                  -- la recherche porte sur ce qui est coché
            refresh()
        end
    end)
    search:SetScript("OnEditFocusGained", function() hint:Hide() end)
    search:SetScript("OnEditFocusLost", function(self) hint:SetShown(self:GetText() == "") end)
    search:SetScript("OnEnterPressed", function(self)
        self:ClearFocus()
        local keys = currentList()
        if #keys == 1 then openPlayer(keys[1]) end           -- un seul résultat : on l'ouvre
    end)
    hr.search = search
    local d2 = divider(hr, 200)
    d2:SetPoint("TOP", 0, -58)
    hr.rows = {}
    hr.empty = T.Text(hr, 12, true)
    hr.empty:SetPoint("TOP", 0, -110)
    hr.empty:SetWidth(320)
    hr.empty:SetJustifyH("CENTER")
    hr.empty:SetText(NS.Translate("Aucune fiche ici.\nClic droit sur le portrait d'un joueur, puis « Ajouter au carnet »."))
    hr.prev = pageTurn(hr, false, function() ui.page = ui.page - 1 refresh() end)
    hr.prev:SetPoint("BOTTOMLEFT", 0, 0)
    hr.next = pageTurn(hr, true, function() ui.page = ui.page + 1 refresh() end)
    hr.next:SetPoint("BOTTOMLEFT", 110, 0)
    hr.pageText = T.Text(hr, 11, true)
    hr.pageText:SetPoint("LEFT", hr.prev, "RIGHT", 6, 0)
    hr.pageText:SetWidth(76)
    hr.pageText:SetJustifyH("CENTER")
    footer(hr, 2)
    f.homeRight = hr

    -- fiche, page de gauche : le profil
    local pl = pageFrame(f, true)
    pl.name = T.InkTitle(pl, 26)
    pl.name:SetPoint("TOP", 0, -2)
    pl.realm = T.Text(pl, 11, true)
    pl.realm:SetPoint("TOP", 0, -32)
    pl.realm:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    pl.who = T.Text(pl, 13, true, "")
    pl.who:SetPoint("TOP", 0, -48)
    local d3 = divider(pl, 230)
    d3:SetPoint("TOP", 0, -64)
    local frameBox = CreateFrame("Frame", nil, pl)
    frameBox:SetSize(150, 186)
    frameBox:SetPoint("TOPLEFT", 0, -88)
    local fb = frameBox:CreateTexture(nil, "BACKGROUND")
    fb:SetAllPoints()
    fb:SetColorTexture(0.30, 0.20, 0.10, 0.16)
    T.Border(frameBox, 0)
    local okModel, model = pcall(CreateFrame, "PlayerModel", nil, frameBox)
    if okModel and model then
        model:SetPoint("TOPLEFT", 3, -3)
        model:SetPoint("BOTTOMRIGHT", -3, 3)
        model:EnableMouse(true)
        model:SetScript("OnMouseDown", function(self) self.dragX = GetCursorPosition() end)
        model:SetScript("OnMouseUp", function(self) self.dragX = nil end)
        model:SetScript("OnUpdate", function(self)
            if not self.dragX then return end
            local x = GetCursorPosition()
            pcall(self.SetFacing, self, (self:GetFacing() or 0) + (x - self.dragX) / 60)
            self.dragX = x
        end)
        pl.model = model
    end
    pl.crest = frameBox:CreateTexture(nil, "ARTWORK")
    pl.crest:SetSize(96, 96)
    pl.crest:SetPoint("CENTER", 0, 12)
    pl.crestNote = T.Text(frameBox, 10, true)
    pl.crestNote:SetPoint("BOTTOM", 0, 6)
    pl.crestNote:SetWidth(140)
    pl.crestNote:SetJustifyH("CENTER")
    pl.crestNote:SetText(NS.Translate("Portrait visible quand ce joueur est à portée"))
    pl.faction = pl:CreateTexture(nil, "ARTWORK")
    pl.faction:SetSize(64, 64)
    pl.faction:SetPoint("TOPRIGHT", 4, 6)
    pl.factionBig = pl:CreateTexture(nil, "BACKGROUND")
    pl.factionBig:SetSize(300, 300)
    pl.factionBig:SetPoint("CENTER", 0, -14)
    pl.factionBig:SetAlpha(0.13)
    -- clic sur le coin du blason : passe d'une présentation à l'autre
    local crest = CreateFrame("Button", nil, pl)
    crest:SetSize(64, 64)
    crest:SetPoint("TOPRIGHT", 4, 6)
    crest:SetScript("OnClick", function()
        N.SetCrestStyle(NS.AccountDB().settings.crestStyle == "filigrane" and "grand" or "filigrane")
    end)
    crest:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_LEFT")
        GameTooltip:AddLine(NS.Translate("Blason : grand ou en filigrane (clic)"), 1, 0.82, 0.38)
        GameTooltip:Show()
    end)
    crest:SetScript("OnLeave", function() GameTooltip:Hide() end)
    pl.crestButton = crest
    pl.details = T.Text(pl, 12, true)
    pl.details:SetPoint("TOPLEFT", frameBox, "TOPRIGHT", 12, -2)
    pl.details:SetWidth(186)
    pl.details:SetSpacing(9)
    local hTitle = T.InkTitle(pl, 14)
    hTitle:SetPoint("TOPLEFT", 0, -284)
    hTitle:SetText(NS.Translate("Rencontres"))
    pl.history = T.Text(pl, 11, true)
    pl.history:SetPoint("TOPLEFT", 0, -302)
    pl.history:SetWidth(350)
    pl.history:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    pl.history:SetMaxLines(4)
    footer(pl, 3)
    pl.back = pageTurn(pl, false, function() stepPlayer(-1) end, function() return N.NeighbourLabel(-1) end)
    pl.back:SetPoint("BOTTOMLEFT", 0, 2)
    -- « Chapitres » : retour direct au sommaire, à côté de « Précédent »
    local chapters = CreateFrame("Button", nil, pl)
    chapters:SetSize(24, 24)
    chapters:SetPoint("LEFT", pl.back, "RIGHT", 6, 0)
    local icon = chapters:CreateTexture(nil, "ARTWORK")
    icon:SetAllPoints()
    icon:SetTexture("Interface\\Icons\\INV_Misc_Book_09")
    icon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
    chapters:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square", "ADD")
    chapters:SetScript("OnClick", function() ui.view, ui.page = "home", 1 refresh() end)
    chapters:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_TOP")
        GameTooltip:AddLine(NS.Translate("Chapitres"), 1, 0.82, 0.38)
        GameTooltip:Show()
    end)
    chapters:SetScript("OnLeave", function() GameTooltip:Hide() end)
    pl.chapters = chapters
    f.playerLeft = pl

    -- fiche, page de droite : ce que vous renseignez
    local pr = pageFrame(f, false)
    local nTitle = T.InkTitle(pr, 22)
    nTitle:SetPoint("TOP", 0, -4)
    nTitle:SetText(NS.Translate("Mes notes"))
    local d4 = divider(pr, 200)
    d4:SetPoint("TOP", 0, -30)
    local rTitle = T.Text(pr, 11, true)
    rTitle:SetPoint("TOPLEFT", 0, -54)
    rTitle:SetText(NS.Translate("Appréciation"))
    pr.rate = {}
    local rx = 86
    for _, value in ipairs({ 1, 0, -1 }) do
        local b = T.Button(pr, RATINGS[value][1], 84, function()
            local e = ui.key and store()[ui.key]
            if e then e.rating, e.noted = value, true refresh() end
        end, true)
        b:SetPoint("TOPLEFT", rx, -50)
        pr.rate[value] = b
        rx = rx + 88
    end
    -- papier ligné : une ligne d'encre pâle tous les 14 pixels, la note s'écrit dessus
    local paper = CreateFrame("ScrollFrame", nil, pr)
    paper:SetPoint("TOPLEFT", 0, -84)
    paper:SetSize(352, 224)
    for k = 1, 16 do
        local l = pr:CreateTexture(nil, "BORDER")
        l:SetColorTexture(0.42, 0.28, 0.12, 0.22)
        l:SetSize(352, 1)
        l:SetPoint("TOPLEFT", paper, "TOPLEFT", 0, -k * 14 - 2)
    end
    local margin = pr:CreateTexture(nil, "BORDER")
    margin:SetColorTexture(0.70, 0.20, 0.15, 0.35)
    margin:SetSize(1, 224)
    margin:SetPoint("TOPLEFT", paper, "TOPLEFT", 22, 0)
    local box = CreateFrame("EditBox", nil, paper)
    box:SetMultiLine(true)
    box:SetAutoFocus(false)
    box:SetMaxLetters(3000)
    box:SetWidth(322)
    box:SetFont(T.BodyFont(), 12, "")
    box:SetTextColor(0.16, 0.10, 0.30)                     -- encre bleu-noir, comme écrite à la plume
    box:SetTextInsets(28, 4, 4, 4)
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    box:SetScript("OnTextChanged", function(self, userInput)
        if not userInput or not ui.key then return end
        local e = store()[ui.key]
        if e then
            e.note, e.noteEdited = self:GetText(), time()
            if e.note ~= "" then e.noted = true end
        end
        N.dirtyList = true
    end)
    box:SetScript("OnCursorChanged", function(_, _, y, _, h)
        local top = paper:GetVerticalScroll()
        if -y < top then paper:SetVerticalScroll(-y)
        elseif -y + h > top + paper:GetHeight() then paper:SetVerticalScroll(-y + h - paper:GetHeight()) end
    end)
    paper:SetScrollChild(box)
    paper:EnableMouse(true)
    paper:SetScript("OnMouseDown", function() box:SetFocus() end)
    paper:EnableMouseWheel(true)
    paper:SetScript("OnMouseWheel", function(self, delta)
        local max = math.max(0, box:GetHeight() - self:GetHeight())
        self:SetVerticalScroll(math.max(0, math.min(max, self:GetVerticalScroll() - delta * 14)))
    end)
    pr.noteBox = box
    pr.edited = T.Text(pr, 10, true)
    pr.edited:SetPoint("TOPRIGHT", paper, "BOTTOMRIGHT", 0, -2)
    pr.edited:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    local whisper = T.Button(pr, "Chuchoter", 84, function()
        local e = ui.key and store()[ui.key]
        if not e then return end
        local target = e.name .. ((e.realm and e.realm ~= myRealm()) and ("-" .. e.realm) or "")
        if ChatFrame_SendTell then ChatFrame_SendTell(target)
        elseif ChatFrameUtil and ChatFrameUtil.SendTell then ChatFrameUtil.SendTell(target) end
    end, true)
    whisper:SetPoint("TOPLEFT", 0, -326)
    local invite = T.Button(pr, "Inviter", 70, function()
        local e = ui.key and store()[ui.key]
        if not e then return end
        local target = e.name .. ((e.realm and e.realm ~= myRealm()) and ("-" .. e.realm) or "")
        if C_PartyInfo and C_PartyInfo.InviteUnit then pcall(C_PartyInfo.InviteUnit, target)
        elseif InviteUnit then pcall(InviteUnit, target) end
    end, true)
    invite:SetPoint("LEFT", whisper, "RIGHT", 6, 0)
    pr.remove = T.Button(pr, "Retirer du carnet", 126, function()
        if not ui.key then return end
        if pr.remove.armed then
            store()[ui.key] = nil
            ui.key, ui.view = nil, "home"
            refresh()
        else
            pr.remove.armed = true                   -- second clic pour confirmer : rien ne s'efface par mégarde
            pr.remove:SetLabel("Confirmer ?")
            C_Timer.After(3, function() pr.remove.armed = nil pr.remove:SetLabel("Retirer du carnet") end)
        end
    end, true)
    pr.remove:SetPoint("TOPRIGHT", 0, -326)
    footer(pr, 4)
    pr.next = pageTurn(pr, true, function() stepPlayer(1) end, function() return N.NeighbourLabel(1) end)
    pr.next:SetPoint("BOTTOMRIGHT", 0, 2)
    f.playerRight = pr

    -- double page de fin de liste : la gauche reste vierge (place pour plus tard)
    local el = pageFrame(f, true)
    footer(el, 5)
    f.endLeft = el
    local er = pageFrame(f, false)
    er.title = T.InkTitle(er, 22)
    er.title:SetPoint("TOP", 0, -120)
    er.title:SetText(NS.Translate("Fin de la liste"))
    local d5 = divider(er, 200)
    d5:SetPoint("TOP", 0, -148)
    er.count = T.Text(er, 12, true)
    er.count:SetPoint("TOP", 0, -172)
    er.count:SetJustifyH("CENTER")
    er.count:SetTextColor(T.INK_SOFT[1], T.INK_SOFT[2], T.INK_SOFT[3])
    er.back = pageTurn(er, false, function() stepPlayer(-1) end, function() return N.NeighbourLabel(-1) end)
    er.back:SetPoint("BOTTOMLEFT", 0, 2)
    er.home = T.Button(er, "Retour à la liste des chapitres", 220, function()
        ui.view, ui.page = "home", 1
        refresh()
    end, true)
    er.home:SetPoint("BOTTOMRIGHT", 0, 4)
    footer(er, 6)
    f.endRight = er

    f:SetScript("OnShow", function() refresh() end)
    f:Hide()
end

refresh = function()
    if not book or not book:IsShown() then return end
    local view = ui.view
    book.homeLeft:SetShown(view == "home")
    book.homeRight:SetShown(view == "home")
    book.playerLeft:SetShown(view == "player")
    book.playerRight:SetShown(view == "player")
    book.endLeft:SetShown(view == "end")
    book.endRight:SetShown(view == "end")
    if view == "home" then
        drawSummary(book.homeLeft)
        drawList(book.homeRight)
    elseif view == "end" then
        book.endRight.count:SetText(string.format(NS.Translate("%d fiche(s) dans cette liste"), #currentList()))
    else
        local e = ui.key and store()[ui.key]
        if not e then ui.view = "home" return refresh() end
        drawProfile(book.playerLeft, ui.key, e)
        drawNotes(book.playerRight, ui.key, e)
    end
    N.dirtyList = false
end

openPlayer = function(key)
    ui.view, ui.key = "player", key
    refresh()
end

-- Blason de faction de la fiche : « grand » (coin de la page) ou « filigrane » (en transparence, toute la page).
function N.SetCrestStyle(style)
    NS.AccountDB().settings.crestStyle = (style == "filigrane") and "filigrane" or "grand"
    NS.Log("Carnet : blason de faction « " .. NS.AccountDB().settings.crestStyle .. " ».")
    refresh()
end

-- Fiche voisine dans la liste affichée (filtres + recherche) : -1 précédente, +1 suivante.
local function neighbour(delta)
    local keys = currentList()
    local index = ui.view == "end" and (#keys + 1) or 0
    if ui.view == "player" then                              -- depuis le sommaire : on part du début
        for i, k in ipairs(keys) do if k == ui.key then index = i end end
    end
    return keys, index + delta
end

function N.NeighbourLabel(delta)
    local keys, index = neighbour(delta)
    if index < 1 then return "Retour à la liste" end
    if index > #keys then return "Fin de la liste" end
    local e = store()[keys[index]]
    return (delta < 0 and "Précédent : " or "Suivant : ") .. (e and e.name or "?")
end

stepPlayer = function(delta)
    local keys, index = neighbour(delta)
    if index < 1 then ui.view = "home"
    elseif index > #keys then ui.view = "end"
    else ui.view, ui.key = "player", keys[index] end
    refresh()
end
N.Step = function(delta) stepPlayer(delta) end

function N.Open(key)
    build()
    book:Show()
    if key and store()[key] then
        -- la liste derrière la fiche : toutes les fiches, sans filtre
        for _, set in pairs(ui.filters) do wipe(set) end
        ui.special, ui.query = "all", ""
        book.homeRight.search:SetText("")
        openPlayer(key)
    else
        refresh()
    end
end

function N.Toggle()
    build()
    if book:IsShown() then book:Hide() else N.Open() end
end

function N.State() return ui end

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
    elseif (arg or ""):lower():match("^cuir") then
        local id = (arg or ""):lower():match("^cuir%s+(%S+)")
        if not (id and N.SetLeather(id)) then N.CycleLeather() end
    elseif (arg or ""):lower():match("^blason") then
        local style = (arg or ""):lower():match("^blason%s+(%S+)")
        if style ~= "grand" and style ~= "filigrane" then
            style = (s.crestStyle == "filigrane") and "grand" or "filigrane"
        end
        N.SetCrestStyle(style)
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
    if book and book:IsShown() and N.dirtyList then refresh() end
end)
