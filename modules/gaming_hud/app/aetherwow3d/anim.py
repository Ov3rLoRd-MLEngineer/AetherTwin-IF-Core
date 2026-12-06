"""
Squelettes et animations des modèles M2 : os (pivot, parent, pistes translation / rotation / échelle), séquences
(repos, marche…), données intégrées au modèle ou rangées dans des fichiers .anim, squelettes partagés (.skel).

`Skeleton.pose(séquence, temps_ms)` rend une matrice 4x4 par os (repère du jeu), envoyée telle quelle au rendu.
Format : documentation publique de la communauté (wowdev.wiki : M2, M2/.anim, M2/.skel).
"""
import bisect
import math
import struct

import numpy as np

from .m2 import chunks

SEQ_EMBEDDED = 0x20          # données de la séquence dans le fichier du squelette (sinon : fichier .anim)
SEQ_ALIAS = 0x40             # la séquence renvoie à une autre (aliasNext)

ANIMATION_NAMES = {0: "Repos", 1: "Mort", 4: "Marche", 5: "Course", 13: "Recul", 26: "Prêt", 37: "Saut",
                   60: "Parole", 64: "Salut", 66: "Révérence", 69: "Danse", 70: "Rire", 97: "Assis",
                   135: "Vol", 143: "Monté", 158: "Vol stationnaire"}


def _arr(buf, off):
    return struct.unpack_from("<II", buf, off)


def _quat(raw):
    """Quaternion compressé (4 x int16) → flottants."""
    q = raw.astype(np.float32)
    q = np.where(raw < 0, (q + 32768) / 32767.0, (q - 32767) / 32767.0)
    return q


def _quat_matrix(q):
    x, y, z, w = q
    n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]], np.float32)


class Track:
    """Piste animée d'un os : clés par séquence, lues à la demande dans la bonne source."""

    def __init__(self, buf, off, kind):
        self.interp, self.gseq = struct.unpack_from("<Hh", buf, off)
        self.times = _arr(buf, off + 4)
        self.values = _arr(buf, off + 12)
        self.buf, self.kind = buf, kind
        self._cache = {}

    def keys(self, seq, source):
        """(temps, valeurs) de la séquence `seq` ; `source` : octets où pointent les tableaux intérieurs."""
        if seq in self._cache:
            return self._cache[seq]
        out = None
        if seq < self.times[0] and seq < self.values[0] and source is not None:
            tn, to = _arr(self.buf, self.times[1] + seq * 8)
            vn, vo = _arr(self.buf, self.values[1] + seq * 8)
            if tn and vn and to + tn * 4 <= len(source):
                times = np.frombuffer(source, "<u4", tn, to)
                stride = 3 if self.interp >= 2 else 1               # Hermite / Bézier : valeur + 2 tangentes
                if self.kind == "quat":
                    raw = np.frombuffer(source, "<i2", vn * 4, vo).reshape(vn, 4)
                    vals = _quat(raw)
                elif self.kind == "alpha":                          # opacité « fixed16 » (0..32767)
                    vals = np.frombuffer(source, "<i2", vn, vo).astype(np.float32).reshape(vn, 1) / 32767.0
                else:
                    vals = np.frombuffer(source, "<f4", vn * 3, vo).reshape(vn, 3)
                if stride == 3 and len(vals) >= 3 * len(times):
                    vals = vals[::3]
                n = min(len(times), len(vals))
                out = (times[:n].tolist(), vals[:n])
        self._cache[seq] = out
        return out

    def at(self, seq, t, source, default):
        found = self.keys(seq, source)
        if not found or not found[0]:
            return default
        times, vals = found
        if len(times) == 1 or t <= times[0]:
            return vals[0]
        if t >= times[-1]:
            return vals[-1]
        i = bisect.bisect_right(times, t) - 1
        if self.interp == 0:
            return vals[i]
        t0, t1 = times[i], times[i + 1]
        f = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
        a, b = vals[i], vals[i + 1]
        if self.kind == "quat" and float(np.dot(a, b)) < 0:
            b = -b
        return a + (b - a) * f


class Bone:
    def __init__(self, buf, off):
        self.key_id, self.flags, self.parent, self.submesh = struct.unpack_from("<iIhH", buf, off)
        self.translation = Track(buf, off + 16, "vec")
        self.rotation = Track(buf, off + 36, "quat")
        self.scale = Track(buf, off + 56, "vec")
        self.pivot = np.array(struct.unpack_from("<3f", buf, off + 76), np.float32)


class Sequence:
    def __init__(self, buf, off, index):
        (self.id, self.variation, self.duration, self.speed, self.flags, _freq, _pad, _r0, _r1, _bi,
         _bo) = struct.unpack_from("<HHIfIhHIIHH", buf, off)
        self.next_variation, self.alias = struct.unpack_from("<hH", buf, off + 60)
        self.index = index

    @property
    def name(self):
        base = ANIMATION_NAMES.get(self.id, f"Animation {self.id}")
        return base if not self.variation else f"{base} ({self.variation + 1})"


def _bones(buf, at):
    n, off = _arr(buf, at)
    return [Bone(buf, off + k * 88) for k in range(n)]


def _sequences(buf, at):
    n, off = _arr(buf, at)
    return [Sequence(buf, off + k * 64, k) for k in range(n)]


def _loops(buf, at):
    n, off = _arr(buf, at)
    return list(struct.unpack_from("<%dI" % n, buf, off)) if n else []


