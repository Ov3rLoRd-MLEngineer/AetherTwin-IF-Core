"""Texte d'un PDF (fichier local ou adresse web), page par page, avec pypdf (BSD-3-Clause).

Lecture seule : aucun script du PDF n'est exécuté (pypdf n'en exécute pas), les formulaires ne sont pas remplis.
Un PDF chiffré sans mot de passe vide est refusé plutôt que deviné. Les PDF numérisés (images seulement) n'ont
pas de texte : la réponse le dit (`no_text`) au lieu de rendre des pages vides comme si elles l'étaient.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from modules.browser import web

MAX_BYTES = 40 * 1024 * 1024
MAX_PAGES = 200


def fetch_pdf(url: str) -> bytes:
    """Télécharge un PDF entier (jusqu'à 40 Mo) ; plus gros : refusé plutôt que coupé (un PDF coupé est illisible)."""
    data, ctype, _final = web.fetch(url, max_bytes=MAX_BYTES, strict=True)
    if not data.startswith(b"%PDF") and "pdf" not in ctype:
        raise ValueError(f"ce n'est pas un PDF ({ctype or 'type inconnu'})")
    return data


def read_bytes(data: bytes, first: int = 1, count: int = 20, max_chars: int = 40000) -> dict[str, Any]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise PermissionError("PDF protégé par un mot de passe")
    total = len(reader.pages)
    first = max(1, int(first or 1))
    count = max(1, min(int(count or 20), MAX_PAGES))
    pages, used = [], 0
    for number in range(first, min(total, first + count - 1) + 1):
        text = (reader.pages[number - 1].extract_text() or "").strip()
        room = max(0, max_chars - used)
        pages.append({"page": number, "text": text[:room], "cut": len(text) > room})
        used += min(len(text), room)
        if used >= max_chars:
            break
    meta = reader.metadata or {}
    title = str(meta.get("/Title") or "").strip()
    return {
        "title": title,
        "pages_total": total,
        "pages": pages,
        "next_page": pages[-1]["page"] + 1 if pages and pages[-1]["page"] < total else None,
        "no_text": bool(pages) and not any(p["text"] for p in pages),
    }


def read_pdf(target: str, fetcher: Any = fetch_pdf, **kwargs: Any) -> dict[str, Any]:
    """`target` : chemin d'un fichier local ou adresse http(s)."""
    target = str(target or "").strip()
    if not target:
        raise ValueError("fichier ou adresse attendu")
    if urlsplit(target).scheme in ("http", "https"):
        data, source = fetcher(target), target
    else:
        path = Path(target)
        if not path.is_file():
            raise FileNotFoundError(f"fichier introuvable : {target}")
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("PDF trop gros (plus de 40 Mo)")
        data, source = path.read_bytes(), str(path.resolve())
    out = read_bytes(data, **kwargs)
    out["source"] = source
    if out["no_text"]:
        out["note"] = "aucun texte dans ces pages : PDF probablement numérisé (images seulement)"
    return out
