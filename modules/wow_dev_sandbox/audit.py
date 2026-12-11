"""
WowDevSandbox : analyse complète des profils (le travail de vérification qu'on ferait à la main, personnage par
personnage).

Pour chaque profil :
- données du personnage : niveau, emplacements d'équipement, objets (nom, icône, niveau requis, place, armure et
  armes permises à la classe), sacs, quêtes, métiers, sorts, spécialisation, zone, réputations ;
- chargement des addons : erreurs Lua, fonctions de l'API simulée manquantes ;
- commandes : toutes les commandes `/…` des addons, puis leurs sous-commandes trouvées dans l'aide ;
- interface : chaque élément cliquable visible est survolé puis cliqué (les fenêtres qui s'ouvrent sont
  explorées à leur tour, les boutons « fermer » en dernier), saisie dans les champs, molette ; textes coupés,
  fenêtres hors de l'écran ;
- combat simulé avec journal, lu par le bestiaire de WoW Assistant ;
- /reload puis sauvegardes relues par WoW Assistant (comme avec le vrai jeu) et comparées au profil.

    report = audit_all()                     # les 51 profils
    report = audit_all(["retail-warrior"])   # un seul
    write_report(report)                     # data/wow_dev_sandbox/audit/<date>.json et .md

Tout est simulé : un profil « sans erreur » veut dire sans erreur dans la simulation, pas en jeu.
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

from modules.wow_dev_sandbox import profiles, world
from modules.wow_dev_sandbox.runtime import plain

AUDIT_DIR = profiles.DATA_DIR / "audit"
HUD_APP = profiles.REPO_ROOT / "modules" / "gaming_hud" / "app"

MAX_CLICKS = 1500  # éléments cliqués par profil au plus
MAX_SECONDS = 20.0  # temps réel au plus pour explorer ce qu'ouvre une commande ou un clic de départ
CLOSE_WORDS = ("close", "fermer", "quitter", "annuler", "cancel", "×", "x")
DANGEROUS = ("reset", "wipe", "efface", "vider", "supprim", "logout", "quit")

# emplacements d'équipement attendus (1 tête … 16 main droite) ; 18 : distance / relique avant Mists of Pandaria
BASE_SLOTS = (1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)
RANGED_SLOT_VERSIONS = ("_classic_era_", "_forever_", "_anniversary_")
SLOT_LOCS = {
    1: {"INVTYPE_HEAD"},
    2: {"INVTYPE_NECK"},
    3: {"INVTYPE_SHOULDER"},
    5: {"INVTYPE_CHEST", "INVTYPE_ROBE"},
    6: {"INVTYPE_WAIST"},
    7: {"INVTYPE_LEGS"},
    8: {"INVTYPE_FEET"},
    9: {"INVTYPE_WRIST"},
    10: {"INVTYPE_HAND"},
    11: {"INVTYPE_FINGER"},
    12: {"INVTYPE_FINGER"},
    13: {"INVTYPE_TRINKET"},
    14: {"INVTYPE_TRINKET"},
    15: {"INVTYPE_CLOAK"},
    16: {"INVTYPE_2HWEAPON", "INVTYPE_WEAPON", "INVTYPE_WEAPONMAINHAND", "INVTYPE_RANGED", "INVTYPE_RANGEDRIGHT"},
    17: {"INVTYPE_WEAPON", "INVTYPE_WEAPONOFFHAND", "INVTYPE_SHIELD", "INVTYPE_HOLDABLE", "INVTYPE_2HWEAPON"},
    18: {"INVTYPE_RANGED", "INVTYPE_RANGEDRIGHT", "INVTYPE_THROWN", "INVTYPE_RELIC"},
}
ARMOR_NAMES = {1: "tissu", 2: "cuir", 3: "mailles", 4: "plaques"}
ARMOR_SLOTS = (1, 3, 5, 6, 7, 8, 9, 10)
# classes qui n'ont pas encore leur armure la plus lourde au niveau maximum de Classic Era / Forever : aucune
# (chasseur et chaman portent les mailles dès 40) ; avant 40 ce serait du cuir.
HYBRID_CLASSES = {3, 7}  # chasseur, chaman : cuir avant le niveau 40


def _finding(level: str, area: str, message: str, detail: str = "") -> dict:
    return {"gravite": level, "zone": area, "message": message, **({"detail": detail} if detail else {})}


# ------------------------------------------------------------------------------------------- données du profil
def check_profile_data(p: dict) -> list[dict]:
    """Cohérence du personnage simulé (sans lancer les addons)."""
    out: list[dict] = []
    version, player = p["version"], p["player"]
    conf = profiles.VERSIONS.get(version, {})
    items = {int(k): v for k, v in p.get("items", {}).items()}
    equipment = {int(k): int(v) for k, v in p.get("equipment", {}).items()}
    class_id = int(player.get("classId", 0))

    if player.get("level") != conf.get("maxLevel"):
        out.append(_finding("erreur", "profil", f"niveau {player.get('level')} au lieu de {conf.get('maxLevel')}"))
    for key in ("name", "raceName", "className", "faction"):
        if not player.get(key):
            out.append(_finding("erreur", "profil", f"champ du personnage vide : {key}"))
    if not p.get("zone", {}).get("name"):
        out.append(_finding("avertissement", "profil", "nom de zone vide", str(p.get("zone"))))
    if version in ("_retail_", "_classic_") and not player.get("spec"):
        out.append(_finding("avertissement", "profil", "pas de spécialisation"))

    expected = list(BASE_SLOTS) + ([18] if version in RANGED_SLOT_VERSIONS else [])
    for slot in expected:
        if slot not in equipment:
            out.append(_finding("avertissement", "équipement", f"emplacement {slot} vide"))
    if version not in RANGED_SLOT_VERSIONS and 18 in equipment:
        out.append(
            _finding("erreur", "équipement", "emplacement 18 (distance) rempli alors que cette version ne l'a plus")
        )
    main = items.get(equipment.get(16, 0), {})
    if (
        main
        and main.get("equipLoc") not in ("INVTYPE_2HWEAPON", "INVTYPE_RANGED", "INVTYPE_RANGEDRIGHT")
        and 17 not in equipment
    ):
        out.append(_finding("avertissement", "équipement", "arme à une main sans main gauche (emplacement 17 vide)"))
    if main.get("equipLoc") == "INVTYPE_2HWEAPON" and 17 in equipment and class_id != 1:
        out.append(_finding("erreur", "équipement", "arme à deux mains et main gauche en même temps"))
    if (
        version not in RANGED_SLOT_VERSIONS
        and main.get("equipLoc") == "INVTYPE_RANGEDRIGHT"
        and version == "_classic_era_"
    ):
        out.append(_finding("erreur", "équipement", "baguette en main droite"))

    max_armor = profiles.ARMOR.get(class_id, 1)
    ilvls = []
    for slot, item_id in sorted(equipment.items()):
        item = items.get(item_id)
        if not item:
            out.append(_finding("erreur", "équipement", f"emplacement {slot} : objet {item_id} absent du catalogue"))
            continue
        label = f"emplacement {slot} « {item.get('name', '?')} » ({item_id})"
        if not item.get("name"):
            out.append(_finding("erreur", "équipement", f"emplacement {slot} : objet {item_id} sans nom"))
        if not item.get("icon"):
            out.append(_finding("avertissement", "équipement", f"{label} sans icône"))
        if int(item.get("reqLevel") or 0) > int(player.get("level") or 0):
            out.append(_finding("erreur", "équipement", f"{label} demande le niveau {item.get('reqLevel')}"))
        loc = item.get("equipLoc")
        if slot in SLOT_LOCS and loc not in SLOT_LOCS[slot]:
            out.append(_finding("erreur", "équipement", f"{label} : place {loc} impossible ici"))
        if slot in ARMOR_SLOTS and item.get("classId") == 4:
            sub = int(item.get("subclassId") or 0)
            if sub > max_armor:
                out.append(
                    _finding(
                        "erreur",
                        "équipement",
                        f"{label} : {ARMOR_NAMES.get(sub, sub)} interdit à la classe ({ARMOR_NAMES.get(max_armor)})",
                    )
                )
            elif 0 < sub < max_armor:
                out.append(
                    _finding(
                        "avertissement",
                        "équipement",
                        f"{label} : {ARMOR_NAMES.get(sub, sub)} au lieu de {ARMOR_NAMES.get(max_armor)}",
                    )
                )
        if item.get("ilvl"):
            ilvls.append((int(item["ilvl"]), label))
    if ilvls:
        mean = sum(v for v, _ in ilvls) / len(ilvls)
        for value, label in ilvls:
            if value < mean * 0.7:
                out.append(
                    _finding(
                        "avertissement",
                        "équipement",
                        f"{label} : niveau d'objet {value}, bien sous la moyenne ({mean:.0f})",
                    )
                )

    for bag_id, bag in p.get("bags", {}).items():
        for slot, entry in bag.get("slots", {}).items():
            item = items.get(int(entry.get("id", 0)))
            if not item or not item.get("name"):
                out.append(_finding("erreur", "sacs", f"sac {bag_id} case {slot} : objet {entry.get('id')} inconnu"))
            elif int(entry.get("count", 1)) > max(1, int(item.get("stack") or 1)):
                out.append(
                    _finding(
                        "avertissement",
                        "sacs",
                        f"sac {bag_id} case {slot} « {item['name']} » : "
                        f"{entry.get('count')} pour une pile de {item.get('stack')}",
                    )
                )

    if conf.get("quests") and not p.get("quests"):
        out.append(_finding("avertissement", "quêtes", "aucune quête dans le journal"))
    for q in p.get("quests", []):
        if not q.get("title"):
            out.append(_finding("erreur", "quêtes", f"quête {q.get('id')} sans titre"))
        if int(q.get("level") or 0) > int(conf.get("maxLevel") or 0):
            out.append(_finding("erreur", "quêtes", f"quête {q.get('id')} de niveau {q.get('level')}"))
        for o in q.get("objectives", []):
            m = re.search(r"(\d+)/(\d+)", str(o.get("text", "")))
            if m and bool(o.get("done")) != (int(m.group(1)) >= int(m.group(2))):
                out.append(
                    _finding(
                        "avertissement",
                        "quêtes",
                        f"quête {q.get('id')} : objectif « {o.get('text')} » "
                        f"marqué {'fait' if o.get('done') else 'à faire'}",
                    )
                )
    pmax = profiles.PROFESSION_MAX.get(version)
    if len(p.get("professions", [])) != 2:
        out.append(_finding("avertissement", "métiers", f"{len(p.get('professions', []))} métier(s) principal(aux)"))
    for prof in p.get("professions", []):
        if not prof.get("name") or not prof.get("icon"):
            out.append(_finding("erreur", "métiers", f"métier incomplet : {prof}"))
        if pmax and int(prof.get("max") or 0) != pmax:
            out.append(
                _finding(
                    "avertissement", "métiers", f"{prof.get('name')} : maximum {prof.get('max')} au lieu de {pmax}"
                )
            )
    spells = p.get("spells", [])
    if len(spells) < 3:
        out.append(_finding("avertissement", "sorts", f"seulement {len(spells)} sort(s)"))
    for s in spells:
        if not s.get("name") or not s.get("icon"):
            out.append(_finding("erreur", "sorts", f"sort {s.get('id')} sans nom ou sans icône"))
    for r in p.get("reputations", []):
        if not r.get("name"):
            out.append(_finding("avertissement", "réputations", f"faction {r.get('id')} sans nom"))
    return out


# ------------------------------------------------------------------------------------------- session simulée
_PATH_LUA = """
function WDS_AuditPath(f)
    local parts, cur = {}, f
    while cur do
        if cur._name then table.insert(parts, 1, cur._name) break end
        local idx, p = 0, cur._parent
        if p then for i, c in ipairs(p._children) do if c == cur then idx = i break end end end
        table.insert(parts, 1, cur._kind .. "#" .. idx)
        cur = p
    end
    return table.concat(parts, ">")
