-- Auction.lua : prix de l'hôtel des ventes sans addon tiers.
-- Bouton « Scanner » posé sur la fenêtre de l'hôtel des ventes : un scan complet (Retail : C_AuctionHouse.
-- ReplicateItems ; Classic : QueryAuctionItems « tout d'un coup »), limité par le jeu à un toutes les 15 min.
-- On garde, par royaume (et faction sur Classic), le prix unitaire minimal de chaque objet, la quantité en vente et
-- un historique quotidien court. Infobulle des objets : prix HV et ancienneté.
-- Données : HermesAssistantDB.auction (lu par WoW Assistant et l'agent pour les conseils de vente / d'achat).
local ADDON_NAME, NS = ...
local T = NS.Theme
local AH = {}
NS.Auction = AH

local HISTORY_DAYS = 21
local CHUNK = 600                 -- entrées traitées par image : le jeu ne se fige pas pendant le scan
local try, plain = NS.try, NS.Plain

local all = NS.tryAll

local function realmKey()
    local realm = (GetNormalizedRealmName and try(GetNormalizedRealmName)) or try(GetRealmName) or "?"
    if realm == "" or realm == "?" then realm = NS.RealmName() end       -- WoW Forever : nom de royaume vide
    if C_AuctionHouse and C_AuctionHouse.ReplicateItems then return realm end   -- Retail : HV commun aux factions
    return realm .. "-" .. (try(UnitFactionGroup, "player") or "?")
end

function AH.Store()
    local db = NS.AccountDB()
    db.auction = db.auction or {}
    local key = realmKey()
    db.auction[key] = db.auction[key] or { prices = {}, history = {} }
    return db.auction[key], key
end

-- Prix : "min:quantité" (chaîne compacte), historique : "jour:min,jour:min"
function AH.Price(itemID)
    local s = AH.Store()
    local raw = s.prices[itemID]
    if not raw then return nil end
    local price, qty = raw:match("^(%d+):(%d+)$")
    return tonumber(price), tonumber(qty), s.scanned
end

local function today() return math.floor((time() or 0) / 86400) end

