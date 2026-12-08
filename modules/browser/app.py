"""Fenêtre du navigateur (moteur WebView2 de Windows, par pywebview) et sa page d'accueil locale.

    .venv\\Scripts\\python.exe modules\browser\app.py                 page par défaut (moteur de recherche, sombre)
    .venv\\Scripts\\python.exe modules\browser\app.py accueil         accueil local : flux suivis, favoris
    .venv\\Scripts\\python.exe modules\browser\app.py https://…       une adresse
    .venv\\Scripts\\python.exe modules\browser\app.py C:\\…\\photo.png  un fichier local (image, PDF, vidéo)

L'accueil est un fichier HTML écrit dans `data/browser/accueil.html` : textes échappés, aucun script venu d'ailleurs.
Si la fenêtre Tauri est compilée (`tauri/target/release/aethertwin-navigateur.exe`, voir tauri/README.md), elle est
préférée à pywebview : même moteur WebView2, sans Python dans la fenêtre.
"""

from __future__ import annotations

import html
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from modules.browser import web  # noqa: E402
from modules.browser.agent import DATA, Context  # noqa: E402

STYLE = """body{font:15px Segoe UI,sans-serif;background:#16161c;color:#e8e4d8;margin:0;padding:24px 40px}
h1{color:#d9b25f;font:600 26px Georgia,serif;margin:0 0 16px}h2{color:#d9b25f;font:600 18px Georgia,serif}
a{color:#9fd3ff;text-decoration:none}a:hover{text-decoration:underline}.muted{color:#8d8a80;font-size:13px}
form{display:flex;gap:8px;margin-bottom:24px}input{flex:1;padding:8px 10px;background:#22222b;color:#eee;
border:1px solid #5a4a2a;border-radius:4px}button{padding:8px 16px;background:#3a2f1a;color:#f0d89a;
border:1px solid #8a6d32;border-radius:4px}.cols{display:grid;grid-template-columns:2fr 1fr;gap:32px}
li{margin:6px 0}"""


def home_html(ctx: Context, read_feeds: bool = True) -> str:
    e = html.escape
    parts = [
        "<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><title>Accueil</title>",
        f"<style>{STYLE}</style></head><body><h1>Navigateur d'AetherTwin</h1>",
        "<form onsubmit=\"var v=this.q.value.trim();if(!/^https?:\\/\\//.test(v))v='https://'+v;"
        "location.href=v;return false\"><input name='q' placeholder='Adresse (https://…)' autofocus>"
        "<button>Ouvrir</button></form><div class='cols'><div><h2>Flux suivis</h2>",
    ]
    feeds = ctx.feeds.all()
    if not feeds:
        parts.append(
            "<p class='muted'>Aucun flux : demande à l'assistant « ajoute le flux … » (outil browser_feed_add).</p>"
        )
    for f in feeds:
        parts.append(f"<h3>{e(f.get('title') or f['url'])}</h3><ul>")
        if read_feeds:
            try:
                for item in ctx.feeds.read(f["url"], ctx.fetcher, 5)["items"]:
                    link = item["link"] if item["link"].startswith(("http://", "https://")) else "#"
                    parts.append(
                        f"<li><a href='{e(link)}'>{e(item['title'] or link)}</a> "
                        f"<span class='muted'>{e(item['date'])}</span></li>"
                    )
            except Exception as err:
                parts.append(f"<li class='muted'>illisible : {e(str(err))}</li>")
        parts.append("</ul>")
    parts.append("</div><div><h2>Favoris</h2><ul>")
    marks = ctx.bookmarks.all()[:60]
    if not marks:
        parts.append("<li class='muted'>Aucun favori importé (outil browser_bookmarks_import).</li>")
    for b in marks:
        parts.append(f"<li><a href='{e(b['url'])}'>{e(b.get('title') or b['url'])}</a></li>")
    parts.append("</ul></div></div></body></html>")
    return "".join(parts)


DEFAULT_URL = "https://www.google.com/"  # page par défaut choisie par Ov3rLoRd ; thème sombre par la fenêtre


def target_url(target: str, ctx: Context) -> str:
    if not target:
        return DEFAULT_URL
    if target == "accueil":
        page = ctx.data / "accueil.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(home_html(ctx), encoding="utf-8")
        return page.resolve().as_uri()
    path = Path(target)
    if path.is_file():
        return path.resolve().as_uri()
    return web.check_url(target)


TAURI_EXE = Path(__file__).resolve().parent / "tauri" / "target" / "release" / "aethertwin-navigateur.exe"


def main(argv: list[str] | None = None, start: Any = None, tauri_exe: Path = TAURI_EXE) -> int:
    argv = sys.argv[1:] if argv is None else argv
    url = target_url(argv[0] if argv else "", Context(DATA))
    if start is not None:
        start(url)
        return 0
    if tauri_exe.is_file():
        # bouton « Accueil » de la fenêtre : l'accueil local. La fenêtre s'ouvre tout de suite ; les flux sont lus
        # ensuite et l'accueil réécrit, pour ne pas faire attendre l'ouverture après le réseau.
        ctx = Context(DATA)
        home = ctx.data / "accueil.html"
        if not home.is_file():
            home.parent.mkdir(parents=True, exist_ok=True)
            home.write_text(home_html(ctx, read_feeds=False), encoding="utf-8")
        cmd = [str(tauri_exe), url, "--profil", str(DATA / "profil-tauri"), "--accueil", home.resolve().as_uri()]
        cmd += ["--donnees", str(DATA)]  # historique et téléchargements (sur ce PC seulement)
        subprocess.Popen(cmd)  # noqa: S603
        home.write_text(home_html(ctx), encoding="utf-8")
        return 0
    import webview

    webview.create_window("Navigateur d'AetherTwin", url, width=1280, height=860)
    webview.start(private_mode=False, storage_path=str(DATA / "profil"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
