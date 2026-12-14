"""
Point d'entrée de WoW Assistant
"""

import os
import sys
import threading
import time

import features
import overlay as ov
import pygame
import tabs
from bestiary import Bestiary
from bnet import BattleNet
from character import Character
from combat_report import ReportBuilder
from craft import CraftSystem
from focus import CombatMonitor, FocusManager
from game_connection import GameConnection
from gamedata import GameData, make_context
from history import ActivityLog, History, snapshot_state
from hotkeys import Hotkeys
from inventory import Inventory
from llm import LLMClient
from media import MediaStore
from model3d import Viewer3D
from orihime import Orihime
from quests import QuestTracker
from routine import RoutineStore
from settings import Settings
from snapcache import CharacterLibrary, SnapshotCache, version_label
from ui import UI
from vision import VisionManager
from voice import VoiceManager, game_vocabulary
from webwidget import WebHost
from widgets import WidgetManager
from widgets_builtin import VIEW3D_ID, WEB_URL_SETTINGS, ChatState, build_specs

from config import BASE_DIR, WoWConfig


def resolve_game_path(settings):
    """Détermine le dossier _retail_ : bac à sable (WOW_ASSISTANT_GAME_PATH, jamais enregistré) > réglage enregistré >
    variable WOW_RETAIL_PATH > détection automatique."""
    forced = WoWConfig.set_path(os.environ.get("WOW_ASSISTANT_GAME_PATH", ""))
    if forced:
        return forced
    saved = WoWConfig.set_path(settings.get("game.path", ""))
    if saved:
        return saved
    if WoWConfig.is_wow_installed():
        return WoWConfig.WOW_PATH
    for candidate in WoWConfig.detect_installs():
        if WoWConfig.set_path(candidate) and WoWConfig.is_wow_installed():
            print(f"Jeu détecté automatiquement : {WoWConfig.WOW_PATH}")
            settings.set("game.path", WoWConfig.WOW_PATH)
            settings.save()
            return WoWConfig.WOW_PATH
    return ""


def route_voice_text(ui, chat, vision, manager, settings, text):
    """La voix va toujours dans la discussion avec Hermes (la même que l'overlay et l'onglet Hermes), jamais
    dans une fenêtre d'envoi à part : overlay affiché → son widget ; sinon → l'onglet Hermes de l'appli."""
    auto = settings.get("voice.auto_send", True)
    in_overlay = ui.overlay_on and ui.overlay_visible
    if in_overlay:
        manager.set_enabled("assistant", True)
    else:
        compose = ui._modals.get("app")
        if compose and compose.get("type") == "compose" and compose.get("stage") != "wait":
            ui._modals.pop("app", None)  # sinon elle cacherait l'onglet Hermes
        ui._switch_tab(tabs.DRAWERS.index(tabs.draw_hermes))
    if not auto:
        ui.inputs["chat_msg" if in_overlay else "hermes_msg"] = text
        return
    if chat.submit(text, ui.ctx, vision.payload()):
        vision.clear()
    else:
        ui.inputs["chat_msg" if in_overlay else "hermes_msg"] = text
        ui.notify("Hermes répond encore : votre phrase attend dans le champ de message", 6)