local function commit(mins, qtys, names)
    local s = AH.Store()
    s.names = s.names or {}                   -- nom de chaque objet (une fois) : recherche par nom dans l'application
    local day = today()
    local n = 0
    for id, price in pairs(mins) do
        s.prices[id] = price .. ":" .. (qtys[id] or 0)
        if names[id] and not s.names[id] then s.names[id] = names[id] end
        local hist = s.history[id] or ""
        local kept = {}
        for d, p in hist:gmatch("(%d+):(%d+)") do
            if tonumber(d) ~= day and day - tonumber(d) < HISTORY_DAYS then kept[#kept + 1] = d .. ":" .. p end
        end
        kept[#kept + 1] = day .. ":" .. price
        s.history[id] = table.concat(kept, ",")
        n = n + 1
    end
    s.scanned, s.count = time(), n
    return n
end

---------------------------------------------------------------------------
-- Scan
---------------------------------------------------------------------------
AH.scanning = false

local function setStatus(text)
    if AH.button then AH.button.status:SetText(NS.Translate(text)) end
end

local function process(total, getInfo)
    local mins, qtys, names, i = {}, {}, {}, 0
    local ticker
    local function step()
        local last = math.min(total, i + CHUNK)
        for k = i, last - 1 do
            -- name, texture, count, quality, usable, level, levelType, minBid, minIncrement, buyout, bid, highBidder,
            -- bidderFullName, owner, ownerFullName, saleStatus, itemID, hasAllInfo
            local name, _, count, _, _, _, _, _, _, buyout, _, _, _, _, _, _, itemID = getInfo(k)
            count, buyout, itemID = plain(count), plain(buyout), plain(itemID)
            if itemID and type(name) == "string" and name ~= "" then names[itemID] = name end
            if itemID and buyout and buyout > 0 and count and count > 0 then
                local unit = math.floor(buyout / count)
                if not mins[itemID] or unit < mins[itemID] then mins[itemID] = unit end
                qtys[itemID] = (qtys[itemID] or 0) + count
            end
        end
        i = last
        setStatus(string.format("Analyse : %d / %d", i, total))
        if i >= total then
            if ticker then ticker:Cancel() end
            local n = commit(mins, qtys, names)
            AH.scanning = false
            setStatus(string.format("%d objets — %s", n, date("%H:%M")))
            NS.Log(string.format("Hôtel des ventes : %d prix enregistrés (%d annonces). /ha save pour les envoyer.", n, total))
            local deals = AH.Deals and AH.Deals() or {}
            if #deals > 0 then
                T.Alert(string.format("Liste d'achats : %d bonne(s) affaire(s) — %s", #deals, deals[1].name), true)
            end
            if AH.Panel and AH.Panel.frame and AH.Panel.frame:IsShown() then AH.Panel.Refresh() end
        end
    end
    ticker = C_Timer.NewTicker(0.01, step)
end

function AH.Scan()
    if AH.scanning then return end
    if C_AuctionHouse and C_AuctionHouse.ReplicateItems then
        AH.scanning = true
        AH.mode = "replicate"
        setStatus("Demande envoyée au serveur…")
        if not pcall(C_AuctionHouse.ReplicateItems) then AH.scanning = false setStatus("Scan refusé par le jeu") end
        return
    end
    if type(QueryAuctionItems) == "function" then
        local canQuery, canAll = try(CanSendAuctionQuery)
        if not canAll then
            setStatus("Scan complet possible toutes les 15 min")
            NS.Log("Hôtel des ventes : le jeu limite le scan complet à un toutes les 15 minutes.")
            return
        end
        AH.scanning = true
        AH.mode = "getall"
        setStatus("Demande envoyée au serveur (peut prendre 30 s)…")
        -- texte, niveau min, niveau max, page, utilisable, qualité, tout d'un coup
        if not pcall(QueryAuctionItems, "", nil, nil, 0, false, nil, true) then
            AH.scanning = false
            setStatus("Scan refusé par le jeu")
        end
        return
    end
    NS.Log("Hôtel des ventes : aucune API de scan sur cette version du jeu.")
end

---------------------------------------------------------------------------
-- Bouton posé sur la fenêtre de l'hôtel des ventes
---------------------------------------------------------------------------
local function ahFrame() return AuctionHouseFrame or AuctionFrame end

-- Scan automatique à l'ouverture de l'hôtel des ventes (si le dernier date de plus de 15 min) : réglage du compte.
local AUTO_DELAY = 15 * 60
function AH.AutoEnabled() return NS.AccountDB().settings.auctionAuto and true or false end

function AH.SetAuto(on)
    NS.AccountDB().settings.auctionAuto = on and true or false
    if AH.autoButton then
        AH.autoButton:SetLabel(on and "Auto : oui" or "Auto : non")
        AH.autoButton:SetSelected(on)
    end
    NS.Log(on and "Hôtel des ventes : scan automatique à l'ouverture (toutes les 15 min au plus)."
               or "Hôtel des ventes : scan automatique coupé.")
    local other = on and NS.OtherAddon("prices")
    if other then
        -- le jeu n'accorde qu'un scan complet toutes les 15 min, à partager avec l'autre addon
        NS.Log(other, "est actif : WoW Assistant lit déjà ses prix, et le scan complet du jeu (un toutes les 15 min) est partagé avec lui.")
    end
end

local function autoScan()
    if not AH.AutoEnabled() or AH.scanning then return end
    local s = AH.Store()
    if not s.scanned or (time() - s.scanned) >= AUTO_DELAY then AH.Scan() end
end

local function attach()
    local parent = ahFrame()
    if not parent then return end
    if not AH.button then
        -- bouton rouge du jeu (même modèle que « Recherche ») : il se fond dans la fenêtre de l'hôtel des ventes
        local ok, b = pcall(CreateFrame, "Button", "HermesAssistantScanButton", parent, "UIPanelButtonTemplate")
        if not ok or not b then b = T.Button(parent, "Scanner (Hermes)", 150, AH.Scan) end
        b:SetSize(150, 22)
        if b.SetText then b:SetText(NS.Translate("Scanner (Hermes)")) end
        b:SetScript("OnClick", function() AH.Scan() end)
        local icon = b:CreateTexture(nil, "OVERLAY")
        icon:SetTexture(NS.media .. "icon.tga")
        icon:SetSize(16, 16)
        icon:SetPoint("LEFT", b, "LEFT", 6, 0)
        local auto = T.Button(parent, "Auto : non", 90, function() AH.SetAuto(not AH.AutoEnabled()) end)
        auto:SetPoint("RIGHT", b, "LEFT", -6, 0)
        auto:SetScript("OnEnter", function(self)
            GameTooltip:SetOwner(self, "ANCHOR_TOP")
            GameTooltip:AddLine(NS.Translate("Scan automatique"), 1, 0.82, 0)
            GameTooltip:AddLine(NS.Translate("Scanne dès l'ouverture de l'hôtel des ventes si le dernier scan a plus de 15 min. Aucune clé API : WoW Assistant lit ces prix après /ha save."), 1, 1, 1, true)
            GameTooltip:Show()
        end)
        auto:SetScript("OnLeave", function() GameTooltip:Hide() end)
        AH.autoButton = auto
        b.status = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
        b.status:SetPoint("RIGHT", auto, "LEFT", -8, 0)
        b.status:SetJustifyH("RIGHT")
        AH.button = b
    end
    AH.autoButton:SetLabel(AH.AutoEnabled() and "Auto : oui" or "Auto : non")
    AH.autoButton:SetSelected(AH.AutoEnabled())
    AH.autoButton:Show()
    -- en bas à droite, sur la ligne des onglets « Acheter / Vente »
    AH.button:ClearAllPoints()
    AH.button:SetPoint("TOPRIGHT", parent, "BOTTOMRIGHT", -6, -4)
    AH.button:Show()
    local s = AH.Store()
    setStatus(s.scanned and string.format("%d objets — %s", s.count or 0, T.Ago(s.scanned)) or "Jamais scanné")
    C_Timer.After(1, autoScan)
end

function AH.Summary()
    local s, key = AH.Store()
    if not s.scanned then
        NS.Log("Hôtel des ventes (" .. key .. ") : jamais scanné. Ouvrez l'hôtel des ventes et cliquez « Scanner (Hermes) ».")
    else
        NS.Log(string.format("Hôtel des ventes (%s) : %d prix, dernier scan %s.", key, s.count or 0, T.Ago(s.scanned)))
    end
end

---------------------------------------------------------------------------
-- Infobulle des objets
---------------------------------------------------------------------------
local function itemIDFromLink(link)
    return link and tonumber(link:match("item:(%d+)"))
end

-- guard : Classic peut appeler OnTooltipSetItem deux fois pour la même infobulle (remis à zéro à l'effacement)
local function addPrice(tooltip, itemID, guard)
    if not itemID or (guard and tooltip.hermesPriced == itemID) then return end
    local price, qty, scanned = AH.Price(itemID)
    if not price then return end
    tooltip.hermesPriced = itemID
    tooltip:AddDoubleLine("|T" .. NS.media .. "icon:12|t " .. NS.Translate("HV (unité)"),
        T.Money(price) .. string.format(" |cff999999×%d, %s|r", qty or 0, T.Ago(scanned)), 1, 0.82, 0.38, 1, 1, 1)
    tooltip:Show()
end

local function hookTooltips()
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
        TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tt, data)
            if tt == GameTooltip or tt == ItemRefTooltip then pcall(addPrice, tt, data and plain(data.id)) end
        end)
        return
    end
    for _, tt in ipairs({ GameTooltip, ItemRefTooltip }) do
        if tt and tt.HookScript then
            tt:HookScript("OnTooltipSetItem", function(self)
                local _, link = self:GetItem()
                pcall(addPrice, self, itemIDFromLink(link), true)
            end)
            tt:HookScript("OnTooltipCleared", function(self) self.hermesPriced = nil end)
        end
    end
end

NS.commands.hv = function(arg)
    arg = (arg or ""):lower()
    if arg == "scan" then AH.Scan()
    elseif arg == "auto" then AH.SetAuto(not AH.AutoEnabled())
    else AH.Summary() end
end

local ev = CreateFrame("Frame")
for _, name in ipairs({ "PLAYER_LOGIN", "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED", "REPLICATE_ITEM_LIST_UPDATE",
                        "AUCTION_ITEM_LIST_UPDATE" }) do
    pcall(ev.RegisterEvent, ev, name)
end
ev:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_LOGIN" then
        hookTooltips()
    elseif event == "AUCTION_HOUSE_SHOW" then
        C_Timer.After(0.2, attach)
    elseif event == "AUCTION_HOUSE_CLOSED" then
        if AH.button then AH.button:Hide() end
        if AH.autoButton then AH.autoButton:Hide() end
    elseif event == "REPLICATE_ITEM_LIST_UPDATE" and AH.scanning and AH.mode == "replicate" then
        AH.mode = "processing"
        local total = try(C_AuctionHouse.GetNumReplicateItems) or 0
        process(total, function(k) return all(C_AuctionHouse.GetReplicateItemInfo, k) end)
    elseif event == "AUCTION_ITEM_LIST_UPDATE" and AH.scanning and AH.mode == "getall" then
        AH.mode = "processing"
        local total = try(GetNumAuctionItems, "list") or 0
        process(total, function(k) return all(GetAuctionItemInfo, "list", k + 1) end)
    end
end)
