"""Réponses vérifiées : comptes exacts, recherche citée, API Python réelles, garde-fous de chemin."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from modules.verif import agent
from modules.verif.mcp_server import SERVER


def test_count_is_exact() -> None:
    text = "L'été, l'éclair.\nDeux lignes : 12 mots ?"
    out = agent.count(text, needle="l'", ignore_case=True)
    assert out["lines"] == 2 and out["digits"] == 2 and out["occurrences"] == 2
    assert out["words"] == 6 and out["characters"] == len(text) == 40
    assert agent.count("strawberry", needle="r")["occurrences"] == 3


def test_grep_counts_and_cites(tmp_path: Path) -> None:
    (tmp_path / "a.lua").write_text("local x = 1\nprint(x) -- x\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_text("X majuscule\n", encoding="utf-8")
    (tmp_path / "bin.dat").write_bytes(b"x\0x")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "c.txt").write_text("x x x", encoding="utf-8")
    out = agent.grep("x", allowed=[tmp_path])
    assert out["occurrences"] == 3 and out["files_with_match"] == 1 and out["files_scanned"] == 2
    assert out["hits"][0] == {"file": "a.lua", "line": 1, "count": 1, "text": "local x = 1"}
    assert agent.grep("x", ignore_case=True, glob="*.txt", allowed=[tmp_path])["hits"][0]["file"] == str(
        Path("sub/b.txt")
    )
    assert agent.grep(r"print\(\w\)", regex=True, allowed=[tmp_path])["occurrences"] == 1
    with pytest.raises(PermissionError):
        agent.grep("x", path=str(tmp_path.parent), allowed=[tmp_path])
    with pytest.raises(PermissionError):
        agent.grep("x", path="../", allowed=[tmp_path])


def test_python_api_tells_what_really_exists() -> None:
    real = agent.python_api("json.dumps")
    assert real["exists"] and real["kind"] == "function" and "indent" in real["signature"]
    assert real["version"] == "bibliothèque standard"
    fake = agent.python_api("json.dumpz")
    assert fake["exists"] is False and fake["missing"] == "dumpz" and "dumps" in fake["similar"]
    assert agent.python_api("module_qui_n_existe_pas")["exists"] is False
    assert "loads" in agent.python_api("json")["members"]
    with pytest.raises(ValueError):
        agent.python_api("os; import sys")


def test_tools_never_raise_and_mcp_listing() -> None:
    assert agent.call_tool("verif_python_api", {"name": "__import__('os')"})["ok"] is False
    assert agent.call_tool("verif_lua_api", {"query": "x", "game": "../../Windows"})["ok"] is False
    assert agent.call_tool("verif_edge_values", {"kind": "lua"})["values"]["lua"][0] == "nil"
    assert agent.call_tool("nope", {}) == {"ok": False, "error": "outil inconnu : nope"}
    out = io.StringIO()
    SERVER.serve(io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"), out)
    names = [t["name"] for t in json.loads(out.getvalue())["result"]["tools"]]
    assert names == [
        "verif_grep",
        "verif_count",
        "verif_python_api",
        "verif_lua_api",
        "verif_edge_values",
        "verif_game_ref",
        "verif_lexicon",
        "verif_rotation",
    ]


def test_game_tools_reference_lexicon_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    import simc_data

    class FakeRef:
        version, flavor = "12.1.7.71319", "retail"

        def search(self, kind, query, limit):
            return {"found": 1, "results": [{"kind": kind, "id": 133, "fr": "Boule de feu", "en": "Fireball"}]}

        def translate(self, term, limit):
            return {"found": 1, "kinds": {"spell": {"results": [{"fr": "Orbe gelé", "en": "Frozen Orb"}]}}}

        def names(self, kind):
            return {84714: "Orbe gelé"}

    monkeypatch.setattr(agent, "_game_path", lambda game="": "F:/jeu/_retail_")
    monkeypatch.setattr(agent, "_reference", lambda game="": FakeRef())
    monkeypatch.setattr(
        simc_data,
        "rotation",
        lambda cls, spec: {
            "file": f"{cls.lower()}_{spec}.simc",
            "lists": {"default": [{"action": "frozen_orb", "options": {}, "condition": "", "comment": ""}], "aoe": []},
            "source": {"url": "https://raw.githubusercontent.com/simulationcraft/simc/x"},
        },
    )
    monkeypatch.setattr(simc_data, "english_names", lambda kind: ("12.1.7.71319", {84714: "Frozen Orb"}, {}))
    names = [t["function"]["name"] for t in agent.TOOL_SPECS]
    assert {"verif_game_ref", "verif_lexicon", "verif_rotation"} <= set(names)
    ref = agent.call_tool("verif_game_ref", {"kind": "spell", "query": "boule de feu"})
    assert ref["ok"] and ref["game"] == "12.1.7.71319" and ref["results"][0]["en"] == "Fireball"
    assert agent.call_tool("verif_lexicon", {"term": "Frozen Orb"})["found"] == 1
    rot = agent.call_tool("verif_rotation", {"class": "Mage", "spec": "Givre"})
    assert rot["ok"] and rot["file"] == "mage_frost.simc" and rot["order"] == ["default", "aoe"]
    assert rot["lists"]["default"][0]["spell"] == {"id": 84714, "en": "Frozen Orb", "fr": "Orbe gelé"}
    assert "GPL-3.0" in rot["source"] and "talents" in rot["note"]
    one = agent.call_tool("verif_rotation", {"class": "mage", "spec": "frost", "list": "aoe"})
    assert list(one["lists"]) == ["aoe"]
    bad = agent.call_tool("verif_rotation", {"class": "mage", "spec": "frost", "list": "rien"})
    assert not bad["ok"] and "liste inconnue" in bad["error"]
    assert not agent.call_tool("verif_rotation", {"class": "barde", "spec": "x"})["ok"]
