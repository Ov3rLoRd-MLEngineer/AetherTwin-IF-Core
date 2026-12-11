"""
Orihime côté WoW Assistant : ce que l'addon écrit, ce que Hermes en dit, vos alertes et les timers appris.

- `ChatLogWatcher` lit **en lecture seule** `Logs/WoWChatLog.txt` (le jeu l'écrit avec /chatlog, que l'addon active
  quand le lien est choisi) et ne garde que les lignes « [Ori] … ». Rien n'est jamais envoyé au jeu.
- `HermesFilter` applique les règles de tri pour ne pas surcharger Hermes : priorité (mort d'un allié, interruption
  ratée d'un sort dangereux : tout de suite), regroupement (fenêtre de 20 s), délai minimum par type (30 s),
  budget (4 messages par minute), mode raid (rien pendant le combat, un résumé à la fin), « déjà géré » (ce que
  l'alerte à l'écran a déjà dit n'est pas répété : procs, aggro, dissipations), résumé JSON à la fin du combat.
- `BossTimers` apprend, dans le journal de combat lu par le Bestiaire, quand chaque boss lance ses sorts
  (premier lancement, intervalle médian) : rien n'est écrit à la main ni copié d'un autre addon.
- `RulesStore` garde vos alertes (et les propositions d'Hermes, en attente de votre accord) ; `export_rules`
  écrit l'addon `Orihime_Regles` (règles + timers) dans chaque dossier AddOns du jeu.

Les noms des autres joueurs ne sortent jamais : l'addon écrit un emplacement (party2) et un rôle, et le texte qui
passe à Hermes est nettoyé par le filtre de confidentialité.
"""
import json
import os
import re
import statistics
import threading
import time

from bestiary import _flags, _int
from combat_report import line_time

DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "WoWAssistant")
RULES_PATH = os.path.join(DATA_DIR, "orihime_rules.json")
TIMERS_PATH = os.path.join(DATA_DIR, "orihime_timers.json")
COMBATS_PATH = os.path.join(DATA_DIR, "orihime_combats.json")
RULES_ADDON = "Orihime_Regles"

ORI = re.compile(r"\[Ori\] ([a-z_]+)((?: ;[^\r\n]*)?)")
EVENT_LABELS = {
    "interruption": "interruption", "pv_bas": "PV bas", "ressource_basse": "mana basse", "proc": "proc",
    "aggro": "aggro", "dissipation": "dissipation", "allie_mort": "allié mort", "regle": "alerte perso",
    "timer": "timer de boss", "avertissement": "avertissement du boss", "fin_combat": "fin de combat",
}
ROLES = {"TANK": "le tank", "HEALER": "le soigneur", "DAMAGER": "un DPS"}


# --------------------------------------------------------------------------- lignes [Ori]
def parse_ori(line):
    """{"event", "fields", "t"} d'une ligne du journal de discussion, ou None si elle ne vient pas d'Orihime."""
    m = ORI.search(line or "")
    if not m:
        return None
    fields = {}
    for part in m.group(2).split(";")[1:]:
        key, _, value = part.partition("=")
        fields[key.strip()] = value.strip()
    return {"event": m.group(1), "fields": fields, "t": line_time(line, None), "raw": m.group(0)}


