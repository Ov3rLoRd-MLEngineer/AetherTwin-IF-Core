-- AuctionPanel.lua : notre panneau d'hôtel des ventes, posé à droite de la fenêtre du jeu (toutes versions).
--   Prix            recherche par nom dans nos scans : prix actuel, moyenne et tendance sur 21 jours
--   Vendre          vos sacs triés par valeur ; clic → prix conseillé (stratégie au choix), posé dans le champ du jeu
--   Liste d'achats  objets suivis avec prix maximum ; « bonne affaire » quand le scan passe sous ce prix
-- Stratégies de prix : AH.Strategies (base pour plus tard ; on pourra en ajouter sans toucher au panneau).
local ADDON_NAME, NS = ...
local T = NS.Theme
local AH = NS.Auction
local try, plain = NS.try, NS.Plain
local P = {}
AH.Panel = P

local ROWS = 24          -- lignes préparées ; le nombre affiché suit la hauteur de la fenêtre

---------------------------------------------------------------------------
-- Statistiques et stratégies
---------------------------------------------------------------------------
function AH.History(itemID)
    local raw = AH.Store().history[itemID] or ""
    local list = {}
    for d, p in raw:gmatch("(%d+):(%d+)") do list[#list + 1] = { day = tonumber(d), price = tonumber(p) } end
    table.sort(list, function(a, b) return a.day < b.day end)
    return list
end

function AH.Stats(itemID)
    local price, qty, scanned = AH.Price(itemID)
    local hist = AH.History(itemID)
    if not price and #hist == 0 then return nil end
    local sum, low, high = 0, nil, nil
    for _, h in ipairs(hist) do
        sum = sum + h.price
        low = (not low or h.price < low) and h.price or low
        high = (not high or h.price > high) and h.price or high
    end
    local avg = #hist > 0 and math.floor(sum / #hist) or price
    local trend = 0
    if #hist >= 2 and hist[1].price > 0 then trend = (hist[#hist].price - hist[1].price) / hist[1].price end
    return { price = price, qty = qty or 0, scanned = scanned, avg = avg, low = low, high = high, days = #hist, trend = trend }
end

-- Chaque stratégie reçoit les statistiques et rend un prix unitaire conseillé (en cuivre) et une explication.
AH.Strategies = {
    { id = "undercut", label = "Juste en dessous", fn = function(st)
        if not st.price then return nil end
        return math.max(1, st.price - 1), "1 cuivre sous le moins cher"
    end },
    { id = "average", label = "Moyenne 21 j", fn = function(st)
        if not st.avg then return nil end
        local p = st.price and math.min(st.price - 1, st.avg) or st.avg
        return math.max(1, p), "moyenne des scans, sans dépasser le moins cher"
    end },
    { id = "patient", label = "Patient", fn = function(st)
        if not st.avg then return nil end
        return math.max(st.price or 0, math.floor(st.avg * 1.1)), "10 % au-dessus de la moyenne : vente plus lente"
    end },
}
function AH.RegisterStrategy(strategy)
    if type(strategy) ~= "table" or type(strategy.fn) ~= "function" or not strategy.id then return false end
    table.insert(AH.Strategies, strategy)
    return true
end

local function strategy()
    local id = NS.AccountDB().settings.ahStrategy or "undercut"
    for _, s in ipairs(AH.Strategies) do if s.id == id then return s end end
    return AH.Strategies[1]
end

function AH.Suggest(itemID)
    local st = AH.Stats(itemID)
    if not st then return nil end
    local s = strategy()
    local ok, price, why = pcall(s.fn, st)
    if not ok or not price then return nil end
    return math.floor(price), why, s.label
end

---------------------------------------------------------------------------
-- Données des onglets
---------------------------------------------------------------------------
function AH.SearchNames(query)
    local s = AH.Store()
    local out = {}
    query = (query or ""):lower()
    for id, name in pairs(s.names or {}) do
        if query == "" or name:lower():find(query, 1, true) then
            out[#out + 1] = { id = id, name = name }
        end
    end
    table.sort(out, function(a, b) return a.name < b.name end)
    return out
end

local function bagSlots(bag)
    if C_Container and C_Container.GetContainerNumSlots then return try(C_Container.GetContainerNumSlots, bag) or 0 end
    return GetContainerNumSlots and (try(GetContainerNumSlots, bag) or 0) or 0
end

local function bagItem(bag, slot)
    if C_Container and C_Container.GetContainerItemInfo then
        local info = try(C_Container.GetContainerItemInfo, bag, slot)
        if type(info) == "table" then return plain(info.itemID), plain(info.stackCount) or 1, info.isBound end
        return nil
    end
    if GetContainerItemInfo then
        local _, count, _, _, _, _, _, _, _, itemID = NS.tryAll(GetContainerItemInfo, bag, slot)
        return itemID, count or 1, false
    end
    return nil
end

function AH.BagValues()
    local totals = {}
    for bag = 0, 4 do
        for slot = 1, bagSlots(bag) do
            local id, count, bound = bagItem(bag, slot)
            if id and not bound then totals[id] = (totals[id] or 0) + (count or 1) end
        end
    end
    local out = {}
    for id, count in pairs(totals) do
        local price = AH.Price(id)
        if price then
            out[#out + 1] = { id = id, count = count, price = price, total = price * count,
                name = (AH.Store().names or {})[id] or ("objet " .. id) }
        end
    end
    table.sort(out, function(a, b) return a.total > b.total end)
    return out
end

local function shopping()
    local db = NS.AccountDB()
    db.shopping = db.shopping or {}
    return db.shopping
end

function AH.ShoppingAdd(itemID, maxPrice)
    if not itemID then return false end
    shopping()[itemID] = { max = maxPrice, added = time and time() or 0 }
    return true
end

function AH.ShoppingList()
    local out = {}
    for id, entry in pairs(shopping()) do
        local price, qty = AH.Price(id)
        out[#out + 1] = { id = id, max = entry.max, price = price, qty = qty or 0,
            name = (AH.Store().names or {})[id] or ("objet " .. id),
            deal = price and entry.max and price <= entry.max or false }
    end
    table.sort(out, function(a, b)
        if a.deal ~= b.deal then return a.deal end
        return a.name < b.name
    end)
    return out
end

---------------------------------------------------------------------------
-- Actions sur la fenêtre du jeu (protégées : si le jeu change ses cadres, on prévient sans erreur)
---------------------------------------------------------------------------
function AH.SearchInGame(name)
    if AuctionHouseFrame and AuctionHouseFrame.SearchBar and AuctionHouseFrame.SearchBar.SearchBox then
        local bar = AuctionHouseFrame.SearchBar
        bar.SearchBox:SetText(name)
        if bar.StartSearch and pcall(bar.StartSearch, bar) then return true end
    end
    if BrowseName and AuctionFrameBrowse_Search then
        BrowseName:SetText(name)
        if pcall(AuctionFrameBrowse_Search) then return true end
    end
    NS.Log("Recherche : tapez « " .. name .. " » dans la fenêtre de l'hôtel des ventes.")
    return false
end

function AH.ApplyPrice(copper)
    local frames = {}
    if AuctionHouseFrame then
        frames[#frames + 1] = AuctionHouseFrame.CommoditiesSellFrame
        frames[#frames + 1] = AuctionHouseFrame.ItemSellFrame
    end
    for _, sell in ipairs(frames) do
        local input = sell and sell.PriceInput
        if input and input.SetAmount and sell:IsShown() and pcall(input.SetAmount, input, copper) then return true end
    end
    if BuyoutPrice and MoneyInputFrame_SetCopper then
        local stack = (AuctionsStackSizeEntry and tonumber(AuctionsStackSizeEntry:GetText())) or 1
        if pcall(MoneyInputFrame_SetCopper, BuyoutPrice, copper * stack) then
            if StartPrice then pcall(MoneyInputFrame_SetCopper, StartPrice, math.floor(copper * stack * 0.95)) end
            return true
        end
    end
    NS.Log("Prix conseillé : " .. T.Money(copper) .. " l'unité (à saisir dans la fenêtre de vente).")
    return false
end

---------------------------------------------------------------------------
-- Le panneau
---------------------------------------------------------------------------
P.tab = "prix"

local function trendText(st)
    if not st or st.days < 2 then return "|cff999999—|r" end
    local pct = math.floor(st.trend * 100 + 0.5)
    if pct > 2 then return string.format("|cff66ff66+%d %%|r", pct) end
    if pct < -2 then return string.format("|cffff6666%d %%|r", pct) end
    return "|cffccccccstable|r"
end

local function build()
    if P.frame then return P.frame end
    local f = T.Window("HermesAssistantAuction", 320, 470, "Hôtel des ventes")
    f:SetFrameStrata("HIGH")
    f.tabs = {}
    local labels = { { "prix", "Prix" }, { "vendre", "Vendre" }, { "achats", "Liste d'achats" } }
    local prev
    for _, l in ipairs(labels) do
        local b = T.Button(f, l[2], l[1] == "achats" and 110 or 80, function() P.tab = l[1] P.Refresh() end)
        if prev then b:SetPoint("LEFT", prev, "RIGHT", 6, 0) else b:SetPoint("TOPLEFT", 14, -38) end
        f.tabs[l[1]] = b
        prev = b
    end
    f.search = T.EditBox(f, 200)
    f.search:SetPoint("TOPLEFT", 18, -70)
    f.search:SetText("")
    f.search:SetScript("OnTextChanged", function() P.page = 1 P.Refresh() end)
    f.add = T.Button(f, "Suivre", 70, function() P.AddFromSearch() end)
    f.add:SetPoint("LEFT", f.search, "RIGHT", 8, 0)
    f.rows = {}
    for i = 1, ROWS do
        local r = CreateFrame("Button", nil, f)
        r:SetSize(292, 22)
        r:SetPoint("TOPLEFT", 14, -96 - (i - 1) * 24)
        r.hl = r:CreateTexture(nil, "HIGHLIGHT")
        r.hl:SetAllPoints()
        r.hl:SetColorTexture(1, 0.82, 0.38, 0.12)
        r.name = T.Text(r, 12)
        r.name:SetPoint("LEFT", 4, 0)
        r.name:SetWidth(150)
        r.name:SetJustifyH("LEFT")
        r.value = T.Text(r, 11)
        r.value:SetPoint("RIGHT", -4, 0)
        r.value:SetJustifyH("RIGHT")
        r:SetScript("OnClick", function(self, button) P.Click(self.item, button) end)
        r:RegisterForClicks("LeftButtonUp", "RightButtonUp")
        r:SetScript("OnEnter", function(self) P.Hover(self) end)
        r:SetScript("OnLeave", function() GameTooltip:Hide() end)
        f.rows[i] = r
    end
    f.info = T.Text(f, 11)
    f.info:SetPoint("BOTTOMLEFT", 16, 40)
    f.info:SetWidth(288)
    f.info:SetJustifyH("LEFT")
    f.strategy = T.Button(f, "Stratégie", 140, function()
        local s = NS.AccountDB().settings
        local index = 1
        for i, st in ipairs(AH.Strategies) do if st.id == strategy().id then index = i end end
        s.ahStrategy = AH.Strategies[index % #AH.Strategies + 1].id
        P.Refresh()
    end)
    f.strategy:SetPoint("BOTTOMLEFT", 14, 10)
    f.prevPage = T.Button(f, "<", 30, function() P.page = math.max(1, (P.page or 1) - 1) P.Refresh() end)
    f.prevPage:SetPoint("BOTTOMRIGHT", -52, 10)
    f.nextPage = T.Button(f, ">", 30, function() P.page = (P.page or 1) + 1 P.Refresh() end)
    f.nextPage:SetPoint("BOTTOMRIGHT", -14, 10)
    T.Resizable(f, { minW = 300, minH = 300, maxW = 700, maxH = 900, onResize = function() P.Refresh() end })
    P.frame = f
    return f
end

function P.Items()
    local f = P.frame
    local query = f and f.search:GetText() or ""
    if P.tab == "vendre" then return AH.BagValues() end
    if P.tab == "achats" then return AH.ShoppingList() end
    return AH.SearchNames(query)
end

function P.Refresh()
    local f = build()
    for id, b in pairs(f.tabs) do if b.SetSelected then b:SetSelected(id == P.tab) end end
    f.search:SetShown(P.tab ~= "vendre")
    f.add:SetShown(P.tab ~= "vendre")
    f.strategy:SetLabel("Stratégie : " .. strategy().label)
    local items = P.Items()
    local visible = math.max(4, math.min(ROWS, math.floor(((f:GetHeight() or 470) - 160) / 24)))
    local width = (f:GetWidth() or 320) - 28
    local pages = math.max(1, math.ceil(#items / visible))
    P.page = math.min(P.page or 1, pages)
    for i = 1, ROWS do
        local r = f.rows[i]
        r:SetWidth(width)
        r.name:SetWidth(width - 140)
        local item = i <= visible and items[(P.page - 1) * visible + i] or nil
        r.item = item
        if not item then r:Hide() else
            local name = item.name
            if P.tab == "vendre" then
                r.name:SetText(string.format("%s |cff999999×%d|r", name, item.count))
                r.value:SetText(T.Money(item.total))
            elseif P.tab == "achats" then
                r.name:SetText((item.deal and "|TInterface\\RAIDFRAME\\ReadyCheck-Ready:12|t " or "") .. name)
                r.value:SetText(NS.Translate(item.price and T.Money(item.price) or "|cff999999pas vu|r"))
            else
                local st = AH.Stats(item.id)
                r.name:SetText(name)
                r.value:SetText(NS.Translate((st and st.price and T.Money(st.price) or "—") .. "  " .. trendText(st)))
            end
            r:Show()
        end
    end
    local hints = {
        prix = "Clic : chercher dans l'HV — clic droit : suivre (liste d'achats)",
        vendre = "Clic : poser le prix conseillé dans la fenêtre de vente",
        achats = "Clic : chercher dans l'HV — clic droit : retirer de la liste",
    }
    f.info:SetText(NS.Translate(string.format("%s\n|cff999999Page %d / %d — %d objets|r", NS.Translate(hints[P.tab]), P.page, pages, #items)))
    return items
end

function P.Hover(row)
    local item = row.item
    if not item then return end
    local st = AH.Stats(item.id)
    GameTooltip:SetOwner(row, "ANCHOR_RIGHT")
    GameTooltip:AddLine(item.name, 1, 0.82, 0.38)
    if st then
        if st.price then GameTooltip:AddDoubleLine(NS.Translate("Actuel"), T.Money(st.price) .. string.format(" ×%d", st.qty), 0.8, 0.8, 0.8, 1, 1, 1) end
        if st.avg then GameTooltip:AddDoubleLine(NS.Translate("Moyenne " .. st.days .. " j"), T.Money(st.avg), 0.8, 0.8, 0.8, 1, 1, 1) end
        if st.low then GameTooltip:AddDoubleLine(NS.Translate("Plus bas / haut"), T.Money(st.low) .. " / " .. T.Money(st.high), 0.8, 0.8, 0.8, 1, 1, 1) end
        local price, why, label = AH.Suggest(item.id)
        if price then GameTooltip:AddDoubleLine(NS.Translate("Conseil (" .. label .. ")"), T.Money(price), 0.6, 0.9, 1, 1, 1, 1) end
        if why then GameTooltip:AddLine(NS.Translate(why), 0.6, 0.6, 0.6, true) end
    end
    if item.max then GameTooltip:AddDoubleLine(NS.Translate("Prix max suivi"), T.Money(item.max), 0.8, 0.8, 0.8, 1, 1, 1) end
    GameTooltip:Show()
end

function P.Click(item, button)
    if not item then return end
    if P.tab == "vendre" then
        local price = AH.Suggest(item.id)
        if price then AH.ApplyPrice(price) end
        return
    end
    if button == "RightButton" then
        if P.tab == "achats" then shopping()[item.id] = nil
        else
            local st = AH.Stats(item.id)
            AH.ShoppingAdd(item.id, st and st.avg)
            NS.Log("Liste d'achats : " .. item.name .. (st and st.avg and (" (max " .. T.Money(st.avg) .. ")") or ""))
        end
        P.Refresh()
        return
    end
    AH.SearchInGame(item.name)
end

function P.AddFromSearch()
    local text = P.frame and P.frame.search:GetText() or ""
    local hits = AH.SearchNames(text)
    if text == "" or #hits == 0 then NS.Log("Liste d'achats : aucun objet scanné ne correspond.") return end
    local st = AH.Stats(hits[1].id)
    AH.ShoppingAdd(hits[1].id, st and st.avg)
    NS.Log("Liste d'achats : " .. hits[1].name)
    P.tab = "achats"
    P.Refresh()
end

function P.Attach()
    local parent = AuctionHouseFrame or AuctionFrame
    if not parent then return end
    local f = build()
    f:ClearAllPoints()
    f:SetPoint("BOTTOMLEFT", parent, "BOTTOMRIGHT", 6, 0)
    P.Refresh()
    f:Show()
end

-- Alerte « bonne affaire » après un scan
function AH.Deals()
    local deals = {}
    for _, item in ipairs(AH.ShoppingList()) do if item.deal then deals[#deals + 1] = item end end
    return deals
end

local ev = CreateFrame("Frame")
for _, name in ipairs({ "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED", "BAG_UPDATE_DELAYED" }) do
    pcall(ev.RegisterEvent, ev, name)
end
ev:SetScript("OnEvent", function(_, event)
    if event == "AUCTION_HOUSE_SHOW" then
        C_Timer.After(0.3, P.Attach)
    elseif event == "AUCTION_HOUSE_CLOSED" then
        if P.frame then P.frame:Hide() end
    elseif event == "BAG_UPDATE_DELAYED" and P.frame and P.frame:IsShown() and P.tab == "vendre" then
        P.Refresh()
    end
end)

-- /ha hv achats : la liste et les bonnes affaires, même loin de l'hôtel des ventes
local previous = NS.commands.hv
NS.commands.hv = function(arg)
    local word = (arg or ""):lower()
    if word == "achats" or word == "liste" then
        local list = AH.ShoppingList()
        if #list == 0 then NS.Log("Liste d'achats vide : clic droit sur un objet dans l'onglet Prix.") end
        for _, item in ipairs(list) do
            NS.Log(string.format("%s%s — %s (max %s)", item.deal and "(bonne affaire) " or "", item.name,
                item.price and T.Money(item.price) or "pas vu", item.max and T.Money(item.max) or "—"))
        end
        return
    end
    if word == "panneau" then P.Attach() return end
    previous(arg)
end
