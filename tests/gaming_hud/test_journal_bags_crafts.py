"""Journal sur parchemin, sacs par emplacement, recettes apprises / non apprises, source des montures, textures."""
import os


def test_inventory_reads_each_bag_by_slot() -> None:
    from inventory import Inventory
    inv = Inventory()
    changed = inv.load_from_dict({
        "capacity": 20, "used": 2, "items": [{"id": 6948, "name": "Pierre de foyer", "count": 1}],
        "bags": {1: {"bag": 0, "id": 0, "slots": 16, "free": 15, "contents": {3: {"id": 6948, "count": 1}}},
                 2: {"bag": 1, "id": 4500, "slots": 4, "free": 3,
                     "contents": [{"id": 2589, "count": 12, "quality": 1, "name": "Étoffe de lin"}]}},
    })
    assert changed
    assert [b["bag"] for b in inv.bags] == [0, 1]
    assert inv.bags[0]["contents"] == {3: {"id": 6948, "count": 1, "quality": 0, "name": ""}}
    assert inv.bags[1]["contents"][1]["count"] == 12            # liste Lua : emplacement 1
    assert inv.load_from_dict({"items": [], "bags": []}) and inv.bags == []


def test_quest_keeps_its_text_and_reward_ids() -> None:
    from quests import QuestTracker
    q = QuestTracker()
    q.load_from_dict({"list": [{"id": 1, "title": "Le loup", "status": "incomplete", "text": "Il rôde.",
                                "rewards": [{"name": "Bottes", "id": 2385, "icon": 132539, "choice": True}]}]})
    quest = q.get_quest_by_id(1)
    assert quest["text"] == "Il rôde."
    assert quest["rewards"][0] == {"name": "Bottes", "count": 1, "quality": 1, "id": 2385, "icon": 132539,
                                   "choice": True}


def test_unlearned_recipes_are_listed_but_never_craftable() -> None:
    from craft import CraftSystem
    from inventory import Inventory
    craft = CraftSystem()
    craft.load_professions([{"name": "Ingénierie", "level": 10, "max": 75}])
    craft.load_game_recipes({"Ingénierie": {"list": [
        {"id": 1, "name": "Poudre", "learned": True, "cat": "Matériaux", "mats": [{"ids": [2835], "quantity": 1}]},
        {"id": 2, "name": "Bombe", "learned": False, "cat": "Explosifs", "mats": [{"ids": [2835], "quantity": 1}]},
    ]}})
    recipes = craft.recipes_for("Ingénierie")
    assert {r["name"]: (r["learned"], r["category"]) for r in recipes} == {"Poudre": (True, "Matériaux"),
                                                                          "Bombe": (False, "Explosifs")}
    inv = Inventory()
    inv.load_from_dict({"items": [{"id": 2835, "name": "Pierre brute", "count": 5}]})
    assert [r["name"] for r, _n in craft.craftable_recipes(inv)] == ["Poudre"]


def test_mount_source_lines_read_like_the_game() -> None:
    import tabs_collections
    raw = ("|cFFFFD200Vendeur : |rVeron Distillambre|n|cFFFFD200Région : |rDun Morogh|n"
           "|cFFFFD200Coût : |r1|TINTERFACE\\MONEYFRAME\\UI-GOLDICON.BLP:0|t")
    lines = [text for text, _c, _t in tabs_collections._source_lines(raw)]
    assert lines[0] == "Vendeur : Veron Distillambre"
    assert lines[1] == "Région : Dun Morogh"
    assert lines[2].startswith("Coût : 1")
    assert tabs_collections._source_lines("") == []


def test_routine_goals_fill_the_prompt() -> None:
    import routine
    assert {"XP", "Quêtes", "Donjon", "Raid", "JcJ"} <= set(routine.GOALS)


