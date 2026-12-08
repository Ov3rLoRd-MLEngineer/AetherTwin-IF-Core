"""Favoris : import du fichier HTML d'export des navigateurs (format « Netscape », Edge, Chrome, Firefox),
choisi par l'utilisateur ; gardés dans `data/browser/bookmarks.json`. Aucun accès aux profils des navigateurs.
"""

from __future__ import annotations

import html.parser
import json
from pathlib import Path
from typing import Any


class _Parser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.folders: list[str] = []
        self.items: list[dict[str, str]] = []
        self.pending_folder = False
        self.current: dict[str, str] | None = None
        self.text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Any]]) -> None:
        if tag == "h3":
            self.pending_folder, self.text = True, ""
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self.current = {"url": href} if href.startswith(("http://", "https://")) else None
            self.text = ""
        elif tag == "dl" and getattr(self, "_last_folder", None) is not None:
            self.folders.append(self._last_folder)
            self._last_folder = None

    def handle_endtag(self, tag: str) -> None:
        if tag == "h3":
            self.pending_folder = False
            self._last_folder = " ".join(self.text.split())
        elif tag == "a" and self.current is not None:
            self.current["title"] = " ".join(self.text.split()) or self.current["url"]
            self.current["folder"] = " / ".join(self.folders)
            self.items.append(self.current)
            self.current = None
        elif tag == "dl" and self.folders:
            self.folders.pop()

    def handle_data(self, data: str) -> None:
        self.text += data


def parse_export(page: str) -> list[dict[str, str]]:
    p = _Parser()
    p._last_folder = None
    p.feed(page)
    p.close()
    return p.items


class Bookmarks:
    def __init__(self, path: Path) -> None:
        self.path = path

    def all(self) -> list[dict[str, str]]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def import_file(self, export: Path) -> dict[str, int]:
        found = parse_export(Path(export).read_text(encoding="utf-8", errors="replace"))
        known = {b["url"] for b in self.all()}
        merged = self.all() + [b for b in found if b["url"] not in known]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return {"found": len(found), "added": len(merged) - len(known), "total": len(merged)}

    def search(self, query: str = "", limit: int = 30) -> list[dict[str, str]]:
        words = query.lower().split()
        hits = [
            b
            for b in self.all()
            if all(w in (b.get("title", "") + " " + b["url"] + " " + b.get("folder", "")).lower() for w in words)
        ]
        return hits[: max(1, min(int(limit), 200))]
