-- HermesAssistant.lua  (socle de l'addon 2.0 : export pour WoW Assistant ; les autres fichiers du .toc ajoutent
-- le carnet, le GPS, l'hôtel des ventes et le compteur, via l'espace de noms partagé NS, voir la fin du fichier)
-- Exporte dans HermesAssistantCharDB : personnage, équipement (avec infobulles), sacs,
-- quêtes, métiers + recettes, temps de jeu (/played), talents, grimoire, hauts faits,
-- collections du bataillon.
-- v1.5 : ne réécrit plus jamais de données vides (déconnexion / rechargement), nouvelles collectes
-- (monnaies, réputations, verrouillages, Grande Chambre forte, banques), analyses complètes
-- (hauts faits, statistiques, montures, mascottes, jouets, héritage, transmogrification) : /ha scan
-- RAPPEL : WoW n'écrit le fichier sur le disque qu'au /reload, /logout ou à la fermeture.
-- Option : /ha auto <minutes> déclenche un /reload automatique (prudent, voir plus bas).

local ADDON_NAME, NS = ...
NS = NS or {}
local A = {}

local MAX_ITEMS = 400
local MAX_QUESTS = 60
local MIN_AUTO_MINUTES = 2
local DEBOUNCE_SECONDS = 3
local TICK_SECONDS = 30
local PLAYED_REFRESH_SECONDS = 600

-- Emplacements d'équipement, dans l'ordre de la fenêtre de personnage
-- colonne gauche : tête, cou, épaules, dos, torse, chemise, tabard, poignets
-- colonne droite : mains, taille, jambes, pieds, anneau 1/2, bijou 1/2
-- bas : main droite, main gauche
-- 18 : arme à distance, baguette ou relique (Classic Era, TBC) ; vide depuis Mists of Pandaria
local EQUIP_SLOTS = { 1, 2, 3, 15, 5, 4, 19, 9, 10, 6, 7, 8, 11, 12, 13, 14, 16, 17, 18 }

-- Messages en jeu : français sur un client français, anglais sinon (1.12). Morceaux de phrases remplacés tels quels,
-- du plus long au plus court ; ce qui n'est pas dans la liste reste en français.
local EN_TEXT = {
    { " min (hors combat, hors instance, personnage à l'arrêt, seulement si quelque chose a changé).", " min (out of combat, outside instances, character standing still, only if something changed)." },
    { "Journal de combat activé (dossier Logs de WoW) : l'appli s'en sert pour le mode Focus.", "Combat log enabled (WoW Logs folder): the app uses it for Focus mode." },
    { "Sync auto désactivée (/ha auto 5 pour l'activer, /ha save pour forcer l'écriture)", "Auto sync disabled (/ha auto 5 to enable it, /ha save to force writing)" },
    { "Analyse terminée. Tapez /ha save pour envoyer les résultats à l'application.", "Scan finished. Type /ha save to send the results to the app." },
    { "Données enregistrées, rechargement de l'interface pour écrire le fichier...", "Data saved, reloading the interface to write the file..." },
    { "Usage : /ha way [carte] x y   (ex. /ha way 45.3 60.1 dans la zone actuelle)", "Usage: /ha way [map] x y   (e.g. /ha way 45.3 60.1 in the current zone)" },
    { "Synchronisation automatique (rechargement de l'interface)...", "Automatic sync (reloading the interface)..." },
    { "Analyse en cours (découpée pour ne pas gêner le jeu)...", "Scanning (in small steps so the game is not disturbed)..." },
    { " (ouvrez la fenêtre d'un métier pour les importer)", " (open a profession window to import them)" },
    { "Point de route impossible sur cette carte.", "No waypoint possible on this map." },
    { "Synchronisation automatique désactivée.", "Automatic sync disabled." },
    { "Synchronisation automatique toutes les ", "Automatic sync every " },
    { "Usage : /ha auto <minutes> (minimum ", "Usage: /ha auto <minutes> (minimum " },
    { "Journal de combat désactivé.", "Combat log disabled." },
    { "Aucune donnée de personnage.", "No character data." },
    { " onglets / hauts faits : ", " tabs / achievements: " },
    { " emplacements - Quêtes : ", " slots - Quests: " },
    { "Recettes enregistrées : ", "Recipes saved: " },
    { "Analyses : hauts faits ", "Scans: achievements " },
    { "Sync auto : toutes les ", "Auto sync: every " },
    { "Analyse déjà en cours.", "Scan already running." },
    { "Analyses possibles : ", "Possible scans: " },
    { " points / grimoire : ", " points / spellbook: " },
    { "Journal de combat : ", "Combat log: " },
    { " - Objets équipés : ", " - Equipped items: " },
    { " / verrouillages : ", " / lockouts: " },
    { " / Chambre forte : ", " / Great Vault: " },
    { " pts / montures : ", " pts / mounts: " },
    { ") ou /ha auto off", ") or /ha auto off" },
    { "Point de route : ", "Waypoint: " },
    { "Spécialisation : ", "Specialization: " },
    { " (tapez /ha scan)", " (type /ha scan)" },
    { " / réputations : ", " / reputations: " },
    { " avec infobulle", " with tooltip" },
    { "Temps de jeu : ", "Play time: " },
    { "pas encore reçu", "not received yet" },
    { "Équipement : ", "Gear: " },
    { " / mascottes ", " / pets " },
    { " - Métiers : ", " - Professions: " },
    { " / montures ", " / mounts " },
    { "Commandes : ", "Commands: " },
    { "Monnaies : ", "Currencies: " },
    { "Talents : ", "Talents: " },
    { " activités", " activities" },
    { " - Niveau ", " - Level " },
    { "désactivé", "disabled" },
    { " objets, ", " items, " },
    { "Sacs : ", "Bags: " },
    { "activé", "enabled" }
}

-- Anglais : phrase entière (NS.EN_EXACT, Locale.lua), sinon morceaux du plus long au plus court. Résultats en cache
-- (vidé à 2000 entrées, les compteurs changent sans cesse).
local EN_FRAGS, EN_CACHE, EN_CACHED = nil, {}, 0
local function enFragments()
    local seen, list = {}, {}
    for fr, en in pairs(NS.EN_EXACT or {}) do
        if #fr >= 8 or fr:sub(1, 1) == " " or fr:sub(-1) == " " then seen[fr] = true list[#list + 1] = { fr, en } end
    end
    for _, pair in ipairs(EN_TEXT) do
        if not seen[pair[1]] then seen[pair[1]] = true list[#list + 1] = pair end
    end
    table.sort(list, function(a, b) return #a[1] > #b[1] end)
    return list
end

local function Translate(s)
    if type(s) ~= "string" or s == "" or type(GetLocale) ~= "function" or GetLocale() == "frFR" then return s end
    local hit = EN_CACHE[s]
    if hit then return hit end
    local out = NS.EN_EXACT and NS.EN_EXACT[s]
    if not out then
        EN_FRAGS = EN_FRAGS or enFragments()
        out = s
        for _, pair in ipairs(EN_FRAGS) do
            local i, j = out:find(pair[1], 1, true)
            while i do
                out = out:sub(1, i - 1) .. pair[2] .. out:sub(j + 1)
                i, j = out:find(pair[1], i + #pair[2], true)
            end
        end
    end
    if EN_CACHED >= 2000 then EN_CACHE, EN_CACHED = {}, 0 end
    EN_CACHE[s], EN_CACHED = out, EN_CACHED + 1
    return out
end

local function Log(...)
    local parts = { ... }
    for k = 1, select("#", ...) do parts[k] = Translate(parts[k]) end
    print("|cff33ff99[HermesAssistant]|r", (unpack or table.unpack)(parts, 1, select("#", ...)))
end

-- Appel protégé : retourne les 5 premières valeurs, ou nil en cas d'erreur / fonction absente
local function try(fn, ...)
    if type(fn) ~= "function" then return nil end
    local ok, a, b, c, d, e, f, g, h = pcall(fn, ...)
    if ok then return a, b, c, d, e, f, g, h end
    return nil
end

local function round1(v)
    if type(v) ~= "number" then return 0 end
    return math.floor(v * 10 + 0.5) / 10
end

local function DB()
    HermesAssistantCharDB = HermesAssistantCharDB or {}
    return HermesAssistantCharDB
end


---------------------------------------------------------------------------
-- Utilitaires : chaînes compactes pour les grandes listes (champs ¦ / enregistrements ¶)
---------------------------------------------------------------------------
local FS, RS = "¦", "¶"

local function clean(v)
    if v == nil then return "" end
    if type(v) == "boolean" then return v and "1" or "0" end
    v = tostring(v)
    v = v:gsub("¦", " "):gsub("¶", " "):gsub("[\r\n\t]", " ")
    return v
end

local function join(...)
    local n = select("#", ...)
    local parts = {}
    for i = 1, n do parts[i] = clean((select(i, ...))) end
    return table.concat(parts, FS)
end

-- coupe à N octets sans laisser un caractère UTF-8 tronqué
local function trim(s, maxBytes)
    if type(s) ~= "string" then return "" end
    if #s <= maxBytes then return s end
    s = s:sub(1, maxBytes)
    s = s:gsub("[\192-\255][\128-\191]*$", "")
    return s
end

local function MarkScan(key)
    local db = DB()
    db.scanInfo = db.scanInfo or {}
    db.scanInfo[key] = time()
end

---------------------------------------------------------------------------
-- Spécialisation (plusieurs API possibles selon la version du jeu)
---------------------------------------------------------------------------
function A:GetSpecName()
    -- 1) index de spécialisation puis informations
    local apis = {
        { C_SpecializationInfo and C_SpecializationInfo.GetSpecialization,
          C_SpecializationInfo and C_SpecializationInfo.GetSpecializationInfo },
        { GetSpecialization, GetSpecializationInfo },
    }
    for _, pair in ipairs(apis) do
        local getIndex, getInfo = pair[1], pair[2]
        if getIndex and getInfo then
            local index = try(getIndex)
            if type(index) == "number" and index > 0 then
                local _, name = try(getInfo, index)
                if type(name) == "string" and name ~= "" then
                    return name
                end
            end
        end
    end
    -- 2) identifiant de spécialisation puis informations par identifiant
    local specID = (PlayerUtil and try(PlayerUtil.GetCurrentSpecID))
        or try(GetInspectSpecialization, "player")
    local byID = GetSpecializationInfoByID
        or (C_SpecializationInfo and C_SpecializationInfo.GetSpecializationInfoByID)
    if type(specID) == "number" and specID > 0 then
        local _, name = try(byID, specID)
        if type(name) == "string" and name ~= "" then return name end
    end
    -- 3) aide de l'interface
    if PlayerUtil and PlayerUtil.GetSpecName then
        local name = try(PlayerUtil.GetSpecName)
        if type(name) == "string" and name ~= "" then return name end
    end
    return ""
end

---------------------------------------------------------------------------
-- Collecte : personnage
---------------------------------------------------------------------------
function A:CollectCharacter()
    local name = try(UnitName, "player")
    if not name or name == "" then return nil end

    local race, raceFile = try(UnitRace, "player")
    local class, classFile = try(UnitClass, "player")

    local d = {
        name = name,
        titleName = try(UnitPVPName, "player") or name,   -- nom + titre, comme dans la fenêtre de personnage
        realm = NS.RealmName(),
        region = (GetCurrentRegionName and try(GetCurrentRegionName)) or "",   -- « EU », « US »… (API Battle.net)
        -- remises à zéro (horodatages) pour la routine de la semaine de WoW Assistant (1.10)
        weeklyReset = (C_DateAndTime and C_DateAndTime.GetSecondsUntilWeeklyReset
                       and (time() + (try(C_DateAndTime.GetSecondsUntilWeeklyReset) or 0))) or 0,
        dailyReset = (GetQuestResetTime and (time() + (try(GetQuestResetTime) or 0))) or 0,
        level = try(UnitLevel, "player") or 1,
        race = race or "",
        raceFile = raceFile or "",
        class = class or "",
        classFile = classFile or "",
        faction = try(UnitFactionGroup, "player") or "",
        sex = try(UnitSex, "player") or 0,
        xp = try(UnitXP, "player") or 0,
        xpMax = try(UnitXPMax, "player") or 0,
        restedXP = try(GetXPExhaustion) or 0,
        money = try(GetMoney) or 0,
        zone = try(GetZoneText) or "",
        subzone = try(GetSubZoneText) or "",
        specialization = A:GetSpecName(),
        customization = DB().customization,   -- retenue au dernier passage chez le barbier (Retail)
        ilvl = 0,
        stats = {},
        updated = time(),
    }

    if d.specialization == "" then
        local prev = DB().characterData
        if prev and prev.name == name and type(prev.specialization) == "string" then
            d.specialization = prev.specialization
        end
    end

    -- Niveau d'objet équipé
    local _, equipped = try(GetAverageItemLevel)
    if type(equipped) == "number" then
        d.ilvl = round1(equipped)
    end

    -- Caractéristiques principales
    local statKeys = { "strength", "agility", "stamina", "intellect", "spirit" }
    for i, key in ipairs(statKeys) do
        local _, effective = try(UnitStat, "player", i)
        d.stats[key] = effective or 0
    end

    -- Armure et améliorations (critique, hâte, maîtrise, polyvalence)
    local _, armor = try(UnitArmor, "player")
    d.armor = armor or 0
    d.crit = round1(try(GetCritChance))
    d.haste = round1(try(GetHaste))
    d.mastery = round1(try(GetMasteryEffect))
    local vers = (try(GetCombatRatingBonus, CR_VERSATILITY_DAMAGE_DONE) or 0)
               + (try(GetVersatilityBonus, CR_VERSATILITY_DAMAGE_DONE) or 0)
    d.versatility = round1(vers)

    return d
end