class ChatLogWatcher:
    """Suit `Logs/WoWChatLog.txt` depuis sa fin ; rend les lignes [Ori] nouvelles (doublons des chuchotements ôtés)."""

    NAME = "WoWChatLog.txt"

    def __init__(self, logs_dir):
        self.logs_dir = logs_dir
        self.pos = None
        self.size = 0
        self.recent = {}          # texte de la ligne -> instant : un chuchotement à soi-même apparaît deux fois
        self.status = "pas encore lu"
        self.tests = {}           # numéro d'essai -> canaux arrivés (/ori diag canal)

    @property
    def path(self):
        return os.path.join(self.logs_dir or "", self.NAME)

    def poll(self, now=None):
        now = time.time() if now is None else now
        try:
            size = os.path.getsize(self.path)
        except OSError:
            self.status = "journal absent (/chatlog : /ori lien chuchoter)"
            return []
        if self.pos is None or size < self.pos:      # première lecture : on part de la fin ; fichier recréé
            self.pos = size if self.pos is None else 0
        out = []
        if size > self.pos:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                chunk = f.read(min(size - self.pos, 4_000_000))
            cut = chunk.rfind(b"\n") + 1               # une ligne pas encore finie sera relue
            self.pos += cut
            for raw in chunk[:cut].decode("utf-8", "replace").splitlines():
                item = parse_ori(raw)
                if not item:
                    continue
                last = self.recent.get(item["raw"])
                if last is not None and now - last < 2:
                    continue
                self.recent[item["raw"]] = now
                if item["event"] == "test":
                    n = item["fields"].get("n", "?")
                    self.tests.setdefault(n, set()).add(item["fields"].get("canal", "?"))
                    continue
                out.append(item)
        for key in [k for k, v in self.recent.items() if now - v > 10]:
            del self.recent[key]
        self.status = "lu" if out or self.pos else self.status
        return out

    def test_report(self):
        """Ce que le dernier essai de canal a donné : (numéro, canaux arrivés), ou None."""
        if not self.tests:
            return None
        n = list(self.tests)[-1]
        return n, sorted(self.tests[n])


# --------------------------------------------------------------------------- règles de tri pour Hermes
class HermesFilter:
    """Décide quoi dire et quand. `push(item, now)` puis `due(now)` rend les phrases à dire maintenant."""

    WINDOW = 20.0          # regroupement
    MIN_GAP = 30.0         # délai minimum par type
    BUDGET = 4             # messages par minute
    SPOKEN = ("interruption", "pv_bas", "allie_mort", "regle", "ressource_basse")   # le reste est « déjà géré »

    def __init__(self, combats_path=COMBATS_PATH):
        self.combats_path = combats_path
        self.raid = False
        self.in_combat = False
        self.pending = []      # (instant, item) en attente de regroupement
        self.held = []         # mode raid : gardé jusqu'à la fin du combat
        self.last_type = {}
        self.sent = []         # instants des messages dits (budget)
        self.counts = {}
        self.summaries = []

    # -- règles
    @staticmethod
    def urgent(item):
        f, e = item["fields"], item["event"]
        return e == "allie_mort" or (f.get("urgent") == "1")

    def handled(self, item):
        """« Déjà géré » : l'alerte à l'écran suffit (une interruption non ratée, un proc, une aggro…)."""
        e, f = item["event"], item["fields"]
        if e not in self.SPOKEN:
            return True
        return e == "interruption" and f.get("rate") != "1"

    def _budget_ok(self, now):
        self.sent = [t for t in self.sent if now - t < 60]
        return len(self.sent) < self.BUDGET

    def _say(self, now, text, kind):
        self.sent.append(now)
        self.last_type[kind] = now
        return text

    # -- entrées
    def push(self, item, now):
        e, f = item["event"], item["fields"]
        if e == "reglage":
            if "raid" in f:
                self.raid = f["raid"] == "1"
            return []
        self.raid = f.get("raid") == "1"            # en mode raid, l'addon marque chaque ligne
        if e == "fin_combat":
            return self._end(item, now)
        self.in_combat = True
        self.counts[e] = self.counts.get(e, 0) + 1
        if self.handled(item):
            return []
        if self.raid:
            self.held.append(item)
            return []
        if self.urgent(item) and self._budget_ok(now):
            return [self._say(now, phrase([item]), e)]
        self.pending.append((now, item))
        return []

    def due(self, now):
        """Phrases à dire maintenant (fin de fenêtre de regroupement, délai et budget respectés)."""
        if self.raid or not self.pending or now - self.pending[0][0] < self.WINDOW:
            return []
        by_type = {}
        for _t, item in self.pending:
            by_type.setdefault(item["event"], []).append(item)
        self.pending = []
        out = []
        for kind, items in by_type.items():
            if now - self.last_type.get(kind, -1e9) < self.MIN_GAP or not self._budget_ok(now):
                continue
            out.append(self._say(now, phrase(items), kind))
        return out

    def _end(self, item, now):
        f = item["fields"]
        summary = {"t": item.get("t") or now, "duree": _int(f.get("duree")), "raid": self.raid,
                   "alertes": dict(self.counts), "resume_addon": f.get("resume", "")}
        missed = [i["fields"].get("sort") for i in self.held + [p[1] for p in self.pending]
                  if i["event"] == "interruption"]
        summary["interruptions_ratees"] = [m for m in missed if m]
        deaths = len([i for i in self.held if i["event"] == "allie_mort"])
        summary["allies_morts"] = deaths
        self.summaries.append(summary)
        del self.summaries[:-20]
        self._save()
        said = []
        if self.raid or self.pending:
            text = end_phrase(summary)
            if text:
                said.append(self._say(now, text, "fin_combat"))
        self.held, self.pending, self.counts = [], [], {}
        self.in_combat = False
        return said

    def _save(self):
        if not self.combats_path:
            return
        try:
            os.makedirs(os.path.dirname(self.combats_path) or ".", exist_ok=True)
            tmp = self.combats_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "combats": self.summaries}, fh, ensure_ascii=False)
            os.replace(tmp, self.combats_path)
        except OSError:
            pass


