"""Correctifs de WoW Assistant v9 : fermeture, saisie (répétition, curseur, presse-papier, clic droit), mise en page.

    AETHERTWIN_SHOTS=<dossier>  enregistre aussi une capture PNG de chaque écran rendu.
"""
from __future__ import annotations

import os
from pathlib import Path

import clipboard
import pygame
import pytest

SETTINGS_PAGES = ("game", "llm", "overlay", "widgets", "focus", "voice", "vision", "web")


def key(code: int, char: str = "", mod: int = 0):
    return pygame.event.Event(pygame.KEYDOWN, key=code, unicode=char, mod=mod)


def type_text(ui, text: str) -> None:
    for char in text:
        ui._handle_event(key(ord(char), char))
        ui._handle_event(pygame.event.Event(pygame.KEYUP, key=ord(char)))


def shot(ui, name: str) -> None:
    folder = os.environ.get("AETHERTWIN_SHOTS")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        pygame.image.save(ui.screen, str(Path(folder) / f"{name}.png"))


@pytest.fixture
def field(app):
    """Un champ de saisie avec la main, hors de toute modale."""
    app.inputs["champ"] = ""
    app.focus = "champ"
    app.input_box((100, 100, 300, 34), "champ", "…")
    return app


# --------------------------------------------------------------------------- fermeture de la fenêtre
def test_closing_the_main_window_asks_for_confirmation(app) -> None:
    close = pygame.event.Event(pygame.WINDOWCLOSE)  # SDL envoie ceci (et non QUIT) dès qu'il y a 2 fenêtres
    assert app.handle_events([close]) is True       # 1re demande : « Quitter WoW Assistant ? »
    assert app.modal["type"] == "quit"
    # un clic sur la croix = WINDOWCLOSE puis QUIT (vrai WM_CLOSE, vérifié le 23/11) : la question reste posée
    assert app.handle_events([pygame.event.Event(pygame.QUIT)]) is True and app.modal["type"] == "quit"
    assert app.handle_events([close, pygame.event.Event(pygame.QUIT)]) is True and app.modal["type"] == "quit"
    enter = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="")
    assert app.handle_events([enter]) is False                            # seul « Oui » / Entrée quitte


def test_quit_confirmation_no_restores_the_previous_window(app) -> None:
    app.modal = {"type": "compose-test"}
    assert app.handle_events([pygame.event.Event(pygame.QUIT)]) is True
    assert app.modal["type"] == "quit"
    app.close_modal()                                # « Non » / Échap
    assert app.modal == {"type": "compose-test"} and app._quit_now is False
    app.modal = None
    app.request_quit()
    enter = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="")
    assert app.handle_events([enter]) is False       # Entrée : oui


def test_quit_offers_to_close_the_standalone_terminal(app, tmp_path) -> None:
    """Lancé seul : « Fermer aussi le terminal » et « Se souvenir du choix » ; 3 clics la première fois, 2 ensuite."""
    app.request_quit()
    app.draw(app.test_ctx)
    app.close_modal()
    app.standalone_console = True
    app.request_quit()
    m = app.modal
    assert m["close_terminal"] is False and m["remember"] is True
    app.draw(app.test_ctx)
    pygame.image.save(app.screen, os.environ.get("AT_QUIT_SNAP") or str(tmp_path / "quitter.png"))
    m["close_terminal"] = True                       # clic sur la case
    app.confirm_quit()                               # « Oui »
    assert app._quit_now is True and app.keep_terminal is False
    assert app.settings.get("quit.close_terminal") is True
    app._quit_now, app.modal = False, None
    app.request_quit()
    assert app.modal["close_terminal"] is True       # retenu : il ne reste que « Oui »
    app.modal.update(close_terminal=False, remember=False)
    app.confirm_quit()
    assert app.keep_terminal is True and app.settings.get("quit.close_terminal") is None


def test_closing_the_overlay_window_does_not_quit(app) -> None:
    if not app.open_overlay((900, 500), (0, 0)):
        pytest.skip(f"overlay indisponible en mode headless : {app.overlay_error}")
    close_overlay = pygame.event.Event(pygame.WINDOWCLOSE, window=app.overlay_win)
    assert app.handle_events([close_overlay]) is True and app.overlay_on is False
    # l'overlay est seulement masqué : la fenêtre principale doit toujours pouvoir se fermer (après confirmation)
    assert app.handle_events([pygame.event.Event(pygame.WINDOWCLOSE)]) is True and app.modal["type"] == "quit"
    app._quit_now = True                                                  # « Oui »
    assert app.handle_events([]) is False


# --------------------------------------------------------------------------- saisie
def test_typing_cursor_and_editing_keys(field) -> None:
    ui = field
    type_text(ui, "bonjour")
    assert ui.inputs["champ"] == "bonjour"
    ui._handle_event(key(pygame.K_HOME))
    type_text(ui, "x")
    assert ui.inputs["champ"] == "xbonjour"  # insertion à la position du curseur, plus seulement à la fin
    ui._handle_event(key(pygame.K_DELETE))
    assert ui.inputs["champ"] == "xonjour"
    ui._handle_event(key(pygame.K_END))
    ui._handle_event(key(pygame.K_LEFT))
    ui._handle_event(key(pygame.K_BACKSPACE))
    assert ui.inputs["champ"] == "xonjor"  # efface le « u », à gauche du curseur placé avant le « r »


def test_holding_a_key_repeats_it_inside_a_field(field) -> None:
    ui = field
    type_text(ui, "abcdef")
    for _ in range(4):  # touche maintenue : plusieurs KEYDOWN sans KEYUP
        ui._handle_event(key(pygame.K_BACKSPACE))
    assert ui.inputs["champ"] == "ab"
    assert pygame.key.get_repeat() == (400, 35)


def test_held_escape_does_not_quit_after_closing_a_field(field) -> None:
    ui = field
    assert ui._handle_event(key(pygame.K_ESCAPE)) is True and ui.focus is None  # 1er appui : ferme la saisie
    assert ui._handle_event(key(pygame.K_ESCAPE)) is True  # répétition de la touche maintenue : ignorée
    ui._handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_ESCAPE))
    assert ui._handle_event(key(pygame.K_ESCAPE)) is False  # nouvel appui hors saisie : demande à quitter


def test_number_keys_do_not_repeat_tab_switches(app) -> None:
    switched = []
    app._switch_tab = switched.append
    for _ in range(3):
        app._handle_event(key(pygame.K_2, "2"))
    assert switched == [1]


def test_ctrl_a_c_x_v(field) -> None:
    ui = field
    previous = clipboard.get_text()
    try:
        type_text(ui, "texte à copier")
        ui._handle_event(key(pygame.K_c, "\x03", pygame.KMOD_LCTRL))
        assert clipboard.get_text() == "texte à copier" and ui.inputs["champ"] == "texte à copier"
        ui._handle_event(key(pygame.K_a, "\x01", pygame.KMOD_LCTRL))
        assert ui.select_all == "champ"
        type_text(ui, "Z")  # taper remplace la sélection
        assert ui.inputs["champ"] == "Z"
        ui._handle_event(key(pygame.K_v, "\x16", pygame.KMOD_LCTRL))
        assert ui.inputs["champ"] == "Ztexte à copier"
        ui._handle_event(key(pygame.K_x, "\x18", pygame.KMOD_LCTRL))
        assert ui.inputs["champ"] == "" and clipboard.get_text() == "Ztexte à copier"
        ui._handle_event(key(pygame.K_INSERT, "", pygame.KMOD_LSHIFT))  # Maj+Inser colle aussi
        assert ui.inputs["champ"] == "Ztexte à copier"
    finally:
        clipboard.set_text(previous)


