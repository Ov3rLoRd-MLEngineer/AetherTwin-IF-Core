"""
Arbres de talents lus dans les tables du jeu installé, pour la version du personnage et pour toutes les classes.

- Classic Era (SoD), TBC, Forever : 3 arbres (TalentTab) de talents à rangs (Talent : rangée, colonne, sorts de
  chaque rang, prérequis) ; fond de chaque arbre lu dans les fichiers du jeu (interface/talentframe/<nom>-*.blp).
- MoP Classic : 6 rangées de 3 talents (niveaux 15 à 90), communes aux spécialisations de la classe (ChrSpecialization).
- Retail : arbres modernes (C_Traits) non lus ici : l'appli garde la liste exportée par l'addon.

Le texte des sorts (infobulles) remplace les variables courantes du jeu ($s1, $d, $t1…) par leur valeur.
"""

import re

CLASS_IDS = {
    "WARRIOR": 1,
    "PALADIN": 2,
    "HUNTER": 3,
    "ROGUE": 4,
    "PRIEST": 5,
    "DEATHKNIGHT": 6,
    "SHAMAN": 7,
    "MAGE": 8,
    "WARLOCK": 9,
    "MONK": 10,
    "DRUID": 11,
    "DEMONHUNTER": 12,
    "EVOKER": 13,
}
CLASS_FILES = {v: k for k, v in CLASS_IDS.items()}
# version (dossier) -> style d'arbre
STYLE = {
    "_classic_era_": "trees",
    "_anniversary_": "trees",
    "_forever_": "trees",
    "_classic_": "tiers",
    "_retail_": "modern",
}
MOP_LEVELS = (15, 30, 45, 60, 75, 90)
BACKGROUND_PARTS = ("topleft", "topright", "bottomleft", "bottomright")


def class_id(class_file):
    return CLASS_IDS.get(str(class_file or "").upper().replace(" ", ""), 0)


def points_at(level, folder):
    """Points de talent disponibles à un niveau (arbres) : 1 par niveau à partir du 10."""
    return max(0, int(level or 0) - 9)


def _spell_names(assets):
    try:
        return assets.table("SpellName")
    except Exception:
        return None


def _icon(spells, spell_id):
    for row in spells.get(spell_id, []):
        fid = row.get("SpellIconFileDataID") or row.get("ActiveIconFileDataID")
        if fid:
            return fid
    return 0


def _name(names, spell_id):
    row = names.row(spell_id) if names is not None and spell_id else None
    return (row or {}).get("Name_lang", "") or ""


def _first(spells, names, ranks):
    """Icône et nom du premier rang qui en a (certains rangs manquent dans les tables)."""
    icon = next((i for i in (_icon(spells, r) for r in ranks) if i), 0)
    name = next((n for n in (_name(names, r) for r in ranks) if n), "")
    return icon, name


def backgrounds(assets, name):
    """Numéros de fichier des 4 morceaux du fond d'un arbre (haut-gauche, haut-droit, bas-gauche, bas-droit)."""
    if not name:
        return []
    files = assets.listfile.under("interface/talentframe/")
    found = [files.get(f"interface/talentframe/{name.lower()}-{part}.blp", 0) for part in BACKGROUND_PARTS]
    return found if all(found) else []


