"""
Données de SimulationCraft (GPL-3.0, https://github.com/simulationcraft/simc) lues pour des réponses vérifiées :

- les **listes d'actions par défaut** de chaque spécialisation (`ActionPriorityLists/default/*.simc`) : l'ordre
  de priorité des sorts, avec les conditions telles que SimulationCraft les écrit ;
- les **noms anglais** des sorts et des objets d'équipement (`engine/dbc/generated/sc_spell_data.inc` et
  `item_data.inc`), générés par SimulationCraft depuis les tables du jeu, avec le numéro de build.

Rien n'est livré dans le dépôt : les fichiers sont téléchargés à la demande dans `cache/simc/` et la source est
toujours citée dans les réponses (voir THIRD_PARTY.md).
"""

import json
import os
import re
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "simc")
BRANCH = "midnight"
RAW = "https://raw.githubusercontent.com/simulationcraft/simc/{branch}/{path}"
REPO = "https://github.com/simulationcraft/simc"
LICENSE = "GPL-3.0"
MAX_BYTES = 64 * 1024 * 1024
MAX_AGE = 7 * 24 * 3600  # une semaine : les listes changent souvent pendant une saison

SPELLS_FILE = "engine/dbc/generated/sc_spell_data.inc"
ITEMS_FILE = "engine/dbc/generated/item_data.inc"
APL_DIR = "ActionPriorityLists/default/"

# classe du jeu (classFile de l'addon) -> préfixe des fichiers de SimulationCraft
CLASS_TOKENS = {
    "WARRIOR": "warrior",
    "PALADIN": "paladin",
    "HUNTER": "hunter",
    "ROGUE": "rogue",
    "PRIEST": "priest",
    "DEATHKNIGHT": "deathknight",
    "SHAMAN": "shaman",
    "MAGE": "mage",
    "WARLOCK": "warlock",
    "MONK": "monk",
    "DRUID": "druid",
    "DEMONHUNTER": "demonhunter",
    "EVOKER": "evoker",
}

CLASS_FR = {
    "guerrier": "WARRIOR",
    "paladin": "PALADIN",
    "chasseur": "HUNTER",
    "voleur": "ROGUE",
    "pretre": "PRIEST",
    "chevalier de la mort": "DEATHKNIGHT",
    "chaman": "SHAMAN",
    "mage": "MAGE",
    "demoniste": "WARLOCK",
    "moine": "MONK",
    "druide": "DRUID",
    "chasseur de demons": "DEMONHUNTER",
    "evocateur": "EVOKER",
}
# actions de SimulationCraft qui ne sont pas des sorts
GENERIC = {
    "call_action_list": "appelle la liste",
    "run_action_list": "passe à la liste",
    "variable": "variable",
    "use_item": "utiliser l'objet",
    "use_items": "utiliser les objets à effet",
    "potion": "potion",
    "snapshot_stats": "relevé des statistiques (simulation)",
    "invoke_external_buff": "renfort d'un allié",
    "auto_attack": "attaque automatique",
    "wait": "attendre",
    "pool_resource": "garder la ressource",
    "cancel_buff": "annuler l'effet",
    "flask": "flacon",
    "food": "nourriture",
    "augmentation": "rune",
    "retarget_auto_attack": "changer la cible de l'attaque automatique",
    "start_moving": "se déplacer",
    "stop_moving": "s'arrêter",
    "cancel_action": "interrompre l'action",
    "sequence": "suite d'actions",
    "retarget": "changer de cible",
}

_ENTRY = re.compile(r'^\s*\{\s*"((?:[^"\\]|\\.)*)"\s*,\s*(\d+)\s*,', re.M)
_BUILD = re.compile(r"wow build level ([\d.]+)")
_APL_LINE = re.compile(r"^actions(?:\.([\w]+))?(\+?)=(/?)(.*)$")