def test_paste_is_cleaned_and_limited(field) -> None:
    ui = field
    previous = clipboard.get_text()
    try:
        clipboard.set_text("ligne 1\r\nligne 2\t" + "x" * 500)
        ui.edit_action("paste", "champ")
        assert "\n" not in ui.inputs["champ"] and "\t" not in ui.inputs["champ"]
        assert ui.inputs["champ"].startswith("ligne 1 ligne 2") and len(ui.inputs["champ"]) == 200
    finally:
        clipboard.set_text(previous)


def test_altgr_characters_are_typed_not_taken_as_shortcuts(field) -> None:
    ui = field
    altgr = pygame.KMOD_LCTRL | pygame.KMOD_RALT  # AltGr sous Windows
    ui._handle_event(key(pygame.K_0, "@", altgr))
    ui._handle_event(key(pygame.K_v, "v", 0))
    assert ui.inputs["champ"] == "@v"


def test_masked_field_is_never_copied(app) -> None:
    previous = clipboard.get_text()
    try:
        clipboard.set_text("avant")
        app.inputs["cle"] = "valeur-secrete"
        app.focus = "cle"
        app.input_box((100, 100, 300, 34), "cle", "…", mask=True)
        app._handle_event(key(pygame.K_c, "\x03", pygame.KMOD_LCTRL))
        app._handle_event(key(pygame.K_x, "\x18", pygame.KMOD_LCTRL))
        assert clipboard.get_text() == "avant" and app.inputs["cle"] == "valeur-secrete"
        app._handle_event(key(pygame.K_v, "\x16", pygame.KMOD_LCTRL))  # coller dans un champ masqué reste possible
        assert app.inputs["cle"] == "valeur-secreteavant"
    finally:
        clipboard.set_text(previous)


def test_long_text_scrolls_so_the_cursor_stays_visible(field) -> None:
    ui = field
    ui.inputs["champ"] = "m" * 150
    ui._caret = ("champ", 150)
    ui.screen.cut.clear()
    ui.input_box((100, 100, 300, 34), "champ", "…")
    assert ui._input_rects["champ"][3] > 0  # le début du texte a défilé
    assert ui.screen.cut == []  # et rien ne dépasse du champ


def test_right_click_menu_cut_copy_paste(app) -> None:
    ui = app
    previous = clipboard.get_text()
    try:
        ui.open_settings("llm")
        ui.draw(ui.test_ctx)
        name, (_win, rect, _frame, _start) = next((k, v) for k, v in ui._input_rects.items() if v[2] == ui._frame)
        ui.inputs[name] = "http://127.0.0.1:11434"
        right = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=rect.center)
        ui._handle_event(right)
        assert ui._menu and ui._menu["key"] == name and ui.focus == name
        ui.draw(ui.test_ctx)
        shot(ui, "menu_clic_droit")
        menu = ui._menu["rect"]

        def click_item(index: int) -> None:
            ui.draw(ui.test_ctx)
            pos = (ui._menu["rect"].x + 30, ui._menu["rect"].y + 4 + index * 28 + 14)
            ui._handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))

        click_item(1)  # Copier
        assert clipboard.get_text() == "http://127.0.0.1:11434" and ui._menu is None and ui.focus == name
        ui._handle_event(right)
        click_item(0)  # Couper
        assert ui.inputs[name] == ""
        ui._handle_event(right)
        click_item(2)  # Coller
        assert ui.inputs[name] == "http://127.0.0.1:11434"
        ui._handle_event(right)
        click_item(3)  # Tout sélectionner
        assert ui.select_all == name
        assert menu.right <= ui.W and menu.bottom <= ui.H
        # un clic droit ailleurs que sur un champ n'ouvre rien
        ui._handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=(5, 5)))
        assert ui._menu is None
    finally:
        clipboard.set_text(previous)


def test_click_places_the_cursor(field) -> None:
    ui = field
    ui.inputs["champ"] = "abcdefgh"
    ui.input_box((100, 100, 300, 34), "champ", "…")
    width = ui.fonts["small"].size("abc")[0]
    ui._focus_input("champ", 100 + 8 + width + 1)
    assert ui._caret == ("champ", 3)


# --------------------------------------------------------------------------- clés API
@pytest.mark.parametrize(("page", "field_key", "path"), [("llm", "set_key", "llm.api_key"),
                                                         ("voice", "set_v_stt_key", "voice.stt.api_key")])
def test_clear_button_removes_the_api_key_from_the_settings_file(app, page: str, field_key: str, path: str) -> None:
    import json

    app.settings.set(path, "cle-de-test-a-effacer")
    app.settings.save()
    assert "cle-de-test-a-effacer" in Path(app.settings.path).read_text(encoding="utf-8")
    app.open_settings(page)
    app.draw(app.test_ctx)
    app.draw(app.test_ctx)
    _win, field_rect, _frame, _start = app._input_rects[field_key]
    button = next(rect for rect, _fn in app._buttons
                  if rect.y == field_rect.y and rect.x > field_rect.right and rect.w < 50)
    assert button.x - field_rect.right < 20  # le bouton « × » est collé au champ de la clé
    app._handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=button.center))
    assert app.inputs[field_key] == "" and app.settings.get(path, "") == ""
    stored = Path(app.settings.path).read_text(encoding="utf-8")
    assert "cle-de-test-a-effacer" not in stored and json.loads(stored)  # effacée du fichier, sans « Enregistrer »


# --------------------------------------------------------------------------- voix
def test_faster_whisper_never_receives_an_api_model_name(tmp_path: Path) -> None:
    import voice

    assert voice.faster_whisper_model("", "whisper-1") == "small"  # « whisper-1 » est un nom d'API : refusé
    assert voice.faster_whisper_model("medium", "whisper-1") == "medium"
    assert voice.faster_whisper_model("", "") == "small"
    assert voice.faster_whisper_model("", "Systran/faster-whisper-small") == "Systran/faster-whisper-small"
    assert voice.faster_whisper_model("", str(tmp_path)) == str(tmp_path)  # dossier de modèle local
    assert "whisper-1" not in voice.FASTER_WHISPER_MODELS


def test_missing_package_message_names_the_python_actually_running(monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins
    import sys

    import settings as settings_mod
    import voice
    import webwidget

    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    assert f"({version})" in webwidget.EXIT_MESSAGES[3] and f'"{sys.executable}" -m pip install pywebview' in \
        webwidget.EXIT_MESSAGES[3]
    real_import = builtins.__import__

    def no_faster_whisper(name, *args, **kwargs):
        if name == "faster_whisper":
            raise ImportError("absent")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_faster_whisper)
    with pytest.raises(RuntimeError, match=rf"py -{version} -m pip install faster-whisper"):
        voice.Transcriber(settings_mod.Settings(path="inexistant.json"))._faster(b"")