end
"""


class _Explorer:
    """Survole et clique tout ce qui est cliquable, en suivant les fenêtres qui s'ouvrent."""

    def __init__(self, session, findings: list[dict], log: Callable[[str], None]):
        self.s = session
        self.findings = findings
        self.log = log
        self.done: set[str] = set()
        self.clicks = 0

    @property
    def rt(self):
        return self.s.rt

    def _install(self):
        self.rt.lua.execute(_PATH_LUA)

    def _hits(self) -> list[tuple[str, int, str]]:
        g = self.rt.lua.globals()
        out, seen = [], set()
        for item in self.rt.draw_list():
            if item.get("kind") != "hit" or item["id"] in seen:
                continue
            seen.add(item["id"])
            f = self.rt.frame(item["id"])
            if f is None:
                continue
            text = (
                plain(f._fs._text) if f._kind in ("Button", "CheckButton") and f._fs is not None and f._fs._text else ""
            )
            out.append((str(g.WDS_AuditPath(f)), int(item["id"]), text))
        return out

    def _guard(self, what: str, action: Callable[[], None]):
        before = len(self.rt.errors)
        try:
            action()
        except Exception as exc:  # noqa: BLE001 — une erreur Python dans la simulation est un défaut à signaler
            self.findings.append(
                _finding("erreur", "interface", f"{what} : exception {type(exc).__name__}", str(exc)[:300])
            )
        if self.rt.reload_requested:
            self.rt.reload_requested = False
            self.s.reload()
            self._install()
        for e in self.rt.errors[before:]:
            self.findings.append(_finding("erreur", "lua", f"{what} → {e['where']}", e["message"][:400]))

    @staticmethod
    def _is_close(path: str, text: str) -> bool:
        last = path.rsplit(">", 1)[-1].lower()
        t = text.strip().lower()
        return "close" in last or "fermer" in last or t in CLOSE_WORDS or "fermer" in t

    @staticmethod
    def _is_dangerous(path: str, text: str) -> bool:
        both = (path + " " + text).lower()
        return any(w in both for w in DANGEROUS)

    def run(self, budget: float = MAX_SECONDS, max_clicks: int = MAX_CLICKS):
        self._install()
        start = time.monotonic()
        deferred: dict[str, str] = {}
        while self.clicks < max_clicks and time.monotonic() - start < budget:
            pending = [h for h in self._hits() if h[0] not in self.done]
            if not pending:
                break
            normal = [h for h in pending if not self._is_close(h[0], h[2])]
            for path, _fid, text in pending:
                if self._is_close(path, text):
                    deferred[path] = text
            if not normal:
                break
            path, fid, text = normal[-1]  # le plus récent d'abord : on suit la fenêtre qui vient de s'ouvrir
            self.done.add(path)
            if self._is_dangerous(path, text):
                continue
            self.clicks += 1
            label = f"clic « {text or path} »"
            self._guard(f"survol « {text or path} »", lambda fid=fid: (self.rt.hover(fid), self.rt.run_for(0.05)))
            self._guard(label, lambda fid=fid: (self.rt.click(fid), self.rt.run_for(0.25)))
            f = self.rt.frame(fid)
            if f is not None and f._kind == "EditBox":
                self._guard(
                    f"saisie dans « {path} »",
                    lambda: (
                        self.rt.type_text("essai"),
                        self.rt.key("ENTER"),
                        self.rt.key("ESCAPE"),
                        self.rt.run_for(0.1),
                    ),
                )
            if f is not None and f._wheel:
                self._guard(f"molette sur « {path} »", lambda fid=fid: (self.rt.wheel(fid, -1), self.rt.wheel(fid, 1)))
            self.rt.hover(None)
        for path, text in deferred.items():
            if path in self.done or self._is_dangerous(path, text):
                continue
            fid = self.rt.find_frame(path.rsplit(">", 1)[-1]) if ">" not in path else None
            if fid is not None:
                self.clicks += 1
                self._guard(f"clic « {text or path} »", lambda fid=fid: (self.rt.click(fid), self.rt.run_for(0.2)))
        return self.clicks


