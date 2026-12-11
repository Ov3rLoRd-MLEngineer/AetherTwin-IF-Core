-- Book.lua : le livre de fabrication du compte et ses calculs (coût, marge, composants possédés).
--
--   ArtisanDB.book["Nom - Royaume"] = { class, updated, profs = { [métier] = { updated, list = {
--       { id, name, out, outQty, cat, mats = { { ids = { itemID… }, quantity, name } } } } } } }
-- Seules les recettes apprises sont gardées (la fenêtre de Retail liste aussi celles qu'on ne connaît pas).
local Art = ArtisanNS
if not Art then return end
local NS = Art.NS
local try, plain = Art.try, Art.plain
local B = {}
Art.Book = B

function B.Me()
    local name = plain(try(UnitName, "player")) or "?"
    return name .. " - " .. ((NS.RealmName and NS.RealmName()) or "?")
end

local function short(who) return who:match("^(.-) %- ") or who end
B.Short = short

-- Recopie les recettes que Hermes vient de lire (HermesAssistantCharDB.recipes)
function B.Learn(recipes)
    if type(recipes) ~= "table" then return 0 end
    local db = Art.DB()
    local me = B.Me()
    local e = db.book[me] or { profs = {} }
    db.book[me] = e
    local _, classFile = try(UnitClass, "player")
    e.class = plain(classFile) or e.class
    e.updated = time and time() or 0
    local n = 0
    for prof, rec in pairs(recipes) do
        local list = {}
        for _, r in ipairs(rec.list or {}) do
            if r.learned ~= false and r.name then
                list[#list + 1] = { id = r.id, name = r.name, out = r.out, outQty = r.outQty, cat = r.cat, mats = r.mats }
            end
        end
        if #list > 0 then
            e.profs[prof] = { updated = rec.updated or e.updated, list = list }
            n = n + #list
        end
    end
    B.index = nil
    return n
end

function B.Count()
    local chars, recipes = 0, 0
    for _, e in pairs(Art.DB().book) do
        chars = chars + 1
        for _, p in pairs(e.profs or {}) do recipes = recipes + #(p.list or {}) end
    end
    return chars, recipes
end

-- Index : objet fabriqué → recettes, composant → recettes (refait quand le livre change)
function B.Index()
    if B.index then return B.index end
    local makes, usedIn, all = {}, {}, {}
    for who, e in pairs(Art.DB().book) do
        for prof, p in pairs(e.profs or {}) do
            for _, r in ipairs(p.list or {}) do
                local entry = { who = who, prof = prof, r = r, class = e.class }
                all[#all + 1] = entry
                if r.out then
                    makes[r.out] = makes[r.out] or {}
                    table.insert(makes[r.out], entry)
                end
                for _, m in ipairs(r.mats or {}) do
                    for _, id in ipairs(m.ids or {}) do
                        usedIn[id] = usedIn[id] or {}
                        table.insert(usedIn[id], entry)
                    end
                end
            end
        end
    end
    B.index = { makes = makes, usedIn = usedIn, all = all }
    return B.index
end

local function price(id)
    local AH = NS.Auction
    return AH and AH.Price and (AH.Price(id)) or nil
end

-- Combien en possède le compte (coffre de Hermes : sacs et banques de tous les personnages)
function B.Owned(id)
    if NS.Vault and NS.Vault.Owners then
        local _, total = NS.Vault.Owners(id)
        return total or 0
    end
    local n = try(GetItemCount, id, true)
    return plain(n) or 0
end

-- Analyse d'une recette pour n fabrications : composants (possédés, manquants, prix), coût, vente, marge
function B.Analyze(r, n)
    n = math.max(1, n or 1)
    local out = { mats = {}, cost = 0, complete = true, craftable = math.huge }
    for _, m in ipairs(r.mats or {}) do
        local need = (m.quantity or 1) * n
        local have, unit, best = 0, nil, (m.ids or {})[1]
        for _, id in ipairs(m.ids or {}) do
            have = have + B.Owned(id)
            local p = price(id)
            if p and (not unit or p < unit) then unit, best = p, id end
        end
        local line = { id = best, name = m.name, need = need, have = have, missing = math.max(0, need - have), unit = unit }
        out.mats[#out.mats + 1] = line
        if unit then out.cost = out.cost + unit * need else out.complete = false end
        out.craftable = math.min(out.craftable, math.floor(have / (m.quantity or 1)))
    end
    if out.craftable == math.huge then out.craftable = 0 end
    local qty = (r.outQty or 1) * n
    local sale = r.out and price(r.out)
    if sale then
        out.sale = sale * qty
        out.net = math.floor(out.sale * (1 - Art.AH_CUT))
        if out.complete then out.margin = out.net - out.cost end
    end
    return out
end

-- Recherche par nom (objet fabriqué ou recette)
function B.Find(text)
    local lower = (text or ""):lower()
    local hits, seen = {}, {}
    if lower == "" then return hits end
    for _, e in ipairs(B.Index().all) do
        local key = (e.r.out or e.r.name) .. ""
        if e.r.name:lower():find(lower, 1, true) then
            if not seen[key] then
                seen[key] = { r = e.r, crafters = {} }
                hits[#hits + 1] = seen[key]
            end
            table.insert(seen[key].crafters, e)
        end
    end
    table.sort(hits, function(a, b)
        local ea, eb = a.r.name:lower() == lower, b.r.name:lower() == lower
        if ea ~= eb then return ea end
        return a.r.name < b.r.name
    end)
    return hits
end

-- Recettes classées par marge (une ligne par objet, le premier artisan trouvé)
function B.Ranked()
    local list, seen = {}, {}
    for _, e in ipairs(B.Index().all) do
        local key = (e.r.out or e.r.name) .. ""
        if not seen[key] then
            seen[key] = true
            local a = B.Analyze(e.r, 1)
            list[#list + 1] = { e = e, a = a }
        end
    end
    table.sort(list, function(x, y)
        local mx, my = x.a.margin, y.a.margin
        if (mx ~= nil) ~= (my ~= nil) then return mx ~= nil end
        if mx and my and mx ~= my then return mx > my end
        return x.e.r.name < y.e.r.name
    end)
    return list
end

local function money(c)
    if not c then return "?" end
    local neg = c < 0
    local s = NS.Theme.Money(math.abs(c))
    return neg and ("-" .. s) or s
end
B.Money = money

function B.Explain(hit, n)
    local r = hit.r
    local a = B.Analyze(r, n)
    local who = {}
    for _, e in ipairs(hit.crafters or {}) do who[#who + 1] = NS.ClassColor(e.class) .. short(e.who) .. "|r (" .. e.prof .. ")" end
    Art.Log(string.format("%s%s — %s", r.name, (n or 1) > 1 and (" ×" .. n) or "", table.concat(who, ", ")))
    for _, m in ipairs(a.mats) do
        local state = m.missing > 0 and string.format("|cffff7755manque %d|r", m.missing) or "|cff66dd66ok|r"
        Art.Log(string.format("  %s : %d / %d %s%s", m.name or "?", m.have, m.need, state,
            m.unit and (" — " .. money(m.unit) .. " l'unité") or " — pas de prix relevé"))
    end
    if a.complete then Art.Log("Coût des composants : " .. money(a.cost)) end
    if a.sale then
        Art.Log(string.format("Vente : %s, %s après la part de l'HV (5 %%)", money(a.sale), money(a.net)))
    end
    if a.margin then
        Art.Log("Marge : " .. money(a.margin), a.margin >= 0 and "ok" or "warn")
    elseif not a.complete or not a.sale then
        Art.Log("Marge inconnue : il manque des prix (/ha hv scan à l'hôtel des ventes).", "warn")
    end
    if a.craftable > 0 then Art.Log(string.format("Vos composants suffisent pour %d fabrication(s).", a.craftable)) end
    return a
end

Art.commands.recette = function(arg)
    local text, n = arg:match("^(.-)%s+[xX×](%d+)$")
    text, n = text or arg, tonumber(n) or 1
    if text == "" then Art.Log("Écrivez un nom : /art Potion de soins.") return end
    local hits = B.Find(text)
    if #hits == 0 then
        Art.Log("Aucune recette connue pour « " .. text .. " » : ouvrez la fenêtre du métier sur le personnage qui la connaît.")
        return
    end
    B.Explain(hits[1], n)
    if #hits > 1 then
        local more = {}
        for i = 2, math.min(#hits, 6) do more[#more + 1] = hits[i].r.name end
        Art.Log("Aussi : " .. table.concat(more, ", ") .. (#hits > 6 and " …" or ""))
    end
end

Art.commands.rentable = function(arg)
    local n = math.max(1, math.min(20, tonumber(arg) or 8))
    local shown = 0
    for _, x in ipairs(B.Ranked()) do
        if not x.a.margin then break end
        shown = shown + 1
        Art.Log(string.format("%d. %s — marge %s (coût %s, vente nette %s) · %s", shown, x.e.r.name, money(x.a.margin),
            money(x.a.cost), money(x.a.net), short(x.e.who)), x.a.margin >= 0 and nil or "warn")
        if shown >= n then break end
    end
    if shown == 0 then Art.Log("Aucune marge calculable : il faut des recettes lues et des prix relevés (/ha hv scan).") end
end

Art.commands.fabricable = function()
    local shown = 0
    for _, x in ipairs(B.Ranked()) do
        if x.a.craftable > 0 then
            shown = shown + 1
            Art.Log(string.format("%s ×%d · %s%s", x.e.r.name, x.a.craftable, short(x.e.who),
                x.a.margin and (" — marge " .. money(x.a.margin)) or ""))
            if shown >= 15 then break end
        end
    end
    if shown == 0 then Art.Log("Rien à fabriquer avec les composants connus (sacs et banques de vos personnages).") end
end

Art.commands.achats = function(arg)
    local text, n = arg:match("^(.-)%s+[xX×](%d+)$")
    text, n = text or arg, tonumber(n) or 1
    local hit = B.Find(text)[1]
    if not hit then Art.Log("Aucune recette connue pour « " .. text .. " ».") return end
    local AH = NS.Auction
    if not (AH and AH.ShoppingAdd) then Art.Log("Liste d'achats indisponible (Hermes Assistant trop ancien).", "warn") return end
    local added = {}
    for _, m in ipairs(B.Analyze(hit.r, n).mats) do
        if m.missing > 0 and m.id then
            AH.ShoppingAdd(m.id, m.unit)
            added[#added + 1] = string.format("%s ×%d", m.name or ("objet " .. m.id), m.missing)
        end
    end
    if #added == 0 then Art.Log("Rien ne manque pour " .. hit.r.name .. (n > 1 and (" ×" .. n) or "") .. ".") return end
    Art.Log("Liste d'achats : " .. table.concat(added, ", ") .. ". /ha hv achats pour la voir.")
end

Art.commands.artisans = function(arg)
    local db = Art.DB()
    local who = arg:match("^oublier%s+(.+)$")
    if who then
        for k in pairs(db.book) do
            if k:lower():find(who:lower(), 1, true) == 1 then
                db.book[k] = nil
                B.index = nil
                Art.Log("« " .. k .. " » oublié.")
                return
            end
        end
        Art.Log("Aucun personnage « " .. who .. " ».", "warn")
        return
    end
    local any = false
    for k, e in pairs(db.book) do
        any = true
        local profs = {}
        for prof, p in pairs(e.profs or {}) do profs[#profs + 1] = string.format("%s (%d)", prof, #(p.list or {})) end
        table.sort(profs)
        Art.Log(NS.ClassColor(e.class) .. k .. "|r : " .. table.concat(profs, ", "))
    end
    if not any then Art.Log("Aucun artisan : ouvrez la fenêtre d'un métier pour enregistrer ses recettes.") end
end

-- Branché sur la lecture des recettes de Hermes (A est la table de Hermes, pas une fonction du jeu)
local A = NS.A
local function after(name)
    local old = A and A[name]
    if type(old) ~= "function" then return end
    A[name] = function(...)
        local r = old(...)
        local db = HermesAssistantCharDB
        if db and db.recipes then pcall(B.Learn, db.recipes) end
        return r
    end
end
after("ScanRecipes")
after("ScanClassicRecipes")

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function()
    local db = HermesAssistantCharDB          -- recettes déjà lues avant l'installation de l'Artisan
    if db and db.recipes and db.owner then
        local me = B.Me()
        if db.owner:gsub("%s", "") == me:gsub("%s", "") then pcall(B.Learn, db.recipes) end   -- les siennes seulement
    end
end)