def test_empty_api_address_falls_back_to_local_faster_whisper(monkeypatch) -> None:
    import settings as settings_mod
    import voice

    s = settings_mod.Settings(path="inexistant.json")
    s.set("voice.stt.backend", "api")
    s.set("voice.stt.endpoint", "")
    t = voice.Transcriber(s)
    monkeypatch.setattr(voice.Transcriber, "faster_whisper_installed", staticmethod(lambda: True))
    assert t.backend() == "faster-whisper" and t.is_configured()      # réglage par défaut
    s.set("voice.stt.endpoint", "http://127.0.0.1:5760/v1")
    assert t.backend() == "api"                                         # une adresse donnée est respectée
    s.set("voice.stt.endpoint", "")
    monkeypatch.setattr(voice.Transcriber, "faster_whisper_installed", staticmethod(lambda: False))
    assert t.backend() == "api" and not t.is_configured()
    with pytest.raises(RuntimeError, match="aucune adresse de serveur"):
        t.transcribe(b"")


def test_faster_whisper_falls_back_to_cpu_without_cuda_libraries(monkeypatch) -> None:
    import sys
    import types

    import settings as settings_mod
    import voice

    devices = []

    class FakeModel:
        def __init__(self, name, device="auto", compute_type="default"):
            self.device = device
            devices.append(device)

        def transcribe(self, path, language=None, **kwargs):
            if self.device != "cpu":
                raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
            return [types.SimpleNamespace(text=" Bonjour Hermes ")], None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(voice, "cuda_usable", lambda: True)          # carte vue, mais une autre DLL manque
    s = settings_mod.Settings(path="inexistant.json")
    s.set("voice.stt.backend", "faster-whisper")
    t = voice.Transcriber(s)
    assert t.transcribe(b"RIFF") == "Bonjour Hermes" and devices == ["cuda", "cpu"]
    assert t.transcribe(b"RIFF") == "Bonjour Hermes" and devices == ["cuda", "cpu"]   # le modèle CPU est gardé
    assert t.last_device == "processeur"


def test_whisper_phantom_lines_never_reach_hermes() -> None:
    import voice

    for phantom in ("Sous-titres réalisés par l'Amara.org", "Sous-titrage ST' 501", "Merci d'avoir regardé !",
                    "Thank you for watching.", "...", "", "  "):
        assert voice.is_phantom(phantom), phantom
    for real in ("Hermes, quelle est ma prochaine quête ?", "Où sont les sous-titres du jeu ?", "Merci Hermes"):
        assert not voice.is_phantom(real), real

    class Fake:
        def transcribe(self, wav):
            return "Sous-titres réalisés par la communauté d'Amara.org"

    v = voice.VoiceManager(_FakeSettings(), transcriber=Fake())
    v._transcribing = 1
    v._transcribe(b"", False)
    assert v.poll() == [("error", "Aucune parole reconnue (bruit ou silence)")]


class _FakeSettings:
    def __init__(self):
        self.values = {}

    def get(self, key, default=None):
        return self.values.get(key, default)


def test_spoken_answers_button_sits_under_the_chat_and_toggles_the_setting(app) -> None:
    import pygame
    import widgets_builtin as wb

    app.settings.set("voice.speak_answers", False)
    app._buttons = []
    wb.draw_assistant(app, app.test_ctx, (20, 20, 700, 400))
    found = [(rect, fn) for rect, fn in app._buttons if rect.h == 24 and rect.right == 720]
    assert found, "bouton Réponse vocale absent sous Stop / Effacer"
    found[0][1]()
    assert app.settings.get("voice.speak_answers") is True
    stopped = []
    app.voice.stop_speaking = lambda: stopped.append(1)
    wb.toggle_spoken_answers(app)
    assert app.settings.get("voice.speak_answers") is False and stopped == [1]
    assert isinstance(found[0][0], pygame.Rect)


def test_faster_whisper_model_is_chosen_with_buttons(app) -> None:
    app.settings.set("voice.stt.backend", "faster-whisper")
    app.open_settings("voice")
    app.draw(app.test_ctx)
    app.screen.cut.clear()
    app.draw(app.test_ctx)
    shot(app, "parametres_voice_faster_whisper")
    assert app.screen.cut == []
    assert app.settings.get("voice.stt.fw_model") == "small"  # valeur par défaut valide
    drawn_now = {k for k, v in app._input_rects.items() if v[2] == app._frame}
    assert "set_v_stt_model" not in drawn_now  # plus de champ libre où taper un nom de modèle invalide


def test_long_status_message_does_not_overlap_the_footer(app) -> None:
    app.open_settings("voice")
    app.modal["status"] = ("Invalid model size 'whisper-1', expected one of: tiny.en, tiny, base.en, base, "
                           "small.en, small, medium.en, medium, large-v1, large-v2, large-v3")
    app.modal["status_ok"] = False
    app.draw(app.test_ctx)
    app.screen.blits.clear()
    app.screen.shown.clear()
    app.draw(app.test_ctx)
    shot(app, "parametres_voice_message_long")
    left_edge, bottom = (app.W - 960) // 2, (app.H - 780) // 2 + 780  # cadre de la fenêtre de paramètres
    row = sorted((r for r in app.screen.shown       # un texte masqué par le défilement ne chevauche rien
                  if bottom - 62 <= r.y <= bottom - 36 and left_edge <= r.x <= left_edge + 960 and r.h < 30),
                 key=lambda r: r.x)
    assert len(row) >= 4  # « Enregistrer », « Fermer », le message, la mention de droite
    for left, right in zip(row, row[1:], strict=False):
        assert left.right <= right.left, f"deux textes se chevauchent en bas de la fenêtre : {left} / {right}"


# --------------------------------------------------------------------------- mise en page
@pytest.mark.parametrize("page", SETTINGS_PAGES)
def test_settings_pages_have_no_text_cut_or_overflowing(app, page: str) -> None:
    app.open_settings(page)
    app.draw(app.test_ctx)  # première image : mesure de la hauteur du contenu
    app.screen.cut.clear()
    app.draw(app.test_ctx)
    shot(app, f"parametres_{page}")
    assert app.screen.cut == [], f"page « {page} » : éléments coupés horizontalement {app.screen.cut}"


def test_toolbar_shows_every_button_entirely(app) -> None:
    if not app.open_overlay((1280, 720), (0, 0)):
        pytest.skip(f"overlay indisponible en mode headless : {app.overlay_error}")
    spy = type(app.screen)((1280, 720))
    app._ctx_store["overlay"]["screen"] = spy
    app.draw_overlay(app.test_ctx)
    app.draw_overlay(app.test_ctx)  # la barre s'élargit à la première image si besoin
    spy.cut.clear()
    app.draw_overlay(app.test_ctx)
    folder = os.environ.get("AETHERTWIN_SHOTS")
    if folder:
        pygame.image.save(spy, str(Path(folder) / "overlay_barre.png"))
    bar = app.manager.layout["barre"]
    assert spy.cut == [], f"éléments coupés dans l'overlay : {spy.cut}"
    labels_right = max(rect.right for rect, _fn in app._ctx_store["overlay"]["_buttons"] if rect.y < bar["y"] + 40
                       and rect.y >= bar["y"])
    assert labels_right <= bar["x"] + bar["w"], "un bouton de la barre d'outils dépasse de la barre"


