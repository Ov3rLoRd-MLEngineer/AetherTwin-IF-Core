"""
Tables du jeu (fichiers DB2, format WDC5 / WDC4) lues dans l'installation, avec les définitions publiques de la
communauté (WoWDBDefs, fichiers .dbd) pour nommer les colonnes selon la version (« LAYOUT » du fichier).

Lecture à la demande : l'index (numéro de ligne → emplacement) est construit à l'ouverture, une ligne n'est décodée
que quand on la demande. Sections chiffrées (contenu pas encore sorti) : ignorées. Tables « éparses » : non gérées
(aucune des tables utiles au moteur 3D ne l'est).
"""
import os
import re
import struct

COLUMN = re.compile(r"^(?:\$([^$]*)\$)?([A-Za-z0-9_]+)(?:<(u?)(\d+)>)?(?:\[(\d+)\])?")


class DB2Error(Exception):
    pass


# ---------------------------------------------------------------------------------------------- définitions
class Definition:
    """Fichier .dbd : types des colonnes et, pour chaque LAYOUT, la liste ordonnée des colonnes."""

    def __init__(self, text):
        self.types, self.layouts = {}, {}
        blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
        for block in blocks:
            lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
            if not lines:
                continue
            if lines[0] == "COLUMNS":
                for ln in lines[1:]:
                    kind, _, name = ln.partition(" ")
                    self.types[name.rstrip("?").strip()] = kind.split("<")[0]
                continue
            layouts, columns = [], []
            for ln in lines:
                if ln.startswith("LAYOUT"):
                    layouts += [h.strip().upper() for h in ln[6:].split(",") if h.strip()]
                elif ln.startswith(("BUILD", "COMMENT")):
                    continue
                else:
                    m = COLUMN.match(ln)
                    if m:
                        notes = set((m.group(1) or "").split(","))
                        columns.append({"name": m.group(2), "id": "id" in notes, "inline": "noninline" not in notes,
                                        "relation": "relation" in notes, "unsigned": m.group(3) == "u",
                                        "bits": int(m.group(4) or 32), "array": int(m.group(5) or 1)})
            for h in layouts:
                self.layouts.setdefault(h, columns)

    def columns(self, layout_hash):
        cols = self.layouts.get("%08X" % layout_hash)
        if cols is None:
            raise DB2Error("version de table inconnue des définitions (LAYOUT %08X)" % layout_hash)
        return cols


