"""
Donjons et raids de la version installée, lus dans la table LFGDungeons du jeu (nom, tranche de niveaux, extension).

Pour les versions sans Grande Chambre forte (Classic Era, TBC, MoP Classic, Forever) : l'onglet Instances montre ce
guide à la place. Forever ne donne pas les niveaux : on les reprend de Classic Era s'il est installé (mêmes donjons).
"""
LFG_DUNGEON, LFG_RAID = 1, 2                 # LFGDungeons.TypeID
SUBTYPE_SCENARIO = 3                         # MoP : scénarios (TypeID 1, Subtype 3)
SKIP_GROUPS = (11, 20)                       # LFGDungeons.Group_ID : boss d'événements saisonniers, champs de bataille

# extension (ExpansionLevel) -> région du monde où se trouvent ses instances
REGIONS = {0: "Azeroth", 1: "Outreterre", 2: "Norfendre", 3: "Cataclysme", 4: "Pandarie"}


def _levels(row):
    low, high = row.get("MinLevel"), row.get("MaxLevel")
    if not low or not high or low >= 99:     # 99 : entrées « aléatoire » sans niveau réel
        return 0, 0
    return int(low), int(high)


def version_instances(assets, fallback=None):
    """{"dungeons": [...], "raids": [...]} : {"id", "name", "min", "max", "region"} triés par niveau puis nom.
    Une instance n'apparaît qu'une fois (MoP liste chaque difficulté à part)."""
    table = assets.table("LFGDungeons")
    backup = None
    if fallback is not None:
        try:
            backup = fallback.table("LFGDungeons")
        except Exception:
            backup = None
    out = {"dungeons": {}, "raids": {}}
    for rid in table.ids():
        row = table.row(rid) or {}
        name = str(row.get("Name_lang") or "").strip()
        kind, subtype = row.get("TypeID"), row.get("Subtype") or 0
        low, high = _levels(row)
        if backup is not None and not low:
            low, high = _levels(backup.row(rid) or {})
            if kind in (0, None):            # Forever : type absent, repris aussi de Classic Era
                kind = (backup.row(rid) or {}).get("TypeID")
        skipped = subtype == SUBTYPE_SCENARIO or row.get("Group_ID") in SKIP_GROUPS
        if not name or kind not in (LFG_DUNGEON, LFG_RAID) or skipped:
            continue
        if name.lower().startswith(("donjon aléatoire", "random")):
            continue
        group = "raids" if kind == LFG_RAID or subtype == 2 else "dungeons"
        entry = {"id": rid, "name": name, "min": low, "max": high,
                 "region": REGIONS.get(row.get("ExpansionLevel") or 0, "")}
        known = out[group].get(name)
        if known is None or (low and (not known["min"] or low < known["min"])):
            out[group][name] = entry
    return {group: sorted(items.values(), key=lambda e: (e["min"] or 999, e["name"]))
            for group, items in out.items()}


def level_color(entry, level):
    """Couleur de la tranche pour le niveau du personnage, comme dans le jeu : vert à sa portée, gris trop bas,
    orange un peu trop haut, rouge hors d'atteinte."""
    if not entry["min"] or not level:
        return "light_gray"
    if level > entry["max"]:
        return "gray"
    if level >= entry["min"]:
        return "green"
    return "orange" if entry["min"] - level <= 5 else "red"