def test_several_ai_servers_can_be_saved_toggled_and_queried(app, monkeypatch) -> None:
    """Plusieurs serveurs IA : liste enregistrée, actif / inactif, modèles de chaque serveur actif ; choisir un
    modèle sélectionne aussi son serveur (demande d'Ov3rLoRd, 22/11)."""
    import llm
    import ui as ui_mod

    asked = []

    def fake_list(url, key=""):
        asked.append(url)
        return ({"http://127.0.0.1:5750": ["qwen3-27b:latest"], "http://127.0.0.1:11434/v1": ["llava:34b"]}
                .get(url, []), "" if "5750" in url or "11434" in url else "injoignable")

    monkeypatch.setattr(ui_mod, "list_models_at", fake_list)
    app.open_settings("llm")
    app.inputs["set_endpoint"] = "http://127.0.0.1:5750"
    app._add_server()
    app.inputs["set_endpoint"] = "http://127.0.0.1:11434/v1"
    app._add_server()
    app._add_server()  # déjà présent : pas de doublon
    app.inputs["set_endpoint"] = "http://127.0.0.1:9999"
    app._add_server()
    assert [s["url"] for s in app.settings.get("llm.servers")] == [
        "http://127.0.0.1:5750", "http://127.0.0.1:11434/v1", "http://127.0.0.1:9999"]
    app._toggle_server(2)  # le serveur 9999 n'est plus interrogé
    app.inputs["set_endpoint"] = "http://127.0.0.1:5750"
    app._load_models()
    while not app.modal["bg"]["done"]:
        pass
    app.draw(app.test_ctx)
    assert sorted(asked) == ["http://127.0.0.1:11434/v1", "http://127.0.0.1:5750"]
    assert ("llava:34b", "http://127.0.0.1:11434/v1", "") in app.modal["models"]
    assert "2 serveur(s)" in app.modal["status"]
    app.draw(app.test_ctx)
    shot(app, "settings_llm_servers")
    assert app.settings.get("llm.servers")[0]["provider"] == "Hub AetherTwin"
    assert "Ollama" in app.modal["providers"].values()
    app._cycle_provider(0)
    assert app.settings.get("llm.servers")[0]["provider"] == "Strata"
    app._use_server(1)
    assert app.inputs["set_endpoint"] == "http://127.0.0.1:11434/v1"
    app._remove_server(2)
    assert len(app.settings.get("llm.servers")) == 2
    assert llm.enabled_servers(app.settings, "http://127.0.0.1:5750/")[0]["url"] == "http://127.0.0.1:5750"


def test_strata_server_is_one_click_and_local(app) -> None:
    """Strata (moteur des gros modèles MoE, 23/11) : un bouton l'ajoute une seule fois, sur 127.0.0.1:8090."""
    import llm

    assert llm.guess_provider(llm.STRATA_ENDPOINT) == "Strata" and llm.STRATA_ENDPOINT.startswith("http://127.0.0.1:")
    assert llm.guess_provider("http://127.0.0.1:8080/v1") == "Open WebUI"
    app.open_settings("llm")
    app._add_strata()
    app._add_strata()
    servers = app.settings.get("llm.servers")
    assert servers == [{"url": llm.STRATA_ENDPOINT, "api_key": "", "enabled": True, "provider": "Strata"}]
    app.draw(app.test_ctx)
    shot(app, "settings_llm_strata")


# ------------------------------------------------------------- fenêtre redimensionnable, onglets déplaçables
def test_window_resize_relayouts_instead_of_stretching(app) -> None:
    assert app.dashboard_columns() == ((20, 460), (496, 460), (972, 628))   # 1620 px : la mise en page d'origine
    app._handle_event(pygame.event.Event(pygame.WINDOWSIZECHANGED, x=1920, y=1080))
    assert (app.W, app.H) == (1920, 1080) and app.BOTTOM == 1080 - app.BOTTOM_MARGIN
    (x1, w1), (x2, w2), (x3, w3) = app.dashboard_columns()
    assert w1 == w2 > 460 and w3 > 628 and x3 + w3 == 1920 - 20                # tout s'élargit, jusqu'au bord
    assert app.settings.get("app.size") == [1920, 1080]
    app.screen = pygame.Surface((app.W, app.H))
    app.draw(app.test_ctx)                                                      # se dessine à la nouvelle taille
    app._handle_event(pygame.event.Event(pygame.WINDOWSIZECHANGED, x=800, y=500))
    assert (app.W, app.H) == (app.MIN_W, app.MIN_H)                             # jamais sous le minimum


def test_saved_size_and_tab_order_are_validated() -> None:
    from ui import UI

    class Store(dict):
        def get(self, key, default=None):
            return super().get(key, default)

    assert UI.saved_size(Store({"app.size": [2000, 1100]})) == (2000, 1100)
    assert UI.saved_size(Store({"app.size": [100, 100]})) == (UI.MIN_W, UI.MIN_H)
    assert UI.saved_size(Store({"app.size": "grand"})) == (1620, 860)
    assert UI.saved_tab_order(Store({"ui.tab_order": [2, 0, 1]}), 3) == [2, 0, 1]
    assert UI.saved_tab_order(Store({"ui.tab_order": [0, 0, 1]}), 3) == [0, 1, 2]   # onglet en double : ignoré
    assert UI.saved_tab_order(Store({"ui.tab_order": [1, 0]}), 3) == [1, 0, 2]      # nouvel onglet : à la fin


def test_ctrl_drag_moves_a_tab_and_keeps_it(app, monkeypatch) -> None:
    first, second, third = (rect for rect, _ in app._tab_rects[:3])
    moved = app.tab_order[0]
    monkeypatch.setattr(pygame.key, "get_mods", lambda: pygame.KMOD_LCTRL)
    active = app.active_tab
    app._handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=first.center))
    assert app.active_tab == active                     # Ctrl + clic ne change pas d'onglet : il le saisit
    app._handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(third.centerx + 1, third.centery), rel=(0, 0),
                                         buttons=(1, 0, 0)))
    app.draw(app.test_ctx)                              # le repère doré se dessine pendant le déplacement
    app._handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(third.centerx + 1, third.centery)))
    assert app.tab_order[2] == moved and app._tab_drag is None
    assert app.settings.get("ui.tab_order") == app.tab_order
    monkeypatch.setattr(pygame.key, "get_mods", lambda: 0)
    app._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_3, mod=0, unicode="3"))
    assert app.active_tab == moved                      # la touche 3 suit l'ordre affiché


# ------------------------------------------------------------- plantage aléatoire dans python311.dll (23-28/11)
def test_main_window_object_is_kept_for_window_events(app) -> None:
    """pygame 2.6 donne aux événements de fenêtre l'objet `Window` rangé dans la fenêtre SDL : il doit rester vivant.
    Avec un objet temporaire, `event.window` pointait vers une mémoire réutilisée (constaté : un float)."""
    from pygame._sdl2.video import Window

    window = app.app_sdl_window()
    app.move_app((40, 40))
    assert app.app_sdl_window() is window and app.app_window_position() is not None
    pygame.display.set_caption("essai")
    for event in pygame.event.get():
        if getattr(event, "window", None) is not None:
            assert isinstance(event.window, Window)


def test_no_temporary_window_object_in_the_app() -> None:
    app_dir = Path(__file__).resolve().parents[2] / "modules" / "gaming_hud" / "app"
    calls = [f"{path.name}:{n}" for path in app_dir.glob("*.py")
             for n, line in enumerate(path.read_text("utf-8").splitlines(), 1)
             if "Window.from_display_module()" in line and "self._app_window = " not in line
             and not line.lstrip().startswith(("#", "(`", "\"", "'")) and "`" not in line]
    assert not calls, f"objet Window temporaire (plantage) : {calls} — utiliser UI.app_sdl_window()"


