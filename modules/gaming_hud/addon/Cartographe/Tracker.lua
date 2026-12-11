-- Tracker.lua : le traceur GPS. Le joueur le met en marche (/carto rec) ; toutes les demi-secondes, s'il a bougé,
-- sa position est ajoutée au trajet. Un trajet est découpé en segments (un par carte ou instance, et à chaque saut :
-- téléportation, mort, changement d'étage) ; chaque segment sert à dessiner la carte de l'endroit.
--
--   CartographeDB.traces[i] = { name, flavor, char, started, ended, closed = { [zone] = n },
--       segments = { { key, space, map, inst, zone, kind, pts = { x1, y1, x2, y2, … } } },
--       marks = { { key, space, map, x, y, kind, text, t } } }
--
-- Exploration continue (/carto exploration on) : sans trajet, chaque position remplit une grille de cases
-- (2 % de la carte, ou 8 m dans le monde) ; nos cartes montrent ce qui a été parcouru.
local C = CartographeNS
if not C then return end
local NS = C.NS
local T = {}
C.Tracker = T
T.INTERVAL = 0.5
T.MAX_POINTS = 40000          -- coordonnées par trajet (20 000 positions)
T.JUMP = { map = 6, world = 60 }
T.STEP = { map = 0.12, world = 2 }
T.CELL = { map = 2, world = 8 }

local function round1(v) return math.floor(v * 10 + 0.5) / 10 end

function T.Current()
    local db = C.DB()
    local i = db.recording
    return i and db.traces[i] or nil, i
end

function T.Describe()
    local trace = T.Current()
    if not trace then
        local n = #C.DB().traces
        return n > 0 and string.format("arrêté (%d trajets enregistrés)", n) or "arrêté"
    end
    local pts = 0
    for _, s in ipairs(trace.segments) do pts = pts + #s.pts / 2 end
    return string.format("en cours : « %s », %d positions, %d segments", trace.name, pts, #trace.segments)
end

local function charName()
    local name = C.plain(C.try(UnitName, "player")) or "?"
    return name .. " - " .. ((NS.RealmName and NS.RealmName()) or "?")
end

function T.Start(name)
    local db = C.DB()
    if db.recording then T.Stop(true) end
    name = (name and name ~= "") and name or nil
    local p = C.Position.Get()
    local trace = { name = name or (p and p.zone) or "Trajet", flavor = C.Flavor(), char = charName(),
                    started = time and time() or 0, segments = {}, marks = {}, closed = {} }
    db.traces[#db.traces + 1] = trace
    db.recording = #db.traces
    T.last = nil
    T.Sample()
    if C_Timer and C_Timer.NewTicker then T.ticker = C_Timer.NewTicker(T.INTERVAL, T.Sample) end
    C.Log(string.format("Enregistrement démarré : « %s ». /carto stop pour finir, /carto note <texte> pour un repère.",
        trace.name))
    if not p then C.Log("Position fermée ici pour l'instant : le trajet reprendra dès que le jeu la redonne.", "warn") end
    return trace
end

function T.Stop(quiet)
    local db = C.DB()
    local trace, i = T.Current()
    if T.ticker and T.ticker.Cancel then T.ticker:Cancel() end
    T.ticker = nil
    if not trace then
        if not quiet then C.Log("Aucun enregistrement en cours.") end
        return nil
    end
    db.recording = nil
    trace.ended = time and time() or 0
    if not quiet then
        local pts = 0
        for _, s in ipairs(trace.segments) do pts = pts + #s.pts / 2 end
        C.Log(string.format("Trajet n° %d « %s » enregistré : %d positions, %d segments, %d repères. /carto carte pour le voir.",
            i, trace.name, pts, #trace.segments, #trace.marks))
        for zone, n in pairs(trace.closed) do
            C.Log(string.format("%s : position fermée par le jeu (%d relevés sans position).", zone, n), "warn")
        end
    end
    if C.MapView and C.MapView.Refresh then C.MapView.Refresh() end
    return trace
end

local function count(trace)
    local n = 0
    for _, s in ipairs(trace.segments) do n = n + #s.pts end
    return n
end

-- Ajoute la position p au trajet ; renvoie true si un point a été ajouté.
function T.Add(trace, p)
    local key = C.Position.Key(p)
    local seg = trace.segments[#trace.segments]
    local last = T.last
    local jump = last and last.key == key and (math.abs(p.x - last.x) + math.abs(p.y - last.y)) > T.JUMP[p.space]
    if not seg or seg.key ~= key or jump then
        seg = { key = key, space = p.space, map = p.map, inst = p.inst, zone = p.zone, kind = p.kind, pts = {} }
        trace.segments[#trace.segments + 1] = seg
    elseif last and math.abs(p.x - last.x) < T.STEP[p.space] and math.abs(p.y - last.y) < T.STEP[p.space] then
        return false                                                 -- pas bougé
    end
    if count(trace) >= T.MAX_POINTS then
        if not T.full then C.Log("Trajet plein (20 000 positions) : commencez-en un autre avec /carto rec.", "warn") end
        T.full = true
        return false
    end
    seg.pts[#seg.pts + 1] = round1(p.x)
    seg.pts[#seg.pts + 1] = round1(p.y)
    T.last = { key = key, x = p.x, y = p.y }
    return true
end

-- Exploration : une case de la grille par endroit parcouru (par version, par carte)
function T.Explore(p)
    local db = C.DB()
    local flavor = C.Flavor()
    db.explored[flavor] = db.explored[flavor] or {}
    local key = C.Position.Key(p)
    local book = db.explored[flavor][key] or { space = p.space, map = p.map, inst = p.inst, zone = p.zone, cells = {} }
    db.explored[flavor][key] = book
    book.zone = book.zone or p.zone
    local size = T.CELL[p.space]
    local cell = math.floor(p.x / size) .. ":" .. math.floor(p.y / size)
    if not book.cells[cell] then book.cells[cell] = 1 return true end
    return false
end

function T.Sample()
    local trace = T.Current()
    local explore = C.Settings().exploration
    if not trace and not explore then return end
    local p, reason, zone = C.Position.Get()
    if not p then
        if trace and reason ~= "indisponible pour l'instant" then
            local k = zone or "instance"
            trace.closed[k] = (trace.closed[k] or 0) + 1
            if trace.closed[k] == 1 then
                C.Log(string.format("%s : le jeu ferme la position ici, le trajet attend.", k), "warn")
            end
        end
        T.last = nil
        return
    end
    if trace then T.Add(trace, p) end
    if explore then T.Explore(p) end
end

function T.Mark(kind, text)
    local trace = T.Current()
    if not trace then return false end
    local p = C.Position.Get()
    if not p then
        trace.marks[#trace.marks + 1] = { kind = kind, text = text, t = time and time() or 0 }   -- sans position
        return false
    end
    trace.marks[#trace.marks + 1] = { key = C.Position.Key(p), space = p.space, map = p.map, x = round1(p.x),
                                      y = round1(p.y), kind = kind, text = text, t = time and time() or 0 }
    return true
end

-- Exploration continue : un ticker léger, actif seulement quand le réglage est ouvert
function T.SetExploration(on)
    C.Settings().exploration = on and true or false
    if T.exploreTicker and T.exploreTicker.Cancel then T.exploreTicker:Cancel() end
    T.exploreTicker = nil
    if on and C_Timer and C_Timer.NewTicker then
        T.exploreTicker = C_Timer.NewTicker(1, function() if not T.Current() then T.Sample() end end)
    end
end

local ev = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "ENCOUNTER_START", "ENCOUNTER_END", "PLAYER_DEAD", "ZONE_CHANGED_NEW_AREA" }) do
    pcall(ev.RegisterEvent, ev, e)
end
ev:SetScript("OnEvent", function(_, event, a, b, _, _, success)
    if event == "PLAYER_LOGIN" then
        local db = C.DB()
        if db.recording and db.traces[db.recording] then       -- /reload pendant un trajet : il continue
            T.last = nil
            if C_Timer and C_Timer.NewTicker then T.ticker = C_Timer.NewTicker(T.INTERVAL, T.Sample) end
        else
            db.recording = nil
        end
        if db.settings.exploration then T.SetExploration(true) end
    elseif event == "ENCOUNTER_START" then
        T.Mark("boss", C.plain(b) or "Boss")
    elseif event == "ENCOUNTER_END" then
        if success == 1 or success == true then T.Mark("victoire", (C.plain(b) or "Boss") .. " vaincu") end
    elseif event == "PLAYER_DEAD" then
        T.Mark("mort", "Mort")
    elseif event == "ZONE_CHANGED_NEW_AREA" then
        T.last = nil
    end
end)

C.commands.rec = function(arg) T.Start(arg) end
C.commands.stop = function() T.Stop() end
C.commands.note = function(arg)
    if arg == "" then C.Log("Écrivez le texte du repère : /carto note Porte du boss.") return end
    if not T.Current() then C.Log("Aucun trajet en cours : /carto rec pour en démarrer un.") return end
    if T.Mark("note", arg) then C.Log("Repère posé : " .. arg .. ".")
    else C.Log("Repère noté sans position (fermée par le jeu ici) : " .. arg .. ".", "warn") end
end
C.commands.exploration = function(arg)
    local on = C.OnOff(arg, C.Settings().exploration)
    T.SetExploration(on)
    C.Log(on and "Exploration continue : chaque endroit parcouru est noté." or "Exploration continue arrêtée.")
end
C.commands.trajets = function(arg)
    local db = C.DB()
    local n = arg:match("^oublier%s+(%d+)$") or arg:match("^forget%s+(%d+)$")
    if n then
        n = tonumber(n)
        if not db.traces[n] then C.Log("Pas de trajet n° " .. n .. ".", "warn") return end
        if db.recording == n then T.Stop(true) end
        local old = table.remove(db.traces, n)
        if db.recording and db.recording > n then db.recording = db.recording - 1 end
        C.Log(string.format("Trajet « %s » supprimé.", old.name))
        if C.MapView then C.MapView.Refresh() end
        return
    end
    if #db.traces == 0 then C.Log("Aucun trajet : /carto rec [nom] pour en enregistrer un.") return end
    for i, t in ipairs(db.traces) do
        local pts = 0
        for _, s in ipairs(t.segments) do pts = pts + #s.pts / 2 end
        C.Log(string.format("%d. %s — %s, %d positions, %d repères%s", i, t.name, t.flavor or "?", pts, #t.marks,
            db.recording == i and " (en cours)" or ""))
    end
end
