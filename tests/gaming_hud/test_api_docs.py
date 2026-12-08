"""Documentation de l'API Lua lue dans le jeu installé : analyse, index, recherche, cache par version."""

from __future__ import annotations

import json
from pathlib import Path

import api_docs
import features

DOC = b"""local QuestLog =
{
\tName = "QuestLog",
\tType = "System",
\tNamespace = "C_QuestLog",

\tFunctions =
\t{
\t\t{
\t\t\tName = "GetQuestObjectives",
\t\t\tType = "Function",

\t\t\tArguments =
\t\t\t{
\t\t\t\t{ Name = "questID", Type = "number", Nilable = false },
\t\t\t\t{ Name = "withText", Type = "bool", Nilable = true, Default = false },
\t\t\t},

\t\t\tReturns =
\t\t\t{
\t\t\t\t{ Name = "objectives", Type = "table", InnerType = "QuestObjectiveInfo", Nilable = false },
\t\t\t},
\t\t},
\t},

\tEvents =
\t{
\t\t{
\t\t\tName = "QuestLogUpdate",
\t\t\tType = "Event",
\t\t\tLiteralName = "QUEST_LOG_UPDATE",
\t\t},
\t},

\tTables =
\t{
\t\t{ Name = "QuestObjectiveInfo", Type = "Structure",
\t\t  Fields = { { Name = "text", Type = "string", Nilable = false } } },
\t},
};

APIDocumentation:AddDocumentationTable(QuestLog);
"""


def test_parse_and_search() -> None:
    files = {
        "interface/addons/blizzard_apidocumentationgenerated/questlogdocumentation.lua": DOC,
        "interface/addons/blizzard_apidocumentationgenerated/broken.lua": b"local X = { Name = ",
        "interface/addons/blizzard_apidocumentationgenerated/missing.lua": None,
    }

    def read(path):
        if files[path] is None:
            raise KeyError(path)
        return files[path]

    index = api_docs.build_index(read, files)
    assert index["files"] == 1 and index["unreadable"] == 2
    hit = api_docs.search(index, "getquestobjectives")[0]
    assert (
        hit["kind"] == "function"
        and hit["signature"] == "C_QuestLog.GetQuestObjectives(questID, withText?) -> objectives"
    )
    assert hit["args"][1] == {"name": "withText", "type": "bool", "nilable": True, "default": False}
    assert hit["file"] == "questlogdocumentation.lua"
    assert api_docs.search(index, "QUEST_LOG_UPDATE", "events")[0]["name"] == "QUEST_LOG_UPDATE"
    assert api_docs.search(index, "QuestObjectiveInfo", "tables")[0]["fields"][0]["name"] == "text"
    assert api_docs.search(index, "GetQuestObjectiveInfoFantaisie") == []


def test_index_is_built_once_per_version(tmp_path: Path) -> None:
    game = tmp_path / "World of Warcraft" / "_retail_"
    game.mkdir(parents=True)
    (game.parent / ".build.info").write_text(
        "Branch!STRING:0|Active!DEC:1|Version!STRING:0|Product!STRING:0\neu|1|12.1.7.71319|wow\n", encoding="utf-8"
    )
    listfile = tmp_path / "community-listfile.csv"
    listfile.write_text(
        "77;interface/addons/blizzard_apidocumentationgenerated/questlogdocumentation.lua\n78;interface/other.lua\n",
        encoding="utf-8",
    )
    opened = []

    class FakeCasc:
        def __init__(self, root, product):
            opened.append((Path(root), product))

        def get(self, fid):
            assert fid == 77
            return DOC

    cache = tmp_path / "cache"
    index = api_docs.index_for(str(game), str(listfile), str(cache), FakeCasc)
    assert index["version"] == "12.1.7.71319" and index["functions"][0]["name"] == "C_QuestLog.GetQuestObjectives"
    assert opened == [(game.parent, "wow")]
    assert json.loads((cache / "wow_12.1.7.71319.json").read_text(encoding="utf-8"))["files"] == 1
    api_docs.index_for(str(game), str(listfile), str(cache), FakeCasc)
    assert len(opened) == 1  # deuxième fois : cache


def test_version_note_goes_first(tmp_path: Path) -> None:
    game = tmp_path / "World of Warcraft" / "_classic_era_"
    game.mkdir(parents=True)
    (game.parent / ".build.info").write_text(
        "Branch!STRING:0|Active!DEC:1|Version!STRING:0|Product!STRING:0\neu|1|1.15.8.65000|wow_classic_era\n",
        encoding="utf-8",
    )
    assert features.version_note(str(game)) == "Version du jeu : Classic Era 1.15.8.65000."
    assert (
        features.version_note(str(tmp_path / "rien" / "_retail_"))
        == "Version du jeu : Retail (numéro de version inconnu)."
    )