def test_hovering_tooltips_never_stops_the_app(app, monkeypatch) -> None:
    """Survol des infobulles de chaque onglet (dont la barre d'onglets) : aucune ne doit lever d'exception.
    Le 28/11, l'infobulle des onglets était une chaîne et arrêtait l'appli au premier survol."""
    for index in range(len(app.TABS)):
        app._switch_tab(index)
        monkeypatch.setattr(app, "mouse_pos", lambda: (-9999, -9999))
        app.draw(app.test_ctx)
        rects = [pygame.Rect(rect) for rect, _ in app._tips]
        for rect in rects[:: max(1, len(rects) // 12)] + [r for r, _ in app._tab_rects[:2]]:
            monkeypatch.setattr(app, "mouse_pos", lambda r=rect: r.center)
            app.draw(app.test_ctx)


# ------------------------------------------------------------- onglet Personnage : hauteurs selon le contenu
def test_split_column_shares_space_by_content() -> None:
    from ui import UI

    assert UI.split_column(500, [(100, 150), (100, 200)], gap=10) == [220, 270]   # tout tient : 70 de plus chacun
    tight = UI.split_column(300, [(100, 300), (100, 140)], gap=10)              # trop court : selon le manque
    assert sum(tight) == 290 and tight[0] > tight[1] >= 100
    assert sum(UI.split_column(150, [(100, 120), (100, 120)], gap=10)) == 140   # sous les minimums : ça tombe juste


def test_dashboard_panels_fill_the_column_exactly(app) -> None:
    for size in ((1440, 1400), (1440, 820), (1920, 1080)):
        app._handle_event(pygame.event.Event(pygame.WINDOWSIZECHANGED, x=size[0], y=size[1]))
        left, middle = app.dashboard_heights(app.test_ctx)
        body = app.BOTTOM - app.TOP
        assert sum(left) + 2 * app.PANEL_GAP == body and sum(middle) + app.PANEL_GAP == body


@pytest.mark.parametrize("size", [(1440, 820), (1620, 900), (1920, 1080)])
def test_tab_bar_and_header_never_overlap(app, size) -> None:
    """Police des titres plus large : les onglets tiennent dans la fenêtre sans se chevaucher, et l'état de la
    synchronisation s'arrête avant le titre « WoW Assistant - AetherTwin »."""
    app._handle_event(pygame.event.Event(pygame.WINDOWSIZECHANGED, x=size[0], y=size[1]))
    app.screen = pygame.Surface((app.W, app.H))
    app.test_ctx.status_lines = ["Fichier SavedVariables lu il y a 48 min  |  Sync auto désactivée (/ha auto 5)" * 6]
    app.draw(app.test_ctx)
    rects = sorted(r for r, _ in app._tab_rects)
    assert len(rects) == len(app.TABS) and rects[-1].right <= app.W - 20
    assert all(a.right <= b.left for a, b in zip(rects, rects[1:], strict=False))
    assert all(r.w >= 36 for r in rects)
    status = [r for r, tip in app._tips if r.top < app.HEADER_LINE and isinstance(tip, dict)
              and "Sync" in tip["rows"][0][0]]
    assert status and status[0].left >= app._row2_left                     # raccourcie, texte entier au survol
    assert status[0].top >= app.HEADER_ROW2                                 # 2e ligne : sous le titre et les boutons
    assert app.TOP > app.HEADER_LINE and rects[-1].bottom <= app.H         # contenu sous l'en-tête, onglets en bas


def test_tab_widths_trim_the_widest_first() -> None:
    from ui import UI

    assert UI.tab_widths([50, 60, 70], 40, 300) == [50, 60, 70]
    assert UI.tab_widths([50, 200, 70], 40, 250) == [50, 130, 70]           # les libellés courts restent entiers
    assert sum(UI.tab_widths([300] * 5, 40, 200)) == 200


def test_gold_titles_use_the_title_font(app) -> None:
    rect = app.text("Quêtes (6/35)", "medium", "gold", (100, 100), anchor="center", shadow=True)
    assert rect.w == app.title_width("Quêtes (6/35)", "medium")
    assert ("Quêtes (6/35)", "medium", None) in app._cache["titles"]


def test_overlay_frames_have_no_translucent_edge(app) -> None:
    """En overlay, le magenta est rendu transparent : un pixel à demi transparent dessus deviendrait un halo violet.
    Le cadre de l'overlay n'a donc que des pixels pleins ou vides (pas d'ombre douce)."""
    surf = app._frame_surface(220, 120, shadow=False)
    alphas = {surf.get_at((x, y)).a for x in range(surf.get_width()) for y in range(surf.get_height())}
    assert alphas <= {0, 255}
    shadowed = app._frame_surface(220, 120)
    assert any(0 < shadowed.get_at((x, y)).a < 255 for x in range(0, 236, 3) for y in range(0, 136, 3))


def test_open_webui_address_follows_the_port_that_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    import settings as settings_mod
    import webwidget

    st = settings_mod.Settings()
    st.set("web.openwebui_url", "http://localhost:3000")
    host = webwidget.WebHost(st)
    monkeypatch.setattr(webwidget, "port_open", lambda port, *a, **k: int(port) == 8080)
    assert host.resolve_url("openwebui", "http://localhost:3000") == "http://127.0.0.1:8080"
    assert st.get("web.openwebui_url") == "http://127.0.0.1:8080"
    assert host.resolve_url("video", "https://www.youtube.com") == "https://www.youtube.com"
    monkeypatch.setattr(webwidget, "port_open", lambda port, *a, **k: True)
    assert host.resolve_url("openwebui", "http://localhost:3000") == "http://localhost:3000"   # répond : gardée


def test_hermes_answer_text_can_be_selected_and_copied(app, monkeypatch: pytest.MonkeyPatch) -> None:
    import chatview
    import clipboard

    copied = []
    monkeypatch.setattr(clipboard, "set_text", lambda text: copied.append(text))
    app.chat.messages = [{"role": "user", "text": "qui ai-je noté ?"},
                         {"role": "assistant", "text": "Garviel Krasus : sympa, croisé à Hurlevent."}]
    area = pygame.Rect(20, 20, 420, 300)
    chatview.draw_transcript(app, app.chat, area, "w_chat")
    lines = app._sel_regions["w_chat"][2]
    row = next(i for i, line in enumerate(lines) if line[0].startswith("Garviel"))
    _t, font, x, y, h = lines[row]
    start = (x + 1, y + h // 2)
    end = (x + app.width("Garviel Krasus", font) + 1, y + h // 2)
    app._handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=start))
    app._handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=end, rel=(0, 0), buttons=(1, 0, 0)))
    app._handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=end))
    assert app.selected_text() == "Garviel Krasus"
    app._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c, mod=pygame.KMOD_LCTRL, unicode="c"))
    assert copied == ["Garviel Krasus"]
    # clic droit sans sélection : tout le fil
    app._selection = None
    app._handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=start))
    assert "qui ai-je noté ?" in copied[-1] and "Hurlevent" in copied[-1]


def test_metal_theme_and_toolbar_medallion(app) -> None:
    from theme import METALS, C

    assert app.metal == "or" and C["gold"] == METALS["or"]["gold"]
    app.set_metal("argent")
    assert app.settings.get("ui.metal") == "argent" and C["gold"] == METALS["argent"]["gold"]
    assert type(app).BRONZE == METALS["argent"]["frame"]
    medal = app.medallion(51)
    assert medal.get_size() == (51, 51) and medal.get_at((25, 1))[3] > 0      # anneau en haut
    # barre : médaillon = poignée, bord droit = redimensionner, boutons répartis sur la largeur
    manager = app.manager
    entry = manager.layout["barre"]
    entry["enabled"], entry["w"] = True, 1000
    app.mode_override = None
    manager.draw(app, app.test_ctx)
    kinds = {kind for _rect, wid, kind in manager._hits if wid == "barre"}
    assert {"title", "resize", "body"} <= kinds
    app.set_metal("or")


