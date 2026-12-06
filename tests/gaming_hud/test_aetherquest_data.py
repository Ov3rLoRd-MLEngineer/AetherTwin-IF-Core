"""Script local d'Aether Quest : vidages SQL d'émulateur (cMaNGOS, AzerothCore, SkyFire) → paquet « monde » + parcours.

Les vidages ci-dessous sont FICTIFS (identifiants 8xxxx/9xxxx, noms inventés) : aucune donnée de jeu dans le dépôt.
Le paquet écrit est chargé pour de vrai dans les addons (lupa)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import aetherquest_data as aq

ROOT = Path(__file__).resolve().parents[2]

CMANGOS = """-- vidage fictif façon cMaNGOS
/*!40101 SET NAMES utf8 */;
DROP TABLE IF EXISTS `quest_template`;
CREATE TABLE `quest_template` (
  `entry` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `Type` smallint(5) unsigned NOT NULL DEFAULT '0',
  `ZoneOrSort` smallint(6) NOT NULL DEFAULT '0',
  `MinLevel` tinyint(3) unsigned NOT NULL DEFAULT '0',
  `QuestLevel` smallint(6) NOT NULL DEFAULT '0',
  `RequiredRaces` smallint(5) unsigned NOT NULL DEFAULT '0',
  `RequiredClasses` smallint(5) unsigned NOT NULL DEFAULT '0',
  `PrevQuestId` mediumint(9) NOT NULL DEFAULT '0',
  `SpecialFlags` tinyint(3) unsigned NOT NULL DEFAULT '0',
  `Title` text,
  `ReqCreatureOrGOId1` mediumint(9) NOT NULL DEFAULT '0',
  `ReqCreatureOrGOId2` mediumint(9) NOT NULL DEFAULT '0',
  PRIMARY KEY (`entry`)
) ENGINE=MyISAM DEFAULT CHARSET=utf8;
INSERT INTO `quest_template` VALUES
(90001,0,12,1,2,0,0,0,0,'Loups d''essai',91001,0),
(90002,0,12,1,3,1101,0,90001,0,'Suite \\\\ coffre',0,-92001),
(90003,0,12,1,2,0,0,0,0,'<UNUSED> vieux',0,0),
(90004,0,12,1,2,0,0,0,1,'Répétable',0,0),
(90005,0,12,1,3,0,0,0,0,'Voisine;
sur deux lignes',0,0),
(90006,0,12,1,4,690,0,0,0,'Horde',0,0),
(90007,0,12,1,4,0,0,0,0,'Dernière',0,0),
(90008,81,12,1,4,0,0,0,0,'Donjon',0,0);
CREATE TABLE `creature_questrelation` (
  `id` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `quest` mediumint(8) unsigned NOT NULL DEFAULT '0'
);
INSERT INTO `creature_questrelation` VALUES (81001,90001),(81001,90002),(81001,90004),(81002,90005),
(81003,90006),(81004,90007),(81001,90008);
CREATE TABLE `creature_involvedrelation` (
  `id` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `quest` mediumint(8) unsigned NOT NULL DEFAULT '0'
);
INSERT INTO `creature_involvedrelation` VALUES (81001,90001),(81002,90002),(81001,90004),(81002,90005),
(81003,90006),(81004,90007),(81001,90008);
CREATE TABLE `creature` (
  `guid` int(10) unsigned NOT NULL,
  `id` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `map` smallint(5) unsigned NOT NULL DEFAULT '0',
  `position_x` float NOT NULL DEFAULT '0',
  `position_y` float NOT NULL DEFAULT '0',
  `position_z` float NOT NULL DEFAULT '0'
);
INSERT INTO `creature` VALUES (1,81001,0,100,100,5),(2,81002,0,150,100,5),(3,81003,0,2000,2000,5),
(4,81004,0,120,110,5),(5,91001,0,300,300,0),(6,91001,0,310,305,0),(7,91001,0,900,900,0);
CREATE TABLE `gameobject` (
  `guid` int(10) unsigned NOT NULL,
  `id` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `map` smallint(5) unsigned NOT NULL DEFAULT '0',
  `position_x` float NOT NULL DEFAULT '0',
  `position_y` float NOT NULL DEFAULT '0'
);
INSERT INTO `gameobject` VALUES (1,92001,0,400,100);
CREATE TABLE `creature_template` (
  `entry` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `name` char(100) NOT NULL DEFAULT ''
);
INSERT INTO `creature_template` VALUES (81001,'Garde Ana'),(81002,'Sergent \\'Bo\\''),(81003,'Chef Orc'),
(81004,'Fermier Lou'),(91001,'Loup');
CREATE TABLE `gameobject_template` (
  `entry` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `name` varchar(100) NOT NULL DEFAULT ''
);
INSERT INTO `gameobject_template` VALUES (92001,'Coffre');
CREATE TABLE `locales_quest` (
  `entry` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `Title_loc1` text,
  `Title_loc2` text
);
INSERT INTO `locales_quest` VALUES (90001,NULL,'Loups d''essai (fr)');
"""

AZEROTHCORE = """CREATE TABLE `quest_template` (
  `ID` int unsigned NOT NULL DEFAULT '0',
  `QuestType` tinyint unsigned NOT NULL DEFAULT '2',
  `QuestLevel` smallint NOT NULL DEFAULT '1',
  `MinLevel` tinyint unsigned NOT NULL DEFAULT '0',
  `QuestSortID` smallint NOT NULL DEFAULT '0',
  `QuestInfoID` smallint unsigned NOT NULL DEFAULT '0',
  `AllowableRaces` smallint unsigned NOT NULL DEFAULT '0',
  `LogTitle` text,
  `RequiredNpcOrGo1` int NOT NULL DEFAULT '0'
) ENGINE=InnoDB;
INSERT INTO `quest_template` (`ID`,`QuestType`,`QuestLevel`,`MinLevel`,`QuestSortID`,`QuestInfoID`,
`AllowableRaces`,`LogTitle`,`RequiredNpcOrGo1`) VALUES (95001,2,10,8,40,0,690,'Raptors',96001),
(95002,2,-1,8,40,0,690,'Scaling',0);
CREATE TABLE `quest_template_addon` (`ID` int unsigned NOT NULL, `PrevQuestID` int NOT NULL DEFAULT '0',
  `AllowableClasses` int unsigned NOT NULL DEFAULT '0', `SpecialFlags` tinyint unsigned NOT NULL DEFAULT '0');
INSERT INTO `quest_template_addon` VALUES (95002,95001,1,0);
CREATE TABLE `creature_queststarter` (`id` int unsigned NOT NULL, `quest` int unsigned NOT NULL);
INSERT INTO `creature_queststarter` VALUES (85001,95001),(85001,95002);
CREATE TABLE `creature_questender` (`id` int unsigned NOT NULL, `quest` int unsigned NOT NULL);
INSERT INTO `creature_questender` VALUES (85001,95001);
CREATE TABLE `creature` (`guid` int unsigned NOT NULL, `id1` int unsigned NOT NULL, `id2` int unsigned NOT NULL,
  `map` smallint unsigned NOT NULL, `position_x` float NOT NULL, `position_y` float NOT NULL);
INSERT INTO `creature` (`guid`,`id1`,`id2`,`map`,`position_x`,`position_y`) VALUES (1,85001,0,1,-500.5,250.25),
(2,96001,0,1,-450,250);
CREATE TABLE `creature_template` (`entry` int unsigned NOT NULL, `name` char(100) NOT NULL DEFAULT '');
INSERT INTO `creature_template` VALUES (85001,'Scout'),(96001,'Raptor');
CREATE TABLE `creature_template_locale` (`entry` int unsigned NOT NULL, `locale` varchar(4) NOT NULL,
  `Name` text);
INSERT INTO `creature_template_locale` VALUES (85001,'frFR','Éclaireur'),(85001,'deDE','Späher');
CREATE TABLE `quest_template_locale` (`ID` int unsigned NOT NULL, `locale` varchar(4) NOT NULL, `Title` text);
INSERT INTO `quest_template_locale` VALUES (95001,'frFR','Raptors (fr)');
"""


SKYFIRE = """CREATE TABLE `quest_template` (
  `Id` mediumint(8) unsigned NOT NULL DEFAULT '0',
  `Level` smallint(3) NOT NULL DEFAULT '1',
  `MinLevel` tinyint(3) unsigned NOT NULL DEFAULT '0',
  `ZoneOrSort` smallint(6) NOT NULL DEFAULT '0',
  `Type` smallint(5) unsigned NOT NULL DEFAULT '0',
  `RequiredRaces` int(11) NOT NULL DEFAULT '0',
  `PrevQuestId` mediumint(8) NOT NULL DEFAULT '0',
  `Title` text
) ENGINE=MyISAM;
INSERT INTO `quest_template` VALUES (97001,86,85,7001,0,0,0,'Brume'),(97002,87,85,7001,0,0,97001,'Collecte');
CREATE TABLE `quest_objective` (`questId` int(10) unsigned NOT NULL, `id` int(10) unsigned NOT NULL,
  `index` tinyint(3) unsigned NOT NULL, `type` tinyint(3) unsigned NOT NULL, `objectId` int(10) NOT NULL,
  `amount` int(10) unsigned NOT NULL, `flags` int(10) unsigned NOT NULL, `description` text);
INSERT INTO `quest_objective` VALUES (97001,1,0,0,98001,5,0,'Tigres, virgule, (et parenthèses)'),
(97001,2,1,2,98002,1,0,''),(97002,3,0,1,98500,4,0,''),(97002,4,1,8,0,100,0,'');
CREATE TABLE `creature_queststarter` (`id` mediumint(8) unsigned NOT NULL, `quest` mediumint(8) unsigned NOT NULL);
INSERT INTO `creature_queststarter` VALUES (87001,97001),(87001,97002);
CREATE TABLE `creature_questender` (`id` mediumint(8) unsigned NOT NULL, `quest` mediumint(8) unsigned NOT NULL);
INSERT INTO `creature_questender` VALUES (87001,97001),(87001,97002);
CREATE TABLE `creature` (`guid` int(10) unsigned NOT NULL, `id` mediumint(8) unsigned NOT NULL,
  `map` smallint(5) unsigned NOT NULL, `spawnMask` int(10) unsigned NOT NULL, `phaseId` int(10) NOT NULL,
  `position_x` float NOT NULL, `position_y` float NOT NULL);
INSERT INTO `creature` VALUES (1,87001,870,1,0,1000,2000),(2,98001,870,1,0,1100,2000),(3,98003,870,1,0,1500,2500);
CREATE TABLE `gameobject` (`guid` int(10) unsigned NOT NULL, `id` mediumint(8) unsigned NOT NULL,
  `map` smallint(5) unsigned NOT NULL, `position_x` float NOT NULL, `position_y` float NOT NULL);
INSERT INTO `gameobject` VALUES (1,98002,870,1200,2100);
CREATE TABLE `creature_template` (`entry` mediumint(8) unsigned NOT NULL, `name` char(100) NOT NULL,
  `lootid` mediumint(8) unsigned NOT NULL DEFAULT '0');
INSERT INTO `creature_template` VALUES (87001,'Moine',0),(98001,'Tigre',0),(98003,'Singe',98003);
CREATE TABLE `creature_loot_template` (`entry` mediumint(8) unsigned NOT NULL, `item` mediumint(8) unsigned NOT NULL,
  `ChanceOrQuestChance` float NOT NULL DEFAULT '100');
INSERT INTO `creature_loot_template` VALUES (98003,98500,-50);
CREATE TABLE `locales_quest` (`Id` mediumint(8) unsigned NOT NULL, `Title_loc2` text);
INSERT INTO `locales_quest` VALUES (97001,'Brume (fr)');
"""


@pytest.fixture()
def cmangos(tmp_path: Path) -> Path:
    path = tmp_path / "world.sql"
    path.write_text(CMANGOS, encoding="utf-8")
    return path


def test_values_parser_handles_quotes_escapes_and_nulls() -> None:
    rows = aq.parse_values("(1,'a''b',NULL,-2.5),(2,'x\\'y; z',3)")
    assert rows == [[1, "a'b", None, -2.5], [2, "x'y; z", 3]]


def test_cmangos_dump_becomes_a_filtered_model(cmangos: Path) -> None:
    data = aq.read_dumps([cmangos])
    assert len(data["quest_template"]) == 8 and len(data["creature"]) == 7
    assert aq.detect_family(data) == "cmangos"
    model = aq.build_model(data, "frFR")
    quests = model["quests"]
    assert 90003 not in quests                                       # titre <UNUSED> écarté
    assert quests[90001]["t"] == "Loups d'essai (fr)" and quests[90005]["t"] == "Voisine;\nsur deux lignes"
    assert quests[90002]["t"] == "Suite \\ coffre" and quests[90002]["prev"] == 90001
    assert quests[90001]["area"][0] == (0, 305.0, 302.5) and len(quests[90001]["area"]) == 2   # deux loups regroupés
    assert quests[90002]["area"] == [(0, 400.0, 100.0)]                # objet du décor (identifiant négatif)
    # faction : imposée par les races, sinon celle du même donneur, sinon celle des voisines
    assert quests[90002]["side"] == 1 and quests[90006]["side"] == 2
    assert quests[90001]["side"] == 1 and quests[90005]["side"] == 1 and quests[90007]["side"] == 1
    assert model["npcs"][81002] == ("Sergent 'Bo'", [(0, 150.0, 100.0)])


def test_routes_follow_prerequisites_and_nearest_neighbour(cmangos: Path) -> None:
    model = aq.build_model(aq.read_dumps([cmangos]))
    routes = aq.build_routes(model)
    assert [r["id"] for r in routes] == ["aq-a-12"]                    # 90006 seule côté Horde : trop peu
    steps = [next(iter(s.items())) for s in routes[0]["steps"]]
    assert steps == [("accept", 90001), ("accept", 90007), ("turnin", 90007), ("accept", 90005), ("turnin", 90005),
                     ("complete", 90001), ("turnin", 90001), ("accept", 90002), ("complete", 90002),
                     ("turnin", 90002)]
    assert routes[0]["levels"] == "2–4"
    ids = {q for _, q in steps}
    assert not ids & {90004, 90006, 90008}                             # répétable, Horde, donjon


def test_azerothcore_dump_and_locales(tmp_path: Path) -> None:
    path = tmp_path / "acore.sql"
    path.write_text(AZEROTHCORE, encoding="utf-8")
    data = aq.read_dumps([path])
    assert aq.detect_family(data) == "azerothcore"
    model = aq.build_model(data, "frFR")
    raptors, scaling = model["quests"][95001], model["quests"][95002]
    assert raptors["t"] == "Raptors (fr)" and raptors["side"] == 2 and raptors["area"] == [(1, -450.0, 250.0)]
    assert scaling["lvl"] is None and scaling["prev"] == 95001 and scaling["classes"] == 1
    assert model["npcs"][85001] == ("Éclaireur", [(1, -500.5, 250.2)])


def test_skyfire_dump_reads_the_separate_objective_table(tmp_path: Path) -> None:
    path = tmp_path / "skyfire.sql"
    path.write_text(SKYFIRE, encoding="utf-8")
    data = aq.read_dumps([path])
    assert aq.detect_family(data) == "skyfire"
    model = aq.build_model(data, "frFR")
    brume, collecte = model["quests"][97001], model["quests"][97002]
    assert brume["t"] == "Brume (fr)" and brume["lvl"] == 86 and brume["min"] == 85 and brume["zone"] == 7001
    assert set(brume["area"]) == {(870, 1100.0, 2000.0), (870, 1200.0, 2100.0)}   # créature + objet du décor
    assert collecte["prev"] == 97001 and collecte["area"] == [(870, 1500.0, 2500.0)]  # objet : le singe le fait tomber
    assert model["npcs"][87001] == ("Moine", [(870, 1000.0, 2000.0)])


def test_generated_addon_loads_in_the_game_and_feeds_aether_quest(cmangos: Path, tmp_path: Path) -> None:
    pytest.importorskip("lupa")
    from tests.gaming_hud.test_addon_modules import LOAD, WORLD, load_addon
    out = tmp_path / "AetherQuest_Data"
    assert aq.main(["--dump", str(cmangos), "--flavor", "classic", "--flavor", "forever", "--out", str(out),
                    "--source", "un vidage fictif"]) == 0
    toc = (out / "AetherQuest_Data.toc").read_text(encoding="utf-8")
    assert "## Dependencies: AetherQuest" in toc and toc.rstrip().endswith("classic.lua")
    assert "## IconTexture: Interface\\AddOns\\AetherQuest\\Media\\icon_donnees\n" in toc   # Fuma et son livre
    text = (out / "classic.lua").read_text(encoding="utf-8")
    assert "NE PAS PUBLIER" in text and "un vidage fictif" in text
    # le travail des autres est cité : en tête du fichier, dans le paquet, et chaque parcours est marqué « paquet »
    assert "-- Base : cMaNGOS (classic-db, tbc-db) (GPL-3.0), https://github.com/cmangos" in text
    assert 'credit = {name="cMaNGOS (classic-db, tbc-db)",license="GPL-3.0"' in text
    assert 'pack=true,source="cMaNGOS (classic-db, tbc-db)"' in text
    for flavor, expected in (("classic", True), ("tbc", False)):
        lua, g, ns = load_addon(flavor, WORLD)
        chunk, error = lua.execute(LOAD, text)
        assert chunk, error
        chunk("AetherQuest_Data", lua.table_from({}))
        guides = [x.id for x in ns.Guides.Available().values()]
        assert ("aq-a-12" in guides) is expected
        if expected:
            q = ns.Quests.Get(90001)
            assert ns.QuestData.Credits("classic")[1].url == "https://github.com/cmangos"
            assert q.t == "Loups d'essai" and q.giver.name == "Garde Ana" and (q.giver.x, q.giver.y) == (90, 90)


def test_generated_data_never_goes_into_the_repository() -> None:
    if not (ROOT / ".git").exists():
        pytest.skip("copie installée depuis l'archive : pas de dépôt Git")
    ignored = subprocess.run(["git", "check-ignore", "-q", "modules/gaming_hud/addon/AetherQuest_Data/classic.lua"],
                             cwd=ROOT, capture_output=True)
    assert ignored.returncode == 0
    assert aq.DEFAULT_OUT == ROOT / "modules" / "gaming_hud" / "addon" / "AetherQuest_Data"


def test_collected_items_point_to_the_creatures_and_chests_that_drop_them() -> None:
    data = {
        "quest_template": [{"entry": 1, "Title": "Collecte", "QuestLevel": 5, "ReqItemId1": 500}],
        "creature_template": [{"entry": 10, "name": "Loup", "LootId": 10}, {"entry": 11, "name": "Ours", "LootId": 11},
                              {"entry": 12, "name": "Absent", "LootId": 12}],
        "creature": [{"id": 10, "map": 0, "position_x": 1, "position_y": 2},
                     {"id": 11, "map": 0, "position_x": 500, "position_y": 500}],
        "creature_loot_template": [{"entry": 10, "item": 500, "ChanceOrQuestChance": -80},
                                   {"entry": 11, "item": 500, "ChanceOrQuestChance": -5},
                                   {"entry": 12, "item": 500, "ChanceOrQuestChance": -90}],
        "gameobject_template": [{"entry": 20, "name": "Caisse", "type": 3, "data1": 30}],
        "gameobject": [{"id": 20, "map": 0, "position_x": 900, "position_y": 900}],
        "gameobject_loot_template": [{"entry": 30, "item": 500, "ChanceOrQuestChance": -100}],
    }
    area = aq.build_model(data)["quests"][1]["area"]
    assert set(area) == {(0, 900.0, 900.0), (0, 1.0, 2.0), (0, 500.0, 500.0)}   # le PNJ sans apparition est écarté
