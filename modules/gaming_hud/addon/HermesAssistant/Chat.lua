-- Chat.lua : messages des addons dans la fenêtre de discussion (Hermes Assistant, Aether Quest, Orihime).
--
-- Un seul endroit décide de l'allure des lignes : en-tête coloré par addon, niveaux (info, ok, attention, erreur),
-- lignes de 90 caractères au plus (le reste passe à la ligne, en retrait). Chaque addon déclare ses commandes une
-- fois dans le registre ; le tableau de bord (/ha, /aq, /ori seuls), l'aide (/ha aide [sujet]) et la suggestion
-- « vouliez-vous dire » sont construits à partir de ce registre, ils ne peuvent donc pas oublier une commande.
--
--   /ha aide [commande|tout]     l'aide détaillée          /ha silence     masque la ligne affichée au chargement
local _, NS = ...
local C = {}
NS.Chat = C

C.WIDTH = 90
C.addons = {}          -- clé -> { label, color, slash, order, version, tagline, commands = { nom -> fiche }, list }
local LEVEL = {
    ok = "|cff66dd66",
    warn = "|cffffcc33",
    err = "|cffff5555",
    dim = "|cff9d9d9d",
    key = "|cffffd27f",
}
C.LEVEL = LEVEL

---------------------------------------------------------------------------
-- Largeur visible : sans les codes |cff……, |r, |T…|t, en comptant les caractères UTF-8
---------------------------------------------------------------------------
local function visible(s)
    s = tostring(s or "")
    s = s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", "XX"):gsub("||", "|")
    local n = 0
    for _ in s:gmatch("[^\128-\191]") do n = n + 1 end
    return n
end
C.Visible = visible

local function tr(s) return NS.Translate and NS.Translate(s) or s end

