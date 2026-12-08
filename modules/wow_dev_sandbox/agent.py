"""WowDevSandbox comme outil des agents : tester les addons et WoW Assistant sans lancer le jeu.

Même forme que les autres outils d'AetherTwin (`TOOL_SPECS`, schémas « function calling ») : bus du Hub
(`module.wow_dev_sandbox.cmd.tool`) et serveur MCP stdio (`mcp_server.py`, nom `aethertwin_wowsandbox`).

Une session à la fois : `wds_start` connecte un personnage simulé (profil), puis les autres outils agissent dessus.
Les outils ne lèvent jamais : erreur → `{"ok": False, "error": …}` avec un message qui dit quoi corriger. Tout est
SIMULÉ : le dire quand on rapporte un résultat, un essai en jeu reste nécessaire.
"""

from __future__ import annotations

import time
from typing import Any

from modules.wow_dev_sandbox import profiles, world
from modules.wow_dev_sandbox.runtime import plain

MAX_TEXT = 60_000


def _fn(name: str, description: str, properties: dict | None = None, required: list | None = None) -> dict:
    params: dict[str, Any] = {"type": "object", "properties": properties or {}}
    if required:
        params["required"] = required
    return {"type": "function", "function": {"name": name, "description": description, "parameters": params}}


TOOL_SPECS: list[dict[str, Any]] = [
    _fn(
        "wds_profiles",
        "Profils de personnages simulés : toutes les classes de chaque version installée (Retail, "
        "Classic MoP, TBC, Classic Era, Forever), niveau maximum, équipés. Donne les id à passer à wds_start.",
        {
            "version": {
                "type": "string",
                "description": "Filtre facultatif : _retail_, _classic_, _anniversary_, _classic_era_ ou _forever_.",
            }
        },
    ),
    _fn(
        "wds_start",
        "Connecte un personnage simulé : faux dossier du jeu préparé, addons du dépôt recopiés puis "
        "chargés (ADDON_LOADED, PLAYER_LOGIN…). Remplace la session en cours (ses sauvegardes sont écrites).",
        {
            "profile": {"type": "string", "description": "Id du profil (ex. retail-warrior, classic_era-mage)."},
            "addons": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Addons à charger (tous par défaut).",
            },
            "locale": {"type": "string", "description": "Langue du client simulé : frFR (défaut) ou enUS."},
        },
        ["profile"],
    ),
    _fn(
        "wds_command",
        "Tape une ligne dans la discussion du jeu simulé (/ha, /aq, /ori, /reload, ou un message) et "
        "renvoie ce qui s'est affiché.",
        {
            "text": {"type": "string"},
            "seconds": {"type": "number", "description": "Temps de jeu à laisser passer après (0.5 s par défaut)."},
        },
        ["text"],
    ),
    _fn(
        "wds_chat",
        "Dernières lignes de la discussion (messages des addons, erreurs Lua en rouge).",
        {"last": {"type": "integer", "description": "Nombre de lignes (50 par défaut)."}},
    ),
    _fn(
        "wds_reload",
        "Comme /reload : SavedVariables écrites, addons recopiés depuis le dépôt (après une "
        "modification du code) puis rechargés.",
    ),
    _fn(
        "wds_combat",
        "Combat simulé contre une créature (Geôlier de l'Ethereum par défaut) : événements "
        "COMBAT_LOG_EVENT_UNFILTERED pour les addons et, si le journal de combat est actif, lignes dans "
        "Logs/WoWCombatLog.txt (lues par le bestiaire de WoW Assistant).",
        {
            "npc_id": {"type": "integer"},
            "name": {"type": "string"},
            "level": {"type": "integer"},
            "health": {"type": "integer"},
            "force_log": {"type": "boolean", "description": "Écrire le journal même si /combatlog est éteint."},
        },
    ),
    _fn(
        "wds_combat_log",
        "Active ou coupe le journal de combat (comme /combatlog).",
        {"on": {"type": "boolean"}},
        ["on"],
    ),
    _fn(
        "wds_frames",
        "Fenêtres de l'interface simulée (id, type, nom, texte, position) ; filtre par texte.",
        {"text": {"type": "string"}, "all": {"type": "boolean", "description": "Inclure les fenêtres cachées."}},
    ),
    _fn(
        "wds_click",
        "Clique sur une fenêtre (bouton…) désignée par son nom global, son texte affiché ou son id.",
        {
            "target": {"type": "string"},
            "button": {"type": "string", "description": "LeftButton (défaut) ou RightButton."},
        },
        ["target"],
    ),
    _fn(
        "wds_type",
        "Saisit du texte dans le champ actif de l'interface (après un clic dessus), Entrée en option.",
        {"text": {"type": "string"}, "enter": {"type": "boolean"}},
        ["text"],
    ),
    _fn(
        "wds_advance",
        "Laisse passer du temps de jeu (minuteries, OnUpdate) sans attendre réellement.",
        {"seconds": {"type": "number"}},
        ["seconds"],
    ),
    _fn(
        "wds_audit",
        "Analyse complète, sans session ouverte : chaque profil (ou ceux demandés) est connecté puis passé au "
        "crible (données du personnage, chargement des addons, toutes les commandes et sous-commandes, chaque "
        "élément cliquable, textes coupés, combat lu par le bestiaire, sauvegardes relues par WoW Assistant). "
        "Plusieurs minutes pour les 51 profils. Renvoie les constats regroupés et le chemin du rapport.",
        {
            "profiles": {"type": "array", "items": {"type": "string"}, "description": "Ids (tous par défaut)."},
            "version": {"type": "string", "description": "Seulement cette version (ex. _retail_)."},
        },
    ),
    _fn(
        "wds_report",
        "Bilan de la session : addons chargés, erreurs Lua, API du jeu manquantes dans la "
        "simulation, événements vus, combats.",
    ),
    _fn(
        "wds_saved_variables",
        "Contenu du fichier SavedVariables d'un addon (après wds_save ou /reload).",
        {"addon": {"type": "string"}, "per_character": {"type": "boolean"}},
        ["addon"],
    ),
    _fn("wds_save", "Écrit les SavedVariables maintenant (comme une déconnexion), là où WoW Assistant les lit."),
    _fn(
        "wds_screenshot",
        "Image PNG de l'écran du jeu simulé (fenêtres des addons, minicarte et ses icônes). "
        "Renvoie le chemin du fichier.",
    ),
    _fn(
        "wds_launch_assistant",
        "Lance WoW Assistant branché sur le faux dossier du jeu de la session (il lit les "
        "sauvegardes et le journal de combat comme avec le vrai jeu ; ses réglages restent ceux du bac à sable).",
    ),
]
TOOL_NAMES = {s["function"]["name"] for s in TOOL_SPECS}