def test_generated_textures_are_credited_and_small() -> None:
    import paper
    names = ("parchemin", "carnet", "cuir", "coton", "laine", "pierre")
    for name in names:
        path = os.path.join(paper.TEXTURE_DIR, name + ".jpg")
        assert os.path.isfile(path) and os.path.getsize(path) < 400_000
    readme = open(os.path.join(paper.TEXTURE_DIR, "LISEZMOI.md"), encoding="utf-8").read()
    assert all(name + ".jpg" in readme for name in names)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert "seamless-tiling" in open(os.path.join(root, "THIRD_PARTY.md"), encoding="utf-8").read()


def test_paper_textures_fall_back_without_files(monkeypatch, tmp_path) -> None:
    import paper
    import pygame
    monkeypatch.setattr(paper, "TEXTURE_DIR", str(tmp_path))
    paper._CACHE.clear()
    try:
        for surf in (paper.lining("laine", 40, 30), paper.stone(40, 30), paper.notebook(60, 80),
                     paper.parchment(50, 50)):
            assert isinstance(surf, pygame.Surface)
    finally:
        paper._CACHE.clear()


def test_switching_character_drops_the_previous_bank() -> None:
    from gamedata import GameData
    d = GameData()
    bank = {"updated": 5, "money": 0, "tabs": [{"name": "Banque", "items": [{"id": 1, "count": 1}]}]}
    d.load({"character": {"name": "Dreådy", "realm": "Wild Growth"}, "characterBank": bank})
    assert d.characterBank["tabs"]
    d.load({"character": {"name": "Dreådy", "realm": "Wild Growth"}, "characterBank": {}})
    assert d.characterBank["tabs"]                        # même personnage : la banque mémorisée reste
    d.load({"character": {"name": "Inoue", "realm": ""}, "characterBank": {}})
    assert d.characterBank["tabs"] == []                  # autre personnage : plus celle de Dreådy


def test_forever_has_no_warband() -> None:
    import features
    features.set_current("_forever_")
    try:
        assert not features.has("warband")
        assert features.tab_title("Collections du bataillon") == "Collection"
    finally:
        features.set_current("")


def test_casc_reopens_after_a_game_update(monkeypatch) -> None:
    import casc_local
    c = casc_local.LocalCasc("nulle-part", "wow_classic")
    c._ready, c._opened_as = True, ("ancien build", ())
    opened, calls = [], []
    monkeypatch.setattr(c, "_signature", lambda: ("nouveau build", ()))
    monkeypatch.setattr(c, "_open", lambda: None if c._ready else (opened.append(1), setattr(c, "_ready", True)))

    def fake_get(fid, _enc):
        calls.append(fid)
        if len(calls) == 1:
            raise casc_local.CascError("fichier absent du disque (pas encore téléchargé par le jeu ?)")
        return b"ok"
    monkeypatch.setattr(c, "_get", fake_get)
    assert c.get(42) == b"ok"                 # index relu une fois, puis le fichier est trouvé
    assert opened == [1] and calls == [42, 42]


def test_creature_model_without_meeting_it(monkeypatch) -> None:
    import types

    import features
    import ui as uimod

    class Table:
        def __init__(self, rows):
            self.rows = rows

        def row(self, rid):
            return self.rows.get(int(rid))

    tables = {"_classic_": {"Creature": Table({61071: {"DisplayID": [6297, 0, 0, 0]}}),
                            "CreatureDisplayInfo": Table({6297: {}})},
              "_retail_": {"Creature": Table({}), "CreatureDisplayInfo": Table({6297: {}, 500: {}})}}
    engine = types.SimpleNamespace(assets=lambda f: types.SimpleNamespace(table=lambda n: tables[f][n]))
    u = types.SimpleNamespace(engine3d=engine, media=None, _creature_cache=lambda: None, _bnet_ready=lambda: False)
    for name in ("_creature_table_display", "_display_folder", "creature_3d"):
        setattr(u, name, types.MethodType(getattr(uimod.UI, name), u))
    monkeypatch.setattr(features, "current_folder", lambda: "_classic_")
    assert u.creature_3d(61071, "Petite grenouille")["id"] == 6297     # table « Creature », jamais croisée
    model = u.creature_3d(30, "Araignée", display=500)                  # noté par l'addon, absent de MoP
    assert model["id"] == 500 and model["folder"] == "_retail_"
