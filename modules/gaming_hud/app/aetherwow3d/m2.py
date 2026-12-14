"""
Modèles du jeu (M2, version « chunked » MD21 des clients récents, Classic compris) et leurs découpages (.skin).

Ce qui est lu : sommets (position, normale, coordonnées de texture, os et poids), textures (fixes ou à remplacer
selon l'apparence), matériaux (mélange), sous-maillages (« geosets ») et lots de dessin, os et animations (voir
anim.py). Format : documentation publique de la communauté (wowdev.wiki, M2 / M2/.skin).
"""

import struct

import numpy as np

VERTEX = np.dtype([("pos", "<f4", 3), ("weights", "u1", 4), ("bones", "u1", 4), ("normal", "<f4", 3), ("uv", "<f4", 4)])


class M2Error(Exception):
    pass


def chunks(data):
    """{« MD21 » : octets, « SFID » : ...} (fichiers « chunked » ; un ancien MD20 nu devient {« MD21 » : data})."""
    if data[:4] == b"MD20":
        return {"MD21": data}
    out, pos = {}, 0
    while pos + 8 <= len(data):
        tag = data[pos : pos + 4].decode("latin-1")
        size = struct.unpack_from("<I", data, pos + 4)[0]
        out.setdefault(tag, data[pos + 8 : pos + 8 + size])
        pos += 8 + size
    return out


def _array(md, off):
    return struct.unpack_from("<II", md, off)


class Model:
    """Modèle M2 lu (sans les .skin)."""

    def __init__(self, data):
        ch = chunks(data)
        md = ch.get("MD21")
        if not md or md[:4] != b"MD20":
            raise M2Error("pas un modèle M2")
        self.md = md
        self.version = struct.unpack_from("<I", md, 4)[0]
        self.skin_ids = list(struct.unpack_from("<%dI" % (len(ch.get("SFID", b"")) // 4), ch.get("SFID", b"")))
        self.texture_ids = list(struct.unpack_from("<%dI" % (len(ch.get("TXID", b"")) // 4), ch.get("TXID", b"")))
        afid = ch.get("AFID", b"")
        self.anim_files = {}
        for k in range(len(afid) // 8):
            anim, sub, fid = struct.unpack_from("<HHI", afid, k * 8)
            if fid:
                self.anim_files[(anim, sub)] = fid
        bfid = ch.get("BFID", b"")
        self.bone_files = list(struct.unpack_from("<%dI" % (len(bfid) // 4), bfid))
        self.skeleton_id = struct.unpack_from("<I", ch["SKID"])[0] if len(ch.get("SKID", b"")) >= 4 else 0
        self.num_skins = struct.unpack_from("<I", md, 0x44)[0]

        n, off = _array(md, 0x3C)
        self.vertices = np.frombuffer(md, VERTEX, n, off).copy() if n else np.zeros(0, VERTEX)
        self.textures = []
        n, off = _array(md, 0x50)
        for k in range(n):
            kind, flags = struct.unpack_from("<II", md, off + k * 16)
            self.textures.append(
                {"type": kind, "flags": flags, "file": self.texture_ids[k] if k < len(self.texture_ids) else 0}
            )
        self.materials = [
            struct.unpack_from("<HH", md, _array(md, 0x70)[1] + k * 4) for k in range(_array(md, 0x70)[0])
        ]
        self.texture_lookup = self._u16(0x80)
        self.uv_lookup = self._u16(0x88)
        self.transparency_lookup = self._u16(0x90)
        self.bone_lookup = self._u16(0x78)
        self.key_bones = self._u16(0x34)
        self.bounds = struct.unpack_from("<6f", md, 0xA0)
        self.radius = struct.unpack_from("<f", md, 0xB8)[0]
        n, off = _array(md, 0xF0)
        self.attachments = {}
        for k in range(n):  # M2Attachment : id, os, position (40 octets)
            aid, bone = struct.unpack_from("<IH", md, off + k * 40)
            self.attachments[aid] = (bone, struct.unpack_from("<3f", md, off + k * 40 + 8))

    def _u16(self, at):
        n, off = _array(self.md, at)
        return list(struct.unpack_from("<%dH" % n, self.md, off)) if n else []


class Skin:
    """Découpage .skin : indices, sous-maillages (id de geoset) et lots (matériau, texture)."""

    def __init__(self, data):
        if data[:4] != b"SKIN":
            raise M2Error("pas un fichier .skin")
        n, off = struct.unpack_from("<II", data, 4)
        self.vertex_map = np.frombuffer(data, "<u2", n, off).astype(np.uint32)
        n, off = struct.unpack_from("<II", data, 12)
        self.indices = np.frombuffer(data, "<u2", n, off).astype(np.uint32)
        n, off = struct.unpack_from("<II", data, 28)
        self.sections = []
        for k in range(n):
            sid, level, vstart, vcount, istart, icount = struct.unpack_from("<6H", data, off + k * 48)
            self.sections.append(
                {"id": sid, "vstart": vstart, "vcount": vcount, "istart": istart + (level << 16), "icount": icount}
            )
        n, off = struct.unpack_from("<II", data, 36)
        self.batches = []
        for k in range(n):
            (
                flags,
                _prio,
                shader,
                section,
                _geoset,
                color,
                material,
                layer,
                tex_count,
                tex_combo,
                uv_combo,
                weight,
                transform,
            ) = struct.unpack_from("<BbHHHHHHHHHHH", data, off + k * 24)
            self.batches.append(
                {
                    "section": section,
                    "material": material,
                    "layer": layer,
                    "texture": tex_combo,
                    "tex_count": tex_count,
                    "uv": uv_combo,
                    "shader": shader,
                    "color": color,
                    "flags": flags,
                    "transform": transform,
                    "weight": weight,
                }
            )
