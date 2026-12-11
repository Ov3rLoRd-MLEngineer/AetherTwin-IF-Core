"""Acides polyprotiques : pH exact, formes, titrage à plusieurs équivalences (valeurs des manuels de chimie)."""
from __future__ import annotations

import pytest

from modules.chem_lab import agent
from modules.chem_lab import solutions as s


def test_polyprotic_reduces_to_monoprotic() -> None:
    assert s.polyprotic_ph(0.1, pkas=[4.76])["ph"] == s.solution_ph("acide_faible", 0.1, 4.76)["ph"]
    assert s.polyprotic_ph(0.01, pkas=[-10])["ph"] == pytest.approx(2.0, abs=1e-3)


def test_phosphoric_acid() -> None:
    r = s.polyprotic_ph(0.1, "H3PO4")
    assert r["ph"] == pytest.approx(1.63, abs=0.02)          # valeur classique pour H3PO4 0,1 mol/L
    fractions = [x["fraction"] for x in r["species"]]
    assert sum(fractions) == pytest.approx(1.0, abs=1e-5)
    assert [x["form"] for x in r["species"]] == ["H3A", "H2A-", "HA2-", "A3-"]
    assert fractions[0] > fractions[1] > fractions[2]


def test_distribution_crosses_at_pka() -> None:
    d = s.distribution("H2CO3", points=1401)
    row = min(d["curve"], key=lambda r: abs(r[0] - 6.35))
    assert row[1] == pytest.approx(row[2], abs=0.01)          # au pKa1, H2A et HA- à parts égales


def test_titration_of_phosphoric_acid() -> None:
    t = s.polyprotic_titration(0.1, 10, 0.1, "H3PO4")
    eqs = t["equivalences"]
    assert [e["v_ml"] for e in eqs] == [10.0, 20.0, 30.0]
    assert eqs[0]["ph"] == pytest.approx((2.15 + 7.20) / 2, abs=0.1)   # amphotère H2PO4-
    assert eqs[0]["visible"] and eqs[1]["visible"] and not eqs[2]["visible"]   # pas de 3e saut dans l'eau
    assert t["half_equivalences"][1]["ph"] == pytest.approx(7.20, abs=0.02)
    assert "bleu de bromothymol (BBT)" not in eqs[0]["indicators"]
    assert any("phénolphtaléine" in n or "thymolphtaléine" in n for n in eqs[1]["indicators"])


def test_bad_inputs() -> None:
    with pytest.raises(s.SolutionError):
        s.polyprotic_ph(0.1, "H9X")
    with pytest.raises(s.SolutionError):
        s.polyprotic_ph(0.1, pkas=[7, 2])
    assert s.polyprotic_ph(0.1, pkas="2.5 6")["pkas"] == [2.5, 6.0]


def test_agent_tool() -> None:
    r = agent.call_tool("chem_polyacid", {"concentration": 0.1, "acid": "H3PO4", "v_analyte_ml": 10, "c_titrant": 0.1})
    assert r["ok"] and len(r["result"]["titration"]["equivalences"]) == 3
    assert "all_indicators" not in r["result"]["titration"]
    assert "chem_polyacid" in str(agent.TOOL_SPECS)