# ---------------------------------------------------------------------------------------------- lecture
class Table:
    """Table DB2. `row(id)` → dict nom de colonne → valeur (liste pour les tableaux) ; `ids()` ; `rows()`."""

    def __init__(self, data, definition):
        self.data = data
        magic = data[:4]
        if magic == b"WDC5":
            off = 4 + 4 + 128
        elif magic == b"WDC4":
            off = 4
        else:
            raise DB2Error(f"format {magic!r} non géré")
        (self.record_count, self.field_count, self.record_size, _strings, _th, self.layout, _min, _max,
         _locale) = struct.unpack_from("<9I", data, off)
        off += 36
        self.flags, self.id_index = struct.unpack_from("<HH", data, off)
        off += 4
        (_total, _bitpacked, _lookup, storage_size, common_size, pallet_size,
         section_count) = struct.unpack_from("<7I", data, off)
        off += 28
        if self.flags & 1:
            raise DB2Error("table éparse non gérée")
        self.sections = []
        for _ in range(section_count):
            s = struct.unpack_from("<QIIIIIIII", data, off)
            off += 40
            self.sections.append({"key": s[0], "offset": s[1], "records": s[2], "strings": s[3],
                                  "ids": s[5], "relations": s[6], "offset_map": s[7], "copies": s[8]})
        off += 4 * self.field_count                                     # structure des champs (redite)
        self.storage = []
        for _ in range(storage_size // 24):
            self.storage.append(struct.unpack_from("<HHIIIII", data, off))
            off += 24
        pallet_start, common_start = off, off + pallet_size
        self.pallet_at, self.common = {}, {}
        p, c = pallet_start, common_start
        for i, (_o, _s, extra, kind, _v1, _v2, _v3) in enumerate(self.storage):
            if kind in (3, 4):
                self.pallet_at[i] = p
                p += extra
            elif kind == 2:
                values = {}
                for k in range(extra // 8):
                    rid, val = struct.unpack_from("<II", data, c + k * 8)
                    values[rid] = val
                self.common[i] = values
                c += extra
        self.columns = [col for col in definition.columns(self.layout) if col["inline"]]
        self.all_columns = definition.columns(self.layout)
        self.types = definition.types
        if len(self.columns) != self.field_count:
            raise DB2Error("définition et table ne concordent pas (%d colonnes / %d champs)"
                           % (len(self.columns), self.field_count))
        self._index = {}
        self._relations = {}
        for sec in self.sections:
            self._index_section(sec)

    def _index_section(self, sec):
        data, start, count = self.data, sec["offset"], sec["records"]
        if count == 0:
            return
        block = data[start:start + count * self.record_size]
        if sec["key"] and not any(block[:4096]):                       # section chiffrée, remplie de zéros
            return
        pos = start + count * self.record_size + sec["strings"]
        ids = list(struct.unpack_from("<%dI" % (sec["ids"] // 4), data, pos)) if sec["ids"] else None
        pos += sec["ids"]
        copies = [struct.unpack_from("<II", data, pos + k * 8) for k in range(sec["copies"])]
        pos += sec["copies"] * 8
        pos += sec["offset_map"] * 6
        relation = {}
        if sec["relations"]:
            n = struct.unpack_from("<I", data, pos)[0]
            for k in range(n):
                foreign, index = struct.unpack_from("<II", data, pos + 12 + k * 8)
                relation[index] = foreign
        for i in range(count):
            at = start + i * self.record_size
            rid = ids[i] if ids else self._field(at, self.id_index, None)
            if isinstance(rid, list):
                rid = rid[0]
            self._index[rid] = (at, relation.get(i))
        for new, old in copies:
            if old in self._index:
                self._index[new] = self._index[old]

    def _bits(self, at, bit_offset, bit_size):
        first = at + bit_offset // 8
        last = at + (bit_offset + bit_size + 7) // 8
        value = int.from_bytes(self.data[first:last], "little") >> (bit_offset % 8)
        return value & ((1 << bit_size) - 1)

    def _field(self, at, i, rid, column=None):
        bit_off, bit_size, _extra, kind, v1, v2, v3 = self.storage[i]
        if kind == 0:
            elem = column["bits"] if column else 32
            n = max(1, bit_size // elem)
            out = [self._bits(at, bit_off + k * elem, elem) for k in range(n)]
        elif kind in (1, 5):
            raw = self._bits(at, bit_off, bit_size)
            if kind == 5 and raw >> (bit_size - 1):
                raw -= 1 << bit_size
            out = [raw]
        elif kind == 2:
            out = [self.common[i].get(rid, v1)]
        elif kind == 3:
            index = self._bits(at, bit_off, bit_size)
            out = [struct.unpack_from("<I", self.data, self.pallet_at[i] + index * 4)[0]]
        elif kind == 4:
            index = self._bits(at, bit_off, bit_size)
            base = self.pallet_at[i] + index * 4 * v3
            out = list(struct.unpack_from("<%dI" % v3, self.data, base))
        else:
            raise DB2Error(f"compression {kind} non gérée")
        return out

    def _convert(self, values, column, at, i):
        kind = self.types.get(column["name"], "int")
        if kind == "float":
            return [struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0] for v in values]
        if kind in ("string", "locstring"):
            field_at = at + self.storage[i][0] // 8
            out = []
            for k, v in enumerate(values):
                p = field_at + k * 4 + v
                end = self.data.find(b"\0", p)
                out.append(self.data[p:end].decode("utf-8", "replace") if 0 <= p < len(self.data) else "")
            return out
        bits = column["bits"]
        if not column["unsigned"] and bits < 64:
            values = [v - (1 << bits) if v >> (bits - 1) & 1 else v for v in values]
        return values

    # -------------------------------------------------------------------------------------- usage
    def ids(self):
        return list(self._index)

    def __contains__(self, rid):
        return rid in self._index

    def __len__(self):
        return len(self._index)

    def row(self, rid):
        found = self._index.get(rid)
        if found is None:
            return None
        at, relation = found
        out = {}
        for i, column in enumerate(self.columns):
            values = self._convert(self._field(at, i, rid, column), column, at, i)
            out[column["name"]] = values if column["array"] > 1 else values[0]
        for column in self.all_columns:
            if not column["inline"]:
                out[column["name"]] = rid if column["id"] else relation
        return out

    def rows(self):
        for rid in self._index:
            yield self.row(rid)


class Database:
    """Tables d'une version du jeu, par nom (« CreatureDisplayInfo »), ouvertes à la demande et gardées."""

    def __init__(self, casc, dbd_dir, listfile):
        self.casc, self.dbd_dir, self.listfile = casc, dbd_dir, listfile
        self._tables = {}

    def __getitem__(self, name):
        if name not in self._tables:
            fid = self.listfile.id_of(f"dbfilesclient/{name.lower()}.db2")
            if fid is None:
                raise DB2Error(f"table {name} absente du listfile")
            path = os.path.join(self.dbd_dir, f"{name}.dbd")
            with open(path, encoding="utf-8") as f:
                definition = Definition(f.read())
            self._tables[name] = Table(self.casc.get(fid, encrypted_as_zeros=True), definition)
        return self._tables[name]