def classic_trees(assets, class_file, fallback=None):
    """[{id, name, icon, background, talents: [{id, tier, col, ranks, max, icon, name, prereq, prereq_rank}]}]
    dans l'ordre du jeu. Rangées et colonnes à partir de 0. `fallback` : autre installation (Classic Era) où chercher
    nom et icône d'un sort absent (Forever : quelques talents retouchés dont les données ne sont pas encore lisibles) ;
    le talent porte alors "approx": True."""
    cid = class_id(class_file)
    if not cid:
        return []
    tabs, talents = assets.table("TalentTab"), assets.table("Talent")
    spells, names = assets.rows_by("SpellMisc", "SpellID"), _spell_names(assets)
    spare = (fallback.rows_by("SpellMisc", "SpellID"), _spell_names(fallback)) if fallback is not None else None
    mine = sorted(
        (
            i
            for i in tabs.ids()
            if tabs.row(i).get("ClassMask", 0) & (1 << (cid - 1)) and not tabs.row(i).get("PetTalentMask")
        ),
        key=lambda i: tabs.row(i).get("OrderIndex", 0),
    )
    trees = []
    for tab_id in mine:
        tab = tabs.row(tab_id)
        tree = {
            "id": tab_id,
            "name": tab.get("Name_lang", "") or f"Arbre {len(trees) + 1}",
            "icon": tab.get("SpellIconID", 0),
            "background": backgrounds(assets, tab.get("BackgroundFile", "")),
            "talents": [],
        }
        for tid in talents.ids():
            row = talents.row(tid)
            if row.get("TabID") != tab_id:
                continue
            ranks = [s for s in row.get("SpellRank") or [] if s]
            if not ranks:
                continue
            prereqs = [
                (t, r) for t, r in zip(row.get("PrereqTalent") or [], row.get("PrereqRank") or [], strict=False) if t
            ]
            icon, name = _first(spells, names, ranks)
            approx = False
            if not (icon and name) and spare:
                icon2, name2 = _first(spare[0], spare[1], ranks)
                icon, name, approx = icon or icon2, name or name2, bool(icon2 or name2)
            tree["talents"].append(
                {
                    "id": tid,
                    "tier": row.get("TierID", 0),
                    "col": row.get("ColumnIndex", 0),
                    "ranks": ranks,
                    "max": len(ranks),
                    "icon": icon,
                    "name": name,
                    "approx": approx,
                    "prereq": prereqs[0][0] if prereqs else 0,
                    "prereq_rank": (prereqs[0][1] + 1) if prereqs else 0,
                }
            )
        tree["talents"].sort(key=lambda t: (t["tier"], t["col"]))
        trees.append(tree)
    return trees


def mop_talents(assets, class_file):
    """{"specs": [{id, name, icon, role}], "rows": [[{id, col, spell, icon, name}] × 3] × 6}."""
    cid = class_id(class_file)
    if not cid:
        return {"specs": [], "rows": []}
    spells, names = assets.rows_by("SpellMisc", "SpellID"), _spell_names(assets)
    specs_table = assets.table("ChrSpecialization")
    specs = sorted(
        (
            {
                "id": i,
                "name": specs_table.row(i).get("Name_lang", ""),
                "icon": specs_table.row(i).get("SpellIconFileID", 0),
                "role": specs_table.row(i).get("Role", 0),
                "order": specs_table.row(i).get("OrderIndex", 0),
            }
            for i in specs_table.ids()
            if specs_table.row(i).get("ClassID") == cid
            and not specs_table.row(i).get("PetTalentType")
            and any(specs_table.row(i).get("MasterySpellID") or [])
        ),  # sans maîtrise : « novice »
        key=lambda s: s["order"],
    )
    if not specs:  # classe absente de cette version
        return {"specs": [], "rows": []}
    talents = assets.table("Talent")
    rows = [[None] * 3 for _ in MOP_LEVELS]
    for tid in talents.ids():
        row = talents.row(tid)
        tier, col = row.get("TierID", -1), row.get("ColumnIndex", -1)
        if row.get("ClassID") != cid or not 0 <= tier < len(MOP_LEVELS) or not 0 <= col < 3 or row.get("SpecID"):
            continue
        spell = row.get("SpellID", 0)
        rows[tier][col] = {
            "id": tid,
            "col": col,
            "spell": spell,
            "icon": _icon(spells, spell),
            "name": _name(names, spell),
        }
    return {"specs": specs, "rows": rows}


def book_key(name):
    """Nom d'onglet comparable : minuscules, sans accents ni « s » final (« Arcanes » = « Arcane »)."""
    import unicodedata

    text = unicodedata.normalize("NFD", str(name or "").lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).strip()
    return text[:-1] if text.endswith("s") else text


def spellbook_icons(assets, class_file=""):
    """Icônes des onglets du grimoire lues dans le jeu, par nom d'onglet (clé book_key) : lignes de compétence de
    la classe (SkillLine, catégorie 7, rattachées à la classe par SkillRaceClassInfo : plusieurs classes ont un
    onglet « Protection », « Sacré » ou « Restauration ») et « Général » (livre). Pour les exports sans icône."""
    out = {}
    bit = 1 << (class_id(class_file) - 1) if class_id(class_file) else 0
    try:
        mine = None
        if bit:
            links = assets.table("SkillRaceClassInfo")
            mine = {
                r.get("SkillID")
                for r in (links.row(i) for i in links.ids())
                if r and 0 < (r.get("ClassMask") or 0) and r["ClassMask"] & bit
            }
        lines = assets.table("SkillLine")
        for rid in lines.ids():
            row = lines.row(rid) or {}
            if row.get("CategoryID") != 7 or not row.get("SpellIconFileID") or not row.get("DisplayName_lang"):
                continue
            if mine is not None and rid not in mine:
                continue
            out.setdefault(book_key(row["DisplayName_lang"]), row["SpellIconFileID"])
    except Exception:
        pass
    try:
        book = assets.listfile.under("interface/icons/inv_misc_book_09").get("interface/icons/inv_misc_book_09.blp")
    except Exception:
        book = 0
    out[book_key("général")] = book or out.get(book_key("général"), 0)
    return out


