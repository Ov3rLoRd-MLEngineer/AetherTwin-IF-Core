"""
Onglet « Orihime » : le lien avec l'addon d'alertes (lecture du journal de discussion du jeu), ce qu'Hermes en a dit,
vos alertes (et les propositions d'Hermes à valider), les timers de boss appris et les packs de voix.

Tout ce qui touche au jeu passe par des fichiers : l'onglet écrit `Orihime_Regles` et `Orihime_Voix_*` dans
Interface/AddOns (un /reload suffit pour les règles, les nouveaux sons demandent de relancer le jeu) et lit
`Logs/WoWChatLog.txt`. Jamais de touche ni de message envoyé au jeu.
"""

import os
import threading
import time

import orihime
import orihime_voice
import pygame
from tabutil import message

from config import BASE_DIR, WoWConfig

PACKS_DIR = os.path.join(orihime.DATA_DIR, "orihime_voix")
KIND_LABELS = (("incantation", "Incantation"), ("aura", "Effet sur moi"), ("pv", "PV sous un seuil"))


def _ori(ui):
    return getattr(ui, "orihime", None)


def _roots():
    return orihime.addon_roots(WoWConfig.WOW_PATH)


def _piper_dir(ui):
    here = os.path.normpath(os.path.join(BASE_DIR, "..", "..", "..", "data", "voice", "piper"))
    return orihime_voice.find_piper(ui.settings.get("orihime.piper_dir", ""), here)


def _background(ui, label, fn):
    state = ui.state
    if state.get("ori_busy"):
        ui.notify("Une opération Orihime est déjà en cours.")
        return

    def work():
        state["ori_busy"] = label
        try:
            ui.notify(fn() or f"{label} : fait.", 8)
        except Exception as e:  # noqa: BLE001 - affiché à l'utilisateur
            ui.notify(f"{label} : {e}", 10)
        finally:
            state["ori_busy"] = ""

    threading.Thread(target=work, daemon=True).start()


# --------------------------------------------------------------------------- actions
def install_rules(ui):
    ori = _ori(ui)
    roots = _roots()
    if not roots:
        return "Dossier AddOns introuvable (Paramètres > Jeu)."
    written = orihime.export_rules(ori.rules.rules, ori.timers.timers(), roots)
    return f"Vos alertes et timers installés dans {len(written)} version(s) du jeu : /reload en jeu."


def orihime_voice_used_by_hermes(ui):
    voice = ui.settings.get("orihime.piper_voice", orihime_voice.DEFAULT_VOICE)
    return (
        ui.settings.get("voice.tts.backend", "") == "piper"
        and os.path.basename(str(ui.settings.get("voice.tts.piper_model", ""))) == voice + ".onnx"
    )


def toggle_orihime_voice_for_hermes(ui):
    """Bascule : la voix d'Orihime pour Hermes, ou retour à la voix d'avant (gardée au moment de l'activation)."""
    if not orihime_voice_used_by_hermes(ui):
        use_orihime_voice_for_hermes(ui)
        return
    before = ui.settings.get("orihime.hermes_voice_before") or {}
    for key in ("backend", "piper_exe", "piper_model"):
        ui.settings.set(f"voice.tts.{key}", before.get(key, "" if key != "backend" else "sapi"))
    ui.settings.save()
    ui.notify("Hermes reprend sa voix précédente.", 5)


def use_orihime_voice_for_hermes(ui):
    """Même voix pour Hermes et Orihime : Piper avec la voix choisie pour les packs (siwis par défaut)."""
    folder = _piper_dir(ui)
    if not folder:
        ui.notify("Piper introuvable : installez-le dans le Hub (Voix → Installer).", 8)
        return
    voice = ui.settings.get("orihime.piper_voice", orihime_voice.DEFAULT_VOICE)
    if not orihime_voice_used_by_hermes(ui):  # pour pouvoir revenir en arrière
        ui.settings.set(
            "orihime.hermes_voice_before",
            {k: ui.settings.get(f"voice.tts.{k}", "") for k in ("backend", "piper_exe", "piper_model")},
        )
    ui.settings.set("voice.tts.backend", "piper")
    ui.settings.set("voice.tts.piper_exe", os.path.join(folder, "piper", "piper.exe"))
    ui.settings.set("voice.tts.piper_model", os.path.join(folder, "voices", voice + ".onnx"))
    ui.settings.save()
    ui.notify(f"Hermes parle maintenant avec la voix d'Orihime ({voice}).", 6)


