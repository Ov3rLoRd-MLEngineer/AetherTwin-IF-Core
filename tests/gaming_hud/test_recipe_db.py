"""Recettes des métiers lues dans les tables du jeu (versions Classic) et fusion avec celles lues en jeu."""


class _Table:
    def __init__(self, rows):
        self._rows = rows

    def ids(self):
        return list(self._rows)

    def row(self, rid):
        return self._rows.get(rid)

    def rows(self):
        return list(self._rows.values())


class _Assets:
    """Tables minimales : Couture (197) avec une recette qui crée un objet, une sans composant (rang du métier),
    un doublon de nom et une recette d'une autre phase (au-delà du niveau maximal de Classic Era)."""

    def __init__(self):
        self.tables = {
            "SkillLine": _Table({197: {"DisplayName_lang": "Couture", "CategoryID": 11},
                                 208: {"DisplayName_lang": "Familier - loup", "CategoryID": 7}}),
            "SkillLineAbility": _Table({
                1: {"SkillLine": 197, "Spell": 3908, "MinSkillLineRank": 1, "TrivialSkillLineRankLow": 0},
                2: {"SkillLine": 197, "Spell": 2387, "MinSkillLineRank": 1, "TrivialSkillLineRankLow": 85},
                3: {"SkillLine": 197, "Spell": 2386, "MinSkillLineRank": 1, "TrivialSkillLineRankLow": 90},
                4: {"SkillLine": 197, "Spell": 9999, "MinSkillLineRank": 1, "TrivialSkillLineRankLow": 315},
                5: {"SkillLine": 197, "Spell": 7623, "MinSkillLineRank": 1, "TrivialSkillLineRankLow": 0},
            }),
            "SpellName": _Table({3908: {"Name_lang": "Couture"}, 2387: {"Name_lang": "Cape en lin"},
                                 2386: {"Name_lang": "Cape en lin"}, 9999: {"Name_lang": "Écharpe d'une saison"},
                                 7623: {"Name_lang": "Rouleau d'étoffe de lin"}}),
            "SpellReagents": _Table({
                1: {"SpellID": 2387, "Reagent": [2996, 2320, 0], "ReagentCount": [3, 1, 0]},
                2: {"SpellID": 2386, "Reagent": [2996, 0], "ReagentCount": [3, 0]},
                3: {"SpellID": 9999, "Reagent": [1, 0], "ReagentCount": [1, 0]},
                4: {"SpellID": 7623, "Reagent": [2589, 0], "ReagentCount": [2, 0]},
            }),
            "SpellEffect": _Table({1: {"SpellID": 2387, "Effect": 24, "EffectItemType": 2570, "EffectBasePoints": 0},
                                   2: {"SpellID": 7623, "Effect": 24, "EffectItemType": 2996,
                                       "EffectBasePoints": 1}}),
            "SpellMisc": _Table({1: {"SpellID": 2387, "SpellIconFileDataID": 136249}}),
        }

    def table(self, name):
        return self.tables[name]

    def rows_by(self, table, column):
        groups = {}
        for row in self.tables[table].rows():
            groups.setdefault(row.get(column), []).append(row)
        return groups


def test_profession_recipes_from_game_tables() -> None:
    import recipe_db
    recipes = recipe_db.profession_recipes(_Assets(), "Couture", "_classic_era_")
    assert [r["name"] for r in recipes] == ["Rouleau d'étoffe de lin", "Cape en lin"]
    roll, cape = recipes
    assert roll["category"] == "001 · Apprenti" and roll["out"] == 2996 and roll["outQty"] == 1
    assert cape["category"] == "075 · Compagnon" and cape["required_level"] == 85
    assert cape["materials"] == [{"item_id": 2996, "item_ids": [2996], "name": "", "quantity": 3},
                                 {"item_id": 2320, "item_ids": [2320], "name": "", "quantity": 1}]
    assert cape["icon"] == 0                       # objet fabriqué : son icône, comme en jeu
    assert all(r["learned"] is False and r["source"] == "db" for r in recipes)
    # sans niveau maximal (Forever) la recette d'une autre phase reste
    assert len(recipe_db.profession_recipes(_Assets(), "Couture", "_forever_")) == 3
    assert recipe_db.profession_recipes(_Assets(), "Alchimie") == []


def test_table_recipes_complete_the_learned_ones() -> None:
    import recipe_db
    from craft import CraftSystem
    craft = CraftSystem()
    craft.load_professions([{"name": "Couture", "level": 90, "max": 150}])
    craft.load_game_recipes({"Couture": {"list": [{"id": 7623, "name": "Rouleau d'étoffe de lin", "mats": []}]}})
    craft.set_db_recipes("_classic_era_", "Couture", recipe_db.profession_recipes(_Assets(), "Couture",
                                                                                   "_classic_era_"))
    recipes = craft.recipes_for("Couture")
    assert [(r["name"], r["learned"]) for r in recipes] == [("Rouleau d'étoffe de lin", True), ("Cape en lin", False)]
    assert recipes[0]["category"] == "001 · Apprenti"          # palier repris des tables pour la recette apprise
    craft.set_db_recipes("_classic_", "Couture", [])           # autre version : la liste précédente est oubliée
    assert [r["name"] for r in craft.recipes_for("Couture")] == ["Rouleau d'étoffe de lin"]


def test_profession_icons_are_game_files() -> None:
    import tabs
    assert tabs._profession_look("Calligraphie") == ("Calli", 237171)
    assert tabs._profession_look("Tailoring")[1] == 136249
