"""Fenêtre de bureau du dictionnaire : `python -m modules.dict_lab.app` (lancée par le Hub).

Même principe que la calculatrice (`modules/calc_cas/app.py`) : la page `core/web/dict_app.html` servie par le Hub,
ouverte dans Edge (ou Chrome) en mode application, avec son propre profil (`data/dict_lab/window-profile`). Le
processus attend la fermeture de la fenêtre ; l'arrêt de l'application par le Hub ferme aussi la fenêtre.
"""
from __future__ import annotations

import subprocess
import sys
import webbrowser

from modules.calc_cas.app import (
    brand_in_background,
    browser_args,
    find_browser,
    hub_url,
    tie_children_to_this_process,
)
from modules.dict_lab.module import REPO_ROOT

DATA_DIR = REPO_ROOT / "data" / "dict_lab"

PROFILE = DATA_DIR / "window-profile"
PAGE = "/static/dict_app.html"
WINDOW_SIZE = (1180, 900)


def page_url() -> str:
    return hub_url().rsplit("/static/", 1)[0] + PAGE


def main() -> int:
    url = page_url()
    browser = find_browser()
    if browser is None:
        print(f"Aucun navigateur Edge ou Chrome trouvé : ouverture de {url} dans le navigateur par défaut.")
        webbrowser.open(url)
        return 0
    PROFILE.mkdir(parents=True, exist_ok=True)
    tie_children_to_this_process()
    proc = subprocess.Popen(browser_args(browser, url, PROFILE, WINDOW_SIZE),  # noqa: S603 — chemin fixe
                            stdin=subprocess.DEVNULL)
    brand_in_background(proc.pid, "AetherTwin.dict_lab", "Dictionnaire Æther",
                        f'"{sys.executable}" -m modules.dict_lab.app')
    try:
        return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        return 0


if __name__ == "__main__":
    sys.exit(main())