class Bench:
    """État partagé des outils : la session en cours."""

    def __init__(self):
        self.session = None

    def need(self):
        if self.session is None:
            raise RuntimeError("aucune session : appelle d'abord wds_start avec un id de profil (wds_profiles)")
        return self.session


def _lines(entries) -> list[str]:
    return [plain(e["text"]) for e in entries]


def call_tool(bench: Bench, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Exécute un outil. Ne lève jamais : toute erreur devient `{"ok": False, "error": …}`."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if name not in TOOL_NAMES:
            raise ValueError(f"outil inconnu : {name!r} (outils : {', '.join(sorted(TOOL_NAMES))})")
        if name == "wds_profiles":
            version = str(args.get("version") or "")
            items = [
                {
                    "id": p["id"],
                    "label": p["label"],
                    "level": p["player"]["level"],
                    "race": p["player"]["raceName"],
                    "ilvl": p["player"]["ilvl"],
                }
                for p in profiles.all_profiles(log=lambda _m: None)
                if not version or p["version"] == version
            ]
            return {"ok": True, "profiles": items, "simule": True}
        if name == "wds_start":
            from modules.wow_dev_sandbox.session import Session

            if bench.session is not None:
                bench.session.close()
                bench.session = None
            bench.session = Session(
                str(args.get("profile", "")), addons=args.get("addons") or None, locale=args.get("locale") or None
            )
            rep = bench.session.report()
            return {
                "ok": True,
                "personnage": rep["personnage"],
                "addons": rep["addons_charges"],
                "erreurs_lua": rep["nb_erreurs"],
                "discussion": _lines(bench.session.chat(20)),
                "simule": True,
            }
        if name == "wds_audit":
            from modules.wow_dev_sandbox import audit

            ids = [str(i) for i in args.get("profiles") or []]
            if not ids and args.get("version"):
                ids = [p["id"] for p in profiles.all_profiles(log=lambda _m: None) if p["version"] == args["version"]]
            report = audit.audit_all(ids or None, log=lambda _m: None)
            js, md = audit.write_report(report)
            res = report["resume"]
            return {
                "ok": True,
                "profils": res["profils"],
                "erreurs": res["erreurs"],
                "avertissements": res["avertissements"],
                "constats": res["constats"][:80],
                "rapport": str(md),
                "donnees": str(js),
                "captures": report["captures"],
                "simule": True,
            }
        s = bench.need()
        if name == "wds_command":
            out = s.command(str(args.get("text", "")), float(args.get("seconds", 0.5)))
            return {"ok": True, "affiche": _lines(out)}
        if name == "wds_chat":
            return {"ok": True, "lignes": _lines(s.chat(int(args.get("last", 50))))}
        if name == "wds_reload":
            return {"ok": True, **s.reload()}
        if name == "wds_combat":
            target = {
                k2: args[k1]
                for k1, k2 in (("npc_id", "npcId"), ("name", "name"), ("level", "level"), ("health", "health"))
                if args.get(k1) not in (None, "")
            }
            return {"ok": True, **s.combat(target, bool(args.get("force_log"))), "simule": True}
        if name == "wds_combat_log":
            return {
                "ok": True,
                "journal_actif": s.set_combat_logging(bool(args.get("on"))),
                "fichier": str(world.combat_log(s.version)),
            }
        if name == "wds_frames":
            needle = str(args.get("text") or "").lower()
            frames = s.rt.frames(visible_only=not args.get("all"))
            if needle:
                frames = [
                    f
                    for f in frames
                    if needle in str(f.get("text", "")).lower() or needle in str(f.get("name") or "").lower()
                ]
            return {"ok": True, "fenetres": frames[:300], "total": len(frames)}
        if name == "wds_click":
            target = str(args.get("target", ""))
            fid = int(target) if target.isdigit() else s.rt.find_frame(target)
            if fid is None:
                raise ValueError(f"aucune fenêtre visible « {target} » (wds_frames pour voir ce qui est affiché)")
            before = len(s.chat_history)
            s.rt.click(fid, str(args.get("button") or "LeftButton"))
            s.rt.run_for(0.3)
            return {"ok": True, "id": fid, "affiche": _lines(s.chat_history[before:])}
        if name == "wds_type":
            if not s.rt.type_text(str(args.get("text", ""))):
                raise ValueError("aucun champ de saisie actif : clique d'abord dessus (wds_click)")
            if args.get("enter"):
                s.rt.key("ENTER")
            s.rt.run_for(0.2)
            return {"ok": True}
        if name == "wds_advance":
            s.rt.run_for(max(0.0, min(3600.0, float(args.get("seconds", 1)))))
            return {"ok": True, "horloge": round(s.rt.now(), 2)}
        if name == "wds_report":
            return {"ok": True, **s.report(), "simule": True}
        if name == "wds_saved_variables":
            path = s.saved_file(str(args.get("addon", "")), bool(args.get("per_character")))
            if not path.is_file():
                raise ValueError(f"pas encore de fichier {path.name} : appelle wds_save (ou /reload) d'abord")
            text = path.read_text(encoding="utf-8", errors="replace")
            return {"ok": True, "fichier": str(path), "texte": text[:MAX_TEXT], "tronque": len(text) > MAX_TEXT}
        if name == "wds_save":
            return {"ok": True, "ecrits": s.save()}
        if name == "wds_screenshot":
            from modules.wow_dev_sandbox.app import screenshot

            folder = world.WORLD.parent / "captures"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{s.profile['id']}-{time.strftime('%Y%m%d-%H%M%S')}.png"
            return {"ok": True, "image": screenshot(s, str(path))}
        if name == "wds_launch_assistant":
            s.save()
            proc = world.launch_assistant(s.version)
            return {"ok": True, "pid": proc.pid, "dossier_du_jeu": str(world.version_dir(s.version))}
        raise ValueError(f"outil non géré : {name}")
    except Exception as exc:  # noqa: BLE001 — l'agent reçoit toujours une réponse
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


__all__ = ["TOOL_SPECS", "TOOL_NAMES", "Bench", "call_tool"]