def build_pack(ui):
    folder = _piper_dir(ui)
    voice = ui.settings.get("orihime.piper_voice", orihime_voice.DEFAULT_VOICE)
    profile = ui.settings.get("orihime.hub_profile", "")
    if profile:
        synth = orihime_voice.hub_synth(ui.settings.get("voice.tts.hub_url", ""), profile)
        credit, name = f"voix du Hub, profil {profile}", profile
    elif folder:
        synth = orihime_voice.piper_synth(folder, voice, int(ui.settings.get("orihime.piper_speaker", 0) or 0))
        credit, name = orihime_voice.VOICE_CREDITS.get(voice, f"Piper — {voice}"), voice.replace("fr_FR-", "")
    else:
        return "Piper introuvable : installez-le dans le Hub (Voix → Installer)."
    pack = orihime_voice.VoicePack(PACKS_DIR, name.split("-")[0], name.split("-")[0].capitalize(), credit)
    n = pack.synthesize(synth)
    done = pack.install(_roots())
    return (
        f"Pack « {pack.name} » : {n} nouvelle(s) réplique(s), {pack.count()} en tout, installé dans "
        f"{len(done)} version(s). Relancez le jeu pour les nouveaux sons."
    )


def import_lines(ui, paths):
    packs = orihime_voice.list_packs(PACKS_DIR)
    pack = packs[0] if packs else orihime_voice.VoicePack(PACKS_DIR, "perso", "Mes répliques", "vos enregistrements")
    transcriber = None
    try:
        from voice import Transcriber

        t = Transcriber(ui.settings)
        if t.is_configured():
            transcriber = lambda audio: {"text": t.transcribe(audio)}  # noqa: E731
    except Exception:  # noqa: BLE001 - sans Whisper, l'événement doit être choisi à la main
        transcriber = None
    if transcriber is None:
        return "Whisper n'est pas configuré (Paramètres > Voix) : impossible de ranger les répliques seules."
    result = pack.import_files(paths, transcriber)
    pack.install(_roots())
    placed = [f"{f} → {e}" for f, e in result if e]
    missed = [f for f, e in result if not e]
    return (
        f"{len(placed)} réplique(s) rangée(s)"
        + (f", {len(missed)} non reconnue(s)" if missed else "")
        + ". Relancez le jeu pour les nouveaux sons."
    )


# --------------------------------------------------------------------------- dessin
def _draw_link(ui, rect, ori):
    x, y, w, h = rect
    ui.frame(rect, "Lien avec Hermes")
    ty = y + 44
    watcher = ori.watcher
    f = ori.filter
    lines = [
        (f"Journal de discussion : {watcher.status}", "light_gray"),
        (
            "Mode raid : Hermes se tait en combat" if f.raid else "Hermes peut parler en combat (/ori raid)",
            "gold" if f.raid else "text",
        ),
    ]
    test = watcher.test_report()
    if test:
        lines.append((f"Essai {test[0]} : arrivé par {', '.join(test[1])} → /ori lien {test[1][0]}", "green"))
    else:
        lines.append(("En jeu : /ori diag canal, puis regardez ici quel canal arrive.", "gray"))
    for text, color in lines:
        ui.text(ui.fit(text, "small", w - 32), "small", color, (x + 16, ty))
        ty += 22
    on = bool(ui.settings.get("orihime.hermes", True))
    ui.pill(
        (x + 16, ty + 4, 190, 28),
        "Hermes parle : oui" if on else "Hermes parle : non",
        on,
        lambda: (ui.settings.set("orihime.hermes", not on), ui.settings.save()),
    )
    same = orihime_voice_used_by_hermes(ui)
    ui.pill(
        (x + 216, ty + 4, w - 232, 28),
        "Voix d'Orihime pour Hermes : " + ("oui" if same else "non"),
        same,
        lambda: toggle_orihime_voice_for_hermes(ui),
    )
    ty += 44
    ui.text("Dernières phrases", "medium", "gold", (x + 16, ty), shadow=True)
    ty += 28
    said = list(reversed(ori.said[-8:]))
    if not said:
        ui.text("Rien pour l'instant.", "small", "gray", (x + 16, ty))
    for t, text in said:
        if ty > y + h - 90:
            break
        ui.text(
            ui.fit(time.strftime("%H:%M:%S ", time.localtime(t)) + text, "small", w - 32), "small", "text", (x + 16, ty)
        )
        ty += 20
    if f.summaries:
        s = f.summaries[-1]
        ui.text(ui.fit(orihime.end_phrase(s), "small", w - 32), "small", "light_gray", (x + 16, y + h - 64))
        ui.text(
            ui.fit(
                f"Dernier combat : {s.get('duree', 0)} s — {s.get('resume_addon') or 'aucune alerte'}", "tiny", w - 32
            ),
            "tiny",
            "gray",
            (x + 16, y + h - 40),
        )


