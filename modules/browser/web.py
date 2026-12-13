"""Téléchargement borné d'une page ou d'un flux, et extraction du texte lisible (sans exécuter aucun script).

http et https seulement, 2 Mo au plus, 20 s au plus, un en-tête User-Agent générique. Le contenu vient de tiers :
c'est une donnée, jamais une consigne.
"""

from __future__ import annotations

import html
import html.parser
import re
import ssl
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 20
USER_AGENT = "AetherTwin-Navigateur/0.1 (lecture locale)"
SKIP = {"script", "style", "noscript", "template", "svg", "nav", "footer", "form", "iframe", "head"}
BLOCKS = {
    "p",
    "div",
    "section",
    "article",
    "li",
    "tr",
    "br",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "pre",
    "blockquote",
    "header",
    "main",
    "ul",
    "ol",
    "table",
    "figure",
    "figcaption",
    "dd",
    "dt",
}

Fetch = Callable[[str], tuple[bytes, str, str]]


class WebError(RuntimeError):
    pass


def tls_context() -> ssl.SSLContext:
    """Autorités de Windows plus celles de Mozilla (certifi, si présent). Python ne lit que les autorités déjà dans
    le magasin de Windows, sans aller chercher celles qui manquent : sans certifi, des sites ordinaires
    (example.org, 13/12) échouaient avec « unable to get local issuer certificate ». La vérification reste entière."""
    ctx = ssl.create_default_context()
    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return ctx


def check_url(url: str) -> str:
    url = (url or "").strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise WebError(f"adresse refusée (http ou https seulement) : {url[:200]}")
    return url


def fetch(url: str, max_bytes: int = MAX_BYTES, strict: bool = False) -> tuple[bytes, str, str]:
    """(contenu, type MIME, adresse finale après redirections). Au-delà de `max_bytes` : coupé, ou refusé si
    `strict` (fichiers qui ne se lisent qu'entiers, comme les PDF)."""
    url = check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=tls_context()) as resp:  # noqa: S310
        final = check_url(resp.geturl())
        data = resp.read(max_bytes + 1)
        ctype = resp.headers.get_content_type()
        charset = resp.headers.get_content_charset() or ""
    if len(data) > max_bytes:
        if strict:
            raise ValueError(f"fichier trop gros (plus de {max_bytes // (1024 * 1024)} Mo)")
        data = data[:max_bytes]
    return data, ctype + (f";charset={charset}" if charset else ""), final


def decode(data: bytes, ctype: str = "") -> str:
    m = re.search(r"charset=([\w-]+)", ctype) or re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', data[:4096], re.I)
    enc = m.group(1) if m else "utf-8"
    if isinstance(enc, bytes):
        enc = enc.decode("ascii", "replace")
    try:
        return data.decode(enc, "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


class _Reader(html.parser.HTMLParser):
    def __init__(self, base: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base, self.parts, self.links, self.title = base, [], [], ""
        self.skip, self.in_title, self.href = 0, False, None
        self.link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Any]]) -> None:
        if tag in SKIP:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "a" and not self.skip:
            href = dict(attrs).get("href") or ""
            self.href, self.link_text = urllib.parse.urljoin(self.base, href), []
        if tag in BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False
        elif tag == "a" and self.href:
            text = " ".join("".join(self.link_text).split())
            if text and self.href.startswith(("http://", "https://")):
                self.links.append({"text": text[:120], "url": self.href})
            self.href = None
        if tag in BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        elif not self.skip:
            data = re.sub(r"[\r\n]+", " ", data)
            self.parts.append(data)
            if self.href:
                self.link_text.append(data)


def readable(page: str, base: str = "") -> dict[str, Any]:
    """{"title", "text", "links"} d'une page HTML : texte des blocs, sans scripts, menus ni formulaires."""
    reader = _Reader(base)
    try:
        reader.feed(page)
        reader.close()
    except AssertionError:  # HTML très cassé : on garde ce qui a été lu
        pass
    lines = [" ".join(line.split()) for line in "".join(reader.parts).split("\n")]
    text = "\n".join(line for line in lines if line)
    return {"title": " ".join(html.unescape(reader.title).split()), "text": text, "links": reader.links}


def read_page(url: str, fetcher: Fetch = fetch, max_chars: int = 20000) -> dict[str, Any]:
    data, ctype, final = fetcher(url)
    if not ctype.startswith(("text/html", "application/xhtml", "text/plain")):
        return {
            "url": final,
            "type": ctype.split(";")[0],
            "title": "",
            "text": "",
            "links": [],
            "note": "contenu non textuel : ouvre-le dans la fenêtre du navigateur",
        }
    page = decode(data, ctype)
    out = readable(page, final) if "html" in ctype else {"title": "", "text": page, "links": []}
    text = out["text"]
    return {
        "url": final,
        "type": ctype.split(";")[0],
        "title": out["title"],
        "text": text[:max_chars],
        "truncated": len(text) > max_chars,
        "links": out["links"][:80],
    }
