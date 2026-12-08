"""Flux RSS 2.0 et Atom : liste des abonnements (`data/browser/feeds.json`) et lecture des derniers articles.

Les documents avec DOCTYPE ou entités déclarées sont refusés avant l'analyse (protection contre les bombes XML,
la bibliothèque standard n'ayant pas de mode « défensif »).
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from modules.browser import web

ATOM = "{http://www.w3.org/2005/Atom}"


def _text(el: Any) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def _summary(raw: str, limit: int = 400) -> str:
    text = web.readable(raw)["text"].replace("\n", " ") if "<" in raw else raw
    return text[:limit]


def parse(data: bytes) -> dict[str, Any]:
    """{"title", "link", "items": [{"title", "link", "date", "summary"}]} ; lève web.WebError si illisible."""
    head = data[:2048].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        raise web.WebError("flux refusé : DOCTYPE ou entités déclarées")
    try:
        root = ET.fromstring(data)  # noqa: S314 (DOCTYPE et entités refusés juste au-dessus)
    except ET.ParseError as e:
        raise web.WebError(f"flux illisible : {e}") from None
    items = []
    if root.tag == ATOM + "feed":
        title = _text(root.find(ATOM + "title"))
        link = next(
            (a.get("href", "") for a in root.findall(ATOM + "link") if a.get("rel", "alternate") == "alternate"), ""
        )
        for e in root.findall(ATOM + "entry"):
            href = next(
                (a.get("href", "") for a in e.findall(ATOM + "link") if a.get("rel", "alternate") == "alternate"), ""
            )
            body = e.find(ATOM + "summary")
            if body is None:
                body = e.find(ATOM + "content")
            items.append(
                {
                    "title": _text(e.find(ATOM + "title")),
                    "link": href,
                    "date": _text(e.find(ATOM + "updated")) or _text(e.find(ATOM + "published")),
                    "summary": _summary(_text(body)),
                }
            )
    else:
        channel = root.find("channel")
        if channel is None:
            raise web.WebError("ni RSS ni Atom")
        title, link = _text(channel.find("title")), _text(channel.find("link"))
        for e in channel.findall("item"):
            items.append(
                {
                    "title": _text(e.find("title")),
                    "link": _text(e.find("link")),
                    "date": _text(e.find("pubDate")),
                    "summary": _summary(_text(e.find("description"))),
                }
            )
    return {"title": title, "link": link, "items": items}


class Feeds:
    def __init__(self, path: Path) -> None:
        self.path = path

    def all(self) -> list[dict[str, str]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [f for f in raw if isinstance(f, dict) and f.get("url")]

    def _save(self, feeds: list[dict[str, str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(feeds, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def add(self, url: str, title: str = "") -> dict[str, str]:
        url = web.check_url(url)
        feeds = [f for f in self.all() if f["url"] != url]
        entry = {"url": url, "title": title or re.sub(r"^https?://(www\.)?", "", url).split("/")[0]}
        feeds.append(entry)
        self._save(feeds)
        return entry

    def remove(self, url: str) -> bool:
        feeds = self.all()
        kept = [f for f in feeds if f["url"] != url]
        self._save(kept)
        return len(kept) != len(feeds)

    def read(self, url: str, fetcher: web.Fetch = web.fetch, limit: int = 20) -> dict[str, Any]:
        data, _ctype, final = fetcher(url)
        feed = parse(data)
        feed["url"] = final
        feed["items"] = feed["items"][: max(1, min(int(limit), 100))]
        return feed
