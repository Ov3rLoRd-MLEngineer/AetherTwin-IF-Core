"""
Personnages joueurs : race + sexe + personnalisation (options / choix de Battle.net ou du jeu) → scène texturée.

- Modèle : ChrRaceXChrModel (race, sexe) → ChrModel.DisplayID → modèle de créature.
- Choix : ChrCustomizationOption (par modèle) / ChrCustomizationChoice ; option non précisée → premier choix.
- Effets d'un choix (ChrCustomizationElement, éventuellement liés à un autre choix) : sous-maillage
  (ChrCustomizationGeoset), modèle ajouté (ChrCustomizationSkinnedModel), texture (ChrCustomizationMaterial).
- Peau, cheveux… : textures composées par couches (ChrModelTextureLayer) dans des sections
  (CharComponentTextureSections) d'images aux tailles de ChrModelMaterial. L'équipement (items.py) ajoute ses
  propres couches et sous-maillages avant l'assemblage.
"""

from dataclasses import dataclass, field

import numpy as np

from .creature import CreatureError, build_scene

FULL = -1
# valeur par défaut d'un groupe de sous-maillages non choisi : 1 (« nu », sans équipement), sauf la lueur des yeux
# (17) et les accessoires de visage (25 : bandeau…) qui ne s'affichent que sur demande, et le visage (32) dont la
# variante 1 n'est qu'un raccord (tête cachée par un casque) : visage complet = 2
DEFAULT_GEOSETS = {17: 0, 25: 0, 32: 2}


def blend(dst, src, mode):
    """Empile `src` sur `dst` (flottants 0..1, RGBA). Modes de ChrModelTextureLayer : 0 copie, 4 produit,
    6 incrustation, 7 superposition (« screen ») ; les autres : transparence ordinaire."""
    a = src[..., 3:4]
    if mode == 0:
        out = src.copy()
        out[..., 3:4] = np.maximum(a, dst[..., 3:4])
        return out
    if mode == 4:
        rgb = dst[..., :3] * (1 - a + a * src[..., :3])
    elif mode == 6:
        d = dst[..., :3]
        over = np.where(d < 0.5, 2 * d * src[..., :3], 1 - 2 * (1 - d) * (1 - src[..., :3]))
        rgb = d * (1 - a) + over * a
    elif mode == 7:
        d = dst[..., :3]
        rgb = d * (1 - a) + (1 - (1 - d) * (1 - src[..., :3])) * a
    else:
        rgb = dst[..., :3] * (1 - a) + src[..., :3] * a
    out = np.empty_like(dst)
    out[..., :3] = rgb
    out[..., 3:4] = np.maximum(dst[..., 3:4], a)
    return out


@dataclass
class Look:
    """Ce qu'il faut montrer, avant assemblage : modifié par la personnalisation puis par l'équipement."""

    chr_model: dict
    model: object
    skin: object
    geosets: dict = field(default_factory=dict)  # groupe → valeur (groupe 0 : ensemble de valeurs)
    layers: list = field(default_factory=list)  # (ordre, type de texture, masque de sections, mode, fid)
    extra_models: list = field(default_factory=list)  # (numéro de modèle, {groupe: valeur} ou None)
    attached: list = field(default_factory=list)  # (numéro de modèle, textures, id d'attache) : étape 4
    hidden_groups: set = field(default_factory=set)
    caption: str = ""


