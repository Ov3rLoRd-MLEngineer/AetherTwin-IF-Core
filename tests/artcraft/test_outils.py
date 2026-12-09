"""Outils externes de la machine : détection, ouverture, plan de redéploiement — sans réseau ni vrai programme."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from modules.artcraft import outils as O


def make_tools(tmp_path: Path, folders=None, which=None, launched=None):
    calls = launched if launched is not None else []

    def popen(cmd, **kw):
        calls.append((cmd, kw.get("cwd")))

    def run(cmd, **kw):
        class R:
            stdout = f"{Path(cmd[0]).stem} version 1.2.3\n"
            stderr = ""
        return R()

    return O.Tools(tmp_path / "data", folders or {}, which=which or (lambda name: None), run=run, popen=popen,
                   env={"LOCALAPPDATA": str(tmp_path / "local")})


def test_catalog_lists_every_family_and_finds_declared_folders(tmp_path: Path) -> None:
    llama = tmp_path / "llama.cpp" / "b100"
    llama.mkdir(parents=True)
    (llama / "llama-server.exe").write_bytes(b"")
    n8n = tmp_path / "n8n"
    (n8n / "node_modules" / "n8n").mkdir(parents=True)
    (n8n / "node_modules" / "n8n" / "package.json").write_text('{"version": "2.50.8"}', encoding="utf-8")
    (n8n / "lancer_n8n.bat").write_text("@echo off\n", encoding="utf-8")
    tools = make_tools(tmp_path, {"llamacpp": str(tmp_path / "llama.cpp"), "n8n": str(n8n)})
    cat = {t["tool"]: t for t in tools.catalog()}
    assert {t["family"] for t in cat.values()} == set(O.FAMILIES)
    assert cat["llamacpp"]["installed"] and cat["llamacpp"]["exe"].endswith("llama-server.exe")
    assert cat["n8n"]["installed"] and cat["n8n"]["version"] == "2.50.8" and cat["n8n"]["npm"] == "npm install n8n"
    assert not cat["obs"]["installed"] and cat["obs"]["page"].startswith("https://")
    # chaque outil a une page officielle en https (sauf le lanceur du Hub, interne)
    assert all(t["page"].startswith("https://") for k, t in cat.items() if k != "claude_local")


def test_path_and_store_detection_and_version_in_background(tmp_path: Path) -> None:
    exe = tmp_path / "bin" / "ollama.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    (tmp_path / "local" / "Packages" / "Claude_abc").mkdir(parents=True)
    tools = make_tools(tmp_path, which=lambda name: str(exe) if name == "ollama" else None)
    cat = {t["tool"]: t for t in tools.catalog()}
    assert cat["ollama"]["installed"] and cat["claude_app"]["installed"] and not cat["claude_app"]["can_open"]
    for thread in list(__import__("threading").enumerate()):
        if thread.name.startswith("Thread") and thread.daemon:
            thread.join(timeout=2)
    assert "1.2.3" in {t["tool"]: t for t in tools.catalog()}["ollama"]["version"]


def test_open_uses_the_right_way_for_each_tool(tmp_path: Path) -> None:
    calls: list = []
    obs = tmp_path / "obs" / "bin" / "64bit"
    obs.mkdir(parents=True)
    (obs / "obs64.exe").write_bytes(b"")
    n8n = tmp_path / "n8n"
    n8n.mkdir()
    (n8n / "lancer_n8n.bat").write_text("@echo off\n", encoding="utf-8")
    claude = tmp_path / "npm" / "claude.cmd"
    claude.parent.mkdir()
    claude.write_bytes(b"")
    tools = make_tools(tmp_path, {"obs": str(tmp_path / "obs"), "n8n": str(n8n)},
                       which=lambda name: str(claude) if name == "claude" else None, launched=calls)
    assert tools.open("obs")["exe"].endswith("obs64.exe") and calls[-1][1] == str(obs)   # OBS veut son dossier
    tools.open("n8n")
    assert calls[-1][0][:2] == ["cmd.exe", "/k"] and calls[-1][1] == str(n8n)
    assert tools.open("claude_local") == {"tool": "claude_local", "hub": "developpement"}
    with pytest.raises(ValueError, match="pas installé"):
        tools.open("battlenet")
    with pytest.raises(ValueError, match="inconnu"):
        tools.open("rien")


def test_redeploy_plan_lists_tools_versions_and_ollama_models(tmp_path: Path) -> None:
    n8n = tmp_path / "n8n"
    (n8n / "node_modules" / "n8n").mkdir(parents=True)
    (n8n / "node_modules" / "n8n" / "package.json").write_text('{"version": "2.50.8"}', encoding="utf-8")
    tools = make_tools(tmp_path, {"n8n": str(n8n)})
    plan = tools.plan([{"name": "PhotoCraft", "installed": True, "version": "v0.23.1"}],
                      models=["qwen3-coder:30b-a3b-q4_K_M", "qwen4:35b-a3b-64k"])
    text = plan["text"]
    assert text.index("## Socle de développement") < text.index("## IA locale") < text.index("## Jeu")
    assert "| n8n | installé | 2.50.8 |" in text and "`npm install n8n`" in text
    assert "PhotoCraft : installé — v0.23.1" in text
    assert "`ollama pull qwen3-coder:30b-a3b-q4_K_M`" in text and "qwen4:35b-a3b-64k (variante créée ici" in text
    saved = json.loads((tmp_path / "data" / "redeploiement.json").read_text(encoding="utf-8"))
    assert saved["modeles_ollama"][1] == "qwen4:35b-a3b-64k" and Path(plan["path"]).is_file()
