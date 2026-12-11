"""Classeurs à plusieurs feuilles : références « Feuil2!A1 », enregistrement, import Excel de toutes les feuilles."""
from __future__ import annotations

import io
import zipfile

import pytest

from modules.data_lab import agent
from modules.data_lab.formula import Cells, Sheet, SheetError, display
from modules.data_lab.module import recalc
from modules.data_lab.workbooks import Store, import_book, import_xlsx


def _vals(cells: Cells) -> dict[str, str]:
    return {k: display(v) for k, v in Sheet(cells).values().items()}


def test_cross_sheet_references() -> None:
    cells = Cells({"A1": "=Feuil2!A1*2", "A2": "=SOMME('Mes ventes'!B1:B3)", "A3": "=feuil2!$A$1",
                   "A4": "=Absente!A1"},
                  "Feuil1", {"Feuil2": {"A1": "21"}, "Mes ventes": {"B1": "1", "B2": "2", "B3": "=Feuil2!A1"}})
    assert _vals(cells) == {"A1": "42", "A2": "24", "A3": "21", "A4": "#REF!"}


def test_cycle_between_sheets_and_back_reference() -> None:
    cells = Cells({"A1": "=Feuil2!A1", "B1": "5"}, "Feuil1", {"Feuil2": {"A1": "=Feuil1!A1", "B1": "=Feuil1!B1+1"}})
    assert _vals(cells)["A1"] == "#CYCLE!"
    other = Cells({"C1": "=Feuil2!B1"}, "Feuil1", {"Feuil2": {"B1": "=Feuil1!B1+1"}})
    other["B1"] = "5"
    assert _vals(other)["C1"] == "6"


def test_plain_dict_still_works() -> None:
    assert display(Sheet({"A1": "=2*3"}).value("A1")) == "6"
    assert display(Sheet({"A1": "=Feuil2!A1"}).value("A1")) == "#REF!"


def test_recalc_with_sheets_through_module_payload() -> None:
    from modules.data_lab.module import DataLabModule

    out = DataLabModule.run(object.__new__(DataLabModule), "recalc",
                            {"cells": {"A1": "=Données!A1+1"}, "sheet": "Résumé", "sheets": {"Données": {"A1": "1"}}})
    assert out["values"]["A1"] == ["2", "n"]
    assert recalc({"A1": "3"})["values"]["A1"] == ["3", "n"]


def test_store_keeps_sheets(tmp_path) -> None:
    store = Store(tmp_path)
    store.save("multi", {"A1": "=Feuil2!A1"}, {"sheet_name": "Feuil1", "sheets": {"Feuil2": {"A1": "7"}}})
    book = store.load("multi")
    assert book["sheets"] == {"Feuil2": {"A1": "7"}} and store.list()[0]["sheets"] == 2
    store.save("simple", {"A1": "1"})
    assert "sheets" not in store.load("simple")
    with pytest.raises(SheetError):
        store.save("x", {}, {"sheets": {"feuil1": {}}})          # même nom que la première (casse ignorée)
    with pytest.raises(SheetError):
        store.save("x", {}, {"sheets": {"A!B": {}}})


def test_agent_reads_other_sheets_and_keeps_them(tmp_path) -> None:
    store = Store(tmp_path)
    store.save("multi", {"A1": "=Feuil2!A1*10"}, {"sheets": {"Feuil2": {"A1": "4"}}})
    r = agent.call_tool(store, "data_read_workbook", {"name": "multi"})
    assert r["ok"] and r["result"]["cells"]["A1"]["value"] == "40"
    w = agent.call_tool(store, "data_write_cells", {"name": "multi", "cells": {"B1": "=A1+Feuil2!A1"}})
    assert w["ok"] and w["result"]["written"]["B1"] == "44"
    assert store.load("multi")["sheets"] == {"Feuil2": {"A1": "4"}}


def _xlsx() -> bytes:
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns} {rel}><sheets><sheet name="Synthèse" sheetId="1" r:id="rId2"/>'
                                      f'<sheet name="Data 2026" sheetId="2" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData><row r="1"><c r="A1"><v>12</v></c></row>'
                                               '</sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", f'<worksheet {ns}><sheetData><row r="1"><c r="A1">'
                                               "<f>'Data 2026'!A1*2</f></c></row></sheetData></worksheet>")
    return buf.getvalue()


def test_import_all_xlsx_sheets_in_workbook_order() -> None:
    book = import_book("essai.xlsx", _xlsx())
    assert book["sheet_name"] == "Synthèse" and list(book["sheets"]) == ["Data 2026"]
    assert book["cells"] == {"A1": "='Data 2026'!A1*2"}
    assert _vals(Cells(book["cells"], book["sheet_name"], book["sheets"])) == {"A1": "24"}
    assert import_xlsx(_xlsx()) == book["cells"]
    assert import_book("a.csv", b"1;2\n")["sheets"] == {}
