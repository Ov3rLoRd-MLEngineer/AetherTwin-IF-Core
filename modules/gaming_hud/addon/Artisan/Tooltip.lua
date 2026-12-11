-- Tooltip.lua : dans l'infobulle des objets, « Fabriqué par » (vos personnages) et « Composant de » (vos recettes).
local Art = ArtisanNS
if not Art then return end
local NS = Art.NS
local plain = Art.plain
local B = Art.Book
local TT = {}
Art.Tooltip = TT

function TT.Lines(itemID)
    local lines = {}
    if not itemID or not Art.Settings().tooltip then return lines end
    local idx = B.Index()
    local makers, seen = {}, {}
    for _, e in ipairs(idx.makes[itemID] or {}) do
        if not seen[e.who] then
            seen[e.who] = true
            makers[#makers + 1] = NS.ClassColor(e.class) .. B.Short(e.who) .. "|r"
        end
    end
    if #makers > 0 then
        local a = B.Analyze(idx.makes[itemID][1].r, 1)
        local extra = a.margin and ("  " .. NS.Translate("marge") .. " " .. B.Money(a.margin))
            or (a.complete and ("  " .. NS.Translate("coût") .. " " .. B.Money(a.cost)) or "")
        lines[#lines + 1] = { NS.Translate("Fabriqué par"), table.concat(makers, ", ") .. extra }
    end
    local uses, names = idx.usedIn[itemID] or {}, {}
    local done = {}
    for _, e in ipairs(uses) do
        if not done[e.r.name] then
            done[e.r.name] = true
            names[#names + 1] = e.r.name
        end
    end
    if #names > 0 then
        local text = table.concat(names, ", ", 1, math.min(#names, 3)) .. (#names > 3 and (" +" .. (#names - 3)) or "")
        lines[#lines + 1] = { NS.Translate("Composant de"), text }
    end
    return lines
end

local function add(tooltip, itemID, guard)
    if not itemID or (guard and tooltip.artisanDone == itemID) then return end
    local lines = TT.Lines(itemID)
    if #lines == 0 then return end
    tooltip.artisanDone = itemID
    for _, l in ipairs(lines) do tooltip:AddDoubleLine(l[1], l[2], 0.78, 0.64, 1, 1, 1, 1) end
    tooltip:Show()
end
TT.Add = add

local function hook()
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
        TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tt, data)
            if tt == GameTooltip or tt == ItemRefTooltip then pcall(add, tt, data and plain(data.id)) end
        end)
        return
    end
    for _, tt in ipairs({ GameTooltip, ItemRefTooltip }) do
        if tt and tt.HookScript then
            tt:HookScript("OnTooltipSetItem", function(self)
                local _, link = self:GetItem()
                pcall(add, self, link and tonumber(link:match("item:(%d+)")), true)
            end)
            tt:HookScript("OnTooltipCleared", function(self) self.artisanDone = nil end)
        end
    end
end

Art.commands.infobulle = function(arg)
    local s = Art.Settings()
    local a = (arg or ""):lower()
    if a == "on" then s.tooltip = true elseif a == "off" then s.tooltip = false else s.tooltip = not s.tooltip end
    Art.Log(s.tooltip and "Infobulle de l'Artisan affichée." or "Infobulle de l'Artisan masquée.")
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() hook() end)