def _who(f):
    return ROLES.get(f.get("role", ""), "un allié")


def phrase(items):
    """Une phrase courte pour un ou plusieurs événements du même type."""
    e, f, n = items[0]["event"], items[0]["fields"], len(items)
    if e == "allie_mort":
        return f"Attention, {_who(f)} est mort." if n == 1 else f"{n} alliés sont tombés."
    if e == "interruption":
        spells = sorted({i["fields"].get("sort", "") for i in items if i["fields"].get("sort")})
        names = ", ".join(spells[:3]) or "un sort"
        return f"Interruption ratée : {names}." if n == 1 else f"{n} interruptions ratées : {names}."
    if e == "pv_bas":
        return "Tes points de vie sont descendus bas." if n == 1 else f"Tu es passé {n} fois sous le seuil de vie."
    if e == "ressource_basse":
        return "Mana basse, pense à régénérer."
    if e == "regle":
        texts = sorted({i["fields"].get("texte", "") for i in items if i["fields"].get("texte")})
        return texts[0] if len(texts) == 1 else f"{n} de tes alertes se sont déclenchées."
    return f"{EVENT_LABELS.get(e, e)} ({n})."


def end_phrase(summary):
    parts = []
    missed = summary.get("interruptions_ratees") or []
    if missed:
        plural = "s" if len(missed) > 1 else ""
        parts.append(f"{len(missed)} interruption{plural} ratée{plural}")
    if summary.get("allies_morts"):
        parts.append(f"{summary['allies_morts']} allié{'s' if summary['allies_morts'] > 1 else ''} mort"
                     f"{'s' if summary['allies_morts'] > 1 else ''}")
    low = summary.get("alertes", {}).get("pv_bas", 0)
    if low:
        parts.append(f"{low} passage{'s' if low > 1 else ''} sous le seuil de vie")
    if not parts:
        return "Combat terminé, rien à signaler."
    return "Combat terminé : " + ", ".join(parts) + "."


# --------------------------------------------------------------------------- timers de boss appris
HOSTILE, NPC_TYPE = 0x40, 0x800


