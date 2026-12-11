-- UI.lua : bouton de la minicarte du Cartographe (clic gauche : nos cartes ; clic droit : menu).
local C = CartographeNS
if not C then return end
local NS = C.NS
local UI = {}
C.UI = UI
local MEDIA = "Interface\\AddOns\\Cartographe\\Media\\"

local function yes(v) return v and "oui" or "non" end
local function minimapSettings()
    local s = C.Settings()
    s.minimap = s.minimap or {}
    return s.minimap
end

function UI.Menu()
    local s = C.Settings()
    local recording = C.Tracker.Current()
    return {
        { "Nos cartes", C.MapView.Toggle },
        { recording and "Arrêter l'enregistrement" or "Enregistrer mon trajet",
          function() if C.Tracker.Current() then C.Tracker.Stop() else C.Tracker.Start() end end },
        { "Exploration continue : " .. yes(s.exploration), function() C.commands.exploration("") end },
        { "Coordonnées sur la carte : " .. yes(s.coords), function() C.commands.coord("") end },
        { "Repères sur la carte : " .. yes(s.mapPins), function() C.commands.reperes("carte") end },
        { "GPS : maître de vol le plus proche", C.Landmarks.GoTaxi },
        { "Ce que le jeu donne ici", C.commands.diag },
    }
end

local button
local function create()
    if button or not (NS.Minimap and NS.Minimap.AddButton) then return end
    button = NS.Minimap.AddButton({
        name = "CartographeMinimapButton", title = "Cartographe", icon = MEDIA .. "icon", tint = false,
        angle = 300, settings = minimapSettings, menu = UI.Menu, onLeft = C.MapView.Toggle, hiddenHint = "/carto icone",
        tooltip = { "Clic gauche : nos cartes (trajets enregistrés)" },
    })
end

C.commands.icone = function()
    create()
    if button then NS.Minimap.Toggle(button) end
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() create() end)
