"""Scène prête à dessiner : sommets, parties (indices, texture, mélange), textures décodées, squelette éventuel."""
import io
from dataclasses import dataclass, field

import numpy as np

# Modes de mélange des matériaux M2 : 0 opaque, 1 découpe (alpha ≥ 0,5), 2 transparence, 3+ additifs
OPAQUE, ALPHA_KEY, ALPHA = 0, 1, 2


@dataclass
class Part:
    indices: np.ndarray                 # uint32, triangles, dans les sommets de la scène
    texture: object                     # clé de texture (numéro de fichier ou nom), ou None
    blend: int = OPAQUE
    uv_set: int = 0
    two_sided: bool = False
    geoset: int = 0
    order: int = 0                      # ordre de dessin (couches)


@dataclass
class Scene:
    positions: np.ndarray               # (n, 3) float32, repère du jeu (x avant, y gauche, z haut)
    normals: np.ndarray
    uvs: np.ndarray                     # (n, 4) : deux jeux de coordonnées
    bone_ids: np.ndarray                # (n, 4) uint8
    bone_weights: np.ndarray            # (n, 4) uint8
    parts: list = field(default_factory=list)
    textures: dict = field(default_factory=dict)   # clé -> (largeur, hauteur, octets RGBA)
    bounds: tuple = (-1, -1, -1, 1, 1, 1)
    skeleton: object = None             # anim.Skeleton (étape 2), ou None : pose de repos
    caption: str = ""
    attachments: list = field(default_factory=list)  # scènes accrochées (armes, épaulières…) : (scène, os, matrice)

    def merge(self, other):
        """Ajoute la géométrie d'une autre scène (même squelette) : pièces d'équipement, cheveux…"""
        base = len(self.positions)
        self.positions = np.concatenate([self.positions, other.positions])
        self.normals = np.concatenate([self.normals, other.normals])
        self.uvs = np.concatenate([self.uvs, other.uvs])
        self.bone_ids = np.concatenate([self.bone_ids, other.bone_ids])
        self.bone_weights = np.concatenate([self.bone_weights, other.bone_weights])
        for p in other.parts:
            self.parts.append(Part(p.indices + base, p.texture, p.blend, p.uv_set, p.two_sided, p.geoset, p.order))
        self.textures.update(other.textures)
        a, b = self.bounds, other.bounds
        self.bounds = (*(min(a[i], b[i]) for i in range(3)), *(max(a[i], b[i]) for i in range(3, 6)))


def _blp_palette(data):
    """BLP2 en palette (encodage 1) : index 8 bits + alpha 0/1/4/8 bits. Pillow lit mal l'alpha de ce format."""
    import struct
    alpha_depth = data[9]
    width, height = struct.unpack_from("<II", data, 12)
    offset = struct.unpack_from("<I", data, 20)[0]
    palette = np.frombuffer(data, np.uint8, 1024, 148).reshape(256, 4)       # BGRA
    n = width * height
    index = np.frombuffer(data, np.uint8, n, offset)
    rgba = np.empty((n, 4), np.uint8)
    rgba[:, 0], rgba[:, 1], rgba[:, 2] = palette[index, 2], palette[index, 1], palette[index, 0]
    raw = np.frombuffer(data, np.uint8, (n * alpha_depth + 7) // 8, offset + n) if alpha_depth else None
    if alpha_depth == 8:
        rgba[:, 3] = raw[:n]
    elif alpha_depth == 4:
        nib = np.stack([raw & 0x0F, raw >> 4], 1).reshape(-1)[:n]
        rgba[:, 3] = nib * 17
    elif alpha_depth == 1:
        rgba[:, 3] = np.unpackbits(raw, bitorder="little")[:n] * 255
    else:
        rgba[:, 3] = 255
    return width, height, rgba.tobytes()


def decode_texture(data):
    """Image BLP (ou PNG) → (largeur, hauteur, octets RGBA)."""
    from PIL import Image
    if data[:4] == b"BLP2" and data[8] == 1:
        return _blp_palette(data)
    image = Image.open(io.BytesIO(data)).convert("RGBA")
    if data[:4] == b"BLP2" and len(data) > 9 and data[9] == 0:   # en-tête : profondeur alpha 0 → image opaque
        image.putalpha(255)
    return image.width, image.height, image.tobytes()
