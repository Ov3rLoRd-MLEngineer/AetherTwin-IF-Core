-- Voice.lua : les packs de voix d'Orihime. Un pack est un petit addon « Orihime_Voix_<nom> » que WoW Assistant
-- fabrique (synthèse Piper, voix convertie avec accord, ou vos répliques enregistrées) et installe dans AddOns.
-- Il se déclare ainsi :
--   OrihimeNS.RegisterVoice("siwis", { label = "Siwis", credit = "…", base = "Interface\\AddOns\\Orihime_Voix_siwis\\sons\\",
--                                       events = { interruption = { "interruption_1.ogg", "interruption_2.ogg" }, … } })
-- Plusieurs répliques par événement : une au hasard à chaque fois. Un nouveau son demande de relancer le jeu.
local O = OrihimeNS
if not O then return end
local V = {}
O.Voice = V
V.packs, V.order = {}, {}

function O.RegisterVoice(name, pack)
    if type(name) ~= "string" or type(pack) ~= "table" or type(pack.events) ~= "table" then return false end
    if not V.packs[name] then V.order[#V.order + 1] = name end
    pack.name = name
    V.packs[name] = pack
    local s = O.Settings()
    if s.voice == nil then s.voice = name end            -- le premier pack installé devient la voix par défaut
    return true
end

function V.Current()
    local s = O.Settings()
    return s.voice and s.voice ~= "off" and V.packs[s.voice] or nil
end

function V.Describe()
    local p = V.Current()
    if not p then return (#V.order > 0) and "coupée (/ori voix " .. V.order[1] .. ")" or "aucun pack installé" end
    local n = 0
    for _ in pairs(p.events) do n = n + 1 end
    return string.format("%s (%d événements)", p.label or p.name, n)
end

local rng = 0
local function pick(list)
    if #list == 1 then return list[1] end
    if math.random then return list[math.random(1, #list)] end
    rng = rng % #list + 1
    return list[rng]
end

-- Joue la réplique de l'événement ; sinon, pour une alerte urgente, le son d'avertissement du jeu
function V.Play(event, urgent)
    local s = O.Settings()
    if not s.sound then return false end
    local p = V.Current()
    local list = p and p.events[event]
    if type(list) == "string" then list = { list } end
    if list and #list > 0 and type(PlaySoundFile) == "function" then
        return (pcall(PlaySoundFile, (p.base or "") .. pick(list), s.soundChannel or "Dialog"))
    end
    if urgent and type(PlaySound) == "function" then
        local kit = SOUNDKIT and SOUNDKIT.RAID_WARNING
        if kit then return (pcall(PlaySound, kit, s.soundChannel or "Dialog")) end
    end
    return false
end

O.commands.voix = function(arg)
    local word, rest = (arg or ""):match("^(%S*)%s*(.*)$")
    word = (word or ""):lower()
    local s = O.Settings()
    if word == "off" then s.voice = "off" O.Log("Voix coupée (les alertes urgentes gardent le son du jeu).") return end
    if word == "test" then
        local p = V.Current()
        if not p then O.Log("Aucune voix choisie.", "warn") return end
        for _, e in ipairs(O.EVENTS) do
            if p.events[e.id] then V.Play(e.id) O.Log("Essai : " .. e.label) return end
        end
        return
    end
    if word == "canal" then
        local c = rest:match("^(%S+)")
        local ok = { master = "Master", dialog = "Dialog", sfx = "SFX", ambience = "Ambience", music = "Music" }
        if c and ok[c:lower()] then s.soundChannel = ok[c:lower()] end
        O.Log("Canal sonore : " .. tostring(s.soundChannel) .. " (son volume se règle dans les options du jeu)")
        return
    end
    if word ~= "" and V.packs[word] then
        s.voice = word
        O.Log("Voix : " .. (V.packs[word].label or word), "ok")
        return
    end
    if #V.order == 0 then
        O.Log("Aucun pack de voix : WoW Assistant, onglet Orihime, « Créer le pack de voix », puis relancer le jeu.")
        return
    end
    for _, name in ipairs(V.order) do
        local p = V.packs[name]
        O.Log(string.format("%s%s — %s", name, name == s.voice and " (choisie)" or "", p.credit or p.label or ""))
    end
    O.Log("/ori voix <nom> | off | test | canal Master|Dialog|SFX")
end