def _layout_checks(session, findings: list[dict]):
    """Textes plus larges que leur cadre (coupés en jeu) et fenêtres hors de l'écran."""
    rt = session.rt
    width, height = session.size
    seen = set()
    for item in rt.draw_list():
        if item.get("kind") == "text" and item.get("w"):
            text = plain(str(item.get("text", "")))
            if "\n" in text or not text.strip():
                continue
            need = rt.measure_fn(text, item.get("size") or 12, 0)
            key = ("texte", text[:60])
            if (
                need > float(item["w"]) + 4
                and key not in seen
                and float(item.get("h") or 0) < (item.get("size") or 12) * 2
            ):
                seen.add(key)
                findings.append(
                    _finding(
                        "avertissement",
                        "mise en page",
                        f"texte coupé : « {text[:80]} »",
                        f"{need:.0f} px pour {float(item['w']):.0f} px",
                    )
                )
    for f in rt.frames(named_only=True):
        r = f.get("rect")
        if (
            r
            and f["kind"] not in ("FontString",)
            and (r[0] + r[2] < 0 or r[1] + r[3] < 0 or r[0] > width or r[1] > height)
        ):
            findings.append(_finding("avertissement", "mise en page", f"« {f['name']} » hors de l'écran", str(r)))


def _slash_commands(rt) -> dict[str, list[str]]:
    """{première forme : toutes les formes} des commandes enregistrées (/hermes : /hermes, /ha…)."""
    g = rt.lua.globals()
    out = {}
    for key in list(g.SlashCmdList.keys()):
        forms = [g[f"SLASH_{key}{i}"] for i in range(1, 10)]
        forms = [f for f in forms if isinstance(f, str)]
        if forms:
            out[forms[0]] = forms
    return dict(sorted(out.items()))


