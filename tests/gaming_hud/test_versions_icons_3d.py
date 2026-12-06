"""Icônes et vue 3D sur toutes les versions (demande d'Ov3rLoRd, 05/12 : « pas mal d'icone manquant pour plusieurs
versions … les vue 3d personnage ne fonctionne pas sur toutes les versions »).

Les icônes sont retrouvées dans les tables du jeu de la version du personnage (Wowhead ne connaît pas toutes les
saisons), et la vue 3D hors Retail est décrite à partir de l'export de l'addon (Battle.net ne connaît que Retail).
Tables fabriquées ici : aucun fichier du jeu dans le dépôt.
"""
from __future__ import annotations


class Table:
    def __init__(self, rows):
        self.rows = rows

    def row(self, ident):
        return self.rows.get(ident)

    def ids(self):
        return list(self.rows)


class FakeAssets:
    def __init__(self, tables):
        self.tables = {name: Table(rows) for name, rows in tables.items()}

    def table(self, name):
        return self.tables[name]

    def rows_by(self, name, column):
        out = {}
        for ident, row in self.tables[name].rows.items():
            out.setdefault(row.get(column), []).append(dict(row, ID=ident))
        return out


GAME = FakeAssets({
    "Item": {100: {"IconFileDataID": 5001, "InventoryType": 20}, 101: {"IconFileDataID": 0, "InventoryType": 14},
             102: {"IconFileDataID": 5003, "InventoryType": 2}, 103: {"IconFileDataID": 5004, "InventoryType": 1}},
    "ItemModifiedAppearance": {1: {"ItemID": 100, "ItemAppearanceID": 10, "ItemAppearanceModifierID": 0},
                               2: {"ItemID": 101, "ItemAppearanceID": 11, "ItemAppearanceModifierID": 0},
                               3: {"ItemID": 103, "ItemAppearanceID": 13, "ItemAppearanceModifierID": 1},
                               4: {"ItemID": 103, "ItemAppearanceID": 12, "ItemAppearanceModifierID": 0}},
    "ItemAppearance": {10: {"ItemDisplayInfoID": 900, "DefaultIconFileDataID": 6000},
                       11: {"ItemDisplayInfoID": 901, "DefaultIconFileDataID": 6001},
                       12: {"ItemDisplayInfoID": 902, "DefaultIconFileDataID": 0},
                       13: {"ItemDisplayInfoID": 999, "DefaultIconFileDataID": 0}},
    "SpellMisc": {1: {"SpellID": 16689, "SpellIconFileDataID": 7001, "ActiveIconFileDataID": 0},
                  2: {"SpellID": 16814, "SpellIconFileDataID": 7002, "ActiveIconFileDataID": 0}},
    "Achievement": {}, "CurrencyTypes": {}, "BattlePetSpecies": {39: {"IconFileDataID": 8001}},
    # Druide = classe 11 → masque 1 << 10 ; arbres dans le désordre (OrderIndex)
    "TalentTab": {283: {"ClassMask": 1024, "OrderIndex": 0, "SpellIconID": 136096},
                  282: {"ClassMask": 1024, "OrderIndex": 2, "SpellIconID": 136041},
                  281: {"ClassMask": 1024, "OrderIndex": 1, "SpellIconID": 132276},
                  41: {"ClassMask": 128, "OrderIndex": 0, "SpellIconID": 1}},
    "Talent": {1: {"TabID": 283, "TierID": 0, "ColumnIndex": 1, "SpellRank": [16689, 0], "SpellID": 0},
               2: {"TabID": 283, "TierID": 0, "ColumnIndex": 0, "SpellRank": [16814, 16815], "SpellID": 0}},
    "ChrRaces": {4: {"ClientFileString": "NightElf"}, 24: {"ClientFileString": "Pandaren"},
                 25: {"ClientFileString": "Pandaren"}, 99: {"ClientFileString": "NightElf"}},
    "ChrRaceXChrModel": {1: {"ChrRacesID": 4}, 2: {"ChrRacesID": 24}, 3: {"ChrRacesID": 25}},
})


def local_ids():
    from game_db_icons import LocalIconIds
    ids = LocalIconIds("", "")
    ids.available = lambda: True
    ids._assets_for = lambda folder: GAME
    return ids


