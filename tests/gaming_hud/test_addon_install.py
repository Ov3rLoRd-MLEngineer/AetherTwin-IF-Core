"""Installation des addons : copie des seuls fichiers changés, rien de supprimé, dossiers du joueur intacts."""
from __future__ import annotations

from pathlib import Path

import addon_install


def _game(tmp_path: Path) -> tuple[Path, list[str]]:
    """Faux dossier « World of Warcraft » avec deux versions du jeu."""
    wow = tmp_path / "World of Warcraft"
    for version in ("_retail_", "_classic_era_"):
        (wow / version / "Interface" / "AddOns").mkdir(parents=True)
    return wow, addon_install.addon_roots(str(wow / "_retail_"))


def test_install_copies_every_addon_into_every_version(tmp_path: Path) -> None:
    wow, roots = _game(tmp_path)
    assert len(roots) == 2
    steps = addon_install.install(roots)
    assert {(Path(s["root"]).parent.parent.name, s["addon"]) for s in steps} == {
        (v, a) for v in ("_retail_", "_classic_era_") for a in addon_install.ADDONS
    }
    assert not any(s["errors"] for s in steps)
    for version in ("_retail_", "_classic_era_"):
        addons = wow / version / "Interface" / "AddOns"
        src = Path(addon_install.SOURCE_DIR)
        assert (addons / "HermesAssistant" / "Locale.lua").read_bytes() == (
            src / "HermesAssistant" / "Locale.lua"
        ).read_bytes()
        assert (addons / "Orihime" / "Orihime.toc").is_file() and (addons / "AetherQuest" / "UI.lua").is_file()
    again = addon_install.install(roots)
    assert all(not s["copy"] and not s["written"] for s in again)
    assert all("déjà à jour" in line for line in addon_install.summary(again))


def test_install_never_deletes_nor_touches_player_folders(tmp_path: Path) -> None:
    wow, roots = _game(tmp_path)
    addons = wow / "_retail_" / "Interface" / "AddOns"
    mine = addons / "HermesAssistant" / "MonFichier.lua"
    mine.parent.mkdir()
    mine.write_text("-- à moi", encoding="utf-8")
    old = addons / "HermesAssistant" / "Chat.lua"
    old.write_text("-- ancienne version", encoding="utf-8")
    data = addons / "AetherQuest_Data" / "classic.lua"
    data.parent.mkdir()
    data.write_text("-- généré chez le joueur", encoding="utf-8")
    steps = addon_install.install(roots, addons=addon_install.ADDONS + ("AetherQuest_Data",))
    hermes = next(s for s in steps if s["addon"] == "HermesAssistant" and s["root"] == str(addons))
    assert "Chat.lua" in hermes["written"] and hermes["extra"] == ["MonFichier.lua"]
    assert mine.read_text(encoding="utf-8") == "-- à moi"
    assert data.read_text(encoding="utf-8") == "-- généré chez le joueur"
    assert not any(s["addon"] == "AetherQuest_Data" for s in steps)
    assert old.read_bytes() == (Path(addon_install.SOURCE_DIR) / "HermesAssistant" / "Chat.lua").read_bytes()


def test_dry_run_writes_nothing_and_cli_reports(tmp_path: Path, capsys) -> None:
    wow, roots = _game(tmp_path)
    steps = addon_install.install(roots, dry_run=True)
    assert all(s["copy"] and not s["written"] for s in steps)
    assert not any((Path(r) / "HermesAssistant").exists() for r in roots)
    assert addon_install.main(["--wow", str(wow / "_retail_"), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "_classic_era_ · Orihime (absent → " in out and "à copier" in out
    assert addon_install.main(["--wow", str(tmp_path / "nulle part")]) == 1


def test_install_button_on_the_game_page(app, tmp_path: Path, monkeypatch) -> None:
    import os
    import time

    import pygame

    from config import WoWConfig

    wow, roots = _game(tmp_path)
    monkeypatch.setattr(WoWConfig, "WOW_PATH", str(wow / "_retail_"))
    app.open_settings("game")
    app.draw(app.test_ctx)
    app._game_install_addons()
    job = app.modal["addons_job"]
    deadline = time.time() + 30
    while not job["done"] and time.time() < deadline:
        time.sleep(0.05)
    text, ok = job["result"]
    assert ok and "copié(s) dans 2 version(s)" in text, text
    assert (wow / "_classic_era_" / "Interface" / "AddOns" / "HermesAssistant" / "Locale.lua").is_file()
    app.screen.cut.clear()
    app.draw(app.test_ctx)
    assert app.screen.cut == []
    if os.environ.get("AETHERTWIN_SHOTS"):
        pygame.image.save(app.screen, str(Path(os.environ["AETHERTWIN_SHOTS"]) / "settings_game_addons.png"))