def _afid(raw):
    out = {}
    for k in range(len(raw) // 8):
        anim, sub, fid = struct.unpack_from("<HHI", raw, k * 8)
        if fid:
            out[(anim, sub)] = fid
    return out


class Skeleton:
    """Os et séquences d'un modèle (dans le M2 lui-même ou dans un .skel partagé)."""

    def __init__(self, assets, model):
        self.assets = assets
        self.anim_files = dict(model.anim_files)
        self.attachments = dict(model.attachments)               # id → (os, position)
        self.uses_skel = bool(model.skeleton_id)
        if self.uses_skel:
            self._from_skel(model.skeleton_id)
        else:
            md = model.md
            self.buf = md
            self.bones = _bones(md, 0x2C)
            self.sequences = _sequences(md, 0x1C)
            self.global_loops = _loops(md, 0x14)
        self._anim_cache = {}
        self._order = self._topological()

    def _from_skel(self, fid, depth=0):
        ch = chunks(self.assets.file(fid))
        parent = struct.unpack_from("<I", ch["SKPD"], 8)[0] if len(ch.get("SKPD", b"")) >= 12 else 0
        own_afid = _afid(ch.get("AFID", b""))
        if parent and depth < 4:
            self._from_skel(parent, depth + 1)                    # le parent d'abord, l'enfant précise ensuite
        for key, value in own_afid.items():
            self.anim_files[key] = value
        if "SKA1" in ch:                                          # points d'attache (armes, casque…)
            n, off = _arr(ch["SKA1"], 0)
            for k in range(n):
                aid, bone = struct.unpack_from("<IH", ch["SKA1"], off + k * 40)
                self.attachments[aid] = (bone, struct.unpack_from("<3f", ch["SKA1"], off + k * 40 + 8))
        if "SKB1" in ch:
            self.buf = ch["SKB1"]
            self.bones = _bones(ch["SKB1"], 0)
        if "SKS1" in ch:
            self.seq_buf = ch["SKS1"]
            self.global_loops = _loops(ch["SKS1"], 0)
            self.sequences = _sequences(ch["SKS1"], 8)
        for name in ("bones", "sequences", "global_loops"):
            if not hasattr(self, name):
                setattr(self, name, [])

    def _topological(self):
        order, seen = [], set()

        def visit(i, depth=0):
            if i in seen or depth > 256:
                return
            parent = self.bones[i].parent
            if 0 <= parent < len(self.bones) and parent != i:
                visit(parent, depth + 1)
            seen.add(i)
            order.append(i)

        for i in range(len(self.bones)):
            visit(i)
        return order

    # ------------------------------------------------------------------------------------------ séquences
    def find(self, anim_id=0, variation=0):
        """Index de la séquence `anim_id` (repos par défaut) ou None."""
        best = None
        for seq in self.sequences:
            if seq.id == anim_id:
                if seq.variation == variation:
                    return seq.index
                best = seq.index if best is None else best
        return best

    def available(self):
        """[(index, nom)] des séquences jouables (une par animation, sans les alias)."""
        out, seen = [], set()
        for seq in self.sequences:                  # un alias (souvent le repos) reste jouable : `pose` le suit
            if seq.id in seen:
                continue
            seen.add(seq.id)
            out.append((seq.index, seq.name))
        return out

    def _resolve(self, index):
        for _ in range(8):
            seq = self.sequences[index]
            if seq.flags & SEQ_ALIAS and seq.alias < len(self.sequences) and seq.alias != index:
                index = seq.alias
            else:
                break
        return index

    def _source(self, index):
        """Octets où lire les clés de la séquence (fichier du squelette ou .anim), ou None."""
        if index in self._anim_cache:
            return self._anim_cache[index]
        seq = self.sequences[index]
        source = None
        if seq.flags & SEQ_EMBEDDED:
            source = self.buf
        else:
            fid = self.anim_files.get((seq.id, seq.variation))
            if fid:
                try:
                    raw = self.assets.file(fid)
                    if raw[:4] in (b"AFM2", b"AFSA", b"AFSB"):
                        ch = chunks(raw)
                        source = ch.get("AFSB" if self.uses_skel else "AFM2")
                        if source is None:
                            source = ch.get("AFM2")
                    else:
                        source = raw
                except Exception:
                    source = None
            elif not self.anim_files:
                source = self.buf
        self._anim_cache[index] = source
        return source

    # ------------------------------------------------------------------------------------------ pose
    def pose(self, index, time_ms, global_ms=None):
        """Matrices (n, 4, 4) des os pour la séquence `index` au temps `time_ms` (bouclé sur sa durée)."""
        n = len(self.bones)
        out = np.tile(np.eye(4, dtype=np.float32), (max(n, 1), 1, 1))
        if not n or index is None or not self.sequences:
            return out
        index = self._resolve(index)
        seq = self.sequences[index]
        t = time_ms % seq.duration if seq.duration else 0
        source = self._source(index)
        g = time_ms if global_ms is None else global_ms
        zero, one = np.zeros(3, np.float32), np.ones(3, np.float32)
        ident = np.array([0, 0, 0, 1], np.float32)
        for i in self._order:
            bone = self.bones[i]
            values = []
            for track, default in ((bone.translation, zero), (bone.rotation, ident), (bone.scale, one)):
                if track.gseq >= 0:
                    loop = self.global_loops[track.gseq] if track.gseq < len(self.global_loops) else 0
                    values.append(track.at(0, g % loop if loop else 0, self.buf, default))
                else:
                    values.append(track.at(index, t, source, default))
            trans, rot, scale = values
            local = np.eye(4, dtype=np.float32)
            local[:3, :3] = _quat_matrix(rot) * scale[None, :]
            p = bone.pivot
            local[:3, 3] = p + trans - local[:3, :3] @ p
            parent = bone.parent
            out[i] = out[parent] @ local if 0 <= parent < n and parent != i else local
        return out