def test_game_money_codes_become_coins(app) -> None:
    from theme import money_from_wow_text

    text = (r"3200|TInterface\MoneyFrame\UI-GoldIcon:0:0:2:0|t 24|TInterface\MoneyFrame\UI-SilverIcon:0:0:2:0|t "
            r"13|TInterface\MoneyFrame\UI-CopperIcon:0:0:2:0|t")
    assert money_from_wow_text(text) == 3200 * 10000 + 24 * 100 + 13
    assert money_from_wow_text("1195") is None and money_from_wow_text("12 victoires") is None
    width = app.money(32002413, "small", (500, 10))
    assert width > 0 and app.coin("gold", 10).get_size() == (10, 10)
    assert app.money(0, "small", (500, 10)) > 0                       # « 0 » et une pièce de cuivre


def test_notebook_question_points_hermes_to_the_players_tool(app) -> None:
    sent = []

    class FakeLLM:
        def is_configured(self):
            return True

        def ask(self, prompt, images=None, history=None):
            sent.append(prompt)
            return None

    chat = app.chat
    chat.llm, chat.include_player = FakeLLM(), True
    chat.uses_hermes = lambda: False
    chat.submit("qui ai-je noté dans le carnet ?", app.test_ctx)
    assert "wow_players" in sent[-1] and "Contexte joueur" in sent[-1]
    chat.job = None
    chat.submit("que faire maintenant ?", app.test_ctx)
    assert "wow_players" not in sent[-1]


def test_toy_detail_shows_wowhead_effect_and_flavor_text(tmp_path) -> None:
    import json as json_mod

    from wowhead import ItemTexts, tooltip_lines

    html = ('<table><tr><td><b class="q3">Frenzyheart Brew</b><br>Jouet<br>'
            '<span class="q2">Utilisation : Vous rend ivre de bonheur.</span><br>'
            '<span class="q">« Une bi&egrave;re fruit&eacute;e. »</span></td></tr></table>')
    assert tooltip_lines(html) == ["Jouet", "Utilisation : Vous rend ivre de bonheur.", "« Une bière fruitée. »"]
    calls = []

    def fetch(url):
        calls.append(url)
        return json_mod.dumps({"tooltip": html}).encode("utf-8")

    texts = ItemTexts(str(tmp_path / "t.json"), enabled=True, fetch=fetch)
    texts._load(38294, texts._key(38294))
    assert "locale=2" in calls[0] and texts.get(38294)[1].startswith("Utilisation")
    again = ItemTexts(str(tmp_path / "t.json"), enabled=False)
    assert again.get(38294) == texts.get(38294)                       # gardé sur disque


def test_reputations_fold_by_expansion_with_badges_emblems_and_currency_icons(app) -> None:
    import tabs_data

    assert tabs_data.expansion_badge("The War Within")[0] == "TWW"
    assert tabs_data.expansion_badge("Légion")[0] == "LEG" and tabs_data.expansion_badge("Autres") is None
    data = app.test_ctx.data
    data.factions = [{"name": "Les Assemblées de la terre", "group": "The War Within", "kind": "renown", "cur": 5,
                      "max": 10, "label": "Renom 3", "reaction": 5},
                     {"name": "Cénarion", "group": "Classique", "kind": "normal", "cur": 1, "max": 3, "reaction": 6}]
    data.currencies = [{"id": 3008, "name": "Valorstones", "group": "The War Within", "quantity": 12, "max": 2000}]
    asked = []
    app.icon = lambda kind, ident, rect, **kw: asked.append((kind, ident))
    rect = (0, 0, 1600, 900)
    tabs_data.draw_reputations(app, app.test_ctx, rect)
    assert ("currency", 3008) in asked
    assert ("emblem", "Cénarion") in {k[:2] for k in app._cache if isinstance(k, tuple)}
    rows = tabs_data._grouped(data.factions, "")
    shown, counts, collapsed = tabs_data._collapsible(app, "rep_collapsed", rows)
    assert len(shown) == 4 and counts["The War Within"] == 1
    tabs_data._toggle(collapsed, "Classique")()
    shown, _counts, _c = tabs_data._collapsible(app, "rep_collapsed", rows)
    assert [e if k == "group" else e["name"] for k, e in shown] == ["The War Within", "Les Assemblées de la terre",
                                                                    "Classique"]
    tabs_data.draw_reputations(app, app.test_ctx, rect)                # replié : se dessine sans erreur


def test_equipment_slots_follow_window_size_and_character_has_portrait(app) -> None:
    import widgets_builtin as wb

    small, pos_small, _m = wb.equipment_layout((0, 0, 260, 470))
    big, pos_big, model = wb.equipment_layout((0, 0, 520, 900))
    assert big > small and pos_big[10][0] == 520 - big                 # colonne droite collée au bord
    assert pos_big[16][1] > pos_big[9][1] and model[2] > 200           # armes sous la dernière ligne, modèle au centre
    wb.draw_equipment(app, app.test_ctx, (0, 0, 520, 900))
    wb.draw_character(app, app.test_ctx, (0, 0, 300, 170))
    assert any(isinstance(k, tuple) and k[0] == "portrait" for k in app._cache)


def test_wowhead_names_follow_app_language_and_pet_icons_come_from_battlenet(tmp_path, monkeypatch) -> None:
    from wowhead import IconCache, WoWConfig

    monkeypatch.setattr(WoWConfig, "ITEM_NAMES_FILE", str(tmp_path / "display_names.json"))
    cache = IconCache(str(tmp_path / "icons"), str(tmp_path / "names.json"), enabled=False,
                      display_names_file=str(tmp_path / "display_names.json"))
    cache._names["31036"] = "inv_staff_draenei_a_03"           # icône déjà là, nom anglais seulement
    cache.set_locale("fr")
    assert cache.display_names_file.endswith("display_names_fr.json")
    assert cache._tooltip_url("item", 31036).endswith("&locale=2")
    urls = []

    def fake_get(url):
        urls.append(url)
        if "tooltip" in url:
            return b'{"name": "Sceptre ancien d\'Oronok", "icon": "inv_staff_draenei_a_03"}'
        return b"\xff\xd8jpeg"
    monkeypatch.setattr(IconCache, "_http_get", staticmethod(fake_get))
    cache._download("item", 31036)
    assert cache.display_name(31036) == "Sceptre ancien d'Oronok" and "locale=2" in urls[0]
    cache.resolvers["battle-pet"] = lambda sid: "INV_Pet_MechanicalSquirrel"
    cache._download("battle-pet", 39)
    assert cache._names["battle-pet:39"] == "inv_pet_mechanicalsquirrel"


