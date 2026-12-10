"""Page de présentation de WoW Assistant (docs/wow-assistant) : liens locaux valides, FR et EN en miroir, rien qui
soit chargé depuis un autre site (ni police, ni script, ni mesure d'audience)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs" / "wow-assistant"
PAGES = {"fr": SITE / "index.html", "en": SITE / "en" / "index.html"}


def _refs(page: Path) -> list[str]:
    return re.findall(r'(?:src|href)="([^"]+)"', page.read_text(encoding="utf-8"))


def test_local_links_and_images_exist() -> None:
    for page in PAGES.values():
        for ref in _refs(page):
            if ref.startswith(("https://", "#", "mailto:")):
                continue
            target = (page.parent / ref.split("#")[0]).resolve()
            if ref.endswith("/"):
                target = target / "index.html"
            assert target.is_file(), f"{page.relative_to(ROOT)} : {ref}"


def test_nothing_is_loaded_from_another_site() -> None:
    for page in [*PAGES.values(), SITE / "style.css"]:
        text = page.read_text(encoding="utf-8")
        assert "@import" not in text and "url(http" not in text
        for script in re.findall(r"<script[^>]*>(.*?)</script>", text, re.S):
            assert not script.strip(), "code en ligne"         # seulement des fichiers du site
        for src in re.findall(r'<script[^>]+src="([^"]+)"', text):
            assert "//" not in src and (SITE / Path(src).name).exists(), src
        for tag in re.findall(r"<(?:img|link)[^>]+>", text):
            assert "https://" not in tag, tag          # seuls les liens cliquables vont ailleurs


def test_scripts_stay_on_the_site() -> None:
    for js in SITE.glob("*.js"):
        text = js.read_text(encoding="utf-8")
        assert "http" not in text, js.name                      # aucune adresse : fetch relatif seulement
        assert "localStorage" not in text and "cookie" not in text, js.name


def test_french_and_english_pages_mirror_each_other() -> None:
    def shots(page: Path) -> list[str]:
        return [Path(r).name for r in re.findall(r'<img[^>]+src="([^"]+)"', page.read_text(encoding="utf-8"))]

    fr, en = (PAGES[k].read_text(encoding="utf-8") for k in ("fr", "en"))
    assert shots(PAGES["fr"]) == shots(PAGES["en"]) and len(shots(PAGES["fr"])) == 10
    assert fr.count('class="card"') == en.count('class="card"')
    assert '<html lang="fr">' in fr and '<html lang="en">' in en
    for text in (fr, en):
        assert "releases/latest" in text and "Blizzard Entertainment" in text
    assert "pas encore signé" in fr and "not signed yet" in en


def test_site_root_leads_to_the_page() -> None:
    """La racine publiée (docs/) renvoie vers la page : sans elle, l'adresse du site donne une erreur 404."""
    root = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert 'http-equiv="refresh" content="0; url=wow-assistant/"' in root
    assert '<a href="wow-assistant/">' in root
    assert "<script" not in root and "//" not in root.replace("http-equiv", "")
