"""
Équipement porté : [(emplacement, ItemDisplayInfoID)] (emplacements = types d'inventaire du jeu, comme model3d.SLOTS).

Pour chaque pièce (ItemDisplayInfo) :
- textures posées sur la peau, section par section (ItemDisplayInfoMaterialRes.ComponentSection) ;
- sous-maillages du corps remplacés (GeosetGroup : manches, bottes, gants, cape, robe…) ;
- modèles 3D : « collections » qui épousent le squelette (torse, jambes, cape…) ou objets accrochés à un point
  d'attache (casque, épaulières, armes, bouclier) ;
- casque : groupes de sous-maillages cachés selon la race (HelmetGeosetData : cheveux, oreilles…).
Fichiers choisis selon la race et le sexe (ComponentModelFileData / ComponentTextureFileData).
"""
# ordre d'empilement des textures sur la peau (le plus grand passe par-dessus)
LAYER_ORDER = {4: 1, 7: 2, 8: 3, 5: 4, 20: 4, 9: 5, 10: 6, 6: 7, 19: 8, 16: 9}
# GeosetGroup[i] de la pièce → groupe de sous-maillages du corps (valeur = 1 + GeosetGroup[i])
GEOSET_GROUPS = {4: (8, 10), 5: (8, 10, 13, 22, 28), 20: (8, 10, 13, 22, 28), 7: (11, 9, 13), 8: (5, 20),
                 10: (4, 23), 16: (15,), 19: (12,), 6: (18,), 9: ()}
# ordre d'application des sous-maillages (les suivants l'emportent)
APPLY_ORDER = (4, 7, 8, 5, 20, 9, 10, 6, 19, 16, 1, 3, 21, 22, 23, 26, 13, 14, 15, 17)
# points d'attache M2 : casque 11, épaule droite 5 / gauche 6, main droite 1, main gauche 2
ATTACH = {1: (11,), 3: (6, 5), 21: (1,), 13: (1,), 17: (1,), 15: (1,), 26: (1,), 22: (2,), 23: (2,), 14: (2,)}
SKIN_LAYER_BASE = 100


def _pick(rows_ids, info_table, race, gender):
    """Parmi des numéros de fichiers, celui qui convient le mieux à la race et au sexe (sans contrainte : le 1er)."""
    best, score_best = None, -1
    for fid in rows_ids:
        info = info_table.row(fid) if info_table is not None else None
        if info is None:
            score = 0
        else:
            r, g = info.get("RaceID", 0), info.get("GenderIndex", 2)
            if r not in (0, race) or g not in (2, 3, gender):
                continue
            score = (2 if r == race else 0) + (1 if g == gender else 0)
        if score > score_best:
            best, score_best = fid, score
    return best


class Equipment:
    def __init__(self, characters):
        self.ch = characters
        self.assets = characters.assets

    def _table(self, name):
        try:
            return self.assets.table(name)
        except Exception:
            return None

    def texture_file(self, material_resources_id, race, gender):
        files = self.ch.material_files(material_resources_id) if material_resources_id else []
        return _pick(files, self._table("ComponentTextureFileData"), race, gender)

    def model_files(self, model_resources_id):
        rows = self.assets.rows_by("ModelFileData", "ModelResourcesID").get(model_resources_id, [])
        return [r["FileDataID"] for r in rows]

    def apply(self, look, items, race, gender):
        """Ajoute l'équipement au Look (avant `Characters.scene`)."""
        displays = self.assets.table("ItemDisplayInfo")
        by_slot = {}
        for slot, display_id in items or []:
            row = displays.row(int(display_id)) if display_id else None
            if row:
                by_slot[int(slot)] = row
        cmfd = self._table("ComponentModelFileData")
        for slot in sorted(by_slot, key=lambda s: APPLY_ORDER.index(s) if s in APPLY_ORDER else 99):
            row = by_slot[slot]
            self._textures(look, slot, row, race, gender)
            for i, group in enumerate(GEOSET_GROUPS.get(slot, ())):
                value = row["GeosetGroup"][i] if i < len(row["GeosetGroup"]) else 0
                if value:
                    look.geosets[group] = 1 + value
            if slot == 1:
                self._helmet(look, row, race, gender)
            self._models(look, slot, row, race, gender, cmfd)

    def _textures(self, look, slot, row, race, gender):
        for res in self.assets.rows_by("ItemDisplayInfoMaterialRes", "ItemDisplayInfoID").get(row["ID"], []):
            fid = self.texture_file(res["MaterialResourcesID"], race, gender)
            if fid:
                order = SKIN_LAYER_BASE + LAYER_ORDER.get(slot, 5)
                look.layers.append((order, 1, 1 << res["ComponentSection"], 1, fid))

    def _helmet(self, look, row, race, gender):
        vis = row["HelmetGeosetVis"][gender if gender < len(row["HelmetGeosetVis"]) else 0]
        if not vis:
            return
        for hide in self.assets.rows_by("HelmetGeosetData", "HelmetGeosetVisDataID").get(vis, []):
            if hide["RaceID"] in (0, race):
                look.hidden_groups.add(hide["HideGeosetGroup"])

    def _models(self, look, slot, row, race, gender, cmfd):
        for i in range(2):
            res = row["ModelResourcesID"][i]
            if not res:
                continue
            files = self.model_files(res)
            if not files:
                continue
            tex = self.texture_file(row["ModelMaterialResourcesID"][i], race, gender)
            textures = {2: tex} if tex else {}
            points = ATTACH.get(slot)
            if points is None:                                         # collection : épouse le squelette
                fid = _pick(files, cmfd, race, gender)
                if fid:
                    look.extra_models.append((fid, "follow", textures))
                continue
            if slot == 3:                                              # épaulières : gauche (6) et droite (5)
                both = {(cmfd.row(f) or {}).get("PositionIndex", -1) for f in files} >= {0, 1} if cmfd else False
                if both and i == 0:                                    # une ressource contient les deux côtés
                    for position, point in enumerate(points):
                        fid = self._by_position(files, cmfd, position, race, gender)
                        if fid:
                            look.attached.append((fid, point, textures))
                elif not both and not any(a[1] == points[i] for a in look.attached):
                    fid = _pick(files, cmfd, race, gender)
                    if fid:
                        look.attached.append((fid, points[i], textures))
                continue
            fid = _pick(files, cmfd, race, gender) if slot == 1 else files[0]
            if fid and i == 0:
                look.attached.append((fid, points[0], textures))

    def _by_position(self, files, cmfd, position, race, gender):
        matching = [f for f in files if cmfd is None or (cmfd.row(f) or {}).get("PositionIndex", -1) == position]
        if not matching and position == 0:
            matching = files
        return _pick(matching, cmfd, race, gender) if matching else None