def _subcommands(lines: list[str], forms: list[str]) -> list[str]:
    found = set()
    for line in lines:
        for cmd in forms:
            for m in re.finditer(re.escape(cmd) + r" ([a-zA-Zéèàùç_]+)", line):
                found.add(m.group(1))
    return sorted(found)


def _assistant_parsers():
    if str(HUD_APP) not in sys.path:
        sys.path.insert(0, str(HUD_APP))
    import bestiary
    from game_connection import build_snapshot
    from lua_parser import parse_lua_file

    return bestiary, build_snapshot, parse_lua_file


def _compare_snapshot(p: dict, snap: dict, findings: list[dict]):
    char = snap.get("character", {})
    player = p["player"]
    if char.get("name") != player["name"]:
        findings.append(_finding("erreur", "sauvegarde", f"nom lu par WoW Assistant : {char.get('name')!r}"))
    if int(char.get("level") or 0) != int(player["level"]):
        findings.append(
            _finding("erreur", "sauvegarde", f"niveau lu : {char.get('level')} au lieu de {player['level']}")
        )
    if str(char.get("classFile", "")).upper() != player["class"]:
        findings.append(_finding("erreur", "sauvegarde", f"classe lue : {char.get('classFile')!r}"))
    if int(char.get("money") or 0) != int(player["money"]):
        findings.append(
            _finding("avertissement", "sauvegarde", f"argent lu : {char.get('money')} au lieu de {player['money']}")
        )
    equipped = [e for e in snap.get("equipment", []) if e.get("itemID") or e.get("id") or e.get("link")]
    if len(equipped) < len(p.get("equipment", {})):
        findings.append(
            _finding(
                "erreur", "sauvegarde", f"{len(equipped)} objet(s) équipé(s) lus sur {len(p.get('equipment', {}))}"
            )
        )
    bag_items = sum(len(b.get("slots", {})) for b in p.get("bags", {}).values())
    if bag_items and not snap.get("inventory", {}).get("items"):
        findings.append(_finding("erreur", "sauvegarde", "sacs vides dans la sauvegarde"))
    if p.get("quests") and int(snap.get("quests", {}).get("count") or 0) != len(p["quests"]):
        findings.append(
            _finding(
                "erreur", "sauvegarde", f"{snap.get('quests', {}).get('count')} quête(s) lue(s) sur {len(p['quests'])}"
            )
        )
    if p.get("professions") and len(snap.get("professions", [])) < len(p["professions"]):
        findings.append(
            _finding(
                "erreur",
                "sauvegarde",
                f"{len(snap.get('professions', []))} métier(s) lu(s) sur {len(p['professions'])}",
            )
        )
    if not char.get("zone"):
        findings.append(_finding("avertissement", "sauvegarde", "zone vide dans la sauvegarde"))