def test_icons_are_found_in_the_game_tables() -> None:
    ids = local_ids()
    assert ids.file_id("item", 100) == 5001
    assert ids.file_id("item", 101) == 6001                    # pas d'icône : celle de l'apparence
    assert ids.file_id("spell", 16689) == 7001
    assert ids.file_id("battle-pet", 39) == 8001
    assert ids.file_id("achievement", 1) == 0                  # absent : Wowhead prendra le relais
    assert ids.file_id("item", "x") == 0


def test_classic_talent_icons_by_tree_row_and_column() -> None:
    nodes = [{"tab": 1, "x": 2, "y": 1, "name": "Emprise de la nature"},
             {"tab": 1, "x": 1, "y": 1, "name": "Férocité"},
             {"tab": 3, "x": 4, "y": 7, "name": "inconnu"}]
    tabs = [{"name": "Equilibre"}, {"name": "Combat farouche"}, {"name": "Restauration"}]
    assert local_ids().talent_icons("DRUID", nodes, tabs) == 2
    assert [n.get("icon") for n in nodes] == [7001, 7002, None]
    assert [t["icon"] for t in tabs] == [136096, 132276, 136041]


def test_old_classic_exports_get_their_three_trees_back() -> None:
    import tabs
    t = {"nodes": [{"tab": 1, "x": 2, "y": 1, "tree": "Equilibre", "rank": 1},
                   {"tab": 3, "x": 1, "y": 1, "tree": "Restauration", "rank": 5}], "tabs": []}
    tabs._derive_talent_tabs(t)
    assert [(x["name"], x["points"]) for x in t["tabs"]] == [("Equilibre", 1), ("Arbre 2", 0), ("Restauration", 5)]
    retail = {"nodes": [{"spellID": 1822, "x": 2100, "y": 1500}], "tabs": []}
    tabs._derive_talent_tabs(retail)
    assert retail["tabs"] == []                                 # Retail : pas d'arbre, la liste reste


def test_character_described_from_the_addon_export() -> None:
    from aetherwow3d.snapshot import describe
    equipment = {5: {"id": 100}, 17: {"id": 101}, 2: {"id": 102}, 1: {"id": 103}}
    desc = describe(GAME, "NightElf", 3, equipment)
    assert desc["kind"] == "character" and desc["race"] == 4 and desc["gender"] == 1
    assert sorted(desc["items"]) == [[1, 902], [20, 900], [22, 901]]   # robe, bouclier, apparence de base ; cou omis
    assert describe(GAME, "Pandaren", 2, [{"slot": 5, "id": 100}])["race"] == 24
    try:
        describe(GAME, "Skyborne", 3, {})
    except ValueError as exc:
        assert "Skyborne" in str(exc)
    else:
        raise AssertionError("race inconnue acceptée")


def test_icon_cache_uses_game_tables_before_the_network(tmp_path, monkeypatch) -> None:
    import features
    import wowhead
    cache = wowhead.IconCache(cache_dir=str(tmp_path / "icons"), names_file=str(tmp_path / "n.json"), enabled=False,
                              display_names_file=str(tmp_path / "d.json"))
    seen = []
    cache.local_ids = local_ids()
    monkeypatch.setattr(features, "current_folder", lambda: "_classic_era_")

    def from_game(fid):
        seen.append(fid)
        return True
    monkeypatch.setattr(cache, "_from_game", from_game)
    monkeypatch.setattr(cache, "_http_get", lambda url: (_ for _ in ()).throw(AssertionError("réseau")))
    cache._download("item", 100)
    cache._download("spell", 16689)
    assert seen == [5001, 7001]
    assert cache._names["100"] == "jeu_5001" and cache._names["spell:16689"] == "jeu_7001"
    assert cache.local_ready()


