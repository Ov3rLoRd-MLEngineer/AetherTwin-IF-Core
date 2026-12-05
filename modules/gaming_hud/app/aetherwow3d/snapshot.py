"""
Description 3D d'un personnage à partir de l'export de l'addon (race, sexe, objets équipés), sans Battle.net.

Battle.net ne connaît que les personnages de Retail : pour Classic, TBC, MoP ou Forever, la race est retrouvée par son
nom de fichier (ChrRaces.ClientFileString), et l'apparence de chaque objet par les tables de la version du personnage
(ItemModifiedAppearance -> ItemAppearance -> ItemDisplayInfo). La personnalisation (visage, coiffure…) n'est pas dans
l'export : celle par défaut de la race est utilisée.
"""

# emplacement d'équipement (addon) -> emplacement de la vue 3D (type d'inventaire du jeu) ; absent : non affiché
# (cou, doigts, bijoux, arme à distance de Classic rangée dans le dos).
SHEET_TO_VIEW = {1: 1, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, 10: 10, 15: 16, 19: 19, 16: 21, 17: 22}
ROBE, SHIELD, HOLDABLE = 20, 14, 23


def race_id(assets, race_file):
    """« NightElf », « Pandaren »… -> numéro de race du jeu (0 si inconnu de cette version)."""
    wanted = str(race_file or "").replace(" ", "").lower()
    if not wanted:
        return 0
    races = assets.table("ChrRaces")
    matches = [i for i in races.ids() if str(races.row(i).get("ClientFileString", "")).lower() == wanted]
    if not matches:
        return 0
    playable = [i for i in matches if assets.rows_by("ChrRaceXChrModel", "ChrRacesID").get(i)]
    return min(playable or matches)          # Pandaren : neutre, puis Alliance / Horde (même modèle)


def display_id(assets, item_id):
    """Apparence de base d'un objet (ItemDisplayInfo), ou 0."""
    mods = assets.rows_by("ItemModifiedAppearance", "ItemID").get(int(item_id), [])
    mods = sorted(mods, key=lambda m: (m.get("ItemAppearanceModifierID", 0), m.get("OrderIndex", 0)))
    appearances = assets.table("ItemAppearance")
    for mod in mods:
        row = appearances.row(mod.get("ItemAppearanceID", 0))
        if row and row.get("ItemDisplayInfoID"):
            return int(row["ItemDisplayInfoID"])
    return 0


def view_slot(assets, sheet_slot, item_id):
    slot = SHEET_TO_VIEW.get(int(sheet_slot))
    if slot is None:
        return None
    row = assets.table("Item").row(int(item_id)) or {}
    inventory = row.get("InventoryType", 0)
    if slot == 5 and inventory == ROBE:
        return ROBE
    if slot == 22 and inventory == HOLDABLE:
        return HOLDABLE
    return slot


def describe(assets, race_file, sex, equipment, caption=""):
    """Description « character » (même format que model3d.character_model) ; ValueError si la race est inconnue.
    `equipment` : {emplacement: {"id": …}} ou [{"slot": …, "id": …}] ; `sex` : 2 homme, 3 femme (comme le jeu)."""
    race = race_id(assets, race_file)
    if not race:
        raise ValueError(f"race « {race_file or '?'} » introuvable dans les fichiers de cette version")
    if isinstance(equipment, dict):
        pieces = [(slot, item) for slot, item in equipment.items()]
    else:
        pieces = [(item.get("slot"), item) for item in equipment or []]
    items = []
    for sheet_slot, item in pieces:
        try:
            item_id = int((item or {}).get("id") or 0)
            slot = view_slot(assets, sheet_slot, item_id) if item_id else None
        except (TypeError, ValueError):
            continue
        if slot is None:
            continue
        display = display_id(assets, item_id)
        if display:
            items.append([slot, display])
    return {"kind": "character", "race": race, "gender": 1 if int(sex or 0) == 3 else 0, "options": [],
            "items": items, "caption": caption}
