"""Fenêtre du Hub et icône d'AetherTwin : lancement en mode application, repli sur le navigateur, icônes servies."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core import app_window, daemon, hub_window

WEB = Path(__file__).resolve().parents[1] / "core" / "web"


def test_icons_exist_and_every_page_points_to_them() -> None:
    assert (WEB / "logo.ico").read_bytes()[:4] == b"\x00\x00\x01\x00"  # en-tête ICO
    assert (WEB / "logo-256.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    for page in WEB.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert 'href="/static/logo-256.png"' in text, page.name


def test_app_args_open_an_isolated_window(tmp_path: Path) -> None:
    args = app_window.app_args("msedge.exe", "http://127.0.0.1:5750/", tmp_path, (1480, 960))
    assert args[:2] == ["msedge.exe", "--app=http://127.0.0.1:5750/"]
    assert f"--user-data-dir={tmp_path}" in args and "--window-size=1480,960" in args


def test_hub_window_falls_back_to_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(hub_window, "open_app", lambda *a, **k: None)
    monkeypatch.setattr(hub_window.webbrowser, "open", opened.append)
    assert hub_window.open_window(5761) is False
    assert opened == ["http://127.0.0.1:5761/"]


def test_hub_window_brands_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple] = []

    class Proc:
        pid = 4242

    monkeypatch.setattr(hub_window, "open_app", lambda url, profile, size, app_id, name, command: Proc())
    monkeypatch.setattr(hub_window, "brand_window", lambda *a: calls.append(a) or 1)
    assert hub_window.open_window(5750) is True
    assert calls and calls[0][0] == 4242 and calls[0][1] == "AetherTwin.Hub"


def test_brand_window_is_harmless_without_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_window.sys, "platform", "linux")
    assert app_window.brand_window(1, "AetherTwin.Test", "AetherTwin", "x", timeout_s=0.1) == 0


def test_daemon_open_spawns_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    spawned: list[int] = []
    monkeypatch.setattr(hub_window, "spawn", spawned.append)
    daemon.open_dashboard(5750)
    assert spawned == [5750]


def test_favicon_and_png_are_served() -> None:
    from core.api import create_app

    client = TestClient(create_app(daemon.Daemon()))
    icon = client.get("/favicon.ico")
    assert icon.status_code == 200 and icon.headers["content-type"] == "image/x-icon"
    png = client.get("/static/logo-256.png")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    page = client.get("/").text
    assert re.search(r'id="btn-theme"', page) and "Aether<em>Twin</em>" in page


def test_closing_the_window_stops_the_hub() -> None:
    states = iter([False, True, True, False, True, False, False])   # apparaît, se ferme un instant, puis pour de bon
    stopped: list[int] = []
    assert hub_window.stop_hub_when_closed(5761, is_open=lambda: next(states), stop=lambda port: stopped.append(port)
                                           or True, confirm=lambda: True, sleep=lambda s: None,
                                           alive=lambda port: True) is True
    assert stopped == [5761]


def test_answering_no_keeps_the_hub_and_reopens_the_window() -> None:
    """« Non » à la confirmation : le Hub continue, la fenêtre se rouvre ; « Oui » à la fermeture suivante."""
    states = iter([True, False, False, True, False, False])
    answers, stopped, reopened = iter([False, True]), [], []
    assert hub_window.stop_hub_when_closed(
        5761, is_open=lambda: next(states), stop=lambda port: stopped.append(port) or True,
        confirm=lambda: next(answers), reopen=lambda port: reopened.append(port) or True, sleep=lambda s: None,
        alive=lambda port: True) is True
    assert reopened == [5761] and stopped == [5761]


def test_stop_button_closes_the_window_without_asking() -> None:
    """Hub arrêté par son bouton : la fenêtre encore ouverte est fermée, aucune question, rien d'autre d'arrêté."""
    alive = iter([True, False, False])
    closed, asked = [], []
    assert hub_window.stop_hub_when_closed(
        5761, is_open=lambda: True, stop=lambda port: pytest.fail("arrêt demandé deux fois"),
        confirm=lambda: asked.append(1) or True, sleep=lambda s: None, alive=lambda port: next(alive),
        close=lambda: closed.append(1) or 1) is False
    assert closed == [1] and asked == []


def test_window_closed_after_the_hub_stopped_asks_nothing() -> None:
    states = iter([True, False, False])
    asked: list[int] = []
    assert hub_window.stop_hub_when_closed(
        5761, is_open=lambda: next(states), stop=lambda port: pytest.fail("Hub déjà arrêté"),
        confirm=lambda: asked.append(1) or True, sleep=lambda s: None, alive=lambda port: False,
        close=lambda: pytest.fail("fenêtre déjà fermée")) is False
    assert asked == []


def test_hub_is_left_alone_if_the_window_never_appears() -> None:
    stopped: list[int] = []
    assert hub_window.stop_hub_when_closed(5761, is_open=lambda: False, stop=stopped.append,
                                           confirm=lambda: True, sleep=lambda s: None) is False
    assert stopped == []


def test_window_open_looks_for_the_hub_profile(tmp_path: Path) -> None:
    assert hub_window.window_open(tmp_path / "aucun-navigateur-ici") is False