def audit_profile(profile_id: str, log: Callable[[str], None] = print, screenshots: Path | None = None) -> dict:
    """Analyse d'un profil ; renvoie {profil, constats, chiffres}."""
    from modules.wow_dev_sandbox.session import Session

    t0 = time.monotonic()
    p = profiles.find_profile(profile_id)
    if p is None:
        raise KeyError(f"profil inconnu : {profile_id}")
    findings = check_profile_data(p)
    stats: dict = {}
    painter = None
    try:
        from modules.wow_dev_sandbox import app as app_mod
        from modules.wow_dev_sandbox.runtime import default_measure

        app_mod.pygame.display.init() if not app_mod.pygame.display.get_init() else None
        app_mod.pygame.font.init()
        holder: dict = {}

        def font(size):
            return holder["painter"].font(size) if "painter" in holder else app_mod.pygame.font.SysFont("arial", size)

        session = Session(profile_id, measure=default_measure(font))
        painter = app_mod.make_painter(session)
        holder["painter"] = painter
    except Exception as exc:  # noqa: BLE001
        findings.append(_finding("erreur", "lua", f"démarrage impossible : {type(exc).__name__}", str(exc)[:400]))
        return {"profil": profile_id, "label": p["label"], "constats": findings, "chiffres": stats}

    rt = session.rt
    for e in rt.errors:
        findings.append(_finding("erreur", "lua", f"chargement → {e['where']}", e["message"][:400]))
    stats["addons"] = list(rt.loaded)
    if screenshots:
        screenshots.mkdir(parents=True, exist_ok=True)
        app_mod.screenshot(session, str(screenshots / f"{profile_id}-connexion.png"), painter)

    # commandes et sous-commandes
    explorer = _Explorer(session, findings, log)
    commands = _slash_commands(rt)
    stats["commandes"] = []
    for cmd, forms in commands.items():
        if cmd.lower() in ("/reload", "/rl", "/reloadui", "/run", "/script", "/dump", "/logout", "/quit", "/camp"):
            continue
        for arg in ("", "help", "aide"):
            before = len(session.chat_history)
            line = f"{cmd} {arg}".strip()
            explorer._guard(f"commande {line}", lambda c=line: session.command(c, 0.3))
            explorer.run()  # ce que la commande a ouvert
            if arg == "help":
                subs = _subcommands([plain(e["text"]) for e in session.chat_history[before:]], forms)
                for sub in subs:
                    if any(w in sub.lower() for w in DANGEROUS):
                        continue
                    explorer._guard(f"commande {cmd} {sub}", lambda c=f"{cmd} {sub}": session.command(c, 0.3))
                    explorer.run()
                    stats["commandes"].append(f"{cmd} {sub}")
        stats["commandes"].append(cmd)
    _layout_checks(session, findings)
    if screenshots:
        app_mod.screenshot(session, str(screenshots / f"{profile_id}-commandes.png"), painter)

    # interface : ce qui reste visible, puis chaque bouton de la minicarte (clic gauche et droit) à nouveau
    explorer.run()
    for name in ("HermesAssistantMinimapButton", "AetherQuestMinimapButton", "OrihimeMinimapButton",
                 "CartographeMinimapButton", "ArtisanMinimapButton"):
        for button in ("LeftButton", "RightButton"):
            fid = session.rt.find_frame(name)
            if fid is not None:
                explorer._guard(
                    f"clic {button} sur {name}",
                    lambda fid=fid, b=button: (session.rt.click(fid, b), session.rt.run_for(0.3)),
                )
                explorer.run()
    stats["clics"] = explorer.clicks
    stats["elements_vus"] = len(explorer.done)

    # combat avec journal, lu par le bestiaire
    bestiary, build_snapshot, parse_lua_file = _assistant_parsers()
    log_path = world.combat_log(session.version)
    log_path.unlink(missing_ok=True)
    session.set_combat_logging(True)
    fight = {}
    explorer._guard("combat simulé", lambda: fight.update(session.combat()))
    stats["combat"] = {k: fight.get(k) for k in ("vaincu", "evenements", "lignes_journal")}
    if not fight.get("vaincu"):
        findings.append(_finding("erreur", "combat", "la cible n'est pas morte"))
    if log_path.is_file():

        class _Store:
            def __init__(self):
                self.e = {}

            def entry(self, cid, name=""):
                return self.e.setdefault(cid, {"name": name})

        store = _Store()
        reader = bestiary.CombatLogReader(store)
        for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
            reader.feed(line)
        target = fight.get("npcId") or 23008
        if not store.e.get(target, {}).get("kills"):
            findings.append(_finding("erreur", "combat", "le bestiaire de WoW Assistant ne voit pas la victoire"))
    else:
        findings.append(_finding("erreur", "combat", "journal de combat non écrit"))

    # /reload puis lecture des sauvegardes par WoW Assistant
    explorer._guard("/reload", lambda: session.reload())
    for e in session.rt.errors:
        findings.append(_finding("erreur", "lua", f"après /reload → {e['where']}", e["message"][:400]))
    explorer._guard("/ha save", lambda: session.command("/ha save", 1.0))
    session.save()
    sv = session.saved_file("HermesAssistant")
    if sv.is_file():
        try:
            snap, err = build_snapshot(parse_lua_file(sv.read_text(encoding="utf-8", errors="replace")), 0)
        except Exception as exc:  # noqa: BLE001
            snap, err = None, f"{type(exc).__name__}: {exc}"
        if snap is None:
            findings.append(_finding("erreur", "sauvegarde", "WoW Assistant ne lit pas la sauvegarde", err))
        else:
            _compare_snapshot(p, snap, findings)
    else:
        findings.append(_finding("erreur", "sauvegarde", "HermesAssistant.lua non écrit"))
    missing = dict(rt.missing)  # rt : la session d'avant le /reload
    for key, count in session.rt.missing.items():
        missing[key] = missing.get(key, 0) + count
    stats["api_manquantes"] = dict(sorted(missing.items(), key=lambda kv: -kv[1])[:30])
    stats["secondes"] = round(time.monotonic() - t0, 1)
    session.close()
    log(
        f"{profile_id} : {sum(f['gravite'] == 'erreur' for f in findings)} erreur(s), "
        f"{sum(f['gravite'] == 'avertissement' for f in findings)} avertissement(s), {stats['clics']} clics, "
        f"{stats['secondes']} s"
    )
    return {"profil": profile_id, "label": p["label"], "constats": _dedupe(findings), "chiffres": stats}


