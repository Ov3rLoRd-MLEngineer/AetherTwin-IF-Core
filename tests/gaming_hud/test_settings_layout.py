"""Paramètres : raccourcis capturés par appui, Hermes / Serveur API exclusifs, onglet Interface."""
from __future__ import annotations

import pygame


def _key(app, key, mod=0):
    app._handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode="", scancode=0))


def test_hotkey_is_captured_by_pressing_it(app) -> None:
    app.open_settings("vision")
    app.draw(app.test_ctx)
    app._start_hotkey_capture("set_hk_capture")
    _key(app, pygame.K_LCTRL, pygame.KMOD_LCTRL)            # modificateur seul : on attend la vraie touche
    assert app._hk_capture == "set_hk_capture"
    _key(app, pygame.K_SCROLLLOCK)
    assert app.inputs["set_hk_capture"] == "ScrollLock" and app._hk_capture is None
    app._start_hotkey_capture("set_hk_capture")
    _key(app, pygame.K_F5, pygame.KMOD_LCTRL | pygame.KMOD_LALT)
    assert app.inputs["set_hk_capture"] == "Ctrl+Alt+F5"
    app._start_hotkey_capture("set_v_ptt")
    app._handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=6, pos=(5, 5)))
    assert app.inputs["set_v_ptt"] == "Mouse4"
    app._start_hotkey_capture("set_hk_capture")
    _key(app, pygame.K_ESCAPE)                               # Échap : annule sans rien changer
    assert app.inputs["set_hk_capture"] == "Ctrl+Alt+F5" and app._hk_capture is None


def test_captured_names_are_understood_by_the_global_hotkeys() -> None:
    from hotkeys import Hotkeys, parse_hotkey
    from voice import ptt_keys

    assert parse_hotkey("ScrollLock") == (0, 0x91)
    assert parse_hotkey("Ctrl+Num5") == (0x2, 0x65)
    assert parse_hotkey("PrintScreen") == (0, 0x2C)
    assert Hotkeys.mouse_binding("Ctrl+Mouse4") == [0x11, 0x05]
    assert Hotkeys.mouse_binding("F9") is None
    assert ptt_keys("Pause") == [0x13]


def test_hermes_and_api_server_are_both_shown_but_exclusive(app) -> None:
    """Serveur API toujours affiché sous Hermes Agent ; quand Hermes est choisi, ses champs sont grisés et inertes."""
    app.open_settings("llm")
    app.modal["mode"] = "api"
    app.draw(app.test_ctx)
    active = len(app._buttons)
    app.modal["mode"] = "hermes"
    app.focus = "set_endpoint"
    app.draw(app.test_ctx)
    assert len(app._buttons) < active                        # boutons et champs de la partie Serveur API coupés
    assert app.focus is None                                 # plus de saisie dans un champ grisé


def test_span_screens_option_is_a_setting(app) -> None:
    app.open_settings("overlay")
    app.draw(app.test_ctx)
    assert app.settings.get("overlay.span_screens", False) is False
    app._toggle_setting("overlay.span_screens")
    assert app.settings.get("overlay.span_screens") is True