class BossTimers:
    """Lecteur du journal de combat (branché sur le Bestiaire) qui apprend les sorts de chaque rencontre."""

    MIN_FIGHT = 30.0       # secondes : un essai plus court n'apprend rien
    MERGE = 1.5            # deux lancements plus proches (plusieurs adds) comptent pour un
    MAX_SPELLS = 8

    def __init__(self, path=TIMERS_PATH):
        self.path = path
        self.lock = threading.Lock()
        self.data = {}         # id de rencontre (texte) -> {"name", "fights": [{"spell id": {"name", "times"}}]}
        self.current = None
        self.version = 0
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self.data = raw.get("encounters", {}) if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            self.data = {}

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "encounters": self.data}, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def feed(self, event, f, raw):
        if event == "ENCOUNTER_START" and len(f) >= 3:
            self.current = {"id": str(_int(f[1])), "name": f[2], "start": line_time(raw), "casts": {}}
            return
        if event == "ENCOUNTER_END":
            self._finish(line_time(raw))
            return
        cur = self.current
        if cur is None or event not in ("SPELL_CAST_START", "SPELL_CAST_SUCCESS") or len(f) < 11:
            return
        flags = _flags(f[3])
        if not (flags & HOSTILE and flags & NPC_TYPE):
            return
        spell_id, name = _int(f[9]), f[10]
        if not spell_id:
            return
        t = line_time(raw, cur["start"]) - cur["start"]
        entry = cur["casts"].setdefault(str(spell_id), {"name": name, "start": [], "success": []})
        times = entry["start" if event == "SPELL_CAST_START" else "success"]
        if not times or t - times[-1] > self.MERGE:
            times.append(round(t, 1))

    def _finish(self, end):
        cur, self.current = self.current, None
        if cur is None or end is None or end - cur["start"] < self.MIN_FIGHT:
            return
        fight = {}
        for sid, entry in cur["casts"].items():
            times = entry["start"] or entry["success"]      # le début d'incantation, sinon le lancement
            if times:
                fight[sid] = {"name": entry["name"], "times": times}
        with self.lock:
            enc = self.data.setdefault(cur["id"], {"name": cur["name"], "fights": []})
            enc["name"] = cur["name"]
            enc["fights"].append(fight)
            del enc["fights"][:-10]
            self.version += 1
        self._save()

    def timers(self):
        """{id de rencontre: {"name", "n", "spells": [{"id", "name", "first", "every"}]}} pour Orihime_Regles."""
        out = {}
        with self.lock:
            items = list(self.data.items())
        for eid, enc in items:
            fights = enc.get("fights") or []
            if not fights:
                continue
            seen = {}
            for fight in fights:
                for sid, s in fight.items():
                    seen.setdefault(sid, {"name": s["name"], "first": [], "gaps": [], "fights": 0})
                    rec = seen[sid]
                    rec["fights"] += 1
                    rec["first"].append(s["times"][0])
                    rec["gaps"] += [b - a for a, b in zip(s["times"], s["times"][1:], strict=False)]
            need = 1 if len(fights) == 1 else max(2, (len(fights) + 1) // 2)
            spells = []
            for sid, rec in seen.items():
                if rec["fights"] < need:
                    continue
                spell = {"id": int(sid), "name": rec["name"], "first": round(statistics.median(rec["first"]), 1)}
                if rec["gaps"]:
                    spell["every"] = round(statistics.median(rec["gaps"]), 1)
                spell["_casts"] = len(rec["gaps"]) + rec["fights"]
                spells.append(spell)
            spells.sort(key=lambda s: (-s["_casts"], s["first"]))
            spells = spells[:self.MAX_SPELLS]
            for s in spells:
                del s["_casts"]
            spells.sort(key=lambda s: s["first"])
            if spells:
                out[eid] = {"name": enc.get("name", "?"), "n": len(fights), "spells": spells}
        return out

    def forget(self, eid):
        with self.lock:
            removed = self.data.pop(str(eid), None) is not None
            self.version += 1
        self._save()
        return removed


# --------------------------------------------------------------------------- vos alertes
KINDS = ("incantation", "aura", "pv")


def validate_rule(rule):
    """Une règle propre (champs connus, textes courts) ; ValueError si elle ne peut pas marcher."""
    if not isinstance(rule, dict):
        raise ValueError("règle invalide")
    kind = rule.get("kind")
    if kind not in KINDS:
        raise ValueError(f"type inconnu : {kind!r} (incantation, aura ou pv)")
    out = {"kind": kind}
    rid = re.sub(r"[^a-z0-9_]", "_", str(rule.get("id") or rule.get("label") or kind).lower())[:40].strip("_")
    out["id"] = rid or kind
    out["label"] = str(rule.get("label") or rid)[:60]
    out["texte"] = str(rule.get("texte") or rule.get("label") or "")[:80]
    if kind == "incantation":
        spell = rule.get("spell")
        if isinstance(spell, str) and spell.strip().isdigit():
            spell = int(spell.strip())
        if not spell:
            raise ValueError("une alerte d'incantation demande un sort (nom ou identifiant)")
        out["spell"] = spell if isinstance(spell, int) else str(spell)[:60]
        out["danger"] = bool(rule.get("danger"))
    elif kind == "aura":
        if not rule.get("aura"):
            raise ValueError("une alerte d'effet demande le nom de l'effet")
        out["aura"] = str(rule["aura"])[:60]
    else:
        seuil = _int(rule.get("seuil"), 0)
        if not 1 <= seuil <= 99:
            raise ValueError("le seuil de PV va de 1 à 99 %")
        out["seuil"] = seuil
        unit = rule.get("unit") or "player"
        if unit not in ("player", "target", "focus"):
            raise ValueError("unité : player, target ou focus")
        out["unit"] = unit
    if rule.get("delai"):
        out["delai"] = max(1, min(120, _int(rule["delai"], 3)))
    return out


class RulesStore:
    """Vos alertes et les propositions d'Hermes (en attente : elles n'entrent qu'avec votre accord)."""

    def __init__(self, path=RULES_PATH):
        self.path = path
        self.rules, self.proposals = [], []
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self.rules = [validate_rule(r) for r in raw.get("rules", [])]
            self.proposals = [p for p in raw.get("proposals", []) if isinstance(p, dict)]
        except (OSError, ValueError, AttributeError):
            self.rules, self.proposals = [], []

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "rules": self.rules, "proposals": self.proposals}, f, ensure_ascii=False,
                          indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def add(self, rule):
        rule = validate_rule(rule)
        self.rules = [r for r in self.rules if r["id"] != rule["id"]] + [rule]
        self.save()
        return rule

    def remove(self, rid):
        before = len(self.rules)
        self.rules = [r for r in self.rules if r["id"] != rid]
        self.save()
        return len(self.rules) < before

    def propose(self, rule, why=""):
        """Proposition d'Hermes : vérifiée, puis mise de côté jusqu'à ce que vous l'acceptiez."""
        rule = validate_rule(rule)
        self.proposals = [p for p in self.proposals if p["rule"]["id"] != rule["id"]]
        self.proposals.append({"rule": rule, "why": str(why)[:200], "t": int(time.time())})
        del self.proposals[:-20]
        self.save()
        return rule

    def accept(self, rid):
        for p in list(self.proposals):
            if p["rule"]["id"] == rid:
                self.proposals.remove(p)
                return self.add(p["rule"])
        return None

    def refuse(self, rid):
        before = len(self.proposals)
        self.proposals = [p for p in self.proposals if p["rule"]["id"] != rid]
        self.save()
        return len(self.proposals) < before