def test_icon_queue_serves_what_is_on_screen_first(tmp_path, monkeypatch) -> None:
    import threading

    from wowhead import IconCache

    cache = IconCache(str(tmp_path / "ic"), str(tmp_path / "n.json"), enabled=True,
                      display_names_file=str(tmp_path / "dn.json"))
    done, gate, started = [], threading.Event(), threading.Event()

    def fake_download(kind, ident):
        started.set()
        gate.wait(5)
        done.append((kind, ident))
    monkeypatch.setattr(cache, "_download", fake_download)
    monkeypatch.setattr("wowhead.WoWConfig.ICON_THROTTLE", 0)
    cache.request(1)
    assert started.wait(5)                     # le fil a pris le 1 et attend
    for i in range(2, 6):
        cache.request(i)
    cache.request(3)                           # 3 de nouveau demandé : passe devant 5 et 4
    cache.request(2, "currency")
    gate.set()
    for _ in range(100):
        if len(done) == 6:
            break
        threading.Event().wait(0.02)
    assert done == [("item", 1), ("currency", 2), ("item", 3), ("item", 5), ("item", 4), ("item", 2)]


def test_equipment_widget_hosts_the_3d_view_in_the_overlay(app, monkeypatch) -> None:
    import widgets_builtin as wb
    from overlay import COLOR_KEY

    c = app.test_ctx.character
    c.realm = "Ysondre"
    shown = []

    class FakeViewer:
        def show(self, model, channel="app"):
            shown.append((channel, model["kind"]))

        def url(self, channel="app"):
            return "http://127.0.0.1:1/viewer.html?ch=" + channel

    class FakeMedia:
        def request(self, key, loader):
            pass

        def value(self, key):
            return {"kind": "character", "race": 1, "items": []}

        def available(self):
            return True

        def surface(self, key):
            return None

        def state(self, key):
            return "ok"

    app.viewer3d, app.media = FakeViewer(), FakeMedia()
    monkeypatch.setattr(app, "view3d_enabled", lambda: True)
    running = {"perso3d": False}
    monkeypatch.setattr(app.webhost, "is_running", lambda wid: running.get(wid, False))
    rect = (0, 0, 520, 900)
    _size, _pos, model = wb.equipment_layout(rect)
    view = (model[0], model[1] + 70, model[2], model[3] - 70)

    wb.draw_equipment(app, app.test_ctx, rect)                    # fenêtre de l'appli : pas de vue 3D d'overlay
    assert "perso3d" not in app.manager.web_state and not shown
    monkeypatch.setattr(app, "cur", "overlay")
    wb.draw_equipment(app, app.test_ctx, rect)                    # overlay : la fenêtre 3D est demandée
    want = app.manager.web_state["perso3d"]
    assert want["rect"] == view and want["url"].endswith("?ch=overlay") and ("overlay", "character") in shown
    assert "127.0.0.1" in app.webhost.allowed_hosts()
    running["perso3d"] = True
    wb.draw_equipment(app, app.test_ctx, rect)                    # fenêtre ouverte : zone transparente
    assert app.screen.get_at((view[0] + 5, view[1] + 5))[:3] == COLOR_KEY
    app.state["eq3d_flat"] = True                                 # « Image » : plus de fenêtre 3D demandée
    del app.manager.web_state["perso3d"]
    wb.draw_equipment(app, app.test_ctx, rect)
    assert "perso3d" not in app.manager.web_state


def test_tooltips_never_open_under_the_3d_window(app) -> None:
    import pygame

    view = pygame.Rect(600, 100, 300, 500)                       # vue 3D (vraie fenêtre, au-dessus du dessin)
    app._embed = view
    # emplacement de gauche : l'infobulle irait sur la vue 3D → elle s'ouvre à gauche de la souris
    assert app._tip_clear_of_3d(578, 300, 260, 200, (560, 286)) == 560 - 260 - 14
    # pas la place à gauche de la souris : elle se colle à gauche de la vue 3D
    near = pygame.Rect(300, 100, 300, 500)
    app._embed = near
    assert app._tip_clear_of_3d(298, 300, 260, 200, (280, 286)) == near.x - 260 - 6
    app._embed = view
    assert app._tip_clear_of_3d(950, 300, 260, 200, (932, 286)) == 950        # loin de la vue : inchangée
    app._embed = None
    assert app._tip_clear_of_3d(578, 300, 260, 200, (560, 286)) == 578        # pas de vue 3D : inchangée
    app.cur, app._overlay_3d = "overlay", view                   # overlay : zone posée par le widget Équipement
    try:
        assert app._tip_clear_of_3d(578, 300, 260, 200, (560, 286)) == 286
    finally:
        app.cur, app._overlay_3d = "app", None


def test_voice_goes_to_the_hermes_chat_not_a_separate_send_window(app) -> None:
    import main
    import tabs

    sent = []
    app.chat.submit = lambda text, ctx, images=None: sent.append(text) or True

    class Vision:
        def payload(self):
            return []

        def clear(self):
            pass

    class Manager:
        def set_enabled(self, wid, on):
            pass

    app.overlay_on = False
    app.ask_assistant("Quête : Les parchemins", "contexte")            # fenêtre d'envoi d'une quête ouverte
    main.route_voice_text(app, app.chat, Vision(), Manager(), app.settings, "où rendre cette quête ?")
    assert sent == ["où rendre cette quête ?"]
    assert app._modals.get("app") is None                               # la fenêtre ne cache plus la réponse
    assert tabs.DRAWERS[app.active_tab] is tabs.draw_hermes
    app.chat.submit = lambda text, ctx, images=None: False              # Hermes répond encore
    main.route_voice_text(app, app.chat, Vision(), Manager(), app.settings, "et ensuite ?")
    assert app.inputs["hermes_msg"] == "et ensuite ?"


def test_silent_hermes_failure_is_explained_from_its_error_log(tmp_path) -> None:
    import time

    import hermes_bridge as hb

    logs = tmp_path / "logs"
    logs.mkdir()
    old = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 3600))
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    lines = [f"{old},1 ERROR x: ancienne erreur", f"{now},2 WARNING y: rien",
             f"{now},3 ERROR agent.chat_completion_helpers: Error code: 500 - llama-server returned invalid tool call "
             'arguments for "web_search": unexpected end of JSON input']
    (logs / "errors.log").write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
    found = hb.last_logged_error(time.time() - 60, home=str(tmp_path))
    assert "web_search" in found and "ancienne" not in found
    assert "« web_search » mal formé" in hb.explain_error(found)
    assert hb.last_logged_error(time.time() + 60, home=str(tmp_path)) == ""
    assert hb.last_logged_error(0, home=str(tmp_path / "absent")) == ""
    assert "vision" in hb.explain_error("No LLM provider configured for task=vision provider=auto")