def _dedupe(findings: list[dict]) -> list[dict]:
    seen, out = {}, []
    for f in findings:
        key = (f["gravite"], f["zone"], f["message"], f.get("detail", ""))
        if key in seen:
            seen[key]["fois"] = seen[key].get("fois", 1) + 1
            continue
        seen[key] = f
        out.append(f)
    return out


def audit_all(ids: list[str] | None = None, log: Callable[[str], None] = print, screenshots: bool = True) -> dict:
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    shots = AUDIT_DIR / time.strftime("%Y%m%d-%H%M%S") if screenshots else None
    wanted = ids or [p["id"] for p in profiles.all_profiles(log=lambda _m: None)]
    results = []
    for pid in wanted:
        try:
            results.append(audit_profile(pid, log=log, screenshots=shots))
        except Exception as exc:  # noqa: BLE001 — un profil cassé ne doit pas arrêter l'analyse
            results.append(
                {
                    "profil": pid,
                    "label": pid,
                    "chiffres": {},
                    "constats": [_finding("erreur", "analyse", f"{type(exc).__name__}", str(exc)[:400])],
                }
            )
            log(f"{pid} : analyse interrompue ({type(exc).__name__}: {exc})")
    return {
        "debut": started,
        "fin": time.strftime("%Y-%m-%d %H:%M:%S"),
        "profils": results,
        "captures": str(shots) if shots else "",
        "resume": summarize(results),
        "simule": True,
    }


