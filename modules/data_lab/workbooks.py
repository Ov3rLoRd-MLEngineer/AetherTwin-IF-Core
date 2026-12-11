"""Classeurs de l'explorateur : enregistrement local (JSON), import CSV et Excel (.xlsx), export CSV.

Un classeur = {"cells": {"A1": "texte ou =formule"}, "sheet_name": "Feuil1", "sheets": {"Feuil2": {…}},
"widths": {…}, "charts": […]} dans `data/data_lab/workbooks/<nom>.json` : `cells` est la première feuille,
`sheets` les suivantes dans l'ordre (les formules les lisent par « Feuil2!A1 »). L'import .xlsx lit toutes les
feuilles avec la bibliothèque standard (zip + XML) : valeurs, textes partagés et formules (noms anglais compris).
"""
from __future__ import annotations

import csv
import io
import json
import re
import time
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET  # noqa: S405 — fichiers de l'utilisateur, entités externes non résolues

from modules.data_lab.formula import (
    MAX_COLS,
    MAX_ROWS,
    Sheet,
    SheetError,
    clean_sheet_name,
    display,
    parse_ref,
    ref_name,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path("data") / "data_lab"
NAME = re.compile(r"[\w][\w .\-]{0,59}")
MAX_IMPORT = 20_000_000
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def clean_name(name: Any) -> str:
    text = str(name or "").strip()
    if not NAME.fullmatch(text) or text.startswith("."):
        raise SheetError("nom de classeur : lettres, chiffres, espaces, « _ », « - », « . » (60 au plus)")
    return text


def clean_cells(cells: Any) -> dict[str, str]:
    if not isinstance(cells, dict):
        raise SheetError("cellules : objet {\"A1\": …} attendu")
    out = {}
    for k, v in cells.items():
        c, r = parse_ref(str(k))
        if v is None or v == "":
            continue
        out[ref_name(c, r)] = v if isinstance(v, str) else display(v)
    return out


MAX_SHEETS = 32


def clean_sheets(sheets: Any, first: str = "Feuil1") -> dict[str, dict[str, str]]:
    """Feuilles suivantes {nom: cellules} : noms valides, sans doublon (casse ignorée) ni la première."""
    if not sheets:
        return {}
    if not isinstance(sheets, dict):
        raise SheetError("feuilles : objet {\"Feuil2\": {…}} attendu")
    out: dict[str, dict[str, str]] = {}
    seen = {first.lower()}
    for name, cells in sheets.items():
        clean = clean_sheet_name(name)
        if clean.lower() in seen:
            raise SheetError(f"deux feuilles portent le nom « {clean} »")
        seen.add(clean.lower())
        out[clean] = clean_cells(cells or {})
    if len(out) + 1 > MAX_SHEETS:
        raise SheetError(f"{MAX_SHEETS} feuilles au plus")
    return out


class Store:
    def __init__(self, root: Path) -> None:
        self.folder = root / "workbooks"

    def path(self, name: Any) -> Path:
        return self.folder / f"{clean_name(name)}.json"

    def list(self) -> list[dict[str, Any]]:
        if not self.folder.is_dir():
            return []
        out = []
        for p in sorted(self.folder.glob("*.json"), key=lambda q: q.stat().st_mtime, reverse=True):
            try:
                book = json.loads(p.read_text(encoding="utf-8"))
                cells = book.get("cells", {})
            except (OSError, ValueError):
                continue
            out.append({"name": p.stem, "cells": len(cells), "sheets": 1 + len(book.get("sheets") or {}),
                        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))})
        return out

    def load(self, name: Any) -> dict[str, Any]:
        p = self.path(name)
        if not p.is_file():
            raise SheetError(f"classeur introuvable : {name}")
        book = json.loads(p.read_text(encoding="utf-8"))
        book["name"] = p.stem
        return book

    def save(self, name: Any, cells: Any, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        p = self.path(name)
        extra = extra or {}
        book = {"cells": clean_cells(cells), **{k: v for k, v in extra.items() if k in ("widths", "charts")}}
        first = clean_sheet_name(extra.get("sheet_name") or "Feuil1")
        others = clean_sheets(extra.get("sheets"), first)
        if others or first != "Feuil1":
            book["sheet_name"], book["sheets"] = first, others
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(book, ensure_ascii=False, indent=0), encoding="utf-8")
        tmp.replace(p)
        return {"name": p.stem, "cells": len(book["cells"])}

    def delete(self, name: Any) -> dict[str, Any]:
        p = self.path(name)
        if not p.is_file():
            raise SheetError(f"classeur introuvable : {name}")
        p.unlink()
        return {"name": p.stem, "deleted": True}


def table_to_cells(rows: list[list[Any]], origin: str = "A1") -> dict[str, str]:
    c0, r0 = parse_ref(origin)
    cells = {}
    for i, row in enumerate(rows):
        if r0 + i >= MAX_ROWS:
            break
        for j, v in enumerate(row):
            if c0 + j >= MAX_COLS:
                break
            if v not in (None, ""):
                cells[ref_name(c0 + j, r0 + i)] = v if isinstance(v, str) else display(v)
    return cells