def main():
    print("Démarrage de WoW Assistant...")

    character = Character()
    quests = QuestTracker()
    craft = CraftSystem()
    inventory = Inventory()
    data = GameData()
    history = History(WoWConfig.HISTORY_FILE, WoWConfig.HISTORY_MIN_INTERVAL, WoWConfig.HISTORY_MAX_ENTRIES)
    activity = ActivityLog(WoWConfig.ACTIVITY_FILE)
    settings = Settings()
    import i18n

    i18n.load(settings.get("ui.language") or "fr")
    resolve_game_path(settings)
    connection = GameConnection()
    llm = LLMClient(settings)
    cache = SnapshotCache(WoWConfig.SNAPSHOT_CACHE_FILE)
    ui = UI(settings=settings, llm=llm)
    ui.routine = RoutineStore()
    ui.icons.enabled = bool(settings.get("online_icons", True))
    cached = cache.load()

    # ------------------------------------------------------------------ overlay, widgets, mode Focus, raccourcis
    manager = WidgetManager(build_specs(), WoWConfig.LAYOUT_FILE)
    manager.locked = bool(settings.get("overlay.locked", False))
    ui.manager = manager
    chat = ChatState(WoWConfig.CHAT_FILE, llm)
    ui.chat = chat
    if not settings.get("guide.seen", False):  # guide de démarrage, proposé une fois (facultatif)
        import guide

        guide.open_guide(ui)
    # captures d'écran (vision) et voix : l'overlay est masqué un instant pendant une capture
    vision = VisionManager(
        settings,
        hide=lambda: ui.set_overlay_visible(False),
        show=lambda: ui.set_overlay_visible(True),
        game_rect=ov.find_game_rect,
    )
    voice = VoiceManager(settings)
    # vocabulaire du moment pour la dictée : personnage, zone, titres des quêtes (mieux reconnus par Whisper)
    voice.transcriber.context = lambda: {"words": game_vocabulary(connection.snapshot)}
    ui.vision, ui.voice = vision, voice
    webhost = WebHost(settings)
    ui.webhost = webhost
    # API Battle.net (facultative) : rendus officiels, images des montures, prix de l'Hôtel des ventes
    ui.media = MediaStore(BattleNet(settings, os.path.join(BASE_DIR, "cache", "bnet")))
    focus = FocusManager(settings)
    monitor = CombatMonitor(os.path.join(WoWConfig.WOW_PATH, "Logs"), settings.get("focus.quiet_seconds", 5))
    ui.bestiary = Bestiary(os.path.join(BASE_DIR, "bestiary.json"), os.path.join(WoWConfig.WOW_PATH, "Logs"))
    ui.reports = ReportBuilder()  # bilans de combat (boss, clés M+), mêmes lignes que le bestiaire
    ui.bestiary.listeners.append(ui.reports)
    # Orihime : lignes [Ori] du journal de discussion (lecture seule) -> Hermes, timers de boss appris
    ui.orihime = Orihime(settings, os.path.join(WoWConfig.WOW_PATH, "Logs"), speak=voice.speak)
    ui.bestiary.listeners.append(ui.orihime.timers)
    ui.viewer3d = Viewer3D(os.path.join(BASE_DIR, "cache", "zam"))  # vue 3D facultative (Paramètres > Jeu)
    from aetherwow3d.view import EngineView, engine_available

    if engine_available():  # vue 3D locale : fichiers du jeu installé, sans page web
        ui.engine3d = EngineView(
            os.path.dirname(os.path.normpath(WoWConfig.WOW_PATH or "")), os.path.join(BASE_DIR, "cache", "aetherwow3d")
        )
    hotkeys = Hotkeys()
    overlay_state = {"visible": True, "geometry": None, "checked": 0.0}

    def overlay_geometry():
        """Zone de l'overlay : tous les écrans si « étendre sur l'écran secondaire », sinon la fenêtre de WoW,
        sinon l'écran choisi dans les réglages."""
        if settings.get("overlay.span_screens", False):
            monitors = ov.list_monitors()
            x0, y0 = min(m[0] for m in monitors), min(m[1] for m in monitors)
            x1, y1 = max(m[0] + m[2] for m in monitors), max(m[1] + m[3] for m in monitors)
            return (x1 - x0, y1 - y0), (x0, y0)
        rect = ov.find_game_rect() if settings.get("overlay.anchor_game", True) else None
        if rect:
            return (rect[2], rect[3]), (rect[0], rect[1])
        monitors = ov.list_monitors()
        index = int(settings.get("overlay.monitor", 0))
        mx, my, mw, mh = monitors[index] if 0 <= index < len(monitors) else monitors[0]
        return (mw, mh), (mx, my)

    def enter_overlay():
        """Ouvre l'overlay en plus de la fenêtre principale (qui reste sur son écran)."""
        size, pos = overlay_geometry()
        if ui.open_overlay(size, pos, settings.get("overlay.opacity", 100)):
            overlay_state.update(visible=True, geometry=(size, pos))
        else:
            ui.notify(ui.overlay_error or "Overlay impossible", 8)

    def leave_overlay():
        ui.close_overlay()

    def enter_app():
        """Remet la fenêtre principale au premier plan."""
        ui.raise_app()

    def place_app_window():
        """Restaure la position de la fenêtre principale (écran choisi ou dernière position)."""
        monitors = ov.list_monitors()
        index = int(settings.get("overlay.app_monitor", -1))
        pos = settings.get("app.pos")
        if (
            isinstance(pos, (list, tuple))
            and len(pos) == 2
            and any(
                mx - 50 <= pos[0] < mx + mw - 50 and my - 50 <= pos[1] < my + mh - 50 for mx, my, mw, mh in monitors
            )
        ):
            ui.move_app(pos)
        elif 0 <= index < len(monitors):
            mx, my, mw, mh = monitors[index]
            ui.move_app((mx + max(0, (mw - ui.W) // 2), my + max(0, (mh - ui.H) // 2)))

    def game_path_changed(path):
        """Nouveau dossier du jeu choisi dans les réglages : tout est reconnecté sans redémarrer."""
        nonlocal cached
        if not WoWConfig.set_path(path):
            return
        connection.set_path(WoWConfig.WOW_PATH)
        monitor.logs_dir = os.path.join(WoWConfig.WOW_PATH, "Logs")
        monitor._path = None
        ui.bestiary.logs_dir = monitor.logs_dir
        ui.orihime.set_logs_dir(monitor.logs_dir)
        print(f"Dossier du jeu : {WoWConfig.WOW_PATH}")
        ui.refresh_requested = True

    def toggle_lock():
        manager.locked = not manager.locked
        settings.set("overlay.locked", manager.locked)
        settings.save()
        manager.save()

    def focus_status():
        base = (
            ("forcé " + ("actif" if focus.manual else "inactif"))
            if focus.manual is not None
            else ("automatique" if focus.auto_enabled else "automatique désactivé")
        )
        return f"{base}  ·  journal de combat : {monitor.status}" + ("  ·  FOCUS ACTIF" if focus.active else "")

    def player_context():
        # Dans AetherTwin, le contexte de l'assistant vient de l'adaptateur de jeu (interface GameAdapter).
        # Copie autonome de l'appli (sans le paquet « modules ») ou aucune donnée de jeu : phrase d'origine.
        state = connection.snapshot or cached or {}
        if state.get("character", {}).get("name"):
            try:
                from modules.gaming_hud.adapters.wow_retail import context_from_state

                return context_from_state(state)
            except ImportError:
                pass
        c = character
        return (
            f"Contexte joueur : {c.name}, niveau {c.level} {c.class_name} {c.spec}, zone {c.location or 'inconnue'}, "
            f"niveau d'objet {c.ilvl:g}."
        )

    def after_attach():
        if ui.overlay_on:
            manager.set_enabled("assistant", True)

    def do_capture():
        att = vision.capture_game()
        if att:
            ui.notify(f"Capture jointe ({att.size[0]}x{att.size[1]})")
            after_attach()
        else:
            ui.notify(vision.error or "Capture impossible", 7)

    def mic_cycle():
        """Micro : désactivé -> appuyer pour parler -> activation vocale -> désactivé."""
        if not settings.get("voice.enabled", False):
            settings.set("voice.enabled", True)
            settings.set("voice.mode", "ptt")
        elif settings.get("voice.mode", "ptt") == "ptt":
            settings.set("voice.mode", "vad")
        else:
            settings.set("voice.enabled", False)
        settings.save()
        voice.apply_settings()
        if voice.error:
            ui.notify(voice.error, 8)

    def voice_label():
        if not settings.get("voice.enabled", False):
            return "Micro : off"
        return "Micro : PTT" if settings.get("voice.mode", "ptt") == "ptt" else "Micro : voix"

    def speak_answer(text):
        if settings.get("voice.speak_answers", False):
            voice.speak(text)

    chat.on_answer = speak_answer

    def deliver_voice_text(text):
        route_voice_text(ui, chat, vision, manager, settings, text)

    def handle_voice_event(kind, payload):
        _, settings_modal = ui.any_modal("settings")
        if kind == "error":
            ui.notify("Voix : " + payload, 6)
            if settings_modal:
                settings_modal["status"], settings_modal["status_ok"] = payload, False
        elif kind == "oneshot":
            where, compose = ui.any_modal("compose")
            if compose and compose["stage"] == "input":
                ui.use(where)
                try:
                    ui.inputs["llm_msg"] = payload
                    ui.focus = "llm_msg"
                    if settings.get("voice.auto_send", True):
                        ui._modal_send()
                finally:
                    ui.use("app")
            elif settings_modal:
                settings_modal["status"], settings_modal["status_ok"] = f"Entendu : « {payload} »", True
            else:
                deliver_voice_text(payload)
        elif kind == "text":
            deliver_voice_text(payload)

    def settings_changed():
        voice.apply_settings()
        vision.start_watch()
        manager.locked = bool(settings.get("overlay.locked", False))
        monitor.quiet_seconds = settings.get("focus.quiet_seconds", 5)
        hotkeys.start(settings.get("overlay.hotkeys") or {})
        ui.set_overlay_opacity(settings.get("overlay.opacity", 100))

    def toggle_overlay_hotkey():
        if not ui.overlay_on:
            enter_overlay()
        else:
            overlay_state["visible"] = not overlay_state["visible"]
            ui.set_overlay_visible(overlay_state["visible"])

    ui.actions = {
        "to_overlay": enter_overlay,
        "to_app": enter_app,
        "close_overlay": leave_overlay,
        "game_path_changed": game_path_changed,
        "toggle_lock": toggle_lock,
        "cycle_focus": focus.cycle_manual,
        "focus_label": lambda: focus.label,
        "focus_status": focus_status,
        "open_widgets": lambda: ui.open_settings("widgets"),
        "settings_changed": settings_changed,
        "capture": do_capture,
        "mic_cycle": mic_cycle,
        "voice_label": voice_label,
        "speak": speak_answer,
        "after_attach": after_attach,
    }
    hotkeys.start(settings.get("overlay.hotkeys") or {})
    vision.start_watch()
    voice.apply_settings()

    n_recipes = craft.load_recipes_file(WoWConfig.RECIPES_FILE)
    if n_recipes:
        print(f"{n_recipes} recettes chargées depuis recipes.json")

    def apply_snapshot(snapshot, from_cache=False):
        """Répartit les données du jeu entre les différents modules."""
        # version du personnage affiché (MoP, TBC, Forever...) : l'appli n'affiche que ce qui y existe
        features.set_current(snapshot.get("gameVersion") or connection.game_version_folder())
        character.update_from_dict(snapshot.get("character"))
        character.load_equipment(snapshot.get("equipment"))
        character.load_played(snapshot.get("played"))
        inventory.load_from_dict(snapshot.get("inventory"))
        quests.load_from_dict(snapshot.get("quests"))
        craft.load_professions(snapshot.get("professions"))
        craft.load_game_recipes(snapshot.get("recipes"))
        data.load(snapshot)
        character.spec_from_trees(data.talents)
        ui.last_snapshot = snapshot  # profil SimulationCraft (bouton « Profil Raidbots »)
        try:
            ui.routine.record(snapshot)  # routine de la semaine : résumé de ce personnage (profil Windows)
        except Exception as e:  # noqa: BLE001 - jamais bloquant
            print(f"Routine non enregistrée : {e}")
        if from_cache:
            return
        extras = {"quests": quests.count(), "ach_points": data.achievements.get("points", 0)}
        history.record(character, extras)
        when = int(snapshot["character"].get("updated") or time.time())
        new_events = activity.process(character.key, snapshot_state(character, quests, data), when)
        activity.merge_game_log(character.key, snapshot.get("log"))
        print(
            f"Données actualisées : {character} - {quests.count()} quêtes, "
            f"{inventory.get_total_items()} objets, {len(new_events)} nouvel(s) événement(s)"
        )

    def load_from_game(force=False):
        """Lit le fichier du jeu, le complète avec le cache (une section vide ne remplace jamais une section connue)."""
        nonlocal cached
        if not connection.refresh(force=force):
            return False
        merged = SnapshotCache.merge(connection.snapshot, cached)
        merged["gameVersion"] = connection.game_version_folder()
        connection.snapshot = merged
        apply_snapshot(merged)
        cache.save(merged)
        cached = merged
        library.save(merged, connection.game_version_folder())
        viewing.clear()  # le jeu a écrit : on revient au personnage joué
        return True

    # ------------------------------------------------------------------ personnages déjà vus (jeu fermé)
    library = CharacterLibrary(WoWConfig.CHARACTERS_DIR)
    viewing = {}

    def collect_characters():
        """Range dans la bibliothèque le dernier personnage de chaque version du jeu (fichiers de l'addon)."""
        for version, snapshot in connection.read_all():
            library.save(snapshot, version)

    def load_character(key):
        """Affiche un personnage mémorisé ; « Actualiser » ou une nouvelle sauvegarde du jeu reviennent au jeu."""
        nonlocal cached
        snapshot = library.load(key)
        if not snapshot:
            ui.notify("Personnage introuvable dans la mémoire de l'appli", 5)
            return False
        connection.snapshot = snapshot
        cached = snapshot
        apply_snapshot(snapshot, from_cache=True)
        cache.save(snapshot)
        viewing.update(
            key=key,
            name=snapshot["character"].get("name", ""),
            version=version_label(snapshot.get("gameVersion", "")),
            when=snapshot.get("fileTime") or snapshot.get("cachedAt") or 0,
        )
        ui.notify(f"Personnage chargé : {viewing['name']}", 4)
        return True

    threading.Thread(target=collect_characters, daemon=True).start()
    ui.actions.update(
        characters=library.entries,
        load_character=load_character,
        character_key=lambda: (
            viewing.get("key") or (library.key(cached, connection.game_version_folder()) if cached else "")
        ),
    )

    # 1) on affiche tout de suite le dernier état mémorisé (stuff, stats, sacs, métiers, quêtes...)
    if cached:
        apply_snapshot(cached, from_cache=True)
        print(f"Données mémorisées chargées : {character}")
    # 2) puis on lit le fichier du jeu
    if load_from_game():
        pass
    elif cached:
        print("Fichier du jeu sans nouvelles données : on garde les données mémorisées.")
    elif not connection.is_connected():
        print("Attention : données du jeu inaccessibles. Mode démo.")
        character.name = "Aeliana"
        character.level = 60
        character.class_name = "Mage"
        character.class_file = "MAGE"
        character.race = "Humain"
        character.faction = "Alliance"
    else:
        print("Dossier WoW trouvé mais pas encore de données (tape /ha save en jeu).")

    place_app_window()
    if settings.get("overlay.start_in_overlay", False):
        enter_overlay()
    if not WoWConfig.is_wow_installed():
        ui.open_settings("game")  # dossier du jeu introuvable : on ouvre directement la page « Jeu »
        ui.notify("Dossier du jeu introuvable : indique-le dans Paramètres > Jeu", 10)

    clock = pygame.time.Clock()
    last_check = time.time()

    running = True
    draw_errors = {"last": "", "at": 0.0}

    def draw_error(exc):
        """Trace dans cache/erreurs.log et message à l'écran ; la fenêtre ouverte (modale) est refermée."""
        import traceback

        text = "".join(traceback.format_exception(exc))
        now = time.time()
        if text != draw_errors["last"] or now - draw_errors["at"] > 30:
            draw_errors.update(last=text, at=now)
            try:
                os.makedirs(os.path.join(BASE_DIR, "cache"), exist_ok=True)
                with open(os.path.join(BASE_DIR, "cache", "erreurs.log"), "a", encoding="utf-8") as log:
                    log.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
            except OSError:
                pass
            ui.notify(f"Erreur d'affichage ({exc.__class__.__name__}) : détails dans cache/erreurs.log", 8)
        ui.modal = None

    while running:
        running = ui.handle_events(pygame.event.get())

        now = time.time()
        # raccourcis globaux
        for action in hotkeys.poll():
            if action == "overlay":
                toggle_overlay_hotkey()
            elif action == "lock":
                toggle_lock()
            elif action == "focus":
                focus.cycle_manual()
            elif action == "capture":
                do_capture()
        for kind, payload in voice.poll():
            handle_voice_event(kind, payload)
        # mode Focus : combat détecté par le journal de combat du jeu
        focus.combat = monitor.update(now)
        ui.bestiary.poll(now)  # bestiaire : suite du journal de combat, lue dans un fil
        ui.orihime.poll(now)  # Orihime : ce que l'addon a écrit, trié avant d'être dit
        ui.bestiary.set_owner(features.current_folder(), character.realm, character.name)
        ui.bestiary.set_addon(data.bestiary)
        manager.focus_active = focus.active
        # l'overlay suit la fenêtre de WoW
        if (
            ui.overlay_on
            and settings.get("overlay.anchor_game", True)
            and not settings.get("overlay.span_screens", False)
            and now - overlay_state["checked"] > 2
        ):
            overlay_state["checked"] = now
            rect = ov.find_game_rect()
            if rect:
                geometry = ((rect[2], rect[3]), (rect[0], rect[1]))
                if overlay_state["geometry"] and geometry != overlay_state["geometry"]:
                    if geometry[0] == overlay_state["geometry"][0]:
                        ui.move_overlay(geometry[1])
                        overlay_state["geometry"] = geometry
                    else:
                        ui.open_overlay(geometry[0], geometry[1], settings.get("overlay.opacity", 100))
                        overlay_state["geometry"] = geometry
                        manager.set_screen_size(geometry[0])
        if ui.refresh_requested:
            ui.refresh_requested = False
            last_check = now
            if load_from_game(force=True):
                ui.notify(f"Actualisé à {time.strftime('%H:%M:%S')}")
            else:
                ui.notify("Aucune donnée plus récente : tapez /ha save en jeu puis réessayez", 7)
        elif now - last_check >= WoWConfig.DATA_REFRESH_INTERVAL:
            last_check = now
            load_from_game()

        status = connection.status_lines()
        if cached and not connection.file_path and cached.get("cachedAt"):
            status = [
                f"Données mémorisées du {time.strftime('%d/%m/%Y %H:%M', time.localtime(cached['cachedAt']))} "
                "(fichier du jeu absent)"
            ]
        if viewing:
            where = f" ({viewing['version']})" if viewing.get("version") else ""
            day = time.strftime("%d/%m/%Y %H:%M", time.localtime(viewing["when"])) if viewing.get("when") else "?"
            status = [
                f"Personnage mémorisé : {viewing['name']}{where}, données du {day}  |  Actualiser : retour au jeu"
            ]
        ctx = make_context(
            character=character,
            quests=quests,
            inventory=inventory,
            craft=craft,
            history=history,
            activity=activity,
            data=data,
            status_lines=status,
            session=history.session_summary(character.key),
        )
        try:
            ui.draw(ctx)
            if ui.overlay_on:
                ui.draw_overlay(ctx)
        except Exception as exc:  # une erreur d'affichage ne ferme jamais l'appli : notée, puis on continue
            draw_error(exc)
        # widgets web : leurs fenêtres (processus isolés) suivent la position des widgets de l'overlay
        origin = overlay_state["geometry"][1] if overlay_state.get("geometry") else (0, 0)
        wants = {
            wid: dict(
                state,
                enabled=state.get("enabled", True),
                url=state.get("url") or settings.get(WEB_URL_SETTINGS.get(wid, ""), ""),
            )
            for wid, state in manager.web_state.items()
        }
        # vue 3D du widget Équipement : masquée quand le widget ne la demande pas, arrêtée si l'option est coupée
        wants.setdefault(VIEW3D_ID, {"rect": None, "enabled": ui.view3d_enabled(), "url": ""})
        webhost.sync(wants, origin, ui.overlay_on and overlay_state["visible"])
        pygame.display.flip()
        clock.tick(30)

    pos = ui.app_window_position()
    if pos:
        settings.set("app.pos", [int(pos[0]), int(pos[1])])
    settings.set("app.size", [int(ui.W), int(ui.H)])  # taille choisie par l'utilisateur, reprise au lancement
    settings.save()
    # filet de sécurité : si un thread ou un processus enfant bloque la fermeture, on force la sortie après 4 s
    killer = threading.Timer(4.0, lambda: os._exit(0))
    killer.daemon = True
    killer.start()
    try:
        ui.close_overlay()
    except Exception:
        pass
    hotkeys.stop()
    webhost.stop_all()
    ui.viewer3d.close()  # fenêtre 3D et serveur local
    if ui.engine3d is not None:
        ui.engine3d.close()
    voice.stop()
    vision.stop_watch()
    print("WoW Assistant fermé.")
    pygame.quit()
    sys.exit(3 if ui.keep_terminal else 0)  # 3 : le lanceur garde son terminal ouvert (choix du joueur)


if __name__ == "__main__":
    main()
