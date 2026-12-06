"""
Créatures, montures et mascottes : numéro d'affichage (CreatureDisplayInfo) → scène texturée.

Chemin : CreatureDisplayInfo.ModelID → CreatureModelData.FileDataID (modèle M2) → premier .skin.
Textures : type 0 = fixée dans le modèle (TXID) ; types 11, 12, 13 = variantes de l'affichage
(TextureVariationFileDataID[0..2]). Sous-maillages : groupe 0 entier ; pour les autres groupes, la valeur donnée
par CreatureDisplayInfoGeosetData, sinon la plus petite variante ≥ 1 (sinon la variante 0).
"""
import numpy as np

from .scene import Part, Scene

CREATURE_TEXTURE_TYPES = {11: 0, 12: 1, 13: 2}


def geoset_filter(section_ids, chosen=None):
    """Ensemble des id de sous-maillages à montrer. `chosen` : {groupe: valeur} imposés."""
    chosen = chosen or {}
    groups = {}
    for sid in set(section_ids):
        groups.setdefault(sid // 100, set()).add(sid % 100)
    shown = set()
    for group, variants in groups.items():
        if group == 0:
            shown |= variants
            continue
        if group in chosen:
            value = chosen[group]
        else:
            higher = sorted(v for v in variants if v >= 1)
            value = higher[0] if higher else 0
        if value in variants:
            shown.add(group * 100 + value)
    return shown


def build_scene(model, skin, textures, shown=None, assets=None, caption="", ready=None):
    """Assemble une scène : `textures` {type de texture: numéro de fichier ou clé de `ready`} pour les textures non
    fixées. `shown` : id de sous-maillages à montrer (None : tous). `assets` sert à décoder les textures ; `ready` :
    textures déjà prêtes {clé: (largeur, hauteur, RGBA)} (peau composée d'un personnage…)."""
    verts = model.vertices[skin.vertex_map] if len(skin.vertex_map) else model.vertices
    scene = Scene(positions=np.ascontiguousarray(verts["pos"], np.float32),
                  normals=np.ascontiguousarray(verts["normal"], np.float32),
                  uvs=np.ascontiguousarray(verts["uv"], np.float32),
                  bone_ids=np.ascontiguousarray(verts["bones"]), bone_weights=np.ascontiguousarray(verts["weights"]),
                  caption=caption)
    ready = ready or {}
    used = []
    for order, batch in enumerate(skin.batches):
        if batch["section"] >= len(skin.sections):
            continue
        section = skin.sections[batch["section"]]
        if shown is not None and section["id"] not in shown:
            continue
        start, count = section["istart"], section["icount"]
        indices = skin.indices[start:start + count]
        file_id = None
        if batch["texture"] < len(model.texture_lookup):
            index = model.texture_lookup[batch["texture"]]
            if index < len(model.textures):
                tex = model.textures[index]
                file_id = tex["file"] if tex["type"] == 0 else textures.get(tex["type"])
        flags, blend = model.materials[batch["material"]] if batch["material"] < len(model.materials) else (0, 0)
        uv_set = 0
        if batch["uv"] < len(model.uv_lookup):
            uv_set = 1 if model.uv_lookup[batch["uv"]] == 1 else 0
        scene.parts.append(Part(indices, file_id, blend, uv_set, bool(flags & 0x4), section["id"],
                                order + 1000 * batch["layer"]))
        used.append(indices)
        if file_id and file_id not in scene.textures:
            if file_id in ready:
                scene.textures[file_id] = ready[file_id]
            elif assets is not None and isinstance(file_id, int):
                decoded = assets.texture(file_id)
                if decoded:
                    scene.textures[file_id] = decoded
    scene.bounds = bounds_of(scene.positions, used) or tuple(model.bounds)
    return scene


def bounds_of(positions, index_lists):
    if not index_lists:
        return None
    idx = np.unique(np.concatenate(index_lists))
    if not len(idx):
        return None
    pts = positions[idx]
    return tuple(float(v) for v in (*pts.min(0), *pts.max(0)))


class CreatureError(Exception):
    pass


def display_scene(assets, display_id, caption=""):
    """Scène d'un affichage de créature (monture, mascotte, PNJ)."""
    info = assets.table("CreatureDisplayInfo").row(int(display_id))
    if info is None:
        raise CreatureError(f"affichage {display_id} absent de cette version")
    model_data = assets.table("CreatureModelData").row(info["ModelID"])
    if model_data is None or not model_data.get("FileDataID"):
        raise CreatureError(f"modèle {info['ModelID']} introuvable")
    model = assets.model(model_data["FileDataID"])
    if not model.skin_ids:
        raise CreatureError("modèle sans découpage .skin")
    skin = assets.skin(model.skin_ids[0])
    if not len(model.vertices) or not skin.sections:
        raise CreatureError("modèle invisible dans le jeu (aucun maillage) : rien à afficher en 3D")
    variations = info.get("TextureVariationFileDataID") or []
    textures = {kind: variations[i] for kind, i in CREATURE_TEXTURE_TYPES.items()
                if i < len(variations) and variations[i]}
    chosen = {}
    try:
        for row in assets.rows_by("CreatureDisplayInfoGeosetData", "CreatureDisplayInfoID").get(int(display_id), []):
            chosen[row["GeosetIndex"] + 1] = row["GeosetValue"]
    except Exception:
        pass                                    # table absente de certaines versions : heuristique seule
    shown = geoset_filter([s["id"] for s in skin.sections], chosen)
    scene = build_scene(model, skin, textures, shown, assets, caption)
    scene.model = model
    return scene


def mount_display(assets, mount_id):
    """Premier affichage d'une monture (table MountXDisplay) ou None."""
    for row in assets.table("MountXDisplay").rows():
        if row.get("MountID") == int(mount_id) and row.get("CreatureDisplayInfoID"):
            return row["CreatureDisplayInfoID"]
    return None