def test_print_screen_can_be_left_to_the_game_and_its_capture_joined(app, tmp_path, monkeypatch) -> None:
    """Demande d'Ov3rLoRd (04/12) : pour documenter, Impr. écran doit rester au jeu ; le bouton devient alors
    « Joindre capture du jeu » (image du dossier Screenshots de WoW, sans le reste du bureau)."""
    import widgets_builtin as wb
    from PIL import Image

    from config import WoWConfig

    retail, classic = tmp_path / "_retail_", tmp_path / "_classic_"
    (retail / "Screenshots").mkdir(parents=True)
    (classic / "Screenshots").mkdir(parents=True)
    Image.new("RGB", (64, 32), (10, 20, 30)).save(retail / "Screenshots" / "WoWScrnShot_old.jpg")
    os.utime(retail / "Screenshots" / "WoWScrnShot_old.jpg", (1000, 1000))
    Image.new("RGB", (80, 40), (200, 10, 10)).save(classic / "Screenshots" / "WoWScrnShot_new.jpg")
    monkeypatch.setattr(WoWConfig, "WOW_PATH", str(retail))

    def toolbar():
        app._buttons = []
        app.screen.cut.clear()
        wb.draw_assistant(app, app.test_ctx, (20, 20, 900, 400))
        assert app.screen.cut == []
        return {rect.x: fn for rect, fn in app._buttons if rect.h == 24}

    app.settings.set("vision.watch_clipboard", True)
    app.settings.set("voice.speak_answers", False)
    before = [fn for x, fn in sorted(toolbar().items()) if x > 20 + 278]
    toggle = before[-2]                                                        # à gauche de « Réponse vocale »
    toggle()
    assert app.settings.get("vision.watch_clipboard") is False
    app.vision.clear()
    after = [fn for x, fn in sorted(toolbar().items()) if x > 20 + 278]
    assert len(after) == len(before) + 1                                       # « Joindre capture du jeu » en plus
    shot(app, "assistant_joindre_capture_du_jeu")
    after[-3]()                                                                # joindre : à gauche de l'interrupteur
    assert len(app.vision.attachments) == 1
    assert app.vision.attachments[0].size == (80, 40)                         # la plus récente, autre version du jeu
    assert app.vision.attachments[0].source == "capture du jeu"
    after[-2]()                                                                # l'interrupteur reste : retour à Hermes
    assert app.settings.get("vision.watch_clipboard") is True
    assert len([x for x in toolbar() if x > 20 + 278]) == len(before)         # « Joindre » repart avec la touche
    app.vision.clear()


def test_clipboard_images_copied_while_left_to_the_game_are_never_proposed() -> None:
    import vision
    from PIL import Image

    class S:
        values = {"vision.watch_clipboard": True}

        def get(self, key, default=None):
            return self.values.get(key, default)

    images = [Image.new("RGB", (8, 8), (0, 0, 0))]
    v = vision.VisionManager(S(), clipboard=lambda: images[-1])
    v.check_clipboard()                                     # image déjà là au démarrage : ignorée
    images.append(Image.new("RGB", (8, 8), (255, 0, 0)))    # Impr. écran pendant que la touche est laissée au jeu
    assert v.check_clipboard(propose=False) is False and v.toast is None
    assert v.check_clipboard() is False and v.toast is None  # réactivé : la vieille capture n'est pas proposée
    images.append(Image.new("RGB", (8, 8), (0, 255, 0)))
    assert v.check_clipboard() is True and v.toast is not None
    assert vision.latest_game_screenshot("") is None and vision.game_screenshot_folders(None) == []


def test_vision_settings_page_explains_print_screen_without_cut_text(app) -> None:
    app.open_settings("vision")
    app.draw(app.test_ctx)
    app.screen.cut.clear()
    app.draw(app.test_ctx)
    shot(app, "parametres_vision_impr_ecran")
    assert app.screen.cut == []


def test_classic_talent_trees_are_shown_without_a_broken_wowhead_link(app) -> None:
    """Classic / TBC (04/12) : talents sans identifiant de sort, points par arbre affichés."""
    import game_connection
    import tabs

    t = game_connection._normalize_talents({"points": 8, "trees": "Équilibre 6 / Combat farouche 0 / Restauration 2",
                                            "nodes": [{"name": "Colère améliorée", "rank": 5, "maxRank": 5,
                                                       "spellID": 0, "tree": "Équilibre"}]})
    assert t["trees"].startswith("Équilibre 6")
    assert game_connection._normalize_talents({"trees": 3})["trees"] == ""
    app.test_ctx.data.talents = t
    app._buttons = []
    app.screen.cut.clear()
    links = []
    app.link = lambda rect, url: links.append(url)
    tabs.draw_talents(app, app.test_ctx, (20, 60, 1200, 600))
    assert app.screen.cut == [] and links == []
    shot(app, "talents_classic")


def test_classic_talents_are_drawn_as_three_trees_with_prerequisites(app) -> None:
    """Classic / TBC (05/12) : les 3 arbres en grille comme dans le jeu, icônes par numéro de fichier (Wowhead)."""
    import game_connection
    import tabs

    nodes = []
    for tab, tree in ((1, "Equilibre"), (2, "Combat farouche"), (3, "Restauration")):
        for tier in range(1, 8):
            for col in (1, 2, 3, 4):
                if (tier + col + tab) % 3:
                    continue
                rank = 0 if tab == 3 and tier > 1 else min(tier, 5)
                nodes.append({"name": f"Talent {tab}-{tier}-{col}", "tab": tab, "tree": tree, "x": col, "y": tier,
                              "rank": rank, "maxRank": 5, "icon": 136000 + tab * 100 + tier * 4 + col,
                              "reqX": col if tier > 3 else 0, "reqY": tier - 3 if tier > 3 else 0})
    nodes.append({"name": "Talent à côté", "tab": 1, "tree": "Equilibre", "x": 4, "y": 2, "rank": 1, "maxRank": 1,
                  "icon": 136999, "reqX": 3, "reqY": 2})          # prérequis sur la même rangée
    raw = {"points": 51, "trees": "Equilibre 14 / Combat farouche 32 / Restauration 5", "nodes": nodes,
           "tabs": [{"name": "Equilibre", "points": 14, "icon": 136096},
                    {"name": "Combat farouche", "points": 32, "icon": 132276},
                    {"name": "Restauration", "points": 5, "icon": 136041}]}
    t = game_connection._normalize_talents(raw)
    assert len(t["tabs"]) == 3 and len(t["nodes"]) == len(nodes)
    asked = []
    real_get = app.icons.get
    app.icons.get = lambda ident, size, kind="item": asked.append((kind, ident)) or real_get(ident, size, kind)
    app.test_ctx.data.talents = t
    app._buttons = []
    app.screen.cut.clear()
    tabs.draw_talents(app, app.test_ctx, (20, 60, 1560, 700))
    app.icons.get = real_get
    assert app.screen.cut == []
    assert ("icon", 136096) in asked and ("icon", nodes[0]["icon"]) in asked
    shot(app, "talents_classic_arbres")


def test_wowhead_gives_the_icon_name_of_a_file_id() -> None:
    from wowhead import IconCache

    cache = IconCache(enabled=False)
    pages = []

    def fetch(url):
        pages.append(url)
        return b"<html><head><title>spell_nature_starfall - Icon - World of Warcraft</title></head></html>"
    cache._http_get = fetch
    assert cache.resolvers["icon"](136096) == "spell_nature_starfall"
    assert pages == ["https://www.wowhead.com/icon=136096"]
    assert cache.resolvers["icon"]("Spell_Nature_HealingTouch") == "spell_nature_healingtouch" and len(pages) == 1


def test_no_local_import_shadows_a_name_used_earlier() -> None:
    """05/12 : WoW Assistant plantait au lancement (UnboundLocalError sur `threading`) : `main()` réimportait
    `threading` tout en bas, ce qui rend le nom local à toute la fonction, alors qu'il servait plus haut."""
    import ast

    app = Path(__file__).resolve().parents[2] / "modules" / "gaming_hud" / "app"
    problems = []
    for path in sorted(app.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        top = {(a.asname or a.name).split(".")[0] for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
               for a in n.names}
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            local = {}
            for n in ast.walk(fn):
                if isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        name = (a.asname or a.name).split(".")[0]
                        if name in top:
                            local.setdefault(name, n.lineno)
            problems += [f"{path.name}:{n.lineno} {n.id}" for n in ast.walk(fn)
                         if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.lineno < local.get(n.id, 0)]
    assert problems == []