# ---------------------------------------------------------------------------------------------- texte des sorts
_VAR = re.compile(r"\$(\d*)([sSmMoOtTdDaAhHnNuU])(\d?)")


def spell_text(assets, spell_id, fallback=None):
    """Description d'un sort, variables courantes remplacées ($s1 valeur de l'effet 1, $d durée, $t1 période…)."""
    try:
        row = assets.table("Spell").row(int(spell_id)) or {}
    except Exception:
        row = {}
    if not row.get("Description_lang") and fallback is not None:
        return spell_text(fallback, spell_id)
    text = row.get("Description_lang", "") or ""
    if not text:
        return ""
    effects = {}
    try:
        for e in assets.rows_by("SpellEffect", "SpellID").get(int(spell_id), []):
            effects[e.get("EffectIndex", 0) + 1] = e
    except Exception:
        pass
    aura = {}
    try:
        aura = (assets.rows_by("SpellAuraOptions", "SpellID").get(int(spell_id)) or [{}])[0]
    except Exception:
        pass
    duration = ""
    try:
        misc = (assets.rows_by("SpellMisc", "SpellID").get(int(spell_id)) or [{}])[0]
        dur = assets.table("SpellDuration").row(misc.get("DurationIndex", 0)) or {}
        ms = dur.get("Duration", 0)
        if ms and ms > 0:
            duration = f"{ms / 1000:g} s" if ms < 60000 else f"{ms / 60000:g} min"
    except Exception:
        pass

    def value(match):
        other, kind, index = match.groups()
        if other:  # variable d'un autre sort : non résolue
            return "?"
        index = int(index or 1)
        effect = effects.get(index, {})
        kind = kind.lower()
        if kind in ("s", "m"):
            if effect.get("EffectBasePointsF"):
                return f"{abs(effect['EffectBasePointsF']):g}"
            base, die = effect.get("EffectBasePoints", 0), effect.get("EffectDieSides") or 0
            if kind == "s" and die > 1:  # valeur tirée au hasard : fourchette
                return f"{abs(base) + 1:g} à {abs(base) + die:g}"
            return f"{abs(base) + (1 if kind == 's' and die else 0):g}"
        if kind == "o":
            base = abs(effect.get("EffectBasePointsF") or effect.get("EffectBasePoints", 0))
            period = (effect.get("EffectAuraPeriod") or 0) / 1000
            secs = _seconds(duration)
            return f"{base * secs / period:g}" if period and secs else f"{base:g}"
        if kind == "t":
            return f"{(effect.get('EffectAuraPeriod') or 0) / 1000:g}"
        if kind == "d":
            return duration or "?"
        if kind == "h":
            return f"{aura.get('ProcChance', 0) or '?'}"
        if kind == "n":
            return f"{aura.get('ProcCharges', 0) or '?'}"
        if kind == "u":
            return f"{aura.get('CumulativeAura', 0) or '?'}"
        if kind == "a":
            return "?"
        return match.group(0)

    text = _VAR.sub(value, text)
    # $?s1234[si le sort est connu][sinon] : on garde la forme « sinon » (le personnage n'est pas connu ici)
    text = re.sub(r"\$\?[^\[]*\[([^\]]*)\](?:\[([^\]]*)\])?", lambda m: m.group(2) or "", text)
    text = re.sub(r"\$[lL]([^:;]*):([^;]*);", lambda m: m.group(2), text)  # $lsingulier:pluriel;
    text = re.sub(r"\$[gG]([^:;]*):([^;]*);", lambda m: m.group(1), text)  # $Gmasculin:féminin;
    text = re.sub(r"\$\{[^}]*\}", "?", text)  # formules
    text = re.sub(r"\$\w+", "", text).replace("\xa0", " ")
    return re.sub(r" {2,}", " ", text).strip()