def import_csv(data: bytes) -> dict[str, str]:
    text = data.decode("utf-8-sig", errors="replace")
    sample = text[:5000]
    delim = max((";", ",", "\t"), key=sample.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    return table_to_cells(rows)


def _xlsx_ref(ref: str) -> tuple[int, int]:
    return parse_ref(ref)


def import_xlsx(data: bytes) -> dict[str, str]:
    """Première feuille seulement (compatibilité) ; `import_xlsx_book` lit tout le classeur."""
    return import_xlsx_book(data)[0][1]


def _sheet_cells(root: Any, shared: list[str]) -> dict[str, str]:
    cells: dict[str, str] = {}
    for c in root.iter(f"{{{NS['m']}}}c"):
        ref = c.get("r", "")
        try:
            col, row = _xlsx_ref(ref)
        except SheetError:
            continue
        f = c.find("m:f", NS)
        v = c.find("m:v", NS)
        kind = c.get("t", "")
        if f is not None and f.text:
            cells[ref_name(col, row)] = "=" + f.text   # « , » sépare aussi les arguments ici
        elif kind == "s" and v is not None:
            cells[ref_name(col, row)] = shared[int(v.text or 0)]
        elif kind == "inlineStr":
            cells[ref_name(col, row)] = "".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t"))
        elif kind == "b" and v is not None:
            cells[ref_name(col, row)] = "VRAI" if v.text == "1" else "FAUX"
        elif v is not None and v.text is not None:
            cells[ref_name(col, row)] = v.text
    return cells


def _sheet_order(zf: zipfile.ZipFile, names: set[str]) -> list[tuple[str, str]]:
    """[(nom de la feuille, chemin XML)] dans l'ordre du classeur, d'après workbook.xml et ses relations."""
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    try:
        book = ET.fromstring(zf.read("xl/workbook.xml"))  # noqa: S314
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))  # noqa: S314
    except (KeyError, ET.ParseError):
        book = rels = None
    out: list[tuple[str, str]] = []
    if book is not None and rels is not None:
        targets = {r.get("Id"): r.get("Target", "") for r in rels}
        for s in book.iter(f"{{{NS['m']}}}sheet"):
            target = targets.get(s.get(f"{{{rel_ns}}}id"), "").lstrip("/")
            path = target if target.startswith("xl/") else f"xl/{target}"
            if path in names:
                out.append((s.get("name") or f"Feuil{len(out) + 1}", path))
    if not out:
        sheets = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        out = [(f"Feuil{i + 1}", n) for i, n in enumerate(sheets)]
    return out


def _safe_sheet_name(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^\w .\-]", "_", name).strip()[:31] or "Feuille"
    if not base[0].isalpha():
        base = ("F" + base)[:31]
    try:
        base = clean_sheet_name(base)
    except SheetError:
        base = "Feuille"
    name, i = base, 2
    while name.lower() in taken:
        name, i = f"{base[:27]} ({i})", i + 1
    taken.add(name.lower())
    return name


def import_xlsx_book(data: bytes) -> list[tuple[str, dict[str, str]]]:
    """Toutes les feuilles d'un .xlsx : [(nom, cellules)] dans l'ordre (32 au plus)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise SheetError("fichier Excel illisible (.xlsx attendu ; un vieux .xls doit être réenregistré)") from None
    out: list[tuple[str, dict[str, str]]] = []
    taken: set[str] = set()
    with zf:
        names = set(zf.namelist())
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))  # noqa: S314
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        order = _sheet_order(zf, names)
        if not order:
            raise SheetError("aucune feuille dans ce classeur Excel")
        for name, path in order[:MAX_SHEETS]:
            if zf.getinfo(path).file_size > MAX_IMPORT * 5:
                raise SheetError("feuille Excel trop grosse")
            root = ET.fromstring(zf.read(path))  # noqa: S314
            out.append((_safe_sheet_name(name, taken), _sheet_cells(root, shared)))
    return out


def import_book(filename: str, data: bytes) -> dict[str, Any]:
    """Comme `import_file`, mais un .xlsx garde toutes ses feuilles : {"cells", "sheet_name", "sheets"}."""
    low = filename.lower()
    if len(data) <= MAX_IMPORT and (low.endswith(".xlsx") or low.endswith(".xlsm")):
        sheets = import_xlsx_book(data)
        return {"cells": sheets[0][1], "sheet_name": sheets[0][0], "sheets": dict(sheets[1:])}
    return {"cells": import_file(filename, data), "sheet_name": "Feuil1", "sheets": {}}


def book_cells(book: dict[str, Any]) -> Any:
    """Cellules de la première feuille d'un classeur chargé, avec ses autres feuilles (formules « Feuil2!A1 »)."""
    from modules.data_lab.formula import Cells

    return Cells(book.get("cells") or {}, book.get("sheet_name") or "Feuil1", book.get("sheets") or {})


def import_file(filename: str, data: bytes) -> dict[str, str]:
    if len(data) > MAX_IMPORT:
        raise SheetError("fichier trop gros (20 Mo au plus)")
    low = filename.lower()
    if low.endswith(".xlsx") or low.endswith(".xlsm"):
        return import_xlsx(data)
    if low.endswith((".csv", ".tsv", ".txt")):
        return import_csv(data)
    raise SheetError("format accepté : .csv, .tsv, .txt ou .xlsx")


def export_csv(cells: dict[str, Any], separator: str = ";") -> str:
    sheet = Sheet(cells)
    vals = sheet.values()
    if not vals:
        return ""
    coords = [parse_ref(k) for k in vals]
    max_c, max_r = max(c for c, _ in coords), max(r for _, r in coords)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=separator, lineterminator="\r\n")
    for r in range(max_r + 1):
        row = []
        for c in range(max_c + 1):
            text = display(vals.get(ref_name(c, r)))
            if separator == ";" and isinstance(vals.get(ref_name(c, r)), float):
                text = text.replace(".", ",")
            row.append(text)
        w.writerow(row)
    return buf.getvalue()