class Characters:
    def __init__(self, assets):
        self.assets = assets

    # ---------------------------------------------------------------------------------------- tables
    def chr_model(self, race, gender):
        for row in self.assets.table("ChrRaceXChrModel").rows():
            if row["ChrRacesID"] == int(race) and row["Sex"] == int(gender):
                return self.assets.table("ChrModel").row(row["ChrModelID"])
        raise CreatureError(f"pas de modèle pour la race {race} / sexe {gender} dans cette version")

    def options(self, chr_model_id):
        """[(option, [choix triés])] du modèle, dans l'ordre de l'écran de personnalisation."""
        opts = self.assets.rows_by("ChrCustomizationOption", "ChrModelID").get(chr_model_id, [])
        choices = self.assets.rows_by("ChrCustomizationChoice", "ChrCustomizationOptionID")
        out = []
        for opt in sorted(opts, key=lambda o: o["OrderIndex"]):
            out.append((opt, sorted(choices.get(opt["ID"], []), key=lambda c: c["OrderIndex"])))
        return out

    def material_files(self, material_resources_id):
        rows = self.assets.rows_by("TextureFileData", "MaterialResourcesID").get(material_resources_id, [])
        rows = sorted(rows, key=lambda r: r["UsageType"])
        return [r["FileDataID"] for r in rows]

    # ---------------------------------------------------------------------------------------- apparence
    def look(self, race, gender, choices=None, caption=""):
        """Look d'un personnage. `choices` : {id d'option: id de choix} (ou liste de dicts optionId / choiceId)."""
        if isinstance(choices, list):
            choices = {c["optionId"]: c["choiceId"] for c in choices}
        choices = {int(k): int(v) for k, v in (choices or {}).items()}
        chr_model = self.chr_model(race, gender)
        info = self.assets.table("CreatureDisplayInfo").row(chr_model["DisplayID"])
        model_data = self.assets.table("CreatureModelData").row(info["ModelID"]) if info else None
        if not model_data:
            raise CreatureError("modèle du personnage introuvable")
        model = self.assets.model(model_data["FileDataID"])
        skin = self.assets.skin(model.skin_ids[0])
        look = Look(chr_model, model, skin, caption=caption)
        look.geosets[0] = {0}
        selected = []
        for opt, opt_choices in self.options(chr_model["ID"]):
            wanted = choices.get(opt["ID"])
            pick = next((c for c in opt_choices if c["ID"] == wanted), None) or (
                opt_choices[0] if opt_choices else None
            )
            if pick:
                selected.append(pick["ID"])
        self._apply_choices(look, set(selected))
        return look

    # emplacement d'objet des PNJ (NPCModelItemSlotDisplayInfo.ItemSlot) -> emplacement d'équipement du jeu
    NPC_SLOTS = {0: 1, 1: 3, 2: 4, 3: 5, 4: 6, 5: 7, 6: 8, 7: 9, 8: 10, 9: 19, 10: 15}

    def npc_look(self, extra_id, caption=""):
        """PNJ « personnage » (CreatureDisplayInfoExtra) : modèle de race, personnalisation et équipement du PNJ,
        puis sa peau pré-composée par le jeu (« bake ») à la place de la peau recomposée ici."""
        from .items import Equipment

        extra = self.assets.table("CreatureDisplayInfoExtra").row(int(extra_id))
        if extra is None:
            raise CreatureError(f"apparence de PNJ {extra_id} absente de cette version")
        race, gender = int(extra["DisplayRaceID"]), int(extra["DisplaySexID"])
        try:
            options = self.assets.rows_by("CreatureDisplayInfoOption", "CreatureDisplayInfoExtraID").get(
                int(extra_id), []
            )
        except Exception:  # table absente des versions sans personnalisation moderne
            options = []
        choices = {r["ChrCustomizationOptionID"]: r["ChrCustomizationChoiceID"] for r in options}
        look = self.look(race, gender, choices, caption)
        try:
            slots = self.assets.rows_by("NPCModelItemSlotDisplayInfo", "NpcModelID").get(int(extra_id), [])
        except Exception:
            slots = []
        items = [
            (self.NPC_SLOTS[r["ItemSlot"]], r["ItemDisplayInfoID"])
            for r in slots
            if r["ItemDisplayInfoID"] and r["ItemSlot"] in self.NPC_SLOTS
        ]
        Equipment(self).apply(look, items, race, gender)
        bake = extra.get("HDBakeMaterialResourcesID") or extra.get("BakeMaterialResourcesID")
        files = self.material_files(bake) if bake else []
        if files:  # la peau « cuite » contient déjà visage, corps et vêtements
            look.layers = [layer for layer in look.layers if layer[1] != 1] + [(0, 1, FULL, 0, files[0])]
        return look

    def _apply_choices(self, look, selected):
        elements = self.assets.rows_by("ChrCustomizationElement", "ChrCustomizationChoiceID")
        geo = self.assets.table("ChrCustomizationGeoset")
        skinned = self.assets.table("ChrCustomizationSkinnedModel")
        material = self.assets.table("ChrCustomizationMaterial")
        targets = self._layers_by_target(look.chr_model["CharComponentTextureLayoutID"])
        for choice in selected:
            rows = elements.get(choice, [])
            related = [r for r in rows if r["RelatedChrCustomizationChoiceID"] in selected]
            plain = [r for r in rows if not r["RelatedChrCustomizationChoiceID"]]
            for el in plain + related:  # les éléments liés à un autre choix passent par-dessus
                if el["ChrCustomizationGeosetID"]:
                    g = geo.row(el["ChrCustomizationGeosetID"])
                    if g:
                        self._set_geoset(look, g["GeosetType"], g["GeosetID"])
                if el["ChrCustomizationSkinnedModelID"]:
                    s = skinned.row(el["ChrCustomizationSkinnedModelID"])
                    if s and s["CollectionsFileDataID"]:
                        look.extra_models.append((s["CollectionsFileDataID"], {s["GeosetType"]: s["GeosetID"]}))
                if el["ChrCustomizationMaterialID"]:
                    m = material.row(el["ChrCustomizationMaterialID"])
                    if m:
                        files = self.material_files(m["MaterialResourcesID"])
                        for layer in targets.get(m["ChrModelTextureTargetID"], []):
                            if files:
                                look.layers.append(
                                    (
                                        layer["Layer"],
                                        layer["TextureType"],
                                        layer["TextureSectionTypeBitMask"],
                                        layer["BlendMode"],
                                        files[0],
                                    )
                                )

    @staticmethod
    def _set_geoset(look, group, value):
        if group == 0:
            look.geosets.setdefault(0, {0}).add(value)
        else:
            look.geosets[group] = value

    def _layers_by_target(self, layout):
        out = {}
        for layer in self.assets.rows_by("ChrModelTextureLayer", "CharComponentTextureLayoutsID").get(layout, []):
            for target in layer["ChrModelTextureTargetID"]:
                if target:
                    out.setdefault(target, []).append(layer)
        return out

    # ---------------------------------------------------------------------------------------- textures
    def compose(self, look):
        """{type de texture: (largeur, hauteur, RGBA)} : couches empilées dans leurs sections."""
        from PIL import Image

        layout = look.chr_model["CharComponentTextureLayoutID"]
        sizes = {
            m["TextureType"]: (m["Width"], m["Height"])
            for m in self.assets.rows_by("ChrModelMaterial", "CharComponentTextureLayoutsID").get(layout, [])
        }
        sections = {
            s["SectionType"]: (s["X"], s["Y"], s["Width"], s["Height"])
            for s in self.assets.rows_by("CharComponentTextureSections", "CharComponentTextureLayoutID").get(layout, [])
        }
        canvases = {}
        for _order, kind, mask, mode, fid in sorted(look.layers, key=lambda layer: layer[0]):
            if kind not in sizes:
                continue
            decoded = self.assets.texture(fid)
            if not decoded:
                continue
            w, h = sizes[kind]
            canvas = canvases.setdefault(kind, np.zeros((h, w, 4), np.float32))
            rect = self._rect(mask, sections, w, h)
            if rect is None:
                continue
            x, y, rw, rh = rect
            image = Image.frombytes("RGBA", decoded[:2], decoded[2])
            if image.size != (rw, rh):
                image = image.resize((rw, rh), Image.BILINEAR)
            src = np.asarray(image, np.float32) / 255.0
            dst = canvas[y : y + rh, x : x + rw]
            canvas[y : y + rh, x : x + rw] = blend(dst, src, mode)
        out = {}
        for kind, canvas in canvases.items():
            pixels = (np.clip(canvas, 0, 1) * 255).astype(np.uint8)
            pixels[..., 3] = np.maximum(pixels[..., 3], 0)
            out[kind] = (canvas.shape[1], canvas.shape[0], pixels.tobytes())
        return out

    @staticmethod
    def _rect(mask, sections, w, h):
        if mask == FULL or mask is None:
            return 0, 0, w, h
        boxes = [sections[b] for b in range(32) if mask >> b & 1 and b in sections]
        if not boxes:
            return None
        x0 = min(b[0] for b in boxes)
        y0 = min(b[1] for b in boxes)
        x1 = max(b[0] + b[2] for b in boxes)
        y1 = max(b[1] + b[3] for b in boxes)
        return x0, y0, min(x1, w) - x0, min(y1, h) - y0

    # ---------------------------------------------------------------------------------------- assemblage
    def shown(self, look, section_ids, body=True):
        """Id de sous-maillages à montrer. `body=False` : modèle d'équipement (« collection »), sans le groupe 0."""
        groups = {}
        for sid in set(section_ids):
            groups.setdefault(sid // 100, set()).add(sid % 100)
        out = set()
        for group, variants in groups.items():
            if group == 0:
                if body:  # groupe 0 caché (casque) : corps sans cheveux
                    wanted = {0} if 0 in look.hidden_groups else look.geosets.get(0, {0})
                    out |= {v for v in wanted if v in variants}
                continue
            if group in look.hidden_groups:
                continue
            value = look.geosets.get(group, DEFAULT_GEOSETS.get(group, 1))
            if value and value in variants:
                out.add(group * 100 + value)
        return out

    def scene(self, look):
        """Scène finale : corps, modèles ajoutés (personnalisation, pièces d'équipement « collections ») et objets
        accrochés aux points d'attache (casque, épaulières, armes), liés aux os pour suivre les animations."""
        from .anim import Skeleton

        composed = self.compose(look)
        ready = {("chr", kind): value for kind, value in composed.items()}
        textures = {kind: ("chr", kind) for kind in composed}
        shown = self.shown(look, [s["id"] for s in look.skin.sections])
        scene = build_scene(look.model, look.skin, textures, shown, self.assets, look.caption, ready)
        for entry in look.extra_models:
            fid, groups = entry[0], entry[1]
            extra_textures = {**textures, **(entry[2] if len(entry) > 2 else {})}  # clés : numéros (pas des noms)
            try:
                extra = self.assets.model(fid)
                extra_skin = self.assets.skin(extra.skin_ids[0])
            except Exception:
                continue
            ids = [s["id"] for s in extra_skin.sections]
            if groups == "follow":
                keep = self.shown(look, ids, body=False)
            elif groups:
                keep = {g * 100 + v for g, v in groups.items()}
            else:
                keep = set(ids)
            part = build_scene(extra, extra_skin, extra_textures, keep & set(ids), self.assets, "", ready)
            scene.merge(part)
        scene.model = look.model
        scene.skeleton = Skeleton(self.assets, look.model)
        for fid, attachment, item_textures in look.attached:
            where = scene.skeleton.attachments.get(attachment)
            if where is None:
                continue
            try:
                item = self.assets.model(fid)
                item_skin = self.assets.skin(item.skin_ids[0])
            except Exception:
                continue
            part = build_scene(item, item_skin, item_textures, None, self.assets)
            bone, position = where
            part.positions = part.positions + np.array(position, np.float32)
            part.bounds = tuple(v + position[i % 3] for i, v in enumerate(part.bounds))
            part.normals = part.normals.copy()
            n = len(part.positions)
            part.bone_ids = np.zeros((n, 4), np.uint16)
            part.bone_ids[:, 0] = bone
            part.bone_weights = np.zeros((n, 4), np.uint8)
            part.bone_weights[:, 0] = 255
            scene.merge(part)
        return scene