def _seconds(duration):
    if not duration:
        return 0
    number, unit = duration.split()
    return float(number) * (60 if unit == "min" else 1)


# ---------------------------------------------------------------------------------------------- simulateur
# Règles des arbres à rangs (Classic, TBC, Forever) : 5 points dans l'arbre par rangée débloquée, prérequis au rang
# demandé, total limité par le niveau. `ranks` : {id du talent: rang}.
POINTS_PER_TIER = 5
MAX_LEVEL = {"_classic_era_": 60, "_forever_": 60, "_anniversary_": 70, "_classic_": 90}


def tree_points(tree, ranks):
    return sum(ranks.get(t["id"], 0) for t in tree["talents"])


def spent(trees, ranks):
    return sum(tree_points(tree, ranks) for tree in trees)


def _by_id(tree):
    return {t["id"]: t for t in tree["talents"]}


def _tree_valid(tree, ranks):
    """Chaque talent pris a assez de points dans les rangées au-dessus et son prérequis au rang voulu."""
    index = _by_id(tree)
    for t in tree["talents"]:
        rank = ranks.get(t["id"], 0)
        if not rank:
            continue
        above = sum(ranks.get(o["id"], 0) for o in tree["talents"] if o["tier"] < t["tier"])
        if above < t["tier"] * POINTS_PER_TIER:
            return False
        if t["prereq"] and t["prereq"] in index and ranks.get(t["prereq"], 0) < t["prereq_rank"]:
            return False
    return True


def missing(tree, talent, ranks):
    """Raisons pour lesquelles on ne peut pas (encore) prendre ce talent : liste de textes (vide = possible)."""
    out = []
    need = talent["tier"] * POINTS_PER_TIER
    above = sum(ranks.get(o["id"], 0) for o in tree["talents"] if o["tier"] < talent["tier"])
    if above < need:
        out.append(f"Nécessite {need} points en {tree['name']}")
    prereq = _by_id(tree).get(talent["prereq"]) if talent["prereq"] else None
    if prereq and ranks.get(prereq["id"], 0) < talent["prereq_rank"]:
        out.append(
            f"Nécessite {talent['prereq_rank']} point{'s' if talent['prereq_rank'] > 1 else ''} "
            f"en {prereq['name'] or 'talent requis'}"
        )
    return out


def can_add(trees, tree, talent, ranks, available):
    return (
        ranks.get(talent["id"], 0) < talent["max"]
        and spent(trees, ranks) < available
        and not missing(tree, talent, ranks)
    )


def can_remove(tree, talent, ranks):
    rank = ranks.get(talent["id"], 0)
    if not rank:
        return False
    test = dict(ranks)
    test[talent["id"]] = rank - 1
    return _tree_valid(tree, test)


def add_point(trees, tree, talent, ranks, available):
    if can_add(trees, tree, talent, ranks, available):
        ranks[talent["id"]] = ranks.get(talent["id"], 0) + 1
        return True
    return False


def remove_point(tree, talent, ranks):
    if can_remove(tree, talent, ranks):
        ranks[talent["id"]] -= 1
        if not ranks[talent["id"]]:
            del ranks[talent["id"]]
        return True
    return False


def reset_tree(tree, ranks):
    for t in tree["talents"]:
        ranks.pop(t["id"], None)


def ranks_from_export(trees, nodes):
    """Rangs du personnage (export de l'addon : arbre n° 1-3, colonne x, rangée y à partir de 1) sur les arbres du
    jeu."""
    out = {}
    for tab, tree in enumerate(trees, 1):
        cells = {(t["col"] + 1, t["tier"] + 1): t for t in tree["talents"]}
        for n in nodes or []:
            if n.get("tab") == tab and n.get("rank"):
                t = cells.get((n.get("x"), n.get("y")))
                if t:
                    out[t["id"]] = min(int(n["rank"]), t["max"])
    return out


def mop_choices_from_export(nodes):
    """MoP : {rangée 0-5: colonne 0-2} des talents choisis (export : y rangée et x colonne à partir de 1)."""
    return {
        int(n["y"]) - 1: int(n["x"]) - 1
        for n in nodes or []
        if n.get("rank") and 1 <= int(n.get("y") or 0) <= len(MOP_LEVELS) and 1 <= int(n.get("x") or 0) <= 3
    }
