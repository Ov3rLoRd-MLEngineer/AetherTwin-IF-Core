"""Navigateur intégré au Hub (13/12, demande d'Ov3rLoRd) : module, commandes, adresses refusées."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.module_api import load_manifest
from modules.browser import agent
from modules.browser.module import BrowserModule

ROOT = Path(__file__).resolve().parents[2]


def make(tmp_path: Path, opened: list) -> BrowserModule:
    manifest = load_manifest(ROOT / "modules" / "browser")
    return BrowserModule(manifest, ctx=agent.Context(tmp_path, launcher=opened.append))


def test_open_accepts_home_and_web_addresses_only(tmp_path: Path) -> None:
    opened: list = []
    mod = make(tmp_path, opened)
    mod.run("open", {})
    mod.run("open", {"target": "accueil"})
    mod.run("open", {"target": "wowhead.com"})
    assert opened == ["", "accueil", "https://wowhead.com"]
    for bad in ("file:///C:/Windows/win.ini", "javascript:alert(1)", "C:\\Windows\\notepad.exe"):
        with pytest.raises(Exception, match="refusée"):
            mod.run("open", {"target": bad})
    assert len(opened) == 3


def test_status_history_and_unknown_command(tmp_path: Path) -> None:
    (tmp_path / "historique.json").write_text(
        '[{"url": "https://exemple.org/", "title": "Exemple", "time": 1765000000}]', encoding="utf-8")
    mod = make(tmp_path, [])
    status = mod.run("status", {})
    assert status["visites"] == 1 and status["favoris"] == 0 and "tauri" in status
    assert mod.run("history", {"query": "exemple"})[0]["url"] == "https://exemple.org/"
    with pytest.raises(ValueError):
        mod.run("rien", {})


def test_hub_page_has_the_browser_subtab() -> None:
    page = (ROOT / "core" / "web" / "dashboard.html").read_text(encoding="utf-8")
    outils = page.split('data-panel="outils"', 1)[1].split('<div class="panel', 1)[0]
    assert '<section data-sub="Navigateur"' in outils and "/static/browser_tool.js" in page


def test_tls_keeps_verification_and_adds_mozilla_authorities() -> None:
    """13/12 : example.org échouait (autorité absente du magasin de Windows) ; certifi complète, sans rien relâcher."""
    import ssl

    from modules.browser import web

    ctx = web.tls_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    pytest.importorskip("certifi")
    assert ctx.cert_store_stats()["x509_ca"] >= 100
