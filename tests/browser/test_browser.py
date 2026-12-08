"""Navigateur : flux RSS/Atom, lecture de pages sans script, favoris, outils MCP (aucun accès réseau)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from modules.browser import agent, app, feeds, web
from modules.browser.bookmarks import parse_export
from modules.browser.mcp_server import SERVER

RSS = b"""<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Nouvelles</title>
<link>https://exemple.test/</link>
<item><title>Patch 12.2</title><link>https://exemple.test/a</link><pubDate>Tue, 08 Dec 2026</pubDate>
<description>&lt;p&gt;Les &lt;b&gt;notes&lt;/b&gt;&lt;/p&gt;&lt;script&gt;x()&lt;/script&gt;</description></item>
<item><title>Deux</title><link>https://exemple.test/b</link></item></channel></rss>"""
ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title>
<link href="https://blog.test/"/><entry><title>Billet</title><link href="https://blog.test/1"/>
<link rel="edit" href="https://blog.test/edit"/><updated>2026-12-08</updated><summary>Court</summary></entry></feed>"""
PAGE = b"""<html><head><title>Ma &amp; page</title><script>alert('x')</script><style>p{}</style></head>
<body><nav><a href="/menu">Menu</a></nav><article><h1>Titre</h1><p>Premier   paragraphe
avec <a href="/lien">un lien</a>.</p><p>Second.</p></article><form><input></form>
<footer>Pied</footer></body></html>"""


def fake_fetch(pages: dict[str, tuple[bytes, str]]):
    def fetch(url: str):
        web.check_url(url)
        if url not in pages:
            raise web.WebError(f"introuvable : {url}")
        data, ctype = pages[url]
        return data, ctype, url

    return fetch


PAGES = {
    "https://exemple.test/rss": (RSS, "application/rss+xml"),
    "https://blog.test/atom": (ATOM, "application/atom+xml"),
    "https://exemple.test/page": (PAGE, "text/html;charset=utf-8"),
    "https://exemple.test/img": (b"\x89PNG", "image/png"),
}


def _ctx(tmp_path: Path, opened: list | None = None) -> agent.Context:
    return agent.Context(
        tmp_path / "browser", fake_fetch(PAGES), launcher=(opened if opened is not None else []).append
    )


def test_rss_and_atom() -> None:
    rss = feeds.parse(RSS)
    assert rss["title"] == "Nouvelles" and [i["title"] for i in rss["items"]] == ["Patch 12.2", "Deux"]
    assert rss["items"][0]["summary"] == "Les notes" and rss["items"][0]["link"] == "https://exemple.test/a"
    atom = feeds.parse(ATOM)
    assert atom["items"] == [
        {"title": "Billet", "link": "https://blog.test/1", "date": "2026-12-08", "summary": "Court"}
    ]


def test_xml_bombs_and_garbage_are_refused() -> None:
    bomb = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><rss><channel/></rss>'
    for data in (bomb, b"<rss><channel>", b"<html></html>"):
        with pytest.raises(web.WebError):
            feeds.parse(data)


def test_page_is_read_without_scripts_menus_or_forms() -> None:
    page = web.read_page("https://exemple.test/page", fake_fetch(PAGES))
    assert page["title"] == "Ma & page"
    assert page["text"] == "Titre\nPremier paragraphe avec un lien.\nSecond."
    assert page["links"] == [{"text": "un lien", "url": "https://exemple.test/lien"}]
    image = web.read_page("https://exemple.test/img", fake_fetch(PAGES))
    assert image["type"] == "image/png" and image["text"] == ""
    for bad in ("file:///C:/Windows/win.ini", "javascript:alert(1)", "ftp://x.test/", "https://"):
        with pytest.raises(web.WebError):
            web.check_url(bad)


def test_feed_tools(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    added = agent.call_tool("browser_feed_add", {"url": "https://exemple.test/rss"}, ctx)
    assert added == {"ok": True, "feed": {"url": "https://exemple.test/rss", "title": "Nouvelles"}}
    agent.call_tool("browser_feed_add", {"url": "https://blog.test/atom", "title": "Le blog"}, ctx)
    ctx.feeds.add("https://panne.test/rss")
    out = agent.call_tool("browser_feed_read", {}, ctx)["feeds"]
    assert [f["title"] for f in out] == ["Nouvelles", "Blog", "panne.test"] and "introuvable" in out[2]["error"]
    assert agent.call_tool("browser_feed_add", {"url": "https://exemple.test/page"}, ctx)["ok"] is False
    assert ctx.feeds.remove("https://panne.test/rss")


def test_bookmarks_import_and_search(tmp_path: Path) -> None:
    export = tmp_path / "favoris.html"
    export.write_text(
        """<!DOCTYPE NETSCAPE-Bookmark-file-1><DL><p>