# --------------------------------------------------------------------------- écriture de l'addon Orihime_Regles
def lua_value(v, indent=""):
    """Valeur Python -> texte Lua (tables, chaînes échappées, nombres, booléens)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("|", "||") + '"'
    if isinstance(v, dict):
        inner = indent + "  "
        parts = []
        for k, val in v.items():
            key = f"[{k}]" if isinstance(k, int) else (k if re.fullmatch(r"[A-Za-z_]\w*", str(k)) else
                                                         f"[{lua_value(str(k))}]")
            parts.append(f"{inner}{key} = {lua_value(val, inner)}")
        return "{\n" + ",\n".join(parts) + "\n" + indent + "}" if parts else "{}"
    if isinstance(v, (list, tuple)):
        inner = indent + "  "
        return "{\n" + ",\n".join(inner + lua_value(x, inner) for x in v) + "\n" + indent + "}" if v else "{}"
    return "nil"


def addon_roots(wow_path):
    """Dossiers Interface/AddOns de chaque version installée à côté de `wow_path` (_retail_, _classic_era_…)."""
    roots = []
    if not wow_path:
        return roots
    parent = os.path.dirname(os.path.normpath(wow_path))
    candidates = [os.path.normpath(wow_path)]
    try:
        candidates += [os.path.join(parent, d) for d in sorted(os.listdir(parent))
                       if d.startswith("_") and d.endswith("_")]
    except OSError:
        pass
    for c in candidates:
        addons = os.path.join(c, "Interface", "AddOns")
        if os.path.isdir(addons) and addons not in roots:
            roots.append(addons)
    return roots


def rules_addon_files(rules, timers):
    """{nom de fichier: texte} de l'addon Orihime_Regles."""
    timers_lua = {int(k) if str(k).isdigit() else k: v for k, v in (timers or {}).items()}
    body = ("-- Écrit par WoW Assistant (onglet Orihime) : vos alertes et les timers appris de vos journaux.\n"
            "-- Ne pas modifier à la main : il est réécrit à chaque enregistrement.\n"
            "if not OrihimeNS then return end\n"
            "OrihimeNS.LoadRules(" + lua_value({"source": "WoW Assistant", "rules": list(rules),
                                                "timers": timers_lua}) + ")\n")
    toc = ("## Interface: 11509, 20506, 50504, 120107, 120105, 120100, 120007, 16001\n"
           "## Title: Orihime - vos alertes\n"
           "## Notes: Écrit par WoW Assistant : vos alertes et vos timers de boss appris\n"
           "## Dependencies: Orihime\n\nRegles.lua\n")
    return {f"{RULES_ADDON}.toc": toc, "Regles.lua": body}


