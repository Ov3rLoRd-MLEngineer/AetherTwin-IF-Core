"""Guide des donjons et raids des versions Classic, lu dans la table LFGDungeons du jeu."""


class _Table:
    def __init__(self, rows):
        self._rows = rows

    def ids(self):
        return list(self._rows)

    def row(self, rid):
        return self._rows.get(rid)


class _Assets:
    def __init__(self, rows):
        self.rows = rows

    def table(self, name):
        assert name == "LFGDungeons"
        return _Table(self.rows)


ERA = {
    1: {"Name_lang": "Cavernes des Lamentations", "MinLevel": 15, "MaxLevel": 28, "TypeID": 1},
    49: {"Name_lang": "Repaire de l'Aile noire", "MinLevel": 60, "MaxLevel": 60, "TypeID": 2},
    99: {"Name_lang": "Durotar", "MinLevel": 1, "MaxLevel": 14, "TypeID": 4},
}


def test_classic_era_dungeons_and_raids() -> None:
    import instance_db
    out = instance_db.version_instances(_Assets(ERA))
    assert [e["name"] for e in out["dungeons"]] == ["Cavernes des Lamentations"]      # les zones (TypeID 4) non
    assert out["raids"][0] == {"id": 49, "name": "Repaire de l'Aile noire", "min": 60, "max": 60,
                               "region": "Azeroth"}


def test_mop_keeps_one_entry_per_instance_and_skips_events() -> None:
    import instance_db
    rows = {
        159: {"Name_lang": "Naxxramas", "MinLevel": 80, "MaxLevel": 83, "TypeID": 2, "Subtype": 2,
              "ExpansionLevel": 2},
        227: {"Name_lang": "Naxxramas", "MinLevel": 80, "MaxLevel": 83, "TypeID": 2, "Subtype": 2,
              "ExpansionLevel": 2},
        286: {"Name_lang": "Le seigneur du Givre Ahune", "MinLevel": 89, "MaxLevel": 90, "TypeID": 1, "Subtype": 1,
              "Group_ID": 11},
        567: {"Name_lang": "La chute de Theramore", "MinLevel": 90, "MaxLevel": 90, "TypeID": 1, "Subtype": 3},
        260: {"Name_lang": "Donjon aléatoire héroïque", "MinLevel": 99, "MaxLevel": 99, "TypeID": 6},
    }
    out = instance_db.version_instances(_Assets(rows))
    assert out["dungeons"] == []
    assert [(e["name"], e["region"]) for e in out["raids"]] == [("Naxxramas", "Norfendre")]


def test_forever_takes_levels_from_classic_era() -> None:
    import instance_db
    forever = {1: {"Name_lang": "Cavernes des Lamentations", "TypeID": 0},
               49: {"Name_lang": "Repaire de l'Aile noire", "TypeID": 0}}
    out = instance_db.version_instances(_Assets(forever), fallback=_Assets(ERA))
    assert (out["dungeons"][0]["min"], out["dungeons"][0]["max"]) == (15, 28)
    assert out["raids"][0]["name"] == "Repaire de l'Aile noire"


def test_level_colors() -> None:
    import instance_db
    entry = {"min": 20, "max": 30}
    assert [instance_db.level_color(entry, lv) for lv in (10, 17, 25, 40)] == ["red", "orange", "green", "gray"]
    assert instance_db.level_color({"min": 0, "max": 0}, 25) == "light_gray"