<DT><H3>Barre de favoris</H3><DL><p>
 <DT><A HREF="https://wow.test/guide">Guide &amp; astuces</A>
 <DT><H3>Jeux</H3><DL><p><DT><A HREF="https://jeux.test/">Jeux vidéo</A></DL><p>
 <DT><A HREF="javascript:void(0)">Script</A>
</DL><p><DT><A HREF="https://hors.test/">Hors dossier</A></DL>""",
        encoding="utf-8",
    )
    items = parse_export(export.read_text(encoding="utf-8"))
    assert items == [
        {"url": "https://wow.test/guide", "title": "Guide & astuces", "folder": "Barre de favoris"},
        {"url": "https://jeux.test/", "title": "Jeux vidéo", "folder": "Barre de favoris / Jeux"},
        {"url": "https://hors.test/", "title": "Hors dossier", "folder": ""},
    ]
    ctx = _ctx(tmp_path)
    assert agent.call_tool("browser_bookmarks_import", {"path": str(export)}, ctx) == {
        "ok": True,
        "found": 3,
        "added": 3,
        "total": 3,
    }
    assert agent.call_tool("browser_bookmarks_import", {"path": str(export)}, ctx)["added"] == 0
    hits = agent.call_tool("browser_bookmarks", {"query": "jeux"}, ctx)["bookmarks"]
    assert [b["url"] for b in hits] == ["https://jeux.test/"]
    assert agent.call_tool("browser_bookmarks_import", {"path": str(tmp_path / "x.txt")}, ctx)["ok"] is False


def test_open_and_home_page(tmp_path: Path) -> None:
    opened: list[str] = []
    ctx = _ctx(tmp_path, opened)
    photo = tmp_path / "photo.png"
    photo.write_bytes(b"\x89PNG")
    assert agent.call_tool("browser_open", {"target": "https://exemple.test/page"}, ctx)["ok"]
    assert agent.call_tool("browser_open", {"target": str(photo)}, ctx)["ok"]
    assert agent.call_tool("browser_open", {"target": "file:///C:/x"}, ctx)["ok"] is False
    assert opened == ["https://exemple.test/page", str(photo)]
    ctx.feeds.add("https://exemple.test/rss", "Nouv<b>elles")
    page = app.home_html(ctx)
    assert "Nouv&lt;b&gt;elles" in page and "Patch 12.2" in page and "<script" not in page
    assert app.target_url("", ctx) == app.DEFAULT_URL == "https://www.google.com/"
    url = app.target_url("accueil", ctx)
    assert url.startswith("file:///") and (tmp_path / "browser" / "accueil.html").is_file()
    assert app.target_url(str(photo), ctx) == photo.resolve().as_uri()
    started: list[str] = []
    assert app.main(["https://exemple.test/"], start=started.append) == 0 and started == ["https://exemple.test/"]


def test_compiled_tauri_window_is_preferred(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    exe = tmp_path / "aethertwin-navigateur.exe"
    exe.write_bytes(b"MZ")
    launched: list[list[str]] = []
    monkeypatch.setattr(app.subprocess, "Popen", lambda cmd: launched.append(cmd))
    monkeypatch.setattr(app, "DATA", tmp_path / "browser")
    assert app.main(["https://exemple.test/"], tauri_exe=exe) == 0
    home = tmp_path / "browser" / "accueil.html"
    assert launched == [
        [
            str(exe),
            "https://exemple.test/",
            "--profil",
            str(tmp_path / "browser" / "profil-tauri"),
            "--accueil",
            home.resolve().as_uri(),
            "--donnees",
            str(tmp_path / "browser"),
        ]
    ]
    assert "Navigateur d'AetherTwin" in home.read_text(encoding="utf-8")


def test_unknown_tool_and_mcp_listing(tmp_path: Path) -> None:
    assert agent.call_tool("browser_click", {}, _ctx(tmp_path)) == {
        "ok": False,
        "error": "outil inconnu : browser_click",
    }
    out = io.StringIO()
    SERVER.serve(io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"), out)
    names = [t["name"] for t in json.loads(out.getvalue())["result"]["tools"]]
    assert names == [
        "browser_feeds",
        "browser_feed_add",
        "browser_feed_read",
        "browser_page",
        "browser_pdf",
        "browser_history",
        "browser_bookmarks",
        "browser_bookmarks_import",
        "browser_open",
    ]


def make_pdf(pages: list[str], title: str = "") -> bytes:
    """PDF minimal écrit à la main : une ligne de texte par page (police standard Helvetica)."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    kids = []
    for text in pages:
        content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1") if text else b""
        page_no, content_no = len(objs) + 1, len(objs) + 2
        kids.append(f"{page_no} 0 R")
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_no} 0 R "
            f"/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>"
        )
        objs.append(f"<< /Length {len(content)} >>\nstream\n" + content.decode("latin-1") + "\nendstream")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    objs.append(f"<< /Title ({title}) >>")
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info {len(objs)} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)


