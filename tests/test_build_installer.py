"""Installateur de WoW Assistant : contenu livré (sans données du joueur ni secrets), Python embarqué, script Inno."""
from __future__ import annotations

from pathlib import Path

from scripts import build_installer as bi


def test_payload_has_the_app_and_addons_but_never_player_data() -> None:
    files = bi.payload_map("HEAD")
    targets = set(files.values())
    assert {"app/main.py", "app/requirements.txt", "addon/HermesAssistant/Locale.lua",
            "addon/AetherQuest/AetherQuest.toc", "addon/Orihime/Orihime.toc", "LICENSE.txt",
            "THIRD_PARTY.md", "wowassistant.ico"} <= targets
    assert not any(t.startswith("addon/AetherQuest_Data") for t in targets)
    assert not any(Path(t).name in ("settings.json", "chat_history.json") or "__pycache__" in t for t in targets)
    assert all(t.startswith(("app/", "addon/")) or t in bi.EXTRA.values() for t in targets)
    assert bi.app_version("HEAD") == "2.0.0"


def test_payload_passes_the_secret_scan() -> None:
    _files, problems = bi.check("HEAD")
    assert [p for p in problems if "absent du commit" not in p] == []


def test_embedded_python_sees_site_packages_and_the_app(tmp_path: Path) -> None:
    (tmp_path / "python311._pth").write_text("python311.zip\n.\n\n#import site\n", encoding="utf-8")
    pth = bi.patch_pth(tmp_path)
    lines = pth.read_text(encoding="utf-8").splitlines()
    assert lines == ["python311.zip", ".", "Lib\\site-packages", "..\\app", "import site"]
    assert bi.patch_pth(tmp_path).read_text(encoding="utf-8").splitlines() == lines   # deux fois : pareil


def test_inno_script_installs_per_user_unsigned_and_asks_before_touching_the_game() -> None:
    iss = bi.ISS.read_text(encoding="utf-8")
    assert "PrivilegesRequired=lowest" in iss and "{localappdata}\\Programs\\WoW Assistant" in iss
    assert not any(line.strip().lower().startswith("signtool") for line in iss.splitlines())
    assert 'Name: "fr"' in iss and 'Name: "en"' in iss
    run = iss.split("[Run]")[1].split("[")[0]
    assert "addon_install.py" in run and "Tasks: addons" in run    # copie des addons : case à cocher
    for folder in ("app", "addon", "python"):
        assert f'DestDir: "{{app}}\\{folder}"' in iss


def test_licences_of_the_bundled_packages_are_listed(tmp_path: Path) -> None:
    site = tmp_path / "python" / "Lib" / "site-packages"
    (site / "pygame-2.6.1.dist-info").mkdir(parents=True)
    (site / "pygame-2.6.1.dist-info" / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: pygame\nVersion: 2.6.1\nLicense: LGPL\n"
        "Classifier: License :: OSI Approved :: GNU Library or Lesser General Public License (LGPL)\n\n"
        "License: pas ici, c'est la description\n", encoding="utf-8")
    (site / "pillow-12.0.dist-info").mkdir()
    (site / "pillow-12.0.dist-info" / "METADATA").write_text(
        "Name: pillow\nVersion: 12.0\nLicense-Expression: MIT-CMU\n", encoding="utf-8")
    rows = bi.write_licences(tmp_path / "python", tmp_path / "LICENCES_PYTHON.txt")
    assert rows[0].startswith("Python 3.11")
    assert "pillow 12.0 — MIT-CMU" in rows
    assert "pygame 2.6.1 — GNU Library or Lesser General Public License (LGPL)" in rows
    assert "pillow 12.0" in (tmp_path / "LICENCES_PYTHON.txt").read_text(encoding="utf-8")
