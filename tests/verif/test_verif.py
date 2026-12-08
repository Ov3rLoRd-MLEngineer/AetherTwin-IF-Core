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
    assert names == ["verif_grep", "verif_count", "verif_python_api", "verif_lua_api", "verif_edge_values"]