def test_character_3d_outside_retail_uses_the_export(monkeypatch) -> None:
    import types

    import features
    import ui
    monkeypatch.setattr(features, "current_folder", lambda: "_classic_era_")
    import aetherwow3d.view as view
    monkeypatch.setattr(view, "community_data_ready", lambda cache_dir: True)
    engine = types.SimpleNamespace(cache_dir="", assets=lambda folder: GAME)
    host = types.SimpleNamespace(media=None, engine3d=engine)
    c = types.SimpleNamespace(name="Dreädy", realm="Wild Growth", race_file="NightElf", sex=3,
                              equipment={5: {"id": 100}})
    desc = ui.UI.character_3d(host, c)
    assert desc["race"] == 4 and desc["items"] == [[20, 900]]


# ------------------------------------------------------------------------------------- lot du 06/12 (retours en jeu)

def test_cache_writes_survive_concurrent_threads(tmp_path) -> None:
    """« [WinError 32] … fichier utilisé » : deux fils écrivaient le même fichier temporaire."""
    import threading

    from atomic_io import write_atomic
    target = tmp_path / "cache.json"
    errors = []

    def work(n):
        try:
            for _ in range(30):
                write_atomic(str(target), f'{{"fil": {n}}}')
        except Exception as exc:                               # noqa: BLE001
            errors.append(exc)
    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and target.read_text().startswith('{"fil"')
    assert not list(tmp_path.glob("*.tmp"))


def _wdb_record(npc, name, displays):
    import struct
    body = b"\x00" * 15 + name.encode() + b"\x00" * 30
    body += struct.pack("<If", len(displays), float(sum(p for _d, p in displays)))
    for display, prob in displays:
        body += struct.pack("<Iff", display, 1.0, prob)
    body += struct.pack("<ff", 1.2, 1.0) + b"\x00" * 8
    return struct.pack("<II", npc, len(body)) + body


def test_creature_model_read_from_the_game_cache(tmp_path) -> None:
    import struct

    from aetherwow3d.creature_cache import CreatureCache
    folder = tmp_path / "_classic_era_" / "Cache" / "WDB" / "frFR"
    folder.mkdir(parents=True)
    data = b"BOMW" + struct.pack("<I", 1) + b"RFrf" + struct.pack("<III", 0, 4, 0)
    data += _wdb_record(1432, "Renato", [(5074, 1.0)]) + _wdb_record(99, "Deux", [(10, 0.2), (11, 0.8)])
    (folder / "creaturecache.wdb").write_bytes(data)
    cache = CreatureCache(str(tmp_path), str(tmp_path / "vus.json"))
    assert cache.display_id("_classic_era_", 1432) == 5074
    assert cache.display_id("_classic_era_", 99) == 11              # le plus probable
    (folder / "creaturecache.wdb").unlink()                         # le jeu a vidé son cache : on s'en souvient
    assert CreatureCache(str(tmp_path), str(tmp_path / "vus.json")).display_id("_classic_era_", 1432) == 5074


def test_bestiary_is_per_character(tmp_path) -> None:
    from bestiary import Bestiary
    store = Bestiary(str(tmp_path / "b.json"), None)
    store.set_owner("_classic_era_", "Wild Growth", "Dreädy")
    store.entry(1125, "Sanglier")["kills"] = 3
    store.set_owner("_retail_", "Ner'zhul", "Sakuranïchan")
    assert store.entries() == []
    store.set_owner("_classic_era_", "Wild Growth", "Dreädy")
    assert [e["kills"] for e in store.entries()] == [3]


def test_switch_buttons_and_spec_from_trees() -> None:
    import ui
    from character import Character
    assert ui.UI.switch_state("Hermes parle : oui") is True
    assert ui.UI.switch_state("Vue 3D : désactivée") is False
    assert ui.UI.switch_state("Overlay On") is True and ui.UI.switch_state("Overlay Off") is False
    assert ui.UI.switch_state("Actualiser") is None
    c = Character()
    c.class_name, c.spec, c.level = "Druidesse", "Equilibre", 60
    c.spec_from_trees({"nodes": [{"tab": 1, "tree": "Equilibre", "rank": 14},
                                 {"tab": 2, "tree": "Combat farouche", "rank": 32}]})
    assert c.subtitle == "Druidesse Combat farouche  ·  niveau 60"


def test_battle_pet_link_uses_the_slash_form() -> None:
    from wowhead import battle_pet_url
    assert battle_pet_url(2379).endswith("/battle-pet/2379")