-- Découpe un texte en lignes de `width` caractères visibles au plus ; les suites commencent par `indent`.
function C.Wrap(text, width, indent)
    width, indent = width or C.WIDTH, indent or "   "
    local lines = {}
    text = tostring(text or "")
    if NS.Translate then text = NS.Translate(text) end      -- traduire avant de couper : les phrases restent entières
    local lead = text:match("^ *")          -- le retrait voulu au début est gardé
    local line = ""
    for word in text:gmatch("[^ \t\n]+") do  -- pas %S : 0xA0 (dans « à ») compterait pour une espace
        local candidate = (line == "") and (lead .. word) or (line .. " " .. word)
        if line ~= "" and visible(candidate) > width then
            lines[#lines + 1] = line
            line = indent .. word
        else
            line = candidate
        end
    end
    if line ~= "" then lines[#lines + 1] = line end
    return lines
end

---------------------------------------------------------------------------
-- Addons et lignes
---------------------------------------------------------------------------
function C.AddAddon(key, info)
    local a = C.addons[key] or { commands = {}, list = {} }
    for k, v in pairs(info or {}) do a[k] = v end
    a.key = key
    a.color = a.color or "33ff99"
    a.label = a.label or key
    C.addons[key] = a
    return a
end

local function prefix(key)
    local a = C.addons[key]
    if not a then return "|cff33ff99Hermes|r" end
    return "|cff" .. a.color .. (a.short or a.label) .. "|r"
end

-- Une ligne au nom d'un addon ; level = nil | "ok" | "warn" | "err" | "dim". Coupée à 90 caractères.
function C.Say(key, text, level)
    local head = prefix(key) .. " · "
    local body = tostring(text or "")
    if NS.Translate then body = NS.Translate(body) end
    if level and LEVEL[level] then body = LEVEL[level] .. body .. "|r" end
    local lines = C.Wrap(head .. body, C.WIDTH, "      ")
    for _, l in ipairs(lines) do print(l) end
    return lines
end

-- En-tête de section : « ── Hermes Assistant · Aide ──── »
function C.Header(key, title)
    local a = C.addons[key] or { label = key, color = "33ff99" }
    local text = "|cff" .. a.color .. "── " .. a.label .. (title and (" · " .. tr(title)) or "") .. " "
    local pad = C.WIDTH - visible(text)
    if pad > 40 then pad = 40 end
    print(text .. string.rep("─", math.max(pad, 4)) .. "|r")
end

-- Ligne « clé : valeur » alignée, pour les tableaux de bord
function C.Field(key, label, value, level)
    local v = tr(tostring(value == nil and "—" or value))
    if level and LEVEL[level] then v = LEVEL[level] .. v .. "|r" end
    local lines = C.Wrap("  " .. LEVEL.key .. tr(label) .. "|r : " .. v, C.WIDTH, "      ")
    for _, l in ipairs(lines) do print(l) end
end

---------------------------------------------------------------------------
-- Registre des commandes
--   C.Register("ha", { name = "meter", aliases = { "compteur" }, args = "[raid|reset|details]",
--                      summary = "…", details = { "…", "…" }, group = "Combat" })
---------------------------------------------------------------------------
function C.Register(key, spec)
    local a = C.addons[key] or C.AddAddon(key, {})
    if not (spec and spec.name) then return end
    if not a.commands[spec.name] then a.list[#a.list + 1] = spec.name end
    a.commands[spec.name] = spec
    for _, alias in ipairs(spec.aliases or {}) do a.commands[alias] = a.commands[alias] or spec end
    return spec
end

-- Mêmes mots dans tous nos addons : le nom français est la référence, les autres formes y mènent.
C.COMMON = { icon = "icone", ["icône"] = "icone", help = "aide", ["?"] = "aide", window = "fenetre",
             ["fenêtre"] = "fenetre", debug = "diag", diagnostic = "diag" }

-- Nom de référence d'une commande tapée (alias déclarés à l'enregistrement, puis mots communs), sinon le mot tel quel
-- (minuscules de A à Z seulement : string.lower dépend de la langue du système et peut abîmer « ê »)
function C.Canonical(key, word)
    word = (word or ""):gsub("[A-Z]", string.lower)
    local a = C.addons[key]
    if not a or word == "" then return word end
    local spec = a.commands[word]
    if spec then return spec.name end
    local common = C.COMMON[word]
    spec = common and a.commands[common]
    return spec and spec.name or word
end

function C.Find(key, word)
    local a = C.addons[key]
    return a and word and a.commands[word:lower()] or nil
end

-- Distance d'édition (Levenshtein) bornée, assez pour les fautes de frappe courantes
local function distance(s, t)
    if s == t then return 0 end
    local n, m = #s, #t
    if math.abs(n - m) > 3 then return 99 end
    local prev, cur = {}, {}
    for j = 0, m do prev[j] = j end
    for i = 1, n do
        cur[0] = i
        local si = s:byte(i)
        for j = 1, m do
            local cost = (si == t:byte(j)) and 0 or 1
            cur[j] = math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        end
        prev, cur = cur, prev
    end
    return prev[m]
end
C.Distance = distance

-- Nom de commande le plus proche (au plus 2 fautes, ou un début de mot commun), sinon nil
function C.Suggest(key, word)
    local a = C.addons[key]
    if not (a and word and word ~= "") then return nil end
    word = word:lower()
    local best, bestD
    for name, spec in pairs(a.commands) do
        local d = distance(word, name)
        if #word >= 3 and name:sub(1, #word) == word then d = math.min(d, 1) end
        if d <= 2 and (not bestD or d < bestD or (d == bestD and spec.name < best)) then
            best, bestD = spec.name, d
        end
    end
    return best
end

-- « | » seul est un code du jeu (|r fin de couleur, |n retour à la ligne) : on l'écrit « || » dans les arguments
local function usage(a, spec)
    local args = spec.args and (" " .. spec.args:gsub("|", "||")) or ""
    return LEVEL.key .. a.slash .. " " .. spec.name .. args .. "|r"
end

-- Liste compacte des commandes, groupées : « Combat : meter · raid »
local function grouped(a)
    local groups, order = {}, {}
    for _, name in ipairs(a.list) do
        local spec = a.commands[name]
        if not spec.hidden then
            local g = spec.group or "Commandes"
            if not groups[g] then groups[g] = {} order[#order + 1] = g end
            table.insert(groups[g], name)
        end
    end
    return groups, order
end

-- Tableau de bord : état fourni par l'addon (fonction qui appelle C.Field), puis les commandes groupées.
function C.Dashboard(key, status)
    local a = C.addons[key]
    if not a then return end
    C.Header(key, a.version and ("v" .. a.version) or nil)
    if a.tagline then
        for _, l in ipairs(C.Wrap("  " .. LEVEL.dim .. a.tagline .. "|r", C.WIDTH, "  ")) do print(l) end
    end
    if type(status) == "function" then
        local ok, err = pcall(status)
        if not ok then C.Say(key, "état indisponible : " .. tostring(err), "err") end
    end
    local groups, order = grouped(a)
    print("  " .. LEVEL.dim .. tr("Commandes") .. "|r")
    for _, g in ipairs(order) do
        local text = "    " .. LEVEL.key .. tr(g) .. "|r : " .. a.slash .. " " .. table.concat(groups[g], " · ")
        for _, l in ipairs(C.Wrap(text, C.WIDTH, "      ")) do print(l) end
    end
    for _, l in ipairs(C.Wrap("  " .. LEVEL.dim .. "Détail d'une commande : " .. a.slash .. " aide <commande>"
        .. " · tout : " .. a.slash .. " aide tout|r", C.WIDTH, "  ")) do print(l) end
end

local function detail(a, spec)
    for _, l in ipairs(C.Wrap("  " .. usage(a, spec) .. " — " .. (spec.summary or ""), C.WIDTH, "      ")) do
        print(l)
    end
    for _, d in ipairs(spec.details or {}) do
        for _, l in ipairs(C.Wrap("      " .. d, C.WIDTH, "        ")) do print(l) end
    end
end

-- Aide : sans sujet, une ligne par commande ; « tout » : chaque commande avec son détail ; sinon une commande.
function C.Help(key, topic)
    local a = C.addons[key]
    if not a then return end
    topic = (topic or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
    if topic == "" or topic == "tout" or topic == "all" then
        C.Header(key, "Aide")
        local groups, order = grouped(a)
        for _, g in ipairs(order) do
            print("  " .. LEVEL.key .. tr(g) .. "|r")
            for _, name in ipairs(groups[g]) do
                local spec = a.commands[name]
                if topic == "" then
                    local text = "    " .. usage(a, spec) .. " — " .. (spec.summary or "")
                    for _, l in ipairs(C.Wrap(text, C.WIDTH, "        ")) do print(l) end
                else
                    detail(a, spec)
                end
            end
        end
        if topic == "" then
            print(tr("  " .. LEVEL.dim .. a.slash .. " aide <commande> pour le détail et des exemples|r"))
        end
        return
    end
    local spec = a.commands[topic]
    if not spec then
        local guess = C.Suggest(key, topic)
        C.Say(key, "Pas d'aide pour « " .. topic .. " »." ..
            (guess and (" Vouliez-vous dire " .. a.slash .. " aide " .. guess .. " ?") or
                (" Liste : " .. a.slash .. " aide")), "warn")
        return
    end
    C.Header(key, spec.name)
    detail(a, spec)
end

-- Commande inconnue : message court avec la suggestion la plus proche
function C.Unknown(key, word)
    local a = C.addons[key]
    if not a then return end
    local guess = C.Suggest(key, word)
    C.Say(key, "Commande inconnue « " .. tostring(word) .. " »." ..
        (guess and (" Vouliez-vous dire " .. LEVEL.key .. a.slash .. " " .. guess .. "|r ?") or "") ..
        " Tout voir : " .. a.slash .. " aide", "warn")
end

---------------------------------------------------------------------------
-- Ligne de chargement : une par addon, masquable avec /ha silence
---------------------------------------------------------------------------
function C.Silent()
    return NS.AccountDB and NS.AccountDB().settings.silentLoad == true
end

function C.LoadLine(key, extra)
    if C.Silent() then return end
    local a = C.addons[key]
    if not a then return end
    C.Say(key, (a.version and ("v" .. a.version .. " prêt") or "prêt") .. (extra and (" — " .. extra) or "")
        .. " — " .. LEVEL.key .. a.slash .. "|r pour tout voir")
end

---------------------------------------------------------------------------
-- Hermes Assistant : son fiche et ses commandes (les modules gardent leur code dans NS.commands)
---------------------------------------------------------------------------
C.AddAddon("ha", {
    label = "Hermes Assistant", short = "Hermes", color = "33ff99", slash = "/ha", version = "2.0.0",
    tagline = "Carnet, GPS, hôtel des ventes, compteur de dégâts et export du personnage pour WoW Assistant.",
})
local R = function(spec) C.Register("ha", spec) end
R({ name = "save", aliases = { "sync" }, group = "Données",
    summary = "écrit tout de suite les données pour WoW Assistant (recharge l'interface)",
    details = { "Le jeu n'écrit ses fichiers qu'au rechargement ou à la déconnexion : /ha save le force." } })
R({ name = "auto", args = "<minutes>|off", group = "Données",
    summary = "synchronisation automatique (hors combat, hors instance, à l'arrêt)",
    details = { "Exemple : /ha auto 5 — une écriture toutes les 5 min si quelque chose a changé.",
                "/ha auto off pour l'arrêter." } })
R({ name = "scan", args = "[hauts faits|montures|mascottes|transmog]", group = "Données",
    summary = "analyse les collections, découpée pour ne pas gêner le jeu" })
R({ name = "diag", aliases = { "debug" }, group = "Données", summary = "ce que l'addon voit du personnage (diagnostic)" })
R({ name = "combatlog", args = "on|off", group = "Combat",
    summary = "le journal de combat du jeu (dossier Logs) pour le mode Focus de l'appli" })
R({ name = "meter", aliases = { "compteur" }, args = "[raid|reset|details]", group = "Combat",
    summary = "compteur de dégâts et de soins",
    details = { "/ha meter : affiche ou cache la fenêtre.",
                "/ha meter raid : garde chaque combat en entier pour l'analyse (bouton R aussi).",
                "/ha meter details : la fenêtre d'analyse ; /ha meter reset : remet à zéro." } })
R({ name = "way", args = "[carte] x y [titre]", group = "Carte",
    summary = "pose un point de route du jeu",
    details = { "Exemple : /ha way 45.3 60.1 dans la zone actuelle." } })
R({ name = "gps", args = "[list|next|clear|quest|auto on|off]", group = "Carte",
    summary = "file de points de route, suivi de quête automatique" })
R({ name = "note", args = "[nom]", group = "Carnet",
    summary = "ajoute la cible (ou un nom) au carnet des rencontres" })
R({ name = "carnet", args = "[auto groupe|bg on|off] [cuir <n°>] [blason]", group = "Carnet",
    summary = "ouvre le carnet ; réglages d'enregistrement et d'apparence" })
R({ name = "hv", args = "[scan|auto|achats|panneau]", group = "Hôtel des ventes",
    summary = "prix de l'hôtel des ventes (scan en jeu, sans clé API), scan automatique, liste d'achats, panneau" })
R({ name = "theme", args = "[or|bronze|argent]", group = "Apparence", summary = "métal des cadres et titres" })
R({ name = "icone", aliases = { "icon", "icône" }, group = "Apparence", summary = "montre ou cache l'icône de la minicarte" })
R({ name = "silence", group = "Apparence",
    summary = "masque (ou rétablit) la ligne affichée au chargement de chaque addon" })
R({ name = "aide", aliases = { "help", "?" }, args = "[commande|tout]", group = "Aide",
    summary = "l'aide détaillée" })

-- /ha silence
NS.commands = NS.commands or {}
NS.commands.silence = function()
    local s = NS.AccountDB().settings
    s.silentLoad = not s.silentLoad
    C.Say("ha", s.silentLoad and "Lignes de chargement masquées (/ha silence pour les remettre)."
        or "Lignes de chargement rétablies.", "ok")
end
NS.commands.aide = function(arg) C.Help("ha", arg) end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function()
    if C_Timer and C_Timer.After then
        C_Timer.After(1, function() C.LoadLine("ha") end)
    else
        C.LoadLine("ha")
    end
end)