-- Classic Era / TBC : pas de GetProfessions. Les métiers sont des lignes de compétence : les principaux peuvent être
-- abandonnés ; les secondaires (cuisine, secourisme, pêche) sont sous l'en-tête qui suit celui des principaux.
function A:CollectSkillLineProfessions()
    local list = {}
    if type(GetNumSkillLines) ~= "function" or type(GetSkillLineInfo) ~= "function" then return list end
    local rows, header, primaryHeader = {}, 0, nil
    for i = 1, (try(GetNumSkillLines) or 0) do
        local name, isHeader, _, rank, _, _, maxRank, abandonable = try(GetSkillLineInfo, i)
        if isHeader then
            header = header + 1
        elseif name then
            rows[#rows + 1] = { name = name, level = rank or 0, max = maxRank or 0, header = header }
            if abandonable and not primaryHeader then primaryHeader = header end
        end
    end
    for _, r in ipairs(rows) do
        if primaryHeader and (r.header == primaryHeader or r.header == primaryHeader + 1) then
            list[#list + 1] = { name = r.name, level = r.level, max = r.max }
        end
    end
    return list
end

function A:CollectProfessions()
    local list = {}
    if type(GetProfessions) ~= "function" then return self:CollectSkillLineProfessions() end
    local p1, p2, archaeology, fishing, cooking = try(GetProfessions)
    local indices = { p1, p2, archaeology, fishing, cooking }
    for i = 1, 5 do
        local idx = indices[i]
        if idx then
            local name, _, skill, maxSkill = try(GetProfessionInfo, idx)
            if name then
                list[#list + 1] = { name = name, level = skill or 0, max = maxSkill or 0 }
            end
        end
    end
    return list
end

---------------------------------------------------------------------------
-- Collecte : équipement + infobulles
---------------------------------------------------------------------------
local function hexColor(c)
    if type(c) ~= "table" or type(c.r) ~= "number" then return "ffffff" end
    return string.format("%02x%02x%02x",
        math.floor(c.r * 255 + 0.5), math.floor((c.g or 1) * 255 + 0.5), math.floor((c.b or 1) * 255 + 0.5))
end

-- Lignes de l'infobulle d'un objet équipé : { {l = gauche, r = droite, c = "rrggbb"}, ... }
function A:GetTooltipLines(slot)
    local lines = {}

    -- 1) API moderne
    if C_TooltipInfo and C_TooltipInfo.GetInventoryItem then
        local data = try(C_TooltipInfo.GetInventoryItem, "player", slot)
        if type(data) == "table" and type(data.lines) == "table" then
            if TooltipUtil and TooltipUtil.SurfaceArgs then pcall(TooltipUtil.SurfaceArgs, data) end
            for _, line in ipairs(data.lines) do
                if TooltipUtil and TooltipUtil.SurfaceArgs then pcall(TooltipUtil.SurfaceArgs, line) end
                local l, r = line.leftText, line.rightText
                if type(l) ~= "string" then l = "" end
                if type(r) ~= "string" then r = "" end
                if l ~= "" or r ~= "" then
                    lines[#lines + 1] = { l = l, r = r, c = hexColor(line.leftColor) }
                    if #lines >= 40 then break end
                end
            end
        end
    end
    if #lines > 0 then return lines end

    -- 2) Repli : lecture d'une infobulle cachée
    pcall(function()
        local tip = A.scanTip
        if not tip then
            tip = CreateFrame("GameTooltip", "HermesAssistantScanTip", UIParent, "GameTooltipTemplate")
            A.scanTip = tip
        end
        tip:SetOwner(UIParent, "ANCHOR_NONE")
        tip:ClearLines()
        tip:SetInventoryItem("player", slot)
        for i = 1, tip:NumLines() do
            local left = _G["HermesAssistantScanTipTextLeft" .. i]
            local right = _G["HermesAssistantScanTipTextRight" .. i]
            local l = left and left:GetText() or ""
            local r = right and right:GetText() or ""
            if type(l) ~= "string" then l = "" end
            if type(r) ~= "string" then r = "" end
            if l ~= "" or r ~= "" then
                local cr, cg, cb = 1, 1, 1
                if left then cr, cg, cb = left:GetTextColor() end
                lines[#lines + 1] = { l = l, r = r, c = hexColor({ r = cr, g = cg, b = cb }) }
                if #lines >= 40 then break end
            end
        end
    end)
    return lines
end

-- Apparence affichée d'un emplacement (Retail) : transmogrification appliquée, sinon l'objet lui-même.
local function transmogOf(slot)
    if not (C_Transmog and C_Transmog.GetSlotVisualInfo and TransmogUtil and TransmogUtil.GetTransmogLocation
            and Enum and Enum.TransmogType and Enum.TransmogModification) then return nil end
    local loc = try(TransmogUtil.GetTransmogLocation, slot, Enum.TransmogType.Appearance,
                    Enum.TransmogModification.Main)
    if not loc then return nil end
    local r = { NS.tryAll(C_Transmog.GetSlotVisualInfo, loc) }
    local base, applied, hidden
    if type(r[1]) == "table" then
        base, applied, hidden = r[1].baseSourceID, r[1].appliedSourceID, r[1].isHideVisual
    else                                    -- ancienne forme : base, visuel, appliqué, visuel, …, masqué (8e)
        base, applied, hidden = r[1], r[3], r[8]
    end
    local source = ((tonumber(applied) or 0) > 0) and applied or base
    return tonumber(source) or 0, hidden and true or false
end

function A:CollectEquipment(force)
    local out = {}
    A.tooltipCache = A.tooltipCache or {}
    local level = try(UnitLevel, "player") or 0

    for _, slot in ipairs(EQUIP_SLOTS) do
        local link = try(GetInventoryItemLink, "player", slot)
        if type(link) == "string" then
            local itemString = link:match("|H(item:[^|]*)|h")
            local itemID = itemString and tonumber(itemString:match("^item:(%d+)"))
            if itemID then
                -- L'infobulle ne change que si l'objet ou le niveau change : on la met en cache
                local key = itemString .. "@" .. level
                local cached = A.tooltipCache[slot]
                if force or not cached or cached.key ~= key then
                    cached = { key = key, lines = A:GetTooltipLines(slot) }
                    A.tooltipCache[slot] = cached
                end

                local ilvl
                if ItemLocation and C_Item and C_Item.GetCurrentItemLevel then
                    local loc = try(ItemLocation.CreateFromEquipmentSlot, ItemLocation, slot)
                    if loc then ilvl = try(C_Item.GetCurrentItemLevel, loc) end
                end
                if not ilvl then ilvl = (try(GetDetailedItemLevelInfo, link)) end

                local cur, max = try(GetInventoryItemDurability, slot)
                local appearance, hiddenVisual = transmogOf(slot)
                out[#out + 1] = {
                    appearance = appearance,     -- apparence affichée (transmogrification) : vue 3D locale
                    hiddenVisual = hiddenVisual,
                    slot = slot,
                    id = itemID,
                    name = link:match("%[(.-)%]") or "",
                    itemString = itemString,   -- sert à fabriquer le lien Wowhead (id, bonus, gemmes, enchant)
                    quality = try(GetInventoryItemQuality, "player", slot) or 1,
                    ilvl = ilvl or 0,
                    icon = try(GetInventoryItemTexture, "player", slot),
                    durability = cur,
                    maxDurability = max,
                    tooltip = cached.lines,
                }
            end
        else
            A.tooltipCache[slot] = nil
        end
    end
    return out
end

---------------------------------------------------------------------------
-- Collecte : sacs et quêtes
---------------------------------------------------------------------------
function A:CollectInventory()
    local inv = { capacity = 0, used = 0, items = {} }
    if not C_Container then return inv end

    local instant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
    local lastBag = NUM_TOTAL_EQUIPPED_BAG_SLOTS or NUM_BAG_SLOTS or 4
    local byId = {}

    inv.bags = {}
    for bag = 0, lastBag do
        local slots = try(C_Container.GetContainerNumSlots, bag) or 0
        local free = try(C_Container.GetContainerNumFreeSlots, bag) or 0
        inv.capacity = inv.capacity + slots
        inv.used = inv.used + (slots - free)
        -- chaque sac tel qu'en jeu : l'objet sac (rien pour le sac à dos) et ses emplacements dans l'ordre
        local bagItem = 0
        if bag > 0 and C_Container.ContainerIDToInventoryID and GetInventoryItemID then
            local invSlot = try(C_Container.ContainerIDToInventoryID, bag)
            bagItem = invSlot and try(GetInventoryItemID, "player", invSlot) or 0
        end
        local detail = { bag = bag, id = bagItem or 0, slots = slots, free = free, contents = {} }
        if slots > 0 then inv.bags[#inv.bags + 1] = detail end

        for slot = 1, slots do
            local info = try(C_Container.GetContainerItemInfo, bag, slot)
            if info and info.itemID then
                detail.contents[slot] = { id = info.itemID, count = info.stackCount or 1, quality = info.quality or 0,
                                          name = info.hyperlink and info.hyperlink:match("%[(.-)%]") or "" }
                local entry = byId[info.itemID]
                if not entry then
                    local itemName = ""
                    if info.hyperlink then
                        itemName = info.hyperlink:match("%[(.-)%]") or ""
                    end
                    local itemType = (select(2, try(instant, info.itemID))) or ""
                    entry = {
                        id = info.itemID,
                        name = itemName,
                        count = 0,
                        type = itemType,
                        quality = info.quality or 0,
                    }
                    byId[info.itemID] = entry
                    inv.items[#inv.items + 1] = entry
                end
                entry.count = entry.count + (info.stackCount or 1)
            end
        end
    end

    table.sort(inv.items, function(a, b) return (a.name or "") < (b.name or "") end)
    while #inv.items > MAX_ITEMS do
        table.remove(inv.items)
    end
    return inv
end

---------------------------------------------------------------------------
-- Questie (base de quêtes de Classic, avec une version WoW Forever) : lu s'il est chargé, en lecture seule.
-- Donne, pour une quête du journal, à qui la rendre, où, et le niveau requis. Chaque appel est protégé : une
-- autre version de Questie (ou son absence) ne casse rien.
---------------------------------------------------------------------------
local function QuestieModule(name)
    local loader = rawget(_G, "QuestieLoader")
    if type(loader) ~= "table" or type(loader.ImportModule) ~= "function" then return nil end
    local ok, mod = pcall(loader.ImportModule, loader, name)
    return ok and type(mod) == "table" and mod or nil
end

local function QuestieCall(mod, fn, ...)
    if not mod or type(mod[fn]) ~= "function" then return nil end
    local ok, r = pcall(mod[fn], ...)                  -- QuestieDB.GetQuest(id)
    if ok and r ~= nil then return r end
    ok, r = pcall(mod[fn], mod, ...)                   -- QuestieDB:GetNPC(id)
    if ok then return r end
    return nil
end

function A:QuestieVersion()
    local meta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
    local loaded = (C_AddOns and C_AddOns.IsAddOnLoaded) or IsAddOnLoaded
    if not (loaded and try(loaded, "Questie")) then return nil end
    return try(meta, "Questie", "Version") or "?"
end

-- {level, required, finisher, way = {map, x, y, zone}} ou nil
-- Cohabitation : addons d'autres auteurs que le joueur a peut-être déjà. WoW Assistant leur laisse la place
-- (compteur, scan de l'hôtel des ventes, alertes de boss) et ne lit jamais leur code ; seul Questie est interrogé
-- par son interface publique (QuestieLoader), et l'application lit les prix de TSM / Auctionator sur le disque.
local OTHER_ADDONS = {
    meter = { "Details", "Recount", "Skada" },
    prices = { "Auctionator", "TradeSkillMaster" },
    quests = { "Questie" },
    bossmods = { "DBM-Core", "BigWigs" },
}

function A:OtherAddon(kind)
    local loaded = (C_AddOns and C_AddOns.IsAddOnLoaded) or IsAddOnLoaded
    if type(loaded) ~= "function" then return nil end
    for _, name in ipairs(OTHER_ADDONS[kind] or {}) do
        if try(loaded, name) then return name end
    end
    return nil
end

function A:OtherAddons()
    local out = {}
    for kind in pairs(OTHER_ADDONS) do out[kind] = A:OtherAddon(kind) end
    return out
end

function A:QuestieInfo(questID)
    local db = QuestieModule("QuestieDB")
    if not db then return nil end
    local quest = QuestieCall(db, "GetQuest", questID)
    if type(quest) ~= "table" then return nil end
    local out = { level = tonumber(quest.level) or 0, required = tonumber(quest.requiredLevel) or 0 }
    local starts = type(quest.Starts) == "table" and quest.Starts or nil
    local firstNpc = starts and type(starts.NPC) == "table" and starts.NPC[1]
    if firstNpc then
        local npc = QuestieCall(db, "GetNPC", firstNpc)
        if type(npc) == "table" and type(npc.name) == "string" then out.starter = npc.name end
    end
    local fin = type(quest.Finisher) == "table" and quest.Finisher or nil
    if fin and fin.Id then
        local npc = (fin.Type == "monster" or fin.Type == nil) and QuestieCall(db, "GetNPC", fin.Id)
            or QuestieCall(db, "GetObject", fin.Id)
        if type(npc) == "table" then
            out.finisher = type(npc.name) == "string" and npc.name or (fin.Name or "")
            local zones = QuestieModule("ZoneDB")
            for areaID, spawns in pairs(type(npc.spawns) == "table" and npc.spawns or {}) do
                local first = type(spawns) == "table" and spawns[1]
                if type(first) == "table" and first[1] and first[2] then
                    local map = QuestieCall(zones, "GetUiMapIdByAreaId", areaID) or areaID
                    local info = C_Map and C_Map.GetMapInfo and try(C_Map.GetMapInfo, map)
                    out.way = { map = map, x = round1(first[1]), y = round1(first[2]),
                                zone = info and info.name or "" }
                    break
                end
            end
        end
    end
    return out
end

-- Journal de quêtes de l'ancienne API (Classic, peut-être WoW Forever) : mêmes champs que C_QuestLog.GetInfo
local function ClassicQuestInfo(i)
    if not GetQuestLogTitle then return nil end
    local title, level, _, isHeader, _, isComplete, frequency, questID = GetQuestLogTitle(i)
    if not title then return nil end
    return { title = title, level = level, isHeader = isHeader, questID = questID, frequency = frequency,
             classicIndex = i, classicComplete = isComplete }
end

local function ClassicObjectives(i)
    local out = {}
    local n = (GetNumQuestLeaderBoards and try(GetNumQuestLeaderBoards, i)) or 0
    for j = 1, n do
        local text, kind, finished = try(GetQuestLogLeaderBoard, j, i)
        if text and text ~= "" then
            local have, need = text:match("(%d+)%s*/%s*(%d+)")
            out[#out + 1] = { text = text, done = finished and true or false, have = tonumber(have) or 0,
                              need = tonumber(need) or 0, kind = kind or "" }
        end
    end
    return out
end

-- Titre d'une quête qu'on vient de rendre. MoP Classic ne le donne plus par C_QuestLog une fois la quête rendue
-- (« Quête 30039 » dans le journal du 04/12) : on garde les titres vus dans le journal, puis la fenêtre de quête.
function A:TurnedInTitle(questID)
    local candidates = {
        C_QuestLog and try(C_QuestLog.GetTitleForQuestID, questID),
        A.questTitles and A.questTitles[questID],
        GetTitleText and try(GetTitleText),
    }
    for i = 1, 3 do
        local title = candidates[i]
        if type(title) == "string" and title ~= "" then return title end
    end
    return "Quête " .. tostring(questID)
end

-- Texte de la quête (le récit de la fenêtre de quête), gardé en mémoire : il ne change pas.
function A:QuestText(questID, classicIndex)
    A.questTexts = A.questTexts or {}
    if A.questTexts[questID] then return A.questTexts[questID] end
    if not GetQuestLogQuestText then return "" end
    if not classicIndex and C_QuestLog and C_QuestLog.SetSelectedQuest then
        try(C_QuestLog.SetSelectedQuest, questID)
    end
    local body = try(GetQuestLogQuestText)
    body = type(body) == "string" and body:gsub("\r", ""):sub(1, 1500) or ""
    if body ~= "" then A.questTexts[questID] = body end
    return body
end

function A:CollectQuests()
    local out = { count = 0, max = 35, valid = false, list = {} }
    local QL = C_QuestLog or {}
    local classic = not QL.GetInfo                     -- ancienne API (Classic, peut-être WoW Forever)
    local numEntries, numQuests = try(QL.GetNumQuestLogEntries or GetNumQuestLogEntries)
    if numEntries == nil then return out end   -- API pas prête : on garde l'ancien journal
    out.valid = true
    out.count = numQuests or 0
    out.max = try(QL.GetMaxNumQuestsCanAccept) or (classic and 25) or 35
    out.questie = A:QuestieVersion()

    if not A.completedAt or (GetTime() - A.completedAt) > 120 then
        local done = try(QL.GetAllCompletedQuestIDs)
        A.completedTotal = type(done) == "table" and #done or (A.completedTotal or 0)
        A.completedAt = GetTime()
    end
    out.completedTotal = A.completedTotal or 0

    local superID = C_SuperTrackedQuest and try(C_SuperTrackedQuest.GetSuperTrackedQuestID)
    local zone = ""
    -- coordonnées des quêtes (1.10) : quêtes de la carte actuelle, et prochain point de route d'une quête
    local here = C_Map and C_Map.GetBestMapForUnit and try(C_Map.GetBestMapForUnit, "player")
    local onMap = {}
    if here and QL.GetQuestsOnMap then
        for _, q in ipairs(try(QL.GetQuestsOnMap, here) or {}) do
            if q.questID and q.x and q.y then onMap[q.questID] = { map = here, x = q.x, y = q.y } end
        end
    end
    local function questWay(id)
        local map, x, y
        if QL.GetNextWaypoint then map, x, y = try(QL.GetNextWaypoint, id) end
        if not (map and x and y) and onMap[id] then map, x, y = onMap[id].map, onMap[id].x, onMap[id].y end
        if not (map and x and y) then return nil end
        local info = C_Map and C_Map.GetMapInfo and try(C_Map.GetMapInfo, map)
        return { map = map, x = round1(x * 100), y = round1(y * 100), zone = info and info.name or "" }
    end
    local selected = (GetQuestLogSelection and try(GetQuestLogSelection))
        or (QL.GetSelectedQuest and try(QL.GetSelectedQuest))
    for i = 1, numEntries do
        if #out.list >= MAX_QUESTS then break end
        local info = classic and ClassicQuestInfo(i) or try(QL.GetInfo, i)
        if info then
            if info.isHeader then
                zone = info.title or ""
            elseif info.questID and not info.isHidden then
                local id = info.questID
                A.questTitles = A.questTitles or {}
                if type(info.title) == "string" and info.title ~= "" then A.questTitles[id] = info.title end
                local status = "incomplete"
                if try(QL.IsFailed, id) or info.classicComplete == -1 then
                    status = "failed"
                elseif try(QL.ReadyForTurnIn, id) or info.classicComplete == 1 then
                    status = "complete"
                end

                local objectives = {}
                local objs = try(QL.GetQuestObjectives, id)
                if type(objs) ~= "table" and info.classicIndex then
                    objectives = ClassicObjectives(info.classicIndex)
                elseif type(objs) == "table" then
                    for _, o in ipairs(objs) do
                        if o.text and o.text ~= "" then
                            objectives[#objectives + 1] = {
                                text = o.text, done = o.finished and true or false,
                                have = o.numFulfilled or 0, need = o.numRequired or 0, kind = o.type or "",
                            }
                        end
                    end
                end

                -- Classic lit les récompenses et le texte de la quête sélectionnée : on la sélectionne le temps
                -- de la lecture (la sélection du joueur est remise après la boucle).
                if info.classicIndex and SelectQuestLogEntry then try(SelectQuestLogEntry, info.classicIndex) end
                local rewards = {}
                local nRewards = try(GetNumQuestLogRewards, id) or 0
                for k = 1, math.min(nRewards, 6) do
                    local name, icon, count, quality, _, itemID = try(GetQuestLogRewardInfo, k, id)
                    if name then rewards[#rewards + 1] = { name = name, count = count or 1, quality = quality or 1,
                                                           id = tonumber(itemID) or 0, icon = type(icon) == "number" and icon or 0 } end
                end
                local nChoices = try(GetNumQuestLogChoices, id) or 0
                for k = 1, math.min(nChoices, 6) do
                    local name, icon, count, quality, _, itemID = try(GetQuestLogChoiceInfo, k, id)
                    if name then rewards[#rewards + 1] = { name = name, count = count or 1, quality = quality or 1,
                                                           id = tonumber(itemID) or 0, icon = type(icon) == "number" and icon or 0,
                                                           choice = true } end
                end
                local text = A:QuestText(id, info.classicIndex)

                local questie = out.questie and A:QuestieInfo(id) or nil
                local npcs = DB().questNpcs and DB().questNpcs[id] or {}
                local way = questWay(id)
                if not way and questie and questie.way and status == "complete" then way = questie.way end
                out.list[#out.list + 1] = {
                    id = id,
                    title = info.title or "",
                    level = info.level or info.questLevel or 0,
                    zone = zone,
                    status = status,
                    task = info.isTask and true or false,
                    freq = info.frequency or 0,
                    tracked = try(QL.GetQuestWatchType, id) ~= nil,
                    focus = (superID ~= nil and superID == id),
                    way = way,
                    questie = questie,
                    giver = npcs.giver or (questie and questie.starter) or nil,
                    finisher = npcs.finisher or (questie and questie.finisher) or nil,
                    rewardXP = try(GetQuestLogRewardXP, id) or 0,
                    rewardMoney = try(GetQuestLogRewardMoney, id) or 0,
                    rewards = rewards,
                    objectives = objectives,
                    text = text,
                }
            end
        end
    end
    if selected and classic and SelectQuestLogEntry then try(SelectQuestLogEntry, selected)
    elseif selected and QL.SetSelectedQuest then try(QL.SetSelectedQuest, selected) end
    return out
end

---------------------------------------------------------------------------
-- Talents, grimoire, hauts faits, collections du bataillon, recettes
-- (collectes "paresseuses" : refaites seulement quand un événement les invalide)
---------------------------------------------------------------------------
-- Classic, Season of Discovery, TBC : 3 arbres (GetTalentTabInfo / GetTalentInfo), pas de C_Traits.
-- GetTalentTabInfo rend « nom, icône, points, fond » ou, sur les clients récents, « id, nom, description, icône,
-- points, fond ». GetTalentInfo rend « nom, icône, rangée, colonne, rang, rang max » ; pas d'identifiant de sort.
-- L'icône est un numéro de fichier (clients récents) ou un chemin « Interface\Icons\... » (anciens).
-- Tous les talents sont exportés, même à 0 point, pour dessiner les arbres comme dans le jeu.
local function iconOf(value)
    if type(value) == "number" then return value, "" end
    if type(value) == "string" and value ~= "" then
        local name = (value:match("([^\\/]+)$") or value):gsub("%.%a+$", "")
        return 0, name:lower()
    end
    return 0, ""
end

-- MoP Classic : plus d'arbres, 6 rangées de 3 choix (niveaux 15, 30… 90), dans la spécialisation active.
-- Deux formes d'appel selon le client : GetTalentInfo(rangée, colonne, groupe) → talentID, nom, icône, choisi…
-- (client récent), ou GetTalentInfo(index 1-18) → nom, icône, rangée, colonne, choisi (5.4 d'origine).
-- Prévu sans essai en jeu (aucun personnage de niveau 15 sur MoP le 05/12).
---------------------------------------------------------------------------
-- Apparence (Retail) : transmogrification par emplacement, personnalisation lue chez le barbier.
-- Le jeu ne donne la personnalisation (visage, coiffure…) qu'au barbier : on la retient à chaque passage.
---------------------------------------------------------------------------
function A:ReadCustomization()
    if not (C_BarberShop and C_BarberShop.GetAvailableCustomizations) then return nil end
    local cats = try(C_BarberShop.GetAvailableCustomizations)
    if type(cats) ~= "table" or #cats == 0 then return nil end
    local out = {}
    for _, cat in ipairs(cats) do
        for _, opt in ipairs(type(cat) == "table" and type(cat.options) == "table" and cat.options or {}) do
            local choice = type(opt.choices) == "table" and opt.choices[opt.currentChoiceIndex or 0]
            if opt.id and type(choice) == "table" and choice.id then
                out[#out + 1] = { optionId = opt.id, choiceId = choice.id }
            end
        end
    end
    if #out == 0 then return nil end
    local _, raceFile = try(UnitRace, "player")
    return { options = out, raceFile = raceFile or "", sex = try(UnitSex, "player") or 0, updated = time() }
end

function A:StoreCustomization()
    local found = self:ReadCustomization()
    if found then DB().customization = found end
    return found ~= nil
end

---------------------------------------------------------------------------
-- Arbre de talents moderne (Retail) : tous les nœuds visibles, avec position, liens, choix et héros
---------------------------------------------------------------------------
function A:CollectTraitTree(configID, treeIDs)
    local tree = { nodes = {}, heroID = 0, subs = {}, currency = {}, gates = {} }
    local heroID = C_ClassTalents.GetActiveHeroTalentSpec and try(C_ClassTalents.GetActiveHeroTalentSpec)
    tree.heroID = tonumber(heroID) or 0
    local spellName = (C_Spell and C_Spell.GetSpellName) or GetSpellInfo
    local spellIcon = (C_Spell and C_Spell.GetSpellTexture) or GetSpellTexture
    local seenSubs = {}
    for _, treeID in ipairs(treeIDs) do
        -- points de l'arbre (classe, spécialisation, héros : une monnaie chacun) et paliers (« N points dépensés
        -- au-dessus ») : pour le simulateur de WoW Assistant
        local currencies = C_Traits.GetTreeCurrencyInfo and try(C_Traits.GetTreeCurrencyInfo, configID, treeID, false)
        for _, cur in ipairs(type(currencies) == "table" and currencies or {}) do
            if cur.traitCurrencyID then
                tree.currency[#tree.currency + 1] = { id = cur.traitCurrencyID, max = cur.maxQuantity or 0,
                                                      spent = cur.spent or 0, left = cur.quantity or 0 }
            end
        end
        local info = C_Traits.GetTreeInfo and try(C_Traits.GetTreeInfo, configID, treeID)
        for _, gate in ipairs(type(info) == "table" and type(info.gates) == "table" and info.gates or {}) do
            local cond = gate.conditionID and C_Traits.GetConditionInfo
                         and try(C_Traits.GetConditionInfo, configID, gate.conditionID)
            if gate.topLeftNodeID and type(cond) == "table" and (cond.spentAmountRequired or 0) > 0 then
                tree.gates[#tree.gates + 1] = { node = gate.topLeftNodeID, spent = cond.spentAmountRequired,
                                                currency = cond.traitCurrencyID or 0 }
            end
        end
        local nodeIDs = try(C_Traits.GetTreeNodes, treeID)
        for _, nodeID in ipairs(type(nodeIDs) == "table" and nodeIDs or {}) do
            if #tree.nodes >= 400 then break end
            local node = try(C_Traits.GetNodeInfo, configID, nodeID)
            if type(node) == "table" and node.isVisible and node.posX then
                local entries = {}
                for _, entryID in ipairs(type(node.entryIDs) == "table" and node.entryIDs or {}) do
                    local entry = try(C_Traits.GetEntryInfo, configID, entryID)
                    local def = type(entry) == "table" and entry.definitionID
                                and try(C_Traits.GetDefinitionInfo, entry.definitionID)
                    local spellID = type(def) == "table" and (def.overriddenSpellID or def.spellID) or 0
                    local icon = type(def) == "table" and def.overrideIcon
                    if not icon and spellID > 0 then icon = try(spellIcon, spellID) end
                    local fileID, iconName = iconOf(icon)
                    entries[#entries + 1] = {
                        id = entryID, spellID = spellID, icon = fileID, iconName = iconName,
                        name = (type(def) == "table" and def.overrideName) or (spellID > 0 and try(spellName, spellID)) or "",
                        max = type(entry) == "table" and entry.maxRanks or 1,
                    }
                end
                local edges = {}
                for _, e in ipairs(type(node.visibleEdges) == "table" and node.visibleEdges or {}) do
                    if e.targetNode then edges[#edges + 1] = e.targetNode end
                end
                local sub = tonumber(node.subTreeID) or 0
                if sub > 0 and not seenSubs[sub] and C_Traits.GetSubTreeInfo then
                    seenSubs[sub] = true
                    local info = try(C_Traits.GetSubTreeInfo, configID, sub)
                    if type(info) == "table" then
                        tree.subs[#tree.subs + 1] = { id = sub, name = info.name or "", active = info.isActive and true or false }
                    end
                end
                local costs = C_Traits.GetNodeCost and try(C_Traits.GetNodeCost, configID, nodeID)
                local cost = type(costs) == "table" and costs[1] or nil
                tree.nodes[#tree.nodes + 1] = {
                    id = nodeID, x = node.posX or 0, y = node.posY or 0, type = node.type or 0,
                    rank = node.currentRank or node.ranksPurchased or 0, max = node.maxRanks or 1,
                    active = node.activeEntry and node.activeEntry.entryID or 0,
                    entries = entries, edges = edges, sub = sub,
                    free = ((node.ranksIncreased or 0) > 0) or nil,
                    currency = type(cost) == "table" and cost.ID or nil,
                }
            end
        end
    end
    return tree
end

---------------------------------------------------------------------------
-- Glyphes (MoP) et runes (Season of Discovery)
---------------------------------------------------------------------------
function A:CollectGlyphs()
    local out = {}
    local n = (type(GetNumGlyphSockets) == "function" and try(GetNumGlyphSockets)) or 0
    local spellName = (C_Spell and C_Spell.GetSpellName) or GetSpellInfo
    for i = 1, n do
        local enabled, glyphType, _, spellID, icon = NS.tryAll(GetGlyphSocketInfo, i)
        if enabled ~= nil then
            local fileID, iconName = iconOf(icon)
            spellID = tonumber(spellID) or 0
            out[#out + 1] = { socket = i, enabled = enabled and true or false, type = tonumber(glyphType) or 0,
                              spellID = spellID, name = spellID > 0 and (try(spellName, spellID) or "") or "",
                              icon = fileID, iconName = iconName }
        end
    end
    return out
end

function A:CollectRunes()
    if not (C_Engraving and C_Engraving.GetRuneCategories and C_Engraving.GetRunesForCategory) then return nil end
    if C_Engraving.IsEngravingEnabled and not try(C_Engraving.IsEngravingEnabled) then return nil end
    pcall(C_Engraving.RefreshRunesList)
    local cats = try(C_Engraving.GetRuneCategories, false, false)
    if type(cats) ~= "table" or #cats == 0 then return nil end
    local out = {}
    for _, cat in ipairs(cats) do
        local owned = {}
        for _, r in ipairs(try(C_Engraving.GetRunesForCategory, cat, true) or {}) do
            if type(r) == "table" and r.skillLineAbilityID then owned[r.skillLineAbilityID] = true end
        end
        local engraved = C_Engraving.GetRuneForEquipmentSlot and try(C_Engraving.GetRuneForEquipmentSlot, cat)
        local engravedID = type(engraved) == "table" and engraved.skillLineAbilityID or 0
        local slot = { slot = cat, runes = {} }
        for _, r in ipairs(try(C_Engraving.GetRunesForCategory, cat, false) or {}) do
            if type(r) == "table" then
                local fileID, iconName = iconOf(r.iconTexture)
                local spells = r.learnedAbilitySpellIDs
                slot.runes[#slot.runes + 1] = {
                    id = r.skillLineAbilityID or 0, name = r.name or "", icon = fileID, iconName = iconName,
                    spellID = type(spells) == "table" and (spells[1] or 0) or 0, level = r.level or 0,
                    known = owned[r.skillLineAbilityID] and true or false,
                    engraved = (r.skillLineAbilityID == engravedID and engravedID ~= 0) or false,
                }
            end
        end
        out[#out + 1] = slot
    end
    return out
end

function A:CollectTierTalents()
    local out = { points = 0, nodes = {}, loadout = "", hero = "", trees = "", tabs = {}, tiers = true }
    if type(GetTalentInfo) ~= "function" then return out end
    local group = (GetActiveSpecGroup and try(GetActiveSpecGroup)) or 1
    local rows, cols = tonumber(MAX_TALENT_TIERS) or 6, tonumber(NUM_TALENT_COLUMNS) or 3
    local spec = GetSpecialization and try(GetSpecialization)
    local _, specName, _, specIcon = NS.tryAll(GetSpecializationInfo, spec or 0)
    specName = type(specName) == "string" and specName or "Talents"
    local function add(name, icon, tier, column, selected, spellID)
        local fileID, iconName = iconOf(icon)
        out.nodes[#out.nodes + 1] = {
            id = tier * 10 + column, spellID = tonumber(spellID) or 0, name = name, tree = specName, tab = 1,
            rank = selected and 1 or 0, maxRank = 1, x = column, y = tier, icon = fileID, iconName = iconName,
            reqX = 0, reqY = 0,
        }
        if selected then out.points = out.points + 1 end
    end
    if type((NS.tryAll(GetTalentInfo, 1, 1, group))) == "number" then
        for tier = 1, rows do
            for column = 1, cols do
                local _, name, icon, selected, _, spellID = NS.tryAll(GetTalentInfo, tier, column, group)
                if type(name) == "string" then add(name, icon, tier, column, selected, spellID) end
            end
        end
    else
        for i = 1, rows * cols do
            local name, icon, tier, column, selected = NS.tryAll(GetTalentInfo, i)
            if type(name) == "string" then
                add(name, icon, tonumber(tier) or math.ceil(i / cols), tonumber(column) or ((i - 1) % cols + 1), selected)
            end
        end
    end
    local tabIcon, tabIconName = iconOf(specIcon)
    out.tabs[1] = { name = specName, points = out.points, icon = tabIcon, iconName = tabIconName }
    out.trees = specName .. " " .. out.points
    out.glyphs = A:CollectGlyphs()
    return out, #out.nodes > 0
end

function A:CollectLegacyTalents()
    local out = { points = 0, nodes = {}, loadout = "", hero = "", trees = "", tabs = {} }
    local tabs = try(GetNumTalentTabs) or 0
    if tabs <= 0 and type(GetTalentInfo) == "function" then return self:CollectTierTalents() end
    if tabs <= 0 or type(GetTalentInfo) ~= "function" then return out end
    local spent = {}
    for tab = 1, tabs do
        local r = { try(GetTalentTabInfo, tab) }
        local modern = type(r[1]) == "number" and type(r[2]) == "string"
        local treeName = (modern and r[2]) or (type(r[1]) == "string" and r[1]) or ("Arbre " .. tab)
        local tabIcon, tabIconName = iconOf(modern and r[4] or r[2])
        local treePoints = 0
        for i = 1, (try(GetNumTalents, tab) or 0) do
            local name, icon, tier, column, rank, maxRank = try(GetTalentInfo, tab, i)
            rank = tonumber(rank) or 0
            if type(name) == "string" and #out.nodes < 150 then
                local fileID, iconName = iconOf(icon)
                local reqY, reqX = try(GetTalentPrereqs, tab, i)
                out.nodes[#out.nodes + 1] = {
                    id = tab * 100 + i, spellID = 0, name = name, tree = treeName, tab = tab,
                    rank = rank, maxRank = tonumber(maxRank) or 1,
                    x = tonumber(column) or 0, y = tonumber(tier) or 0,
                    icon = fileID, iconName = iconName,
                    reqX = tonumber(reqX) or 0, reqY = tonumber(reqY) or 0,
                }
                treePoints = treePoints + rank
            end
        end
        out.points = out.points + treePoints
        out.tabs[#out.tabs + 1] = { name = treeName, points = treePoints, icon = tabIcon, iconName = tabIconName }
        spent[#spent + 1] = treeName .. " " .. treePoints
    end
    out.trees = table.concat(spent, " / ")
    table.sort(out.nodes, function(a, b)
        if a.tab ~= b.tab then return a.tab < b.tab end
        if a.y ~= b.y then return a.y < b.y end
        return a.x < b.x
    end)
    out.runes = A:CollectRunes()                -- Season of Discovery seulement (nil ailleurs)
    -- arbres lus (même à 0 point, sous le niveau 10) : la collecte est complète
    return out, true
end

function A:CollectTalents()
    local out = { points = 0, nodes = {}, loadout = "", hero = "" }
    if not (C_ClassTalents and C_Traits) then return self:CollectLegacyTalents() end
    local configID = try(C_ClassTalents.GetActiveConfigID)
    if not configID then return self:CollectLegacyTalents() end
    local config = try(C_Traits.GetConfigInfo, configID)
    if type(config) ~= "table" or type(config.treeIDs) ~= "table" then return out end

    local spellName = (C_Spell and C_Spell.GetSpellName) or GetSpellInfo
    for _, treeID in ipairs(config.treeIDs) do
        local nodeIDs = try(C_Traits.GetTreeNodes, treeID)
        for _, nodeID in ipairs(type(nodeIDs) == "table" and nodeIDs or {}) do
            if #out.nodes >= 150 then break end
            local node = try(C_Traits.GetNodeInfo, configID, nodeID)
            if type(node) == "table" and node.isVisible and (node.currentRank or 0) > 0 then
                local entryID = node.activeEntry and node.activeEntry.entryID
                local entry = entryID and try(C_Traits.GetEntryInfo, configID, entryID)
                local def = entry and entry.definitionID and try(C_Traits.GetDefinitionInfo, entry.definitionID)
                local spellID = def and (def.overriddenSpellID or def.spellID)
                out.nodes[#out.nodes + 1] = {
                    id = nodeID,
                    spellID = spellID or 0,
                    name = spellID and (try(spellName, spellID)) or "",
                    rank = node.currentRank,
                    maxRank = node.maxRanks or 1,
                    x = node.posX or 0,
                    y = node.posY or 0,
                }
                out.points = out.points + node.currentRank
            end
        end
    end
    table.sort(out.nodes, function(a, b)
        if a.y ~= b.y then return a.y < b.y end
        return a.x < b.x
    end)

    local okTree, tree = pcall(A.CollectTraitTree, A, configID, config.treeIDs)
    if okTree and type(tree) == "table" then out.tree = tree end

    local loadout = try(C_Traits.GenerateImportString, configID)
    if type(loadout) == "string" then out.loadout = loadout end
    local heroID = try(C_ClassTalents.GetActiveHeroTalentSpec)
    if heroID and C_Traits.GetSubTreeInfo then
        local sub = try(C_Traits.GetSubTreeInfo, configID, heroID)
        if type(sub) == "table" and type(sub.name) == "string" then out.hero = sub.name end
    end
    return out, #out.nodes > 0
end

-- Grimoire de Classic / TBC : onglets GetSpellTabInfo (nom, icône, début, nombre) et sorts par index.
-- Le jeu y garde tous les rangs d'un sort : on ne montre que le plus haut (le dernier de l'onglet).
function A:CollectLegacySpellbook()
    local out = {}
    local tabs = try(GetNumSpellTabs) or 0
    local book = BOOKTYPE_SPELL or "spell"
    for t = 1, tabs do
        local tabName, tabTexture, offset, count = try(GetSpellTabInfo, t)
        offset, count = tonumber(offset) or 0, tonumber(count) or 0
        local spells, byName = {}, {}
        for index = offset + 1, offset + count do
            local name, subtext = try(GetSpellBookItemName, index, book)
            if not name and GetSpellName then name, subtext = try(GetSpellName, index, book) end
            local kind, spellID = try(GetSpellBookItemInfo, index, book)
            if type(spellID) ~= "number" and type(name) == "string" then
                spellID = select(7, try(GetSpellInfo, name))
            end
            if type(name) == "string" and name ~= "" and kind ~= "FUTURESPELL" then
                local entry = { id = tonumber(spellID) or 0, name = name,
                                icon = (iconOf(try(GetSpellBookItemTexture, index, book))),
                                rank = type(subtext) == "string" and subtext or "",
                                passive = (try(IsPassiveSpell, index, book)) and true or false }
                if byName[name] then
                    spells[byName[name]] = entry          -- rang plus haut : remplace le précédent
                elseif #spells < 150 then
                    spells[#spells + 1] = entry
                    byName[name] = #spells
                end
            end
        end
        if #spells > 0 then
            local tabIcon, tabIconName = iconOf(tabTexture)       -- icône de l'onglet, telle que dans le grimoire
            out[#out + 1] = { name = tabName or ("Onglet " .. t), spells = spells, icon = tabIcon, iconName = tabIconName }
        end
    end
    return out, #out > 0
end

function A:CollectSpellbook()
    local out = {}
    if not (C_SpellBook and C_SpellBook.GetNumSpellBookSkillLines) then return self:CollectLegacySpellbook() end
    local bank = (Enum and Enum.SpellBookSpellBank and Enum.SpellBookSpellBank.Player) or 0
    local spellType = Enum and Enum.SpellBookItemType and Enum.SpellBookItemType.Spell
    local lineCount = try(C_SpellBook.GetNumSpellBookSkillLines) or 0

    for i = 1, lineCount do
        local line = try(C_SpellBook.GetSpellBookSkillLineInfo, i)
        if type(line) == "table" and not line.shouldHide and not line.offSpecID then
            local spells = {}
            local first = (line.itemIndexOffset or 0) + 1
            for index = first, first + (line.numSpellBookItems or 0) - 1 do
                local item = try(C_SpellBook.GetSpellBookItemInfo, index, bank)
                if type(item) == "table" and not item.spellID then item.spellID = item.actionID end  -- MoP Classic ?
                if type(item) == "table" and item.spellID and (not spellType or item.itemType == spellType) then
                    local name = item.name
                    if type(name) ~= "string" or name == "" then
                        name = try(C_SpellBook.GetSpellBookItemName, index, bank)
                    end
                    if type(name) == "string" and name ~= "" and #spells < 150 then
                        spells[#spells + 1] = { id = item.spellID, name = name, icon = (iconOf(item.iconID)),
                                                passive = item.isPassive and true or false }
                    end
                end
            end
            if #spells > 0 then
                local lineIcon, lineIconName = iconOf(line.iconID)
                out[#out + 1] = { name = line.name or "", spells = spells, icon = lineIcon, iconName = lineIconName }
            end
        end
    end
    if #out == 0 then                                              -- client Classic qui expose C_SpellBook vide
        local legacy, ok = self:CollectLegacySpellbook()
        -- diagnostic gardé dans le fichier : le grimoire de MoP Classic est resté vide le 04/12 sans qu'on sache où
        DB().diag = DB().diag or {}
        DB().diag.spellbook = string.format("C_SpellBook lignes=%d, ancienne API onglets=%d, gardés=%d",
            lineCount, tonumber(try(GetNumSpellTabs)) or -1, ok and #legacy or 0)
        return legacy, ok
    end
    return out, true
end

function A:CollectAchievements()
    local out = { points = 0, completed = 0, total = 0, categories = {}, recent = {} }
    out.points = try(GetTotalAchievementPoints) or 0
    local total, completed = try(GetNumCompletedAchievements)
    out.total, out.completed = total or 0, completed or 0

    local categories = try(GetCategoryList)
    for _, id in ipairs(type(categories) == "table" and categories or {}) do
        local title, parentID = try(GetCategoryInfo, id)
        if title and (parentID == -1 or parentID == false or parentID == nil) then
            local numItems, numCompleted = try(GetCategoryNumAchievements, id, true)
            if (numItems or 0) > 0 and #out.categories < 30 then
                out.categories[#out.categories + 1] = { id = id, name = title, total = numItems, completed = numCompleted or 0 }
            end
        end
    end

    local a, b, c, d, e = try(GetLatestCompletedAchievements)
    for _, id in ipairs({ a, b, c, d, e }) do
        if id then
            local _, name, points, done, month, day, year, description = try(GetAchievementInfo, id)
            if name then
                local date = ""
                if month and day and year then
                    date = string.format("%02d/%02d/%d", day, month, year < 100 and 2000 + year or year)
                end
                out.recent[#out.recent + 1] = { id = id, name = name, points = points or 0,
                                                date = date, description = description or "" }
            end
        end
    end
    return out, (out.points > 0 or out.total > 0)
end

function A:CollectCollections()
    local out = {
        mounts = { total = 0, collected = 0, list = {} },
        pets = { total = 0, owned = 0 },
        toys = { total = 0, collected = 0 },
        heirlooms = { total = 0, known = 0 },
        warbandMoney = 0,
    }

    if C_MountJournal and C_MountJournal.GetMountIDs then
        local ids = try(C_MountJournal.GetMountIDs)
        for _, mountID in ipairs(type(ids) == "table" and ids or {}) do
            -- GetMountInfoByID renvoie 13 valeurs : on garde le résultat complet
            local r = { pcall(C_MountJournal.GetMountInfoByID, mountID) }
            if r[1] then
                local hidden, collected = r[11], r[12]
                if not hidden then
                    out.mounts.total = out.mounts.total + 1
                    if collected then
                        out.mounts.collected = out.mounts.collected + 1
                        if #out.mounts.list < 800 then
                            out.mounts.list[#out.mounts.list + 1] = { id = mountID, spellID = r[3] or 0, name = r[2] or "" }
                        end
                    end
                end
            end
        end
        table.sort(out.mounts.list, function(a, b) return (a.name or "") < (b.name or "") end)
    end

    if C_PetJournal and C_PetJournal.GetNumPets then
        local numPets, numOwned = try(C_PetJournal.GetNumPets)
        out.pets.total, out.pets.owned = numPets or 0, numOwned or 0
    end

    if C_ToyBox then
        out.toys.total = try(C_ToyBox.GetNumTotalDisplayedToys) or 0
        out.toys.collected = try(C_ToyBox.GetNumLearnedDisplayedToys) or 0
    end

    if C_Heirloom and C_Heirloom.GetHeirloomItemIDs then
        local ids = try(C_Heirloom.GetHeirloomItemIDs)
        for _, itemID in ipairs(type(ids) == "table" and ids or {}) do
            out.heirlooms.total = out.heirlooms.total + 1
            if try(C_Heirloom.PlayerHasHeirloom, itemID) then out.heirlooms.known = out.heirlooms.known + 1 end
        end
    end

    if C_Bank and C_Bank.FetchDepositedMoney and Enum and Enum.BankType then
        out.warbandMoney = try(C_Bank.FetchDepositedMoney, Enum.BankType.Account) or 0
    end
    return out, out.mounts.total > 0
end

-- Recettes : lues quand la fenêtre d'un métier est ouverte (l'API n'existe pas autrement)
-- Classic Era / TBC : ancienne fenêtre de métier (GetTradeSkill*) ; l'enchantement d'Era passe par GetCraft*.
local function idFromLink(link, kind)
    return type(link) == "string" and tonumber(link:match(kind .. ":(%d+)")) or nil
end

function A:ScanClassicRecipes(craft)
    local P = craft and { line = GetCraftDisplaySkillLine or GetCraftSkillLine, num = GetNumCrafts,
                          info = GetCraftInfo, item = GetCraftItemLink, recipe = GetCraftRecipeLink,
                          nr = GetCraftNumReagents, reagent = GetCraftReagentInfo, rlink = GetCraftReagentItemLink }
                or { line = GetTradeSkillLine, num = GetNumTradeSkills, info = GetTradeSkillInfo,
                     item = GetTradeSkillItemLink, recipe = GetTradeSkillRecipeLink, nr = GetTradeSkillNumReagents,
                     reagent = GetTradeSkillReagentInfo, rlink = GetTradeSkillReagentItemLink }
    if type(P.line) ~= "function" or type(P.num) ~= "function" then return end
    local profession = try(P.line)
    if type(profession) ~= "string" or profession == "" or profession == "UNKNOWN" then return end
    local iconOf = craft and GetCraftIcon or GetTradeSkillIcon
    local list, category = {}, ""
    for i = 1, (try(P.num) or 0) do
        if #list >= 900 then break end
        local name, kind
        if craft then name, _, kind = try(P.info, i) else name, kind = try(P.info, i) end
        if type(name) == "string" and (kind == "header" or kind == "subheader") then
            category = name                              -- catégorie de la fenêtre de métier (Armes, Potions…)
        elseif type(name) == "string" then
            local mats = {}
            for j = 1, (try(P.nr, i) or 0) do
                local rname, _, count = try(P.reagent, i, j)
                local rid = idFromLink(try(P.rlink, i, j), "item")
                if rid then mats[#mats + 1] = { ids = { rid }, quantity = count or 1, name = rname or "" } end
            end
            local itemLink = try(P.item, i)
            local recipeLink = type(P.recipe) == "function" and try(P.recipe, i) or nil
            local entry = { id = idFromLink(recipeLink, "enchant") or idFromLink(itemLink, "enchant")
                                 or idFromLink(itemLink, "item") or i, name = name, mats = mats,
                            learned = true, cat = category }
            local icon = try(iconOf, i)
            if type(icon) == "number" then entry.icon = icon end
            entry.out = idFromLink(itemLink, "item")
            list[#list + 1] = entry
        end
    end
    if #list > 0 then
        local db = DB()
        db.recipes = db.recipes or {}
        db.recipes[profession] = { updated = time(), list = list }
    end
end

function A:ScanRecipes(craft)
    if craft or not (C_TradeSkillUI and C_TradeSkillUI.GetBaseProfessionInfo) then
        return self:ScanClassicRecipes(craft)
    end
    if try(C_TradeSkillUI.IsTradeSkillLinked) or try(C_TradeSkillUI.IsTradeSkillGuild) then return end
    local base = try(C_TradeSkillUI.GetBaseProfessionInfo)
    local profession = type(base) == "table" and base.professionName
    if type(profession) ~= "string" or profession == "" then return end

    local basicType = Enum and Enum.CraftingReagentType and Enum.CraftingReagentType.Basic
    local itemName = (C_Item and C_Item.GetItemNameByID) or GetItemInfo
    local ids = try(C_TradeSkillUI.GetAllRecipeIDs)
    local list, categories = {}, {}
    local function categoryName(id)                      -- nom de la catégorie (Armes, Potions…), en mémoire
        if not id then return "" end
        if categories[id] == nil then
            local c = try(C_TradeSkillUI.GetCategoryInfo, id)
            categories[id] = type(c) == "table" and c.name or ""
        end
        return categories[id]
    end
    -- toutes les recettes du métier, apprises ou non (le jeu les liste toutes dans la fenêtre)
    for _, recipeID in ipairs(type(ids) == "table" and ids or {}) do
        if #list >= 1200 then break end
        local info = try(C_TradeSkillUI.GetRecipeInfo, recipeID)
        if type(info) == "table" and type(info.name) == "string" then
            local mats = {}
            local schematic = try(C_TradeSkillUI.GetRecipeSchematic, recipeID, false)
            if type(schematic) == "table" and type(schematic.reagentSlotSchematics) == "table" then
                for _, slot in ipairs(schematic.reagentSlotSchematics) do
                    if slot.reagentType == basicType and type(slot.reagents) == "table" and #slot.reagents > 0 then
                        local itemIDs = {}
                        for _, reagent in ipairs(slot.reagents) do
                            if reagent.itemID then itemIDs[#itemIDs + 1] = reagent.itemID end
                        end
                        if #itemIDs > 0 then
                            local n = try(itemName, itemIDs[1])
                            mats[#mats + 1] = { ids = itemIDs, quantity = slot.quantityRequired or 1,
                                                name = type(n) == "string" and n or "" }
                        end
                    end
                end
            end
            local entry = { id = recipeID, name = info.name, mats = mats, learned = info.learned and true or false,
                            cat = categoryName(info.categoryID) }
            if type(info.icon) == "number" then entry.icon = info.icon end
            -- objet fabriqué (1.11) : pour la rentabilité des recettes dans WoW Assistant
            if type(schematic) == "table" and type(schematic.outputItemID) == "number" then
                entry.out = schematic.outputItemID
                entry.outQty = math.max(1, ((schematic.quantityMin or 1) + (schematic.quantityMax or 1)) / 2)
            end
            list[#list + 1] = entry
        end
    end
    if #list > 0 then
        local db = DB()
        db.recipes = db.recipes or {}
        db.recipes[profession] = { updated = time(), list = list }
    end
end

---------------------------------------------------------------------------
-- Monnaies, réputations, verrouillages, Grande Chambre forte (collectes légères)
---------------------------------------------------------------------------
-- Les catégories repliées dans la fenêtre du jeu cachent leurs lignes à la liste (0 monnaie relevée le 04/12, sur les
-- trois versions) : on déplie tout le temps de la lecture, puis on replie ce qu'on a déplié.
local function withExpanded(size, info, expand)
    local opened, i = {}, 1
    while i <= (size() or 0) and #opened < 60 do
        local name, isHeader, isOpen = info(i)
        if isHeader and isOpen == false and name then
            try(expand, i, true)
            opened[#opened + 1] = name
        end
        i = i + 1
    end
    return function()
        for k = #opened, 1, -1 do
            for j = 1, size() or 0 do
                local name, isHeader = info(j)
                if isHeader and name == opened[k] then try(expand, j, false) break end
            end
        end
    end
end

function A:CollectCurrencies()
    local out = {}
    if not (C_CurrencyInfo and C_CurrencyInfo.GetCurrencyListSize) then return out end
    local restore = function() end
    if C_CurrencyInfo.ExpandCurrencyList then
        restore = withExpanded(function() return try(C_CurrencyInfo.GetCurrencyListSize) end, function(i)
            local d = try(C_CurrencyInfo.GetCurrencyListInfo, i)
            if type(d) ~= "table" then return nil end
            return d.name, d.isHeader, d.isHeaderExpanded
        end, C_CurrencyInfo.ExpandCurrencyList)
    end
    local size = try(C_CurrencyInfo.GetCurrencyListSize) or 0
    local group = ""
    for i = 1, size do
        local info = try(C_CurrencyInfo.GetCurrencyListInfo, i)
        if type(info) == "table" then
            if info.isHeader then
                group = info.name or ""
            elseif not info.isTypeUnused and info.name then
                local id = info.currencyTypesID
                if not id then
                    local link = try(C_CurrencyInfo.GetCurrencyListLink, i)
                    if type(link) == "string" then id = tonumber(link:match("currency:(%d+)")) end
                end
                out[#out + 1] = {
                    id = id or 0, name = info.name, group = group,
                    quantity = info.quantity or 0, max = info.maxQuantity or 0,
                    weekly = info.quantityEarnedThisWeek or 0, weeklyMax = info.maxWeeklyQuantity or 0,
                    total = info.totalEarned or 0,
                }
            end
        end
    end
    restore()
    return out, #out > 0
end

-- Réputations de l'ancienne API (MoP Classic : 0 réputation relevée le 04/12, seul C_Reputation était lu)
function A:CollectLegacyFactions()
    local out = {}
    if not (GetNumFactions and GetFactionInfo) then return out, false end
    local function info(i)
        local name, _, _, _, _, _, _, _, isHeader, isCollapsed = NS.tryAll(GetFactionInfo, i)
        return name, isHeader, not isCollapsed
    end
    local restore = function() end
    if ExpandFactionHeader and CollapseFactionHeader then
        restore = withExpanded(function() return try(GetNumFactions) end, info, function(i, open)
            if open then ExpandFactionHeader(i) else CollapseFactionHeader(i) end
        end)
    end
    local group = ""
    for i = 1, try(GetNumFactions) or 0 do
        local name, _, standing, barMin, barMax, barValue, atWar, _, isHeader, _, hasRep, _, _, factionID =
            NS.tryAll(GetFactionInfo, i)
        if name then
            if isHeader and not hasRep then
                group = name
            else
                out[#out + 1] = { id = factionID or 0, name = name, group = group, kind = "normal",
                                  reaction = standing or 0, atWar = atWar and true or false,
                                  cur = (barValue or 0) - (barMin or 0),
                                  max = math.max(1, (barMax or 1) - (barMin or 0)),
                                  label = _G["FACTION_STANDING_LABEL" .. tostring(standing or 0)] or "" }
            end
        end
    end
    restore()
    return out, #out > 0
end

function A:CollectFactions()
    local out = {}
    if not (C_Reputation and C_Reputation.GetNumFactions) then return self:CollectLegacyFactions() end
    local count = try(C_Reputation.GetNumFactions) or 0
    if count == 0 then return self:CollectLegacyFactions() end
    local group = ""
    for i = 1, count do
        local d = try(C_Reputation.GetFactionDataByIndex, i)
        if type(d) == "table" and d.name then
            if d.isHeader and not d.isHeaderWithRep then
                group = d.name
            else
                local entry = { id = d.factionID or 0, name = d.name, group = group, kind = "normal",
                                reaction = d.reaction or 0, atWar = d.atWarWith and true or false,
                                cur = 0, max = 1, label = "" }
                if C_Reputation.IsMajorFaction and try(C_Reputation.IsMajorFaction, d.factionID) then
                    local m = C_MajorFactions and try(C_MajorFactions.GetMajorFactionData, d.factionID)
                    if type(m) == "table" then
                        entry.kind = "renown"
                        entry.cur = m.renownReputationEarned or 0
                        entry.max = m.renownLevelThreshold or 1
                        entry.label = "Renom " .. tostring(m.renownLevel or 0)
                    end
                else
                    local f = C_GossipInfo and try(C_GossipInfo.GetFriendshipReputation, d.factionID)
                    if type(f) == "table" and (f.friendshipFactionID or 0) > 0 then
                        entry.kind = "friend"
                        entry.cur = (f.standing or 0) - (f.reactionThreshold or 0)
                        entry.max = math.max(1, (f.nextThreshold or (f.standing or 0) + 1) - (f.reactionThreshold or 0))
                        entry.label = f.reaction or ""
                    else
                        entry.cur = (d.currentStanding or 0) - (d.currentReactionThreshold or 0)
                        entry.max = math.max(1, (d.nextReactionThreshold or 1) - (d.currentReactionThreshold or 0))
                        entry.label = _G["FACTION_STANDING_LABEL" .. tostring(d.reaction or 0)] or ""
                    end
                end
                out[#out + 1] = entry
            end
        end
    end
    return out, #out > 0
end

function A:CollectLockouts()
    local out = { instances = {}, worldBosses = {} }
    local count = try(GetNumSavedInstances) or 0
    for i = 1, count do
        -- GetSavedInstanceInfo renvoie 13 valeurs : on garde le résultat complet
        local r = { pcall(GetSavedInstanceInfo, i) }
        if r[1] and r[6] then   -- verrouillé
            local bosses = {}
            for j = 1, (r[12] or 0) do
                local b = { pcall(GetSavedInstanceEncounterInfo, i, j) }
                if b[1] and b[2] then bosses[#bosses + 1] = { name = b[2], killed = b[4] and true or false } end
            end
            out.instances[#out.instances + 1] = {
                name = r[2], id = r[3], expires = time() + (r[4] or 0), difficulty = r[11] or "",
                isRaid = r[9] and true or false, players = r[10] or 0,
                progress = r[13] or 0, total = r[12] or 0, bosses = bosses,
            }
        end
    end
    local worldCount = try(GetNumSavedWorldBosses) or 0
    for i = 1, worldCount do
        local name, id, reset = try(GetSavedWorldBossInfo, i)
        if name then out.worldBosses[#out.worldBosses + 1] = { name = name, id = id or 0, expires = time() + (reset or 0) } end
    end
    return out, true
end

-- Mythique+ : cote globale, clé en poche, meilleurs résultats par donjon, donjons faits cette semaine.
-- Chaque appel est protégé : si une API manque (autre version du jeu), la section reste simplement vide.
function A:CollectMythicPlus()
    local out = { score = 0, keystone = nil, dungeons = {}, week = {} }
    if not (C_ChallengeMode and C_MythicPlus) then return out, false end
    out.score = try(C_ChallengeMode.GetOverallDungeonScore) or 0
    local keyMap = try(C_MythicPlus.GetOwnedKeystoneChallengeMapID)
    local keyLevel = try(C_MythicPlus.GetOwnedKeystoneLevel)
    if keyMap and keyLevel then
        local name = try(C_ChallengeMode.GetMapUIInfo, keyMap)
        out.keystone = { mapID = keyMap, name = name or "", level = keyLevel }
    end
    local maps = try(C_ChallengeMode.GetMapTable)
    for _, mapID in ipairs(type(maps) == "table" and maps or {}) do
        local name = try(C_ChallengeMode.GetMapUIInfo, mapID)
        local best, level, score = nil, 0, 0
        if C_MythicPlus.GetSeasonBestAffixScoreInfoForMap then
            local affixScores, overall = try(C_MythicPlus.GetSeasonBestAffixScoreInfoForMap, mapID)
            score = overall or 0
            for _, a in ipairs(type(affixScores) == "table" and affixScores or {}) do
                if (a.level or 0) > level then level, best = a.level or 0, a end
            end
        end
        out.dungeons[#out.dungeons + 1] = { mapID = mapID, name = name or "", level = level, score = score,
                                            inTime = best and not best.overTime or false }
    end
    local runs = C_MythicPlus.GetRunHistory and try(C_MythicPlus.GetRunHistory, false, true)
    for _, r in ipairs(type(runs) == "table" and runs or {}) do
        local name = try(C_ChallengeMode.GetMapUIInfo, r.mapChallengeModeID or 0)
        out.week[#out.week + 1] = { name = name or "", level = r.level or 0, completed = r.completed and true or false }
    end
    return out, #out.dungeons > 0
end

function A:CollectVault()
    local out = { activities = {}, canClaim = false, hasRewards = false }
    if not (C_WeeklyRewards and C_WeeklyRewards.GetActivities) then return out end
    local acts = try(C_WeeklyRewards.GetActivities)
    for _, a in ipairs(type(acts) == "table" and acts or {}) do
        out.activities[#out.activities + 1] = {
            type = a.type or 0, index = a.index or 0, threshold = a.threshold or 0,
            progress = a.progress or 0, level = a.level or 0, id = a.id or 0,
        }
    end
    out.canClaim = try(C_WeeklyRewards.CanClaimRewards) and true or false
    out.hasRewards = try(C_WeeklyRewards.HasAvailableRewards) and true or false
    return out, #out.activities > 0
end

---------------------------------------------------------------------------
-- Banques (lues quand elles sont ouvertes) et journal d'événements
---------------------------------------------------------------------------
local function ScanBags(bagIDs)
    local byId, list = {}, {}
    for _, bag in ipairs(bagIDs) do
        local slots = try(C_Container.GetContainerNumSlots, bag) or 0
        for slot = 1, slots do
            local info = try(C_Container.GetContainerItemInfo, bag, slot)
            if info and info.itemID then
                local e = byId[info.itemID]
                if not e then
                    e = { id = info.itemID, name = info.hyperlink and info.hyperlink:match("%[(.-)%]") or "",
                          count = 0, quality = info.quality or 0, type = "" }
                    byId[info.itemID] = e
                    list[#list + 1] = e
                end
                e.count = e.count + (info.stackCount or 1)
            end
        end
    end
    table.sort(list, function(a, b) return (a.name or "") < (b.name or "") end)
    return list
end

function A:ScanWarbandBank()
    if not (C_Bank and C_Container and Enum and Enum.BankType) then return end
    local bankType = Enum.BankType.Account
    if not try(C_Bank.CanViewBank, bankType) then return end
    local tabData = try(C_Bank.FetchPurchasedBankTabData, bankType)
    if type(tabData) ~= "table" or #tabData == 0 then return end
    local tabs = {}
    for idx, t in ipairs(tabData) do
        local bagID = (Enum.BagIndex and Enum.BagIndex["AccountBankTab_" .. idx]) or (12 + idx)
        tabs[#tabs + 1] = { name = t.name or ("Onglet " .. idx), items = ScanBags({ bagID }) }
    end
    DB().warbandBank = { updated = time(), money = try(C_Bank.FetchDepositedMoney, bankType) or 0, tabs = tabs }
end

-- Banque du personnage : onglets (11.2 et après) ou ancienne banque (emplacement principal + sacs de banque).
function A:ScanCharacterBank()
    if not C_Container then return end
    local bagIndex = (Enum and Enum.BagIndex) or {}
    local tabs = {}
    local charType = Enum and Enum.BankType and Enum.BankType.Character
    local tabData = charType and C_Bank and C_Bank.FetchPurchasedBankTabData
        and try(C_Bank.FetchPurchasedBankTabData, charType)
    if type(tabData) == "table" and #tabData > 0 and bagIndex.CharacterBankTab_1 then
        if C_Bank.CanViewBank and not try(C_Bank.CanViewBank, charType) then return end
        for idx, t in ipairs(tabData) do
            local bagID = bagIndex["CharacterBankTab_" .. idx] or (bagIndex.CharacterBankTab_1 + idx - 1)
            local name = (t.name and t.name ~= "") and t.name or ("Onglet " .. idx)
            tabs[#tabs + 1] = { name = name, items = ScanBags({ bagID }) }
        end
    else
        local bags = { bagIndex.Bank or -1 }
        for i = 1, 7 do
            local id = bagIndex["BankBag_" .. i]
            if id then bags[#bags + 1] = id end
        end
        if #bags == 1 and type(NUM_BAG_SLOTS) == "number" and type(NUM_BANKBAGSLOTS) == "number" then
            for i = NUM_BAG_SLOTS + 1, NUM_BAG_SLOTS + NUM_BANKBAGSLOTS do bags[#bags + 1] = i end
        end
        tabs[1] = { name = "Banque", items = ScanBags(bags) }
        local reagents = bagIndex.Reagentbank or (type(REAGENTBANK_CONTAINER) == "number" and REAGENTBANK_CONTAINER)
        if reagents then
            local list = ScanBags({ reagents })
            if #list > 0 then tabs[2] = { name = "Composants", items = list } end
        end
    end
    DB().characterBank = { updated = time(), money = 0, tabs = tabs }
end

function A:ScanGuildBankTab()
    if type(GetCurrentGuildBankTab) ~= "function" then return end
    local tab = try(GetCurrentGuildBankTab)
    if not tab then return end
    local byId, list = {}, {}
    for slot = 1, 98 do
        local link = try(GetGuildBankItemLink, tab, slot)
        if type(link) == "string" then
            local id = tonumber(link:match("item:(%d+)"))
            if id then
                local _, count, _, _, quality = try(GetGuildBankItemInfo, tab, slot)
                local e = byId[id]
                if not e then
                    e = { id = id, name = link:match("%[(.-)%]") or "", count = 0, quality = quality or 1, type = "" }
                    byId[id] = e
                    list[#list + 1] = e
                end
                e.count = e.count + (count or 1)
            end
        end
    end
    table.sort(list, function(a, b) return (a.name or "") < (b.name or "") end)
    local db = DB()
    db.guildBank = db.guildBank or { tabs = {} }
    db.guildBank.guild = (try(GetGuildInfo, "player")) or db.guildBank.guild or ""
    db.guildBank.money = try(GetGuildBankMoney) or db.guildBank.money or 0
    db.guildBank.tabs[tab] = { name = (try(GetGuildBankTabInfo, tab)) or ("Onglet " .. tab), items = list, updated = time() }
    db.guildBank.updated = time()
end

function A:AddLog(kind, text)
    local db = DB()
    db.log = db.log or {}
    db.log[#db.log + 1] = { t = time(), kind = kind, text = text }
    while #db.log > 300 do table.remove(db.log, 1) end
end

---------------------------------------------------------------------------
-- Analyses complètes, découpées en petits morceaux (une portion par image : aucun à-coup)
-- /ha scan  [hautsfaits|statistiques|montures|mascottes|jouets|heritage|transmog|ensembles|logis]
---------------------------------------------------------------------------
function A:RunChunked(total, perChunk, stepFn, doneFn)
    local index = 0
    local function chunk()
        if InCombatLockdown() then C_Timer.After(3, chunk) return end
        local last = math.min(index + perChunk, total)
        for k = index + 1, last do pcall(stepFn, k) end
        index = last
        if index < total then C_Timer.After(0, chunk) else pcall(doneFn) end
    end
    if total <= 0 then pcall(doneFn) else chunk() end
end

function A:ScanAchievements(done)
    local cats = try(GetCategoryList)
    if type(cats) ~= "table" then return done() end
    local catRows, lists = {}, {}
    for _, id in ipairs(cats) do
        local title, parentID = try(GetCategoryInfo, id)
        local total, completed = try(GetCategoryNumAchievements, id, false)
        catRows[#catRows + 1] = join(id, title, type(parentID) == "number" and parentID or -1, total or 0, completed or 0)
    end
    A:RunChunked(#cats, 3, function(i)
        local id = cats[i]
        local n = try(GetCategoryNumAchievements, id, false) or 0
        local out = {}
        for j = 1, n do
            local aid, name, points, completed, month, day, year, desc = try(GetAchievementInfo, id, j)
            if aid and name then
                local date = ""
                if completed and month and day and year then
                    date = string.format("%02d/%02d/%d", day, month, year < 100 and 2000 + year or year)
                end
                out[#out + 1] = join(aid, name, points or 0, completed and 1 or 0, date, trim(desc, 140))
            end
        end
        lists[id] = table.concat(out, RS)
    end, function()
        DB().achv = { updated = time(), cats = table.concat(catRows, RS), list = lists }
        MarkScan("achievements")
        done()
    end)
end

function A:ScanStatistics(done)
    local cats = try(GetStatisticsCategoryList)
    if type(cats) ~= "table" then return done() end
    local catRows, lists = {}, {}
    for _, id in ipairs(cats) do
        local title, parentID = try(GetCategoryInfo, id)
        catRows[#catRows + 1] = join(id, title, type(parentID) == "number" and parentID or -1)
    end
    A:RunChunked(#cats, 4, function(i)
        local id = cats[i]
        local n = try(GetCategoryNumAchievements, id, false) or 0
        local out = {}
        for j = 1, n do
            local sid, name = try(GetAchievementInfo, id, j)
            if sid and name then
                out[#out + 1] = join(sid, name, try(GetStatistic, sid) or "--")
            end
        end
        lists[id] = table.concat(out, RS)
    end, function()
        DB().stats = { updated = time(), cats = table.concat(catRows, RS), list = lists }
        MarkScan("statistics")
        done()
    end)
end

function A:ScanMounts(done)
    local ids = C_MountJournal and try(C_MountJournal.GetMountIDs)
    if type(ids) ~= "table" then return done() end
    local rows = {}
    A:RunChunked(#ids, 30, function(i)
        local mountID = ids[i]
        local r = { pcall(C_MountJournal.GetMountInfoByID, mountID) }
        if r[1] and not r[11] then   -- pas masquée
            local extra = { pcall(C_MountJournal.GetMountInfoExtraByID, mountID) }
            rows[#rows + 1] = join(mountID, r[3], r[2], r[12], r[7], r[8],
                trim(extra[1] and extra[4] or "", 160), trim(extra[1] and extra[3] or "", 200))
        end
    end, function()
        DB().mounts = { updated = time(), list = table.concat(rows, RS) }
        MarkScan("mounts")
        done()
    end)
end

function A:ScanPets(done)
    if not (C_PetJournal and C_PetJournal.GetNumPets) then return done() end
    local numPets = try(C_PetJournal.GetNumPets) or 0
    local species = {}
    A:RunChunked(numPets, 40, function(i)
        local r = { pcall(C_PetJournal.GetPetInfoByIndex, i) }
        if r[1] and r[3] then
            local sid = r[3]
            local sp = species[sid]
            if not sp then
                sp = { id = sid, name = r[9] or "", owned = 0, level = 0, rarity = 0, ptype = r[11] or 0,
                       creature = r[12] or 0, source = trim(r[13] or "", 160), desc = trim(r[14] or "", 220),
                       battle = r[16] and 1 or 0 }
                species[sid] = sp
            end
            if r[4] then
                sp.owned = sp.owned + 1
                sp.level = math.max(sp.level, r[6] or 0)
                if r[2] then
                    local st = { pcall(C_PetJournal.GetPetStats, r[2]) }
                    if st[1] and type(st[6]) == "number" then sp.rarity = math.max(sp.rarity, st[6]) end
                end
            end
        end
    end, function()
        local rows = {}
        for _, sp in pairs(species) do
            rows[#rows + 1] = join(sp.id, sp.name, sp.owned, sp.level, sp.rarity, sp.ptype, sp.creature,
                                   sp.source, sp.desc, sp.battle)
        end
        DB().pets = { updated = time(), list = table.concat(rows, RS) }
        MarkScan("pets")
        done()
    end)
end

function A:ScanToys(done)
    if not C_ToyBox then return done() end
    local n = try(C_ToyBox.GetNumTotalDisplayedToys) or 0
    local rows = {}
    A:RunChunked(n, 40, function(i)
        local itemID = try(C_ToyBox.GetToyFromIndex, i)
        if itemID and itemID > 0 then
            local _, name, _, _, _, quality = try(C_ToyBox.GetToyInfo, itemID)
            rows[#rows + 1] = join(itemID, name, PlayerHasToy and PlayerHasToy(itemID), quality or 1)
        end
    end, function()
        DB().toys = { updated = time(), list = table.concat(rows, RS) }
        MarkScan("toys")
        done()
    end)
end

function A:ScanHeirlooms(done)
    local ids = C_Heirloom and try(C_Heirloom.GetHeirloomItemIDs)
    if type(ids) ~= "table" then return done() end
    local rows = {}
    A:RunChunked(#ids, 40, function(i)
        local itemID = ids[i]
        local name, equipLoc, _, _, _, source = try(C_Heirloom.GetHeirloomInfo, itemID)
        rows[#rows + 1] = join(itemID, name, try(C_Heirloom.PlayerHasHeirloom, itemID), equipLoc, trim(source, 120))
    end, function()
        DB().heirlooms = { updated = time(), list = table.concat(rows, RS) }
        MarkScan("heirlooms")
        done()
    end)
end

-- Décors du logis (11.2.7+, aussi sur WoW Forever) : compteurs sûrs, puis liste détaillée en essai protégé.
-- Le parcours complet du catalogue n'est que partiellement documenté : chaque appel est protégé, et une liste
-- vide n'empêche pas d'avoir les compteurs.
local function DecorInfo(HC, item)
    local info
    if type(item) == "table" then
        info = try(HC.GetCatalogEntryInfo, item)
        if type(info) ~= "table" and item.recordID then
            info = try(HC.GetCatalogEntryInfoByRecordID, item.entryType or 1, item.recordID, true)
        end
    elseif type(item) == "number" then
        info = try(HC.GetCatalogEntryInfoByRecordID, 1, item, true)
            or try(HC.GetCatalogEntryInfo, { recordID = item, entryType = 1 })
    end
    return type(info) == "table" and info or nil
end

function A:ScanDecor(done)
    local HC = C_HousingCatalog
    -- Logis : Retail seulement. Le client MoP Classic 5.5.4 expose C_HousingCatalog, mais l'appel plante le jeu
    -- (ACCESS_VIOLATION dans le code du jeu, que pcall ne peut pas rattraper) : on n'y touche pas ailleurs.
    if not HC or NS.Flavor() ~= "retail" then return done() end
    local out = { updated = time(), owned = 0, exempt = 0, max = 0, list = "" }
    local owned, exempt = try(HC.GetDecorTotalOwnedCount)
    out.owned, out.exempt = tonumber(owned) or 0, tonumber(exempt) or 0
    out.max = tonumber(try(HC.GetDecorMaxOwnedCount)) or 0
    local finished = false
    local function finish(searcher)
        if finished then return end
        finished = true
        local items = searcher and try(searcher.GetAllSearchItems, searcher)
        local rows = {}
        for _, item in ipairs(type(items) == "table" and items or {}) do
            if #rows >= 1500 then break end
            local info = DecorInfo(HC, item)
            if info and type(info.name) == "string" then
                local stored, placed = tonumber(info.totalNumStored) or 0, tonumber(info.totalNumPlaced) or 0
                rows[#rows + 1] = join(info.itemID or 0, info.name, stored, placed, info.quality or 1,
                                       info.remainingRedeemable or 0, trim(info.sourceText, 120),
                                       type(item) == "table" and item.recordID or item)
            end
        end
        out.list = table.concat(rows, RS)
        DB().decor = out
        MarkScan("decor")
        done()
    end
    local searcher = try(HC.CreateCatalogSearcher)
    if type(searcher) ~= "table" then return finish(nil) end
    try(searcher.SetCollected, searcher, true)
    try(searcher.SetResultsUpdatedCallback, searcher, function() finish(searcher) end)
    try(searcher.RunSearch, searcher)
    C_Timer.After(4, function() finish(searcher) end)     -- sans rappel : on lit ce qui est là
end

function A:ScanTransmog(done)
    local TC = C_TransmogCollection
    if not TC then return done() end
    local instant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
    local catRows, work, items = {}, {}, {}

    -- étape 1 : catégories et apparences obtenues
    A:RunChunked(29, 1, function(cat)
        local name, isWeapon = try(TC.GetCategoryInfo, cat)
        if type(name) == "string" and name ~= "" then
            catRows[#catRows + 1] = join(cat, name, isWeapon and 1 or 0,
                try(TC.GetCategoryCollectedCount, cat) or 0, try(TC.GetCategoryTotal, cat) or 0)
            local apps = try(TC.GetCategoryAppearances, cat)
            for _, app in ipairs(type(apps) == "table" and apps or {}) do
                if app.isCollected and app.visualID then work[#work + 1] = { cat, app.visualID } end
            end
        end
    end, function()
        -- étape 2 : un objet représentatif par apparence obtenue
        A:RunChunked(#work, 25, function(i)
            local cat, visualID = work[i][1], work[i][2]
            local sources = try(TC.GetAppearanceSources, visualID, cat)
            if type(sources) == "table" and #sources > 0 then
                local pick = sources[1]
                for _, src in ipairs(sources) do
                    if src.isCollected then pick = src break end
                end
                local itemID = pick.itemID
                local _, _, _, equipLoc, _, classID, subClassID = try(instant, itemID)
                items[cat] = items[cat] or {}
                items[cat][#items[cat] + 1] = join(pick.sourceID, itemID, pick.name, pick.quality or 1,
                                                   classID, subClassID, equipLoc)
            end
        end, function()
            local packed = {}
            for cat, list in pairs(items) do packed[cat] = table.concat(list, RS) end
            local previous = DB().transmog
            DB().transmog = { updated = time(), cats = table.concat(catRows, RS), items = packed,
                              sets = previous and previous.sets or "", setsUpdated = previous and previous.setsUpdated or 0 }
            MarkScan("transmog")
            done()
        end)
    end)
end

function A:ScanSets(done)
    local sets = C_TransmogSets and try(C_TransmogSets.GetAllSets)
    if type(sets) ~= "table" then return done() end
    local rows = {}
    A:RunChunked(#sets, 25, function(i)
        local set = sets[i]
        local apps = try(C_TransmogSets.GetSetPrimaryAppearances, set.setID)
        local total, have = 0, 0
        for _, a in ipairs(type(apps) == "table" and apps or {}) do
            total = total + 1
            if a.collected then have = have + 1 end
        end
        rows[#rows + 1] = join(set.setID, set.name, trim(set.label or set.description or "", 80),
                               set.classMask or 0, set.expansionID or 0, have, total)
    end, function()
        local db = DB()
        db.transmog = db.transmog or { updated = time(), cats = "", items = {} }
        db.transmog.sets = table.concat(rows, RS)
        db.transmog.setsUpdated = time()
        MarkScan("sets")
        done()
    end)
end

local SCAN_ORDER = {
    achievements = "ScanAchievements", statistiques = "ScanStatistics", montures = "ScanMounts",
    mascottes = "ScanPets", jouets = "ScanToys", heritage = "ScanHeirlooms",
    transmog = "ScanTransmog", ensembles = "ScanSets", logis = "ScanDecor",
}
local SCAN_SEQUENCE = { "achievements", "statistiques", "montures", "mascottes", "jouets", "heritage", "transmog", "ensembles", "logis" }

function A:StartScans(which)
    if A.scanning then Log("Analyse déjà en cours.") return end
    local queue = {}
    for _, key in ipairs(SCAN_SEQUENCE) do
        if not which or which == "" or which == "tout" or which == key then queue[#queue + 1] = key end
    end
    if #queue == 0 then
        Log("Analyses possibles : tout, achievements, statistiques, montures, mascottes, jouets, heritage, transmog, ensembles, logis")
        return
    end
    A.scanning = true
    local i = 0
    local function nextTask()
        i = i + 1
        if i > #queue then
            A.scanning = false
            Log("Analyse terminée. Tapez /ha save pour envoyer les résultats à l'application.")
            return
        end
        local fn = A[SCAN_ORDER[queue[i]]]
        if type(fn) ~= "function" then return nextTask() end
        if not pcall(fn, A, nextTask) then nextTask() end   -- erreur : on passe à la suivante
    end
    Log("Analyse en cours (découpée pour ne pas gêner le jeu)...")
    nextTask()
end

function A:ScansStale()
    local db = DB()
    if db.settings and db.settings.autoScan == false then return false end
    local last = db.scanInfo and db.scanInfo.achievements
    return (not last) or (time() - last) > 3 * 86400
end

local LAZY = {
    talents = "CollectTalents",
    spellbook = "CollectSpellbook",
    achievements = "CollectAchievements",
    collections = "CollectCollections",
    currencies = "CollectCurrencies",
    factions = "CollectFactions",
    lockouts = "CollectLockouts",
    vault = "CollectVault",
    mythicPlus = "CollectMythicPlus",
}
A.dirty = { talents = true, spellbook = true, achievements = true, collections = true,
            currencies = true, factions = true, lockouts = true, vault = true, mythicPlus = true }

local EVENT_DIRTY = {
    PLAYER_TALENT_UPDATE = { "talents", "spellbook" },
    TRAIT_CONFIG_UPDATED = { "talents" },
    CHARACTER_POINTS_CHANGED = { "talents" },   -- Classic / TBC : point de talent placé
    PLAYER_SPECIALIZATION_CHANGED = { "talents", "spellbook" },
    ACTIVE_PLAYER_SPECIALIZATION_CHANGED = { "talents", "spellbook" },
    SPELLS_CHANGED = { "spellbook" },
    PLAYER_LEVEL_UP = { "talents", "spellbook" },
    ACHIEVEMENT_EARNED = { "achievements" },
    NEW_MOUNT_ADDED = { "collections" },
    NEW_PET_ADDED = { "collections" },
    NEW_TOY_ADDED = { "collections" },
    HEIRLOOMS_UPDATED = { "collections" },
    CURRENCY_DISPLAY_UPDATE = { "currencies" },
    CHALLENGE_MODE_COMPLETED = { "mythicPlus", "vault" },
    CHALLENGE_MODE_MAPS_UPDATE = { "mythicPlus" },
    BAG_UPDATE_DELAYED = { "mythicPlus" },   -- la clé change de main ou de niveau
    UPDATE_FACTION = { "factions" },
    MAJOR_FACTION_RENOWN_LEVEL_CHANGED = { "factions" },
    UPDATE_INSTANCE_INFO = { "lockouts" },
    WEEKLY_REWARDS_UPDATE = { "vault" },
    RUNE_UPDATED = { "talents" },               -- Season of Discovery : rune gravée ou apprise
    GLYPH_ADDED = { "talents" },                -- MoP : glyphes
    GLYPH_REMOVED = { "talents" },
    GLYPH_UPDATED = { "talents" },
}

function A:RefreshLazy()
    local db = DB()
    for key, method in pairs(LAZY) do
        if A.dirty[key] then
            local ok, result, complete = pcall(self[method], self)
            if ok and result then
                db[key] = result
                -- résultat vide ou incomplet (données pas encore chargées) : on réessaiera
                A.dirty[key] = not complete
            end
        end
    end
end

---------------------------------------------------------------------------
-- Temps de jeu (/played) : demandé sans afficher le message dans le chat
---------------------------------------------------------------------------
function A:RestoreChat()
    for _, cf in ipairs(A.chatMuted or {}) do
        pcall(cf.RegisterEvent, cf, "TIME_PLAYED_MSG")
    end
    A.chatMuted = nil
end

function A:RequestPlayed()
    if type(RequestTimePlayed) ~= "function" then return end
    if not A.chatMuted then
        A.chatMuted = {}
        for i = 1, (NUM_CHAT_WINDOWS or 10) do
            local cf = _G["ChatFrame" .. i]
            if cf and cf.UnregisterEvent then
                pcall(cf.UnregisterEvent, cf, "TIME_PLAYED_MSG")
                A.chatMuted[#A.chatMuted + 1] = cf
            end
        end
        C_Timer.After(5, function() A:RestoreChat() end)   -- filet de sécurité
    end
    pcall(RequestTimePlayed)
end

function A:OnPlayed(total, levelTime)
    if type(total) == "number" and type(levelTime) == "number" then
        DB().played = { total = total, level = levelTime, updated = time() }
    end
    if A.chatMuted then
        C_Timer.After(0.5, function() A:RestoreChat() end)
    end
end

---------------------------------------------------------------------------
-- Instantané dans la base (mémoire ; écrit sur disque au /reload)
---------------------------------------------------------------------------
local PER_CHARACTER = { "characterBank", "guildBank", "professions", "recipes", "played", "inventory", "quests",
    "equipment", "talents", "spellbook", "lockouts", "vault", "mythicPlus", "bestiary", "stats" }

function A:Snapshot(force)
    -- Jamais pendant un chargement / une déconnexion : les API renvoient alors du vide
    -- et écraseraient les bonnes données déjà enregistrées.
    if not A.worldReady then return false end
    if InCombatLockdown() and not force then
        A.snapshotAfterCombat = true   -- repris à la sortie du combat (PLAYER_REGEN_ENABLED)
        return false
    end

    local ok, char = pcall(self.CollectCharacter, self)
    if not ok or not char then return false end

    local db = DB()
    -- HermesAssistantCharDB est une sauvegarde du compte : au changement de personnage, les sections du précédent
    -- (banque, métiers, recettes, temps de jeu, bestiaire…) ne doivent pas partir avec le nouveau.
    local owner = tostring(char.name or "?") .. "-" .. tostring(char.realm or "")
    if db.owner ~= owner then
        for _, key in ipairs(PER_CHARACTER) do db[key] = nil end
        db.owner = owner
    end
    db.characterData = char
    db.otherAddons = self:OtherAddons()

    -- Chaque section n'est remplacée que si la nouvelle lecture est valide
    local ok2, prof = pcall(self.CollectProfessions, self)
    if ok2 and prof and #prof > 0 then db.professions = prof end
    local ok3, inv = pcall(self.CollectInventory, self)
    if ok3 and inv and inv.capacity > 0 then db.inventory = inv end
    local ok4, quests = pcall(self.CollectQuests, self)
    if ok4 and quests and quests.valid then db.quests = quests end
    local ok5, equip = pcall(self.CollectEquipment, self, force)
    if ok5 and equip and #equip > 0 then db.equipment = equip end
    self:RefreshLazy()

    db.settings = db.settings or { autoMinutes = 0 }
    return true
end

---------------------------------------------------------------------------
-- Empreinte du contenu : sert à ne recharger l'UI que si quelque chose a changé
-- (le temps de jeu n'en fait pas partie : il changerait à chaque minute)
function A:Signature()
    local db = DB()
    local c = db.characterData or {}
    local parts = {
        tostring(c.name), tostring(c.level), tostring(c.xp), tostring(c.money),
        tostring(c.zone), tostring(c.subzone), tostring(c.specialization), tostring(c.ilvl),
    }
    local inv = db.inventory
    if inv then
        parts[#parts + 1] = tostring(inv.used)
        for _, it in ipairs(inv.items or {}) do
            parts[#parts + 1] = it.id .. ":" .. it.count
        end
    end
    local q = db.quests
    if q then
        for _, quest in ipairs(q.list or {}) do
            local done = 0
            for _, o in ipairs(quest.objectives or {}) do
                if o.done then done = done + 1 end
            end
            parts[#parts + 1] = quest.id .. ":" .. quest.status .. ":" .. done
        end
    end
    for _, p in ipairs(db.professions or {}) do
        parts[#parts + 1] = p.name .. ":" .. p.level
    end
    for _, it in ipairs(db.equipment or {}) do
        parts[#parts + 1] = it.slot .. ":" .. it.id .. ":" .. tostring(it.ilvl)
    end
    parts[#parts + 1] = "t" .. tostring(db.talents and db.talents.points)
    parts[#parts + 1] = "a" .. tostring(db.achievements and db.achievements.points)
    parts[#parts + 1] = "m" .. tostring(db.collections and db.collections.mounts and db.collections.mounts.collected)
    for name, rec in pairs(db.recipes or {}) do
        parts[#parts + 1] = "r" .. name .. #(rec.list or {})
    end
    return table.concat(parts, "|")
end

---------------------------------------------------------------------------
-- Rechargement automatique optionnel (/ha auto <minutes>)
---------------------------------------------------------------------------
function A:CanReloadSafely()
    if InCombatLockdown() then return false end
    if UnitIsDeadOrGhost("player") then return false end
    if UnitOnTaxi("player") then return false end
    if IsInInstance() then return false end
    if (GetUnitSpeed("player") or 0) > 0 then return false end   -- seulement à l'arrêt
    if try(UnitCastingInfo, "player") or try(UnitChannelInfo, "player") then return false end
    return true
end

function A:AutoSyncTick()
    local db = DB()
    local minutes = (db.settings and db.settings.autoMinutes) or 0
    if minutes < MIN_AUTO_MINUTES then return end
    if (GetTime() - A.loadedAt) < minutes * 60 then return end
    if not A:CanReloadSafely() then return end

    if not A:Snapshot() then return end
    local sig = A:Signature()
    if sig == db.diskSig then return end   -- rien de nouveau depuis la dernière écriture

    db.diskSig = sig
    Log("Synchronisation automatique (rechargement de l'interface)...")
    ReloadUI()
end

---------------------------------------------------------------------------
-- Événements
---------------------------------------------------------------------------
A.loadedAt = GetTime()
A.pending = false
A.worldReady = false

function A:ScheduleSnapshot()
    if A.pending then return end
    A.pending = true
    C_Timer.After(DEBOUNCE_SECONDS, function()
        A.pending = false
        A:Snapshot()
    end)
end

function A:ScheduleRecipeScan(craft)
    if A.recipePending then return end
    A.recipePending = true
    C_Timer.After(1.5, function()
        A.recipePending = false
        pcall(A.ScanRecipes, A, craft)
        A:ScheduleSnapshot()
    end)
end

---------------------------------------------------------------------------
-- Bestiaire (1.9) : créatures croisées (cible, survol, barres d'info) et butin de chaque corps.
-- Le nombre de créatures tuées et leurs aptitudes viennent du journal de combat, lu par l'appli.
---------------------------------------------------------------------------
local BESTIARY_MAX_ITEMS = 40
local function plainNumber(v)
    -- depuis Midnight, certaines valeurs d'ennemis sont « secrètes » en combat : on ne les garde pas
    if type(v) ~= "number" then return nil end
    if type(issecretvalue) == "function" and issecretvalue(v) then return nil end
    return v
end

local function NpcID(guid)
    if type(guid) ~= "string" then return nil end
    local kind, _, _, _, _, id = strsplit("-", guid)
    if kind ~= "Creature" and kind ~= "Vehicle" then return nil end
    return tonumber(id)
end
A.NpcID = NpcID

local function BestiaryEntry(id, name)
    local db = DB()
    db.bestiary = db.bestiary or {}
    local e = db.bestiary[id]
    if not e then
        e = { name = name or "", loots = 0, money = 0, items = {}, zones = {} }
        db.bestiary[id] = e
    end
    if name and name ~= "" then e.name = name end
    return e
end

local noted = {}   -- GUID déjà relevés pendant la session : une fiche par créature, pas à chaque image

-- Modèle affiché d'une créature : un cadre de modèle invisible prend l'unité et rend son numéro d'affichage.
-- Gardé dans la fiche : le cache du jeu (creaturecache.wdb) est vidé à chaque mise à jour, pas le bestiaire.
local displayProbe
local function UnitDisplay(unit)
    if displayProbe == nil then
        displayProbe = false
        if type(CreateFrame) ~= "function" then return nil end
        local ok, frame = pcall(CreateFrame, "PlayerModel", nil, UIParent)
        if not ok or type(frame) ~= "table" then return nil end
        local placed = pcall(function()
            frame:SetSize(2, 2)
            frame:SetPoint("TOPLEFT", UIParent, "BOTTOMRIGHT", 50, -50)   -- hors écran
            frame:SetAlpha(0)
        end)
        if placed then displayProbe = frame end
    end
    if not displayProbe or not displayProbe.GetDisplayInfo then return nil end
    if not pcall(displayProbe.SetUnit, displayProbe, unit) then return nil end
    local ok, display = pcall(displayProbe.GetDisplayInfo, displayProbe)
    pcall(displayProbe.ClearModel, displayProbe)
    display = ok and plainNumber(display)
    return (display and display > 0) and display or nil
end
function A:NoteCreature(unit)
    if not (type(UnitExists) == "function" and try(UnitExists, unit)) or try(UnitIsPlayer, unit) then return end
    local guid = try(UnitGUID, unit)
    if type(guid) ~= "string" or (type(issecretvalue) == "function" and issecretvalue(guid)) then return end
    local id = NpcID(guid)
    if not id or noted[guid] then return end
    noted[guid] = true
    local e = BestiaryEntry(id, try(UnitName, unit))
    local level = plainNumber(try(UnitLevel, unit))
    if level and level > 0 then
        e.lvl = (e.lvl and math.min(e.lvl, level)) or level
        e.lvlMax = math.max(e.lvlMax or 0, level)
    end
    e.class = try(UnitClassification, unit) or e.class
    e.ctype = try(UnitCreatureType, unit) or e.ctype
    e.family = try(UnitCreatureFamily, unit) or e.family
    local shown, display = pcall(UnitDisplay, unit)
    if shown and display then e.display = display end
    local hp = plainNumber(try(UnitHealthMax, unit))
    if hp and hp > (e.hp or 0) then e.hp = hp end
    local power = plainNumber(try(UnitPowerMax, unit))
    if power and power > 0 then e.power, e.ptype = math.max(power, e.power or 0), plainNumber(try(UnitPowerType, unit)) end
    local mapID = C_Map and try(C_Map.GetBestMapForUnit, "player")
    local info = mapID and C_Map and try(C_Map.GetMapInfo, mapID)
    if info and info.name then e.zones[info.name] = (e.zones[info.name] or 0) + 1 end
    e.seen = time()
end

-- PNJ qui donne / reprend une quête : le jeu ne le dit qu'à l'ouverture de la fenêtre de quête, on le note là.
local questNpcPending
function A:NoteQuestNpc(event)
    local name = try(UnitName, "questnpc") or try(UnitName, "npc")
    if type(name) ~= "string" or name == "" then return end
    if event == "QUEST_DETAIL" then questNpcPending = name return end
    local id = try(GetQuestID)
    if type(id) == "number" and id > 0 then
        local db = DB()
        db.questNpcs = db.questNpcs or {}
        local e = db.questNpcs[id] or {}
        e.finisher = name
        db.questNpcs[id] = e
    end
end

function A:NoteQuestAccepted(a1, a2)
    local id = type(a2) == "number" and a2 or a1               -- Classic : (index, numéro) ; Retail : (numéro)
    if type(id) ~= "number" or not questNpcPending then return end
    local db = DB()
    db.questNpcs = db.questNpcs or {}
    local e = db.questNpcs[id] or {}
    e.giver = questNpcPending
    db.questNpcs[id] = e
    questNpcPending = nil
end

local looted = {}  -- corps déjà comptés (on peut rouvrir la fenêtre de butin)
function A:NoteLoot()
    if type(GetNumLootItems) ~= "function" then return end
    local corpses = {}
    for slot = 1, (try(GetNumLootItems) or 0) do
        local sources = { try(GetLootSourceInfo, slot) }
        local slotType = try(GetLootSlotType, slot)
        local link = try(GetLootSlotLink, slot)
        local _, name, quantity, _, quality = try(GetLootSlotInfo, slot)
        for i = 1, #sources, 2 do
            local guid, amount = sources[i], sources[i + 1]
            local id = NpcID(guid)
            if id and not looted[guid] then
                corpses[guid] = id
                local e = BestiaryEntry(id)
                if slotType == 2 then                       -- pièces : la quantité est en cuivre
                    e.money = (e.money or 0) + (tonumber(amount) or 0)
                elseif type(link) == "string" then
                    local itemID = tonumber(link:match("item:(%d+)"))
                    if itemID and (e.items[itemID] or A.CountKeys(e.items) < BESTIARY_MAX_ITEMS) then
                        local it = e.items[itemID] or { name = link:match("%[(.-)%]") or name or "", q = quality or 1, n = 0, c = 0 }
                        it.n = it.n + 1
                        it.c = it.c + (tonumber(amount) or quantity or 1)
                        e.items[itemID] = it
                    end
                end
            end
        end
    end
    for guid, id in pairs(corpses) do
        looted[guid] = true
        local e = BestiaryEntry(id)
        e.loots = (e.loots or 0) + 1
    end
end

function A.CountKeys(t)
    local n = 0
    for _ in pairs(t) do n = n + 1 end
    return n
end

function A:ScheduleBankScan(guild)
    local key = guild and "guildPending" or "bankPending"
    if A[key] then return end
    A[key] = true
    C_Timer.After(1.2, function()
        A[key] = false
        if not A.worldReady then return end
        if guild then
            pcall(A.ScanGuildBankTab, A)
        else
            pcall(A.ScanCharacterBank, A)
            pcall(A.ScanWarbandBank, A)
        end
    end)
end

local frame = CreateFrame("Frame")
frame:RegisterEvent("ADDON_LOADED")
frame:RegisterEvent("PLAYER_ENTERING_WORLD")
frame:RegisterEvent("PLAYER_LEAVING_WORLD")
frame:RegisterEvent("PLAYER_LOGOUT")
frame:RegisterEvent("PLAYER_REGEN_ENABLED")

-- Événements facultatifs : certains n'existent pas selon la version du jeu
local optionalEvents = {
    "BAG_UPDATE_DELAYED", "QUEST_LOG_UPDATE", "PLAYER_MONEY", "PLAYER_XP_UPDATE",
    "PLAYER_LEVEL_UP", "ZONE_CHANGED_NEW_AREA", "ZONE_CHANGED",
    "PLAYER_SPECIALIZATION_CHANGED", "SKILL_LINES_CHANGED", "PLAYER_EQUIPMENT_CHANGED",
    "PLAYER_TALENT_UPDATE", "TIME_PLAYED_MSG", "TRAIT_CONFIG_UPDATED", "CHARACTER_POINTS_CHANGED",
    "ACTIVE_PLAYER_SPECIALIZATION_CHANGED", "SPELLS_CHANGED", "ACHIEVEMENT_EARNED",
    "NEW_MOUNT_ADDED", "NEW_PET_ADDED", "NEW_TOY_ADDED", "HEIRLOOMS_UPDATED",
    "TRADE_SKILL_LIST_UPDATE", "TRADE_SKILL_SHOW", "TRADE_SKILL_UPDATE", "CRAFT_SHOW", "CRAFT_UPDATE",
    "CURRENCY_DISPLAY_UPDATE", "UPDATE_FACTION", "MAJOR_FACTION_RENOWN_LEVEL_CHANGED",
    "UPDATE_INSTANCE_INFO", "WEEKLY_REWARDS_UPDATE",
    "QUEST_WATCH_LIST_CHANGED", "SUPER_TRACKING_CHANGED", "QUEST_TURNED_IN", "PLAYER_DEAD",
    "BANKFRAME_OPENED", "BANKFRAME_CLOSED", "GUILDBANKFRAME_OPENED", "GUILDBANKBAGSLOTS_CHANGED",
    "CHALLENGE_MODE_COMPLETED", "CHALLENGE_MODE_MAPS_UPDATE",
    "PLAYER_TARGET_CHANGED", "UPDATE_MOUSEOVER_UNIT", "NAME_PLATE_UNIT_ADDED", "LOOT_OPENED",
    "BARBER_SHOP_OPEN", "BARBER_SHOP_APPEARANCE_APPLIED", "RUNE_UPDATED", "GLYPH_ADDED", "GLYPH_REMOVED",
    "GLYPH_UPDATED", "TRANSMOGRIFY_SUCCESS", "QUEST_DETAIL", "QUEST_ACCEPTED", "QUEST_COMPLETE",
}
for _, ev in ipairs(optionalEvents) do
    pcall(frame.RegisterEvent, frame, ev)
end

frame:SetScript("OnEvent", function(_, event, arg1, arg2, arg3)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON_NAME then
            local db = DB()
            db.settings = db.settings or {}
            db.settings.autoMinutes = db.settings.autoMinutes or 0
            if db.settings.autoScan == nil then db.settings.autoScan = true end
            if db.settings.combatLog == nil then db.settings.combatLog = false end
        end
    elseif event == "PLAYER_LEAVING_WORLD" or event == "PLAYER_LOGOUT" then
        -- On fige tout : les données restent celles du dernier bon instantané
        A.worldReady = false
    elseif event == "TIME_PLAYED_MSG" then
        A:OnPlayed(arg1, arg2)
    elseif event == "PLAYER_ENTERING_WORLD" then
        C_Timer.After(2, function()
            A.worldReady = true
            pcall(A.StoreCustomization, A)          -- au cas où le client la donne hors du barbier
            A:Snapshot()
            pcall(RequestRaidInfo)
        end)
        C_Timer.After(4, function() A:RequestPlayed() end)
        C_Timer.After(3, function()
            -- Mode Focus de l'appli : le journal de combat (fichier Logs/WoWCombatLog*.txt) lui sert à savoir
            -- quand vous êtes en combat. Activé seulement si vous l'avez demandé : /ha combatlog on
            local db = DB()
            if db.settings and db.settings.combatLog and type(LoggingCombat) == "function" then
                pcall(LoggingCombat, true)
            end
        end)
        C_Timer.After(45, function()
            if A.worldReady and not InCombatLockdown() and not IsInInstance() and A:ScansStale() then A:StartScans() end
        end)
    elseif event == "PLAYER_REGEN_ENABLED" then
        -- Un instantané refusé pendant le combat (par exemple 2 s après la connexion) est repris ici ;
        -- sinon les données du personnage précédent restaient jusqu'au prochain événement du jeu.
        if A.snapshotAfterCombat then
            A.snapshotAfterCombat = false
            A:ScheduleSnapshot()
        end
    elseif event == "BARBER_SHOP_OPEN" or event == "BARBER_SHOP_APPEARANCE_APPLIED" then
        -- seul moment où le jeu donne la personnalisation : retenue pour la vue 3D de l'appli
        C_Timer.After(0.5, function() if A:StoreCustomization() then A:ScheduleSnapshot() end end)
    elseif event == "TRADE_SKILL_LIST_UPDATE" or event == "TRADE_SKILL_SHOW" or event == "TRADE_SKILL_UPDATE" then
        A:ScheduleRecipeScan()
    elseif event == "CRAFT_SHOW" or event == "CRAFT_UPDATE" then
        A:ScheduleRecipeScan(true)
    elseif event == "BANKFRAME_OPENED" then
        A.bankOpen = true
        A:ScheduleBankScan(false)
    elseif event == "BANKFRAME_CLOSED" then
        A.bankOpen = false
    elseif event == "GUILDBANKFRAME_OPENED" or event == "GUILDBANKBAGSLOTS_CHANGED" then
        A:ScheduleBankScan(true)
    elseif event == "PLAYER_TARGET_CHANGED" then
        pcall(A.NoteCreature, A, "target")
    elseif event == "UPDATE_MOUSEOVER_UNIT" then
        pcall(A.NoteCreature, A, "mouseover")
    elseif event == "NAME_PLATE_UNIT_ADDED" then
        pcall(A.NoteCreature, A, arg1)
    elseif event == "LOOT_OPENED" then
        pcall(A.NoteLoot, A)
    elseif event == "QUEST_DETAIL" or event == "QUEST_COMPLETE" then
        pcall(A.NoteQuestNpc, A, event)
    elseif event == "QUEST_ACCEPTED" then
        pcall(A.NoteQuestAccepted, A, arg1, arg2)
    else
        if event == "PLAYER_DEAD" then
            A:AddLog("death", "Mort")
        elseif event == "QUEST_TURNED_IN" then
            local text = "Quête rendue : " .. A:TurnedInTitle(arg1)
            if type(arg2) == "number" and arg2 > 0 then text = text .. " (+" .. arg2 .. " XP)" end
            A:AddLog("quest", text)
        elseif event == "ACHIEVEMENT_EARNED" then
            local _, name = try(GetAchievementInfo, arg1)
            if name then A:AddLog("achievement", "Haut fait : " .. name) end
        elseif event == "PLAYER_LEVEL_UP" then
            A:AddLog("level", "Niveau " .. tostring(arg1))
            C_Timer.After(2, function() A:RequestPlayed() end)
        elseif event == "BAG_UPDATE_DELAYED" and A.bankOpen then
            A:ScheduleBankScan(false)
        end
        for _, key in ipairs(EVENT_DIRTY[event] or {}) do
            A.dirty[key] = true
        end
        A:ScheduleSnapshot()
    end
end)

C_Timer.NewTicker(TICK_SECONDS, function() A:AutoSyncTick() end)
C_Timer.NewTicker(PLAYED_REFRESH_SECONDS, function() A:RequestPlayed() end)

---------------------------------------------------------------------------
-- Commandes : /ha, /hermes
---------------------------------------------------------------------------
SLASH_HERMESASSISTANT1 = "/hermes"
SLASH_HERMESASSISTANT2 = "/ha"
SlashCmdList["HERMESASSISTANT"] = function(msg)
    msg = strtrim(msg or "")
    local cmd, arg = msg:match("^(%S*)%s*(.-)$")
    cmd = (cmd or ""):lower()
    if NS.Chat and NS.Chat.Canonical then cmd = NS.Chat.Canonical("ha", cmd) end   -- alias et mots communs

    if cmd == "save" then
        for key in pairs(A.dirty) do A.dirty[key] = true end
        pcall(RequestRaidInfo)
        A:Snapshot(true)
        Log("Données enregistrées, rechargement de l'interface pour écrire le fichier...")
        ReloadUI()

    elseif cmd == "auto" then
        local db = DB()
        db.settings = db.settings or {}
        local value = (arg or ""):lower()
        if value == "off" or value == "0" then
            db.settings.autoMinutes = 0
            Log("Synchronisation automatique désactivée.")
        else
            local minutes = tonumber(value)
            if not minutes or minutes < MIN_AUTO_MINUTES then
                Log("Usage : /ha auto <minutes> (minimum " .. MIN_AUTO_MINUTES .. ") ou /ha auto off")
            else
                db.settings.autoMinutes = math.floor(minutes)
                Log("Synchronisation automatique toutes les " .. db.settings.autoMinutes ..
                    " min (hors combat, hors instance, personnage à l'arrêt, seulement si quelque chose a changé).")
            end
        end

    elseif cmd == "combatlog" then
        local db = DB()
        db.settings = db.settings or {}
        local value = (arg or ""):lower()
        if value == "on" or value == "off" then
            db.settings.combatLog = (value == "on")
            if type(LoggingCombat) == "function" then pcall(LoggingCombat, db.settings.combatLog) end
            Log(db.settings.combatLog
                and "Journal de combat activé (dossier Logs de WoW) : l'appli s'en sert pour le mode Focus."
                or "Journal de combat désactivé.")
        else
            Log("Journal de combat : " .. ((db.settings.combatLog and "activé") or "désactivé")
                .. " — /ha combatlog on | off")
        end

    elseif cmd == "scan" then
        A:StartScans((arg or ""):lower())

    elseif cmd == "way" and NS.Waypoint then
        NS.Waypoint.Command(arg or "")

    elseif cmd == "way" then
        -- /ha way [carte] x y [titre] : point de route du jeu (sans TomTom), donné par WoW Assistant / Hermes
        local tokens = {}
        for tok in (arg or ""):gmatch("%S+") do tokens[#tokens + 1] = tok end
        local nums = {}
        for _, tok in ipairs(tokens) do
            local n = tonumber((tok:gsub("^#", ""):gsub(",", ".")))
            if not n or #nums >= 3 then break end
            nums[#nums + 1] = n
        end
        local mapID, x, y
        if #nums == 3 then
            mapID, x, y = nums[1], nums[2], nums[3]
        elseif #nums == 2 then
            x, y = nums[1], nums[2]
            mapID = C_Map and C_Map.GetBestMapForUnit and try(C_Map.GetBestMapForUnit, "player")
        end
        if not (mapID and x and y and C_Map and C_Map.SetUserWaypoint and UiMapPoint) then
            Log("Usage : /ha way [carte] x y   (ex. /ha way 45.3 60.1 dans la zone actuelle)")
        elseif pcall(C_Map.SetUserWaypoint, UiMapPoint.CreateFromCoordinates(mapID, x / 100, y / 100)) then
            if C_SuperTrack and C_SuperTrack.SetSuperTrackedUserWaypoint then
                pcall(C_SuperTrack.SetSuperTrackedUserWaypoint, true)
            end
            local info = C_Map.GetMapInfo and try(C_Map.GetMapInfo, mapID)
            Log(string.format("Point de route : %s %.1f %.1f", info and info.name or tostring(mapID), x, y))
        else
            Log("Point de route impossible sur cette carte.")
        end

    elseif cmd == "diag" then
        A:Snapshot(true)
        local db = DB()
        Log("Spécialisation : '" .. tostring(A:GetSpecName()) .. "'")
        local equip = db.equipment or {}
        local withTip = 0
        for _, it in ipairs(equip) do
            if it.tooltip and #it.tooltip > 0 then withTip = withTip + 1 end
        end
        Log(string.format("Équipement : %d objets, %d avec infobulle", #equip, withTip))
        Log("Temps de jeu : " .. (db.played and (db.played.total .. " s") or "pas encore reçu"))
        -- diagnostic de la spécialisation : ce que renvoie chaque API
        local csi = C_SpecializationInfo
        Log("Spéc. C_SpecializationInfo.GetSpecialization = " .. tostring(csi and try(csi.GetSpecialization)))
        Log("Spéc. GetSpecialization = " .. tostring(try(GetSpecialization)))
        Log("Spéc. PlayerUtil.GetCurrentSpecID = " .. tostring(PlayerUtil and try(PlayerUtil.GetCurrentSpecID)))
        Log(string.format("Talents : %d points / grimoire : %d onglets / hauts faits : %s pts / montures : %s",
            db.talents and db.talents.points or 0, #(db.spellbook or {}),
            tostring(db.achievements and db.achievements.points),
            tostring(db.collections and db.collections.mounts and db.collections.mounts.collected)))
        local info = db.scanInfo or {}
        Log(string.format("Analyses : hauts faits %s / montures %s / mascottes %s / transmog %s (tapez /ha scan)",
            info.achievements and "ok" or "non", info.mounts and "ok" or "non",
            info.pets and "ok" or "non", info.transmog and "ok" or "non"))
        Log(string.format("Monnaies : %d / réputations : %d / verrouillages : %d / Chambre forte : %d activités",
            #(db.currencies or {}), #(db.factions or {}),
            db.lockouts and #(db.lockouts.instances or {}) or 0, db.vault and #(db.vault.activities or {}) or 0))
        local recipeCount = 0
        for _, rec in pairs(db.recipes or {}) do recipeCount = recipeCount + #(rec.list or {}) end
        Log("Recettes enregistrées : " .. recipeCount .. " (ouvrez la fenêtre d'un métier pour les importer)")
        A:RequestPlayed()

    elseif cmd == "" then
        A:Snapshot(true)
        local db = DB()
        local d = db.characterData
        local function status()
            local F = NS.Chat.Field
            if not d then F("ha", "Personnage", "aucune donnée pour l'instant", "warn") return end
            F("ha", "Personnage", string.format("%s (%s) — niveau %s %s %s — %s",
                d.titleName or d.name or "?", d.realm or "?", d.level or "?", d.class or "", d.specialization or "",
                d.faction or ""))
            local inv, q = db.inventory, db.quests
            F("ha", "Sacs", string.format("%s/%s — quêtes %s — métiers %s — objets équipés %s",
                inv and inv.used or 0, inv and inv.capacity or 0,
                q and #(q.list or {}) or 0, #(db.professions or {}), #(db.equipment or {})))
            local minutes = (db.settings and db.settings.autoMinutes) or 0
            F("ha", "Sync auto", minutes > 0 and ("toutes les " .. minutes .. " min")
                or "désactivée (/ha auto 5 pour l'activer, /ha save pour écrire tout de suite)",
                minutes > 0 and "ok" or "warn")
            F("ha", "Journal de combat", (db.settings and db.settings.combatLog) and "activé" or "désactivé")
        end
        if NS.Chat then NS.Chat.Dashboard("ha", status) elseif d then Log(d.name or "?") end
    elseif NS.commands[cmd] then
        -- commandes des autres fichiers de l'addon (carnet, GPS, hôtel des ventes, compteur…)
        local ok, err = pcall(NS.commands[cmd], arg or "")
        if not ok then Log("Erreur : " .. tostring(err)) end
    elseif NS.Chat then
        NS.Chat.Unknown("ha", cmd)
    else
        Log("Commande inconnue : /ha " .. cmd)
    end
end


---------------------------------------------------------------------------
-- Espace de noms partagé avec les autres fichiers de l'addon (Theme, Minimap, Notebook, Waypoint, Auction, Meter)
---------------------------------------------------------------------------
NS.A, NS.Log, NS.try, NS.DB, NS.Translate, NS.round1 = A, Log, try, DB, Translate, round1
function NS.OtherAddon(kind) return A:OtherAddon(kind) end
NS.name = ADDON_NAME
HermesAssistantNS = NS          -- partagé avec l'addon Aether Quest (quêtes, parcours), qui en dépend
NS.commands = NS.commands or {}
NS.media = "Interface\\AddOns\\" .. tostring(ADDON_NAME) .. "\\Media\\"

-- Version du jeu : d'abord WOW_PROJECT_ID, puis le numéro d'interface. Les modules testent surtout la présence
-- des API (C_DamageMeter, C_AuctionHouse, Menu…), jamais le seul nom de la version.
function NS.Flavor()
    local _, _, _, interface = (GetBuildInfo or function() end)()
    interface = tonumber(interface) or 0
    local id = WOW_PROJECT_ID
    local name
    if id ~= nil and id == WOW_PROJECT_MAINLINE then name = "retail"
    elseif id ~= nil and id == WOW_PROJECT_CLASSIC then name = "classic"
    elseif id ~= nil and id == WOW_PROJECT_BURNING_CRUSADE_CLASSIC then name = "tbc"
    elseif id ~= nil and id == (WOW_PROJECT_MISTS_CLASSIC or -1) then name = "mists"
    elseif interface >= 110000 then name = "retail"
    elseif interface >= 50000 and interface < 60000 then name = "mists"
    elseif interface >= 20000 and interface < 30000 then name = "tbc"
    elseif interface >= 10000 and interface < 20000 then name = (interface >= 16000) and "forever" or "classic"
    else name = "unknown" end
    if interface >= 16000 and interface < 20000 then name = "forever" end
    return name, interface
end

-- Nom du royaume ; WoW Forever le rend vide (04/12) : on met alors le nom de la version, pour que l'HV et la liste
-- des personnages aient une clé lisible.
local FLAVOR_REALM = { forever = "Forever", retail = "Retail", mists = "MoP", tbc = "TBC", classic = "Classic" }
function NS.RealmName()
    local realm = try(GetRealmName)
    if type(realm) == "string" and realm ~= "" then return realm end
    return FLAVOR_REALM[(NS.Flavor())] or "?"
end

-- Appel protégé qui rend TOUTES les valeurs (try s'arrête à 8 : GetBattlefieldScore, GetAuctionItemInfo… en ont plus)
function NS.tryAll(fn, ...)
    if type(fn) ~= "function" then return nil end
    local function pack(...) return select("#", ...), { ... } end
    local n, r = pack(pcall(fn, ...))
    if not r[1] then return nil end
    return (unpack or table.unpack)(r, 2, n)
end

-- Valeur « secrète » (Midnight 12.x, en combat) : inutilisable par un addon, on la traite comme absente.
function NS.Plain(v)
    if v == nil then return nil end
    if type(issecretvalue) == "function" then
        local ok, secret = pcall(issecretvalue, v)
        if not ok or secret then return nil end
    end
    return v
end

-- Table propre à tout le compte (les deux factions, tous les personnages) : carnet, prix, réglages d'interface.
function NS.AccountDB()
    HermesAssistantDB = HermesAssistantDB or {}
    local db = HermesAssistantDB
    db.version = 1
    db.settings = db.settings or {}
    return db
end

-- Couleur de classe en code |cffrrggbb (repli : gris)
function NS.ClassColor(classFile)
    local c = classFile and RAID_CLASS_COLORS and RAID_CLASS_COLORS[classFile]
    if c and c.colorStr then return "|c" .. c.colorStr end
    if c then return string.format("|cff%02x%02x%02x", c.r * 255, c.g * 255, c.b * 255) end
    return "|cffbbbbbb"
end
