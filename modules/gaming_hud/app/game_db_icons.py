"""
Numéros de fichier des icônes lus dans les tables du jeu installé (DB2), pour la version du personnage.

Wowhead ne connaît pas toutes les versions (saisons de Classic, Forever…) : avant d'aller en ligne, on cherche
l'icône d'un objet, d'un sort, d'un haut fait, d'une monnaie ou d'une mascotte dans les fichiers du jeu, puis
l'image elle-même est lue par casc_local.GameIcons. Les tables sont lues par AetherWow3D (définitions WoWDBDefs
téléchargées une fois dans cache/aetherwow3d).
"""

import os
import threading

# classFile (addon) -> numéro de classe du jeu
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

# genre d'icône -> (table, colonne de recherche ou None pour l'identifiant de ligne, colonnes d'icône par ordre)
TABLES = {
    "item": ("Item", None, ("IconFileDataID",)),
    "spell": ("SpellMisc", "SpellID", ("SpellIconFileDataID", "ActiveIconFileDataID")),
    "achievement": ("Achievement", None, ("IconFileID",)),
    "currency": ("CurrencyTypes", None, ("InventoryIconFileID",)),
    "battle-pet": ("BattlePetSpecies", None, ("IconFileDataID",)),
}


class LocalIconIds:
    """`file_id(genre, identifiant, dossier de version)` -> numéro de fichier de l'icône, ou 0."""

    def __init__(self, wow_root, cache_dir):
        self.wow_root, self.cache_dir = wow_root, cache_dir
        self._assets = {}
        self._lock = threading.Lock()
        self.last_error = ""

    def available(self):
        try:
            from aetherwow3d.view import community_data_ready
        except ImportError:
            return False
        return (
            bool(self.wow_root)
            and os.path.isfile(os.path.join(self.wow_root, ".build.info"))
            and community_data_ready(self.cache_dir)
        )

    def _assets_for(self, folder):
        folder = folder or "_retail_"
        with self._lock:
            if folder not in self._assets:
                from aetherwow3d.assets import Assets

                self._assets[folder] = Assets(self.wow_root, folder, self.cache_dir)
            return self._assets[folder]

    @staticmethod
    def _first(row, columns):
        for column in columns:
            value = row.get(column) if row else 0
            if isinstance(value, int) and value > 0:
                return value
        return 0

    def file_id(self, kind, ident, folder=""):
        spec = TABLES.get(kind)
        try:
            ident = int(ident)
        except (TypeError, ValueError):
            return 0
        if spec is None or ident <= 0 or not self.available():
            return 0
        table, column, icons = spec
        try:
            assets = self._assets_for(folder)
            if column is None:
                fid = self._first(assets.table(table).row(ident), icons)
            else:
                fid = next((f for r in assets.rows_by(table, column).get(ident, []) if (f := self._first(r, icons))), 0)
            if not fid and kind == "item":  # repli : icône par défaut de l'apparence de l'objet
                for mod in assets.rows_by("ItemModifiedAppearance", "ItemID").get(ident, []):
                    fid = self._first(
                        assets.table("ItemAppearance").row(mod.get("ItemAppearanceID", 0)), ("DefaultIconFileDataID",)
                    )
                    if fid:
                        break
            return fid
        except Exception as exc:  # table absente de cette version, fichier illisible…
            self.last_error = f"{kind} {ident} : {exc}"
            return 0

    def talent_icons(self, class_file, nodes, tabs=None, folder=""):
        """Classic / TBC : l'addon ne donne ni sort ni icône pour les talents. On les retrouve par la classe, l'arbre
        (1-3), la rangée (y) et la colonne (x). Remplit n["icon"] (et tab["icon"]) en place ; rend le nombre trouvé."""
        class_id = CLASS_IDS.get(str(class_file or "").upper().replace(" ", ""))
        if not class_id or not self.available():
            return 0
        try:
            assets = self._assets_for(folder)
            tab_table, talents = assets.table("TalentTab"), assets.table("Talent")
            mine = sorted(
                (i for i in tab_table.ids() if tab_table.row(i).get("ClassMask", 0) & (1 << (class_id - 1))),
                key=lambda i: tab_table.row(i).get("OrderIndex", 0),
            )
            spells = assets.rows_by("SpellMisc", "SpellID")
            by_cell = {}
            for i in talents.ids():
                r = talents.row(i)
                if r.get("TabID") in mine:
                    by_cell[(mine.index(r["TabID"]) + 1, r.get("ColumnIndex", 0) + 1, r.get("TierID", 0) + 1)] = r
            found = 0
            for n in nodes or []:
                if n.get("icon"):
                    continue
                r = by_cell.get((n.get("tab"), n.get("x"), n.get("y")))
                ranks = ([s for s in r.get("SpellRank") or [] if s] or [r.get("SpellID", 0)]) if r else []
                fid = next(
                    (f for s in ranks for m in spells.get(s, []) if (f := self._first(m, ("SpellIconFileDataID",)))), 0
                )
                if fid:
                    n["icon"] = fid
                    found += 1
            for index, tab in enumerate(tabs or [], 1):
                if not (tab.get("icon") or tab.get("iconName")) and index <= len(mine):
                    tab["icon"] = tab_table.row(mine[index - 1]).get("SpellIconID", 0) or None
            return found
        except Exception as exc:
            self.last_error = f"talents : {exc}"
            return 0
