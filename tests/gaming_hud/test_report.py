"""Signaler un problème : brouillon sans rien de personnel, modèles d'Issues GitHub valides."""

from __future__ import annotations

from pathlib import Path

import addon_install
import report
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _game(tmp_path: Path) -> list[str]:
    wow = tmp_path / "Joueur Secret" / "World of Warcraft"
    for version in ("_retail_", "_classic_era_"):
        (wow / version / "Interface" / "AddOns").mkdir(parents=True)
    (wow / ".build.info").write_text(
        "Branch!STRING:0|Active!DEC:1|Version!STRING:0|Product!STRING:0\n"
        "eu|1|12.1.5.70961|wow\neu|1|1.15.8.65000|wow_classic_era\n",
        encoding="utf-8",
    )
    hermes = wow / "_retail_" / "Interface" / "AddOns" / "HermesAssistant"
    hermes.mkdir()
    (hermes / "HermesAssistant.toc").write_text("## Title: x\n## Version: 2.0.0\n", encoding="utf-8")
    return addon_install.addon_roots(str(wow / "_retail_"))


def test_draft_lists_versions_without_paths(tmp_path: Path) -> None:
    text = report.draft(_game(tmp_path), "en")
    assert text.startswith("WoW Assistant " + report.app_version())
    assert "- Retail 12.1.5.70961 : HermesAssistant 2.0.0, AetherQuest absent, Orihime absent" in text
    assert "- Classic Era 1.15.8.65000 : HermesAssistant absent" in text
    assert "langue : en" in text
    assert "Joueur Secret" not in text and str(tmp_path) not in text and ":\\" not in text


def test_draft_without_game_folder() -> None:
    assert "aucune (dossier du jeu non choisi)" in report.draft([])


def test_issue_templates_are_valid_forms() -> None:
    folder = ROOT / ".github" / "ISSUE_TEMPLATE"
    config = yaml.safe_load((folder / "config.yml").read_text(encoding="utf-8"))
    assert config["blank_issues_enabled"] is False
    forms = sorted(p.name for p in folder.glob("*.yml") if p.name != "config.yml")
    assert forms == ["bogue.yml", "donnees-quetes.yml", "idee.yml"]
    for name in forms:
        form = yaml.safe_load((folder / name).read_text(encoding="utf-8"))
        assert form["name"] and form["description"] and form["body"]
        ids = [b["id"] for b in form["body"] if b["type"] != "markdown"]
        assert len(ids) == len(set(ids))
    quests = (folder / "donnees-quetes.yml").read_text(encoding="utf-8")
    assert "Apache-2.0" in quests and "required: true" in quests


def test_report_button_copies_the_draft(app, tmp_path: Path, monkeypatch) -> None:
    import os

    import clipboard
    import pygame

    from config import WoWConfig

    roots = _game(tmp_path)
    copied, opened = [], []
    monkeypatch.setattr(WoWConfig, "WOW_PATH", str(Path(roots[0]).parent.parent))
    monkeypatch.setattr(clipboard, "set_text", copied.append)
    monkeypatch.setattr("webbrowser.open", opened.append)
    app.open_settings("game")
    app.draw(app.test_ctx)
    app._report_problem()
    assert opened == [report.ISSUES_URL]
    assert copied and "Retail 12.1.5.70961" in copied[0] and "Joueur Secret" not in copied[0]
    assert app.modal["report_msg"][1] is True
    app.screen.cut.clear()
    app.draw(app.test_ctx)
    assert app.screen.cut == []
    if os.environ.get("AETHERTWIN_SHOTS"):
        pygame.image.save(app.screen, str(Path(os.environ["AETHERTWIN_SHOTS"]) / "settings_game_report.png"))