def _download(url, timeout=60):
    if not url.startswith("https://"):
        raise ValueError("adresse https attendue")
    req = urllib.request.Request(url, headers={"User-Agent": "AetherTwin-WoW-Assistant"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (https vérifié au-dessus)
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("fichier trop gros")
    return data.decode("utf-8", "replace")


def fetch(path, cache_dir=CACHE, download=_download, refresh=False, branch=BRANCH, now=None):
    """Texte d'un fichier du dépôt SimulationCraft, depuis le cache (moins d'une semaine) ou téléchargé.

    Retourne (texte, informations) ; informations = adresse, date de téléchargement, licence."""
    now = time.time() if now is None else now
    local = os.path.join(cache_dir, branch, *path.split("/"))
    meta_path = local + ".json"
    meta = {}
    try:
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass
    fresh = os.path.isfile(local) and now - float(meta.get("fetched", 0)) < MAX_AGE
    if fresh and not refresh:
        with open(local, encoding="utf-8") as f:
            return f.read(), meta
    url = RAW.format(branch=branch, path=path)
    try:
        text = download(url)
    except Exception:
        if os.path.isfile(local):  # hors ligne : l'ancienne copie, signalée comme telle
            with open(local, encoding="utf-8") as f:
                return f.read(), dict(meta, stale=True)
        raise
    os.makedirs(os.path.dirname(local), exist_ok=True)
    with open(local + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(local + ".tmp", local)
    meta = {"url": url, "fetched": now, "license": LICENSE, "repo": REPO, "branch": branch}
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return text, meta


def tokenize(name):
    """Nom anglais -> jeton des listes d'actions (« Power Word: Shield » -> « power_word_shield »)."""
    out = []
    for ch in str(name or "").lower():
        if ch == " ":
            out.append("_")
        elif ch.isascii() and (ch.isalnum() or ch in "_.%+"):
            out.append(ch)
    return re.sub(r"_+", "_", "".join(out)).strip("_")


def parse_names(text):
    """Fichier généré (sorts ou objets) -> (build, {numéro: nom anglais}). Le premier nom d'un numéro gagne."""
    m = _BUILD.search(text[:500])
    names = {}
    for name, ident in _ENTRY.findall(text):
        names.setdefault(int(ident), name.replace('\\"', '"').replace("\\\\", "\\"))
    return (m.group(1) if m else ""), names


def apl_file(class_file, spec):
    """Nom du fichier de liste d'actions : (« MAGE », « frost ») -> « mage_frost.simc »."""
    cls = CLASS_TOKENS.get(str(class_file or "").upper().replace(" ", ""), tokenize(class_file).replace("_", ""))
    return f"{cls}_{tokenize(spec)}.simc"


def parse_apl(text):
    """Liste d'actions -> {liste: [{action, options, condition, comment}]} dans l'ordre de priorité.

    La liste principale s'appelle « default » ; « precombat » est jouée avant le combat."""
    lists, comment = {}, []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            comment = []
            continue
        if line.startswith("#"):
            comment.append(line.lstrip("#").strip())
            continue
        m = _APL_LINE.match(line)
        if not m:
            continue
        name = m.group(1) or "default"
        if not m.group(2):  # « = » remet la liste à zéro
            lists[name] = []
        for part in [p for p in m.group(4).split("/") if p] if m.group(2) else [m.group(4)]:
            bits = part.split(",")
            options = {}
            for opt in bits[1:]:
                key, _, value = opt.partition("=")
                options[key.strip()] = value.strip()
            entry = {
                "action": bits[0].strip(),
                "options": options,
                "condition": options.pop("if", ""),
                "comment": " ".join(comment),
            }
            lists.setdefault(name, []).append(entry)
        comment = []
    return lists


def ordered_lists(lists):
    """Ordre de lecture : avant le combat, la liste principale, puis les sous-listes dans l'ordre d'appel."""
    order = [n for n in ("precombat", "default") if n in lists]
    i = 0
    while i < len(order):
        for e in lists[order[i]]:
            target = e["options"].get("name") if e["action"] in ("call_action_list", "run_action_list") else None
            if target in lists and target not in order:
                order.append(target)
        i += 1
    return order + [n for n in lists if n not in order]


def english_names(kind="spell", cache_dir=CACHE, download=_download):
    """(build, {numéro: nom anglais}, informations) pour « spell » ou « item »."""
    text, meta = fetch(SPELLS_FILE if kind == "spell" else ITEMS_FILE, cache_dir, download)
    build, names = parse_names(text)
    if kind == "item":  # le fichier des objets ne porte pas le build : celui des sorts fait foi
        build = parse_names(fetch(SPELLS_FILE, cache_dir, download)[0][:500])[0]
    return build, names, meta


def _plain(text):
    import unicodedata

    text = unicodedata.normalize("NFKD", str(text or "")).lower()
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).replace("-", " ").split())


def class_token(value):
    """« Mage », « MAGE », « chevalier de la mort », « death knight » -> classFile du jeu (« DEATHKNIGHT »)."""
    plain = _plain(value)
    if plain in CLASS_FR:
        return CLASS_FR[plain]
    joined = plain.replace(" ", "").replace("_", "").upper()
    if joined in CLASS_TOKENS:
        return joined
    raise ValueError(f"classe inconnue : {value}")


def spec_token(value):
    """« Givre », « frost », « maîtrise des bêtes », « beast mastery » -> jeton de SimulationCraft."""
    from simc import SPEC_FR

    plain = _plain(value)
    for fr, token in SPEC_FR.items():
        if _plain(fr) == plain:
            return token
    return tokenize(plain)


def spell_tokens(english):
    """{numéro: nom anglais} -> {jeton: [numéros]} (le plus petit numéro d'abord : souvent le sort de base)."""
    out = {}
    for ident in sorted(english):
        out.setdefault(tokenize(english[ident]), []).append(ident)
    return out


def annotate(lists, english, french):
    """Ajoute à chaque action son sort (numéro, nom anglais, nom français) quand le jeton en désigne un."""
    tokens = spell_tokens(english)
    for entries in lists.values():
        for e in entries:
            action = e["action"]
            if action in GENERIC:
                e["meaning"] = GENERIC[action]
                continue
            ids = tokens.get(action, [])
            best = next((i for i in ids if french.get(i)), ids[0] if ids else None)
            if best is not None:
                e["spell"] = {"id": best, "en": english.get(best, ""), "fr": french.get(best, "")}
    return lists


def rotation(class_file, spec, cache_dir=CACHE, download=_download, refresh=False):
    """Liste d'actions par défaut d'une spécialisation, prête à citer."""
    name = apl_file(class_file, spec)
    try:
        text, meta = fetch(APL_DIR + name, cache_dir, download, refresh=refresh)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise FileNotFoundError(
                f"pas de liste d'actions par défaut {name} : SimulationCraft ne simule pas "
                "cette spécialisation (souvent un soigneur)"
            ) from None
        raise
    lists = parse_apl(text)
    return {"file": name, "lists": {n: lists[n] for n in ordered_lists(lists)}, "source": meta}