def summarize(results: list[dict]) -> dict:
    """Constats regroupés : le même défaut vu sur plusieurs profils n'est listé qu'une fois."""
    groups: dict = {}
    for r in results:
        for f in r["constats"]:
            key = (f["gravite"], f["zone"], f["message"], f.get("detail", ""))
            groups.setdefault(key, []).append(r["profil"])
    rows = [{"gravite": k[0], "zone": k[1], "message": k[2], "detail": k[3], "profils": v} for k, v in groups.items()]
    rows.sort(key=lambda row: (row["gravite"] != "erreur", -len(row["profils"]), row["zone"], row["message"]))
    return {
        "profils": len(results),
        "erreurs": sum(r["gravite"] == "erreur" for r in rows),
        "avertissements": sum(r["gravite"] == "avertissement" for r in rows),
        "constats": rows,
    }


def write_report(report: dict, folder: Path = AUDIT_DIR) -> tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    js = folder / f"analyse-{stamp}.json"
    md = folder / f"analyse-{stamp}.md"
    js.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    res = report["resume"]
    lines = [
        f"# Analyse WowDevSandbox ({report['debut']} → {report['fin']})",
        "",
        f"{res['profils']} profils · {res['erreurs']} erreur(s) distincte(s) · {res['avertissements']} "
        f"avertissement(s) distinct(s). Tout est simulé.",
        "",
        "| Gravité | Zone | Constat | Profils |",
        "|---|---|---|---|",
    ]
    for row in res["constats"]:
        who = ", ".join(row["profils"]) if len(row["profils"]) <= 6 else f"{len(row['profils'])} profils"
        msg = row["message"] + (f" — {row['detail']}" if row["detail"] else "")
        lines.append(f"| {row['gravite']} | {row['zone']} | {msg.replace('|', '/')[:300]} | {who} |")
    lines += ["", "| Profil | Clics | Commandes | Combat | Secondes |", "|---|---|---|---|---|"]
    for r in report["profils"]:
        c = r.get("chiffres", {})
        lines.append(
            f"| {r['label']} | {c.get('clics', '')} | {len(c.get('commandes', []))} | "
            f"{c.get('combat', '')} | {c.get('secondes', '')} |"
        )
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return js, md


if __name__ == "__main__":
    rep = audit_all(sys.argv[1:] or None)
    paths = write_report(rep)
    print("rapport :", *paths)
