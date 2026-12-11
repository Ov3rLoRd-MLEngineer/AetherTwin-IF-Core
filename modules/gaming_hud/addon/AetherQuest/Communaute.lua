-- Communaute.lua : base communautaire d'Aether Quest (GÉNÉRÉ par scripts/aq_community.py, ne pas modifier).
-- Données de quêtes vues en jeu et envoyées par les joueurs, sous licence Apache-2.0. Source à part : citée
-- dans le jeu, jamais recopiée dans la base apprise du joueur (Data.lua marque chaque table).
local NS = HermesAssistantNS
if not NS or not NS.QuestData or not NS.QuestData.Register then return end
local flavor = NS.Flavor()
local quests = {}
local function add(f, block)
  if f ~= flavor then return end
  for id, q in pairs(block()) do quests[id] = q end
end
if quests and next(quests) then
  NS.QuestData.Register(flavor, { quests = quests, community = true, credit = {name="Communauté Aether Quest",license="Apache-2.0",url="https://github.com/Ov3rLoRd-MLEngineer/AetherTwin-IF-Core"} })
end