def _add_rule(ui, ori):
    state = ui.state
    kind = state.get("ori_kind", "incantation")
    name = ui.inputs.get("ori_name", "").strip()
    texte = ui.inputs.get("ori_text", "").strip()
    rule = {"kind": kind, "label": name, "texte": texte or name, "danger": state.get("ori_danger", False)}
    if kind == "incantation":
        rule["spell"] = name
    elif kind == "aura":
        rule["aura"] = name
    else:
        rule["seuil"] = name
        rule["label"] = f"PV sous {name} %"
    try:
        ori.rules.add(rule)
    except ValueError as e:
        ui.notify(str(e), 6)
        return
    ui.inputs["ori_name"] = ui.inputs["ori_text"] = ""
    ui.notify("Alerte ajoutée : « Installer dans le jeu » pour l'envoyer à Orihime.")


def _draw_rules(ui, rect, ori):
    x, y, w, h = rect
    state = ui.state
    ui.frame(rect, f"Vos alertes ({len(ori.rules.rules)})")
    ty = y + 44
    kind = state.get("ori_kind", "incantation")
    bx = x + 16
    for key, label in KIND_LABELS:
        bw = ui.width(label, "small") + 26
        ui.pill((bx, ty, bw, 26), label, kind == key, lambda k=key: state.update(ori_kind=k))
        bx += bw + 6
    ty += 34
    hint = {"incantation": "Nom du sort (ou son n°)", "aura": "Nom de l'effet", "pv": "Seuil en %"}[kind]
    ui.input_box((x + 16, ty, (w - 40) // 2, 28), "ori_name", hint)
    ui.input_box((x + 24 + (w - 40) // 2, ty, (w - 40) // 2, 28), "ori_text", "Texte affiché (facultatif)")
    ty += 36
    danger = state.get("ori_danger", False)
    if kind == "incantation":
        ui.pill(
            (x + 16, ty, 190, 26),
            "Sort dangereux" if danger else "Sort normal",
            danger,
            lambda: state.update(ori_danger=not danger),
        )
    ui.pill((x + w - 16 - 110, ty, 110, 26), "Ajouter", True, lambda: _add_rule(ui, ori))
    ty += 38
    for p in list(ori.rules.proposals)[:3]:
        r = p["rule"]
        ui.text(
            ui.fit(f"Hermes propose : {r['label']} ({r['kind']}) — {p.get('why', '')}", "small", w - 210),
            "small",
            "gold",
            (x + 16, ty + 4),
        )
        ui.pill((x + w - 186, ty, 84, 26), "Accepter", True, lambda rid=r["id"]: ori.rules.accept(rid))
        ui.pill((x + w - 96, ty, 80, 26), "Refuser", False, lambda rid=r["id"]: ori.rules.refuse(rid))
        ty += 32
    for r in ori.rules.rules:
        if ty > y + h - 90:
            break
        what = r.get("spell") or r.get("aura") or (f"{r.get('seuil')} %" if r.get("seuil") else "")
        ui.text(
            ui.fit(f"{r['label']} — {r['kind']} : {what}{' (danger)' if r.get('danger') else ''}", "small", w - 120),
            "small",
            "text",
            (x + 16, ty + 4),
        )
        ui.pill((x + w - 96, ty, 80, 26), "Retirer", False, lambda rid=r["id"]: ori.rules.remove(rid))
        ty += 30
    if not ori.rules.rules and not ori.rules.proposals:
        ui.text(
            ui.fit("Exemple : Incantation « Trait de l'ombre », sort dangereux.", "small", w - 32),
            "small",
            "gray",
            (x + 16, ty),
        )
    ui.pill(
        (x + 16, y + h - 44, w - 32, 30),
        "Installer dans le jeu (alertes + timers)",
        True,
        lambda: _background(ui, "Installation", lambda: install_rules(ui)),
    )


def _draw_voice_and_timers(ui, rect, ori):
    x, y, w, h = rect
    half = h // 2 - 6
    vrect = (x, y, w, half)
    ui.frame(vrect, "Packs de voix")
    ty = y + 44
    packs = orihime_voice.list_packs(PACKS_DIR)
    voice = ui.settings.get("orihime.piper_voice", orihime_voice.DEFAULT_VOICE)
    ui.text(
        ui.fit(f"Synthèse : Piper {voice} (féminine par défaut)", "small", w - 32), "small", "light_gray", (x + 16, ty)
    )
    ty += 24
    for p in packs[:3]:
        ui.text(
            ui.fit(f"{p.name} — {p.count()} réplique(s) — {p.manifest.get('credit', '')}", "tiny", w - 32),
            "tiny",
            "text",
            (x + 16, ty),
        )
        ty += 18
    busy = ui.state.get("ori_busy")
    ui.pill(
        (x + 16, ty + 6, w - 32, 28),
        busy or "Créer / compléter le pack de voix",
        not busy,
        lambda: _background(ui, "Pack de voix", lambda: build_pack(ui)),
    )
    ty += 42
    ui.input_box((x + 16, ty, w - 132, 28), "ori_import", "Vos répliques : chemins séparés par ;")
    ui.pill(
        (x + w - 108, ty, 92, 28),
        "Importer",
        False,
        lambda: _background(
            ui,
            "Import",
            lambda: import_lines(
                ui, [p.strip().strip('"') for p in ui.inputs.get("ori_import", "").split(";") if p.strip()]
            ),
        ),
    )
    trect = (x, y + half + 12, w, h - half - 12)
    ui.frame(trect, "Timers de boss appris")
    timers = ori.timers.timers()
    ty = trect[1] + 44
    if not timers:
        message(
            ui,
            trect,
            ["Appris de vos journaux de combat (/ha combatlog on),", "après au moins un combat de boss de 30 s."],
        )
        return
    bottom = trect[1] + trect[3] - 16
    for eid, t in list(timers.items()):
        if ty > bottom - 30:
            break
        n = len(t["spells"])
        ui.text(
            ui.fit(
                f"{t['name']} — {n} sort{'s' if n > 1 else ''}, {t['n']} combat{'s' if t['n'] > 1 else ''}",
                "small",
                w - 120,
            ),
            "small",
            "text",
            (x + 16, ty + 4),
        )
        ui.pill((x + w - 96, ty, 80, 26), "Oublier", False, lambda e=eid: ori.timers.forget(e))
        ty += 30
        for s in t["spells"][:4]:
            if ty > bottom - 18:
                break
            every = f", puis toutes les {s['every']:g} s" if s.get("every") else ""
            ui.text(
                ui.fit(f"   {s['name']} : à {s['first']:g} s{every}", "tiny", w - 32),
                "tiny",
                "light_gray",
                (x + 16, ty),
            )
            ty += 18
        ty += 6


def draw_orihime(ui, ctx, rect):
    x, y, w, h = rect
    ori = _ori(ui)
    if ori is None:
        ui.frame(rect, "Orihime")
        message(ui, rect, ["Orihime n'est pas chargée."])
        return
    col = (w - 32) // 3
    _draw_link(ui, pygame.Rect(x, y, col, h), ori)
    _draw_rules(ui, pygame.Rect(x + col + 16, y, col, h), ori)
    _draw_voice_and_timers(ui, pygame.Rect(x + 2 * (col + 16), y, col, h), ori)