def test_pdf_text_page_by_page(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    from modules.browser import pdf

    doc = tmp_path / "guide.pdf"
    doc.write_bytes(make_pdf(["Page un", "Page deux", "Page trois"], "Guide"))
    out = pdf.read_pdf(str(doc), count=2)
    assert out["title"] == "Guide" and out["pages_total"] == 3 and out["next_page"] == 3
    assert [p["text"] for p in out["pages"]] == ["Page un", "Page deux"] and not out["no_text"]
    rest = pdf.read_pdf(str(doc), first=3)
    assert rest["pages"] == [{"page": 3, "text": "Page trois", "cut": False}] and rest["next_page"] is None
    cut = pdf.read_bytes(doc.read_bytes(), max_chars=10)
    assert [(p["text"], p["cut"]) for p in cut["pages"]] == [("Page un", False), ("Pag", True)]
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(make_pdf(["", ""]))
    assert pdf.read_pdf(str(scan))["no_text"] and "numérisé" in pdf.read_pdf(str(scan))["note"]
    with pytest.raises(FileNotFoundError):
        pdf.read_pdf(str(tmp_path / "absent.pdf"))


def test_pdf_tool_reads_web_and_local_files(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    asked: list[str] = []
    data = make_pdf(["Notes de patch"])
    ctx = agent.Context(
        tmp_path / "browser", fake_fetch(PAGES), launcher=[].append, pdf_fetcher=lambda url: asked.append(url) or data
    )
    out = agent.call_tool("browser_pdf", {"target": "https://exemple.test/notes.pdf"}, ctx)
    assert (
        out["ok"] and out["pdf"]["pages"][0]["text"] == "Notes de patch" and asked == ["https://exemple.test/notes.pdf"]
    )
    assert out["pdf"]["source"] == "https://exemple.test/notes.pdf"
    bad = tmp_path / "faux.pdf"
    bad.write_bytes(b"pas un pdf")
    assert agent.call_tool("browser_pdf", {"target": str(bad)}, ctx)["ok"] is False
    assert agent.call_tool("browser_pdf", {"target": ""}, ctx)["ok"] is False


def test_pdf_download_is_refused_when_too_big_or_not_a_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    from modules.browser import pdf

    monkeypatch.setattr(pdf.web, "fetch", lambda url, max_bytes, strict: (b"<html>", "text/html", url))
    with pytest.raises(ValueError, match="pas un PDF"):
        pdf.fetch_pdf("https://exemple.test/x.pdf")


def test_history_written_by_the_window_is_searchable(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    assert agent.call_tool("browser_history", {}, ctx) == {"ok": True, "history": []}
    (tmp_path / "browser").mkdir(parents=True, exist_ok=True)
    (tmp_path / "browser" / "historique.json").write_text(
        json.dumps(
            [
                {"url": "https://exemple.test/patch", "title": "Notes de patch 12.2", "time": 1_765_000_000},
                {"url": "file:///D:/accueil.html", "title": "Accueil", "time": 1_765_000_100},
                {"url": "https://blog.test/", "title": "Blog", "time": 1_765_000_200},
                "pas une visite",
            ]
        ),
        encoding="utf-8",
    )
    out = agent.call_tool("browser_history", {}, ctx)["history"]
    assert [v["url"] for v in out] == ["https://blog.test/", "https://exemple.test/patch"]
    hit = agent.call_tool("browser_history", {"query": "PATCH notes"}, ctx)["history"]
    assert [v["title"] for v in hit] == ["Notes de patch 12.2"] and len(hit[0]["date"]) == 16
    (tmp_path / "browser" / "historique.json").write_text("{coupé", encoding="utf-8")
    assert agent.call_tool("browser_history", {}, ctx)["history"] == []