def export_rules(rules, timers, roots):
    """Écrit Orihime_Regles dans chaque dossier AddOns ; rend la liste des dossiers écrits."""
    files = rules_addon_files(rules, timers)
    written = []
    for root in roots:
        target = os.path.join(root, RULES_ADDON)
        try:
            os.makedirs(target, exist_ok=True)
            for name, text in files.items():
                with open(os.path.join(target, name), "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            written.append(target)
        except OSError:
            continue
    return written


# --------------------------------------------------------------------------- l'ensemble, branché dans l'appli
class Orihime:
    """Relie le lecteur du journal, les règles de tri, la voix et Hermes ; `poll()` vient de la boucle de l'appli."""

    def __init__(self, settings, logs_dir, speak=None, rules=None, timers=None, combats_path=COMBATS_PATH):
        self.settings = settings
        self.watcher = ChatLogWatcher(logs_dir)
        self.filter = HermesFilter(combats_path)
        self.rules = rules if rules is not None else RulesStore()
        self.timers = timers if timers is not None else BossTimers()
        self.speak = speak
        self.said = []            # (instant, phrase) : le journal visible dans l'onglet
        self.error = ""
        self.last_poll = float("-inf")

    @property
    def enabled(self):
        return bool(self.settings.get("orihime.hermes", True))

    def set_logs_dir(self, logs_dir):
        self.watcher = ChatLogWatcher(logs_dir)

    def _out(self, now, texts):
        for text in texts:
            self.said.append((now, text))
            del self.said[:-50]
            if self.speak and self.enabled:
                try:
                    self.speak(text)
                except Exception as e:      # noqa: BLE001 - une voix en panne ne bloque pas la lecture
                    self.error = str(e)[:200]

    def poll(self, now=None, interval=1.0):
        now = time.time() if now is None else now
        if now - self.last_poll < interval:
            return []
        self.last_poll = now
        items = self.watcher.poll(now)
        said = []
        for item in items:
            said += self.filter.push(item, now)
        said += self.filter.due(now)
        self._out(now, said)
        return said
