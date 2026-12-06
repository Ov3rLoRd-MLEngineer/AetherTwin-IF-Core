"""
Icônes lues dans les fichiers du jeu installé (stockage CASC de `World of Warcraft/Data`), en lecture seule.

Le jeu donne aux addons le numéro de fichier d'une icône (FileDataID, ex. 136096) ; Wowhead ne sait pas toujours
le traduire. Ici on va à la source : configuration de la version (.build.info), fichier « root » (numéro → clé de
contenu), fichier « encoding » (clé de contenu → clé d'encodage), index locaux (`Data/data/*.idx`), puis l'archive
`data.NNN` et son format BLTE. L'image (BLP) est convertie en PNG par Pillow et gardée en cache.

Rien n'est téléchargé, rien n'est écrit dans le dossier du jeu. Les images restent sur le PC (usage personnel) :
elles ne sont jamais copiées dans le dépôt.
Format : documentation publique de la communauté (wowdev.wiki : CASC, TACT, BLTE, Root, Encoding).
"""
import bisect
import glob
import io
import os
import struct
import threading
import zlib
from array import array

PRODUCTS = {"_retail_": "wow", "_forever_": "wowf", "_classic_": "wow_classic", "_classic_era_": "wow_classic_era",
            "_anniversary_": "wow_anniversary"}


class CascError(Exception):
    pass


def _blte(raw, encrypted_as_zeros=False):
    """Décode un bloc BLTE (morceaux bruts « N », zlib « Z », imbriqués « F »). Un morceau chiffré « E » (contenu
    pas encore sorti, clé inconnue) lève CascError, ou devient des zéros de la bonne taille si on le demande (tables
    DB2 : leurs sections chiffrées sont alors ignorées, comme le fait le jeu sans la clé)."""
    if raw[:4] != b"BLTE":
        raise CascError("pas un bloc BLTE")
    header = int.from_bytes(raw[4:8], "big")
    if header == 0:
        sizes, plain_sizes, pos = [len(raw) - 8], [None], 8
    else:
        count = int.from_bytes(raw[9:12], "big")
        sizes = [int.from_bytes(raw[12 + i * 24:16 + i * 24], "big") for i in range(count)]
        plain_sizes = [int.from_bytes(raw[16 + i * 24:20 + i * 24], "big") for i in range(count)]
        pos = header
    out = bytearray()
    for size, plain in zip(sizes, plain_sizes):
        chunk = raw[pos:pos + size]
        pos += size
        mode = chunk[:1]
        if mode == b"N":
            out += chunk[1:]
        elif mode == b"Z":
            out += zlib.decompress(chunk[1:])
        elif mode == b"F":
            out += _blte(chunk[1:], encrypted_as_zeros)
        elif mode == b"E":
            if not (encrypted_as_zeros and plain):
                raise CascError("morceau chiffré")
            out += bytes(plain)
        else:
            raise CascError(f"compression {mode!r} non gérée")
    return bytes(out)


def _config(path):
    out = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                out[key.strip()] = value.split()
    return out


class LocalCasc:
    """Lecture d'une version du jeu installé. `get(file_data_id)` rend les octets du fichier (ou lève CascError)."""

    def __init__(self, wow_root, product="wow"):
        self.root_dir = wow_root
        self.data_dir = os.path.join(wow_root, "Data", "data")
        self.product = product
        self._lock = threading.Lock()
        self._ready = False

    # ------------------------------------------------------------------ ouverture (une fois, quelques secondes)
    def _open(self):
        if self._ready:
            return
        build_key = self._build_key()
        self._opened_as = self._signature()
        cfg = _config(self._config_path(build_key))
        self._load_indices()
        enc_ekey = bytes.fromhex(cfg["encoding"][1])
        self._load_encoding(self._read_ekey(enc_ekey))
        root_ekey = self._ekey_for(bytes.fromhex(cfg["root"][0]))
        self._load_root(self._read_ekey(root_ekey))
        self._ready = True

    def _signature(self):
        """Empreinte de l'installation : change quand le jeu se met à jour (nouveau build, nouveaux index)."""
        try:
            names = sorted(glob.glob(os.path.join(self.data_dir, "*.idx")))
            return (self._build_key(), tuple((n, os.path.getmtime(n)) for n in names))
        except (OSError, CascError):
            return None

    def _reopen_if_updated(self):
        """Après une mise à jour du jeu, l'index gardé en mémoire ne correspond plus aux fichiers : on relit."""
        if self._ready and self._signature() != getattr(self, "_opened_as", None):
            self._ready = False
            self._open()
            return True
        return False

    def _build_key(self):
        path = os.path.join(self.root_dir, ".build.info")
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [line.rstrip("\r\n") for line in f if line.strip()]
        header = [h.split("!")[0] for h in lines[0].split("|")]
        for line in lines[1:]:
            row = dict(zip(header, line.split("|")))
            if row.get("Product") == self.product:
                return row["Build Key"]
        raise CascError(f"version {self.product} absente de .build.info")

    def _config_path(self, key):
        return os.path.join(self.root_dir, "Data", "config", key[:2], key[2:4], key)

    def _load_indices(self):
        latest = {}
        for path in glob.glob(os.path.join(self.data_dir, "*.idx")):
            name = os.path.basename(path)
            bucket, version = name[:2], int(name[2:10], 16)
            if version >= latest.get(bucket, (-1, ""))[0]:
                latest[bucket] = (version, path)
        self.index = {}
        for _version, path in latest.values():
            with open(path, "rb") as f:
                data = f.read()
            header_size = struct.unpack_from("<I", data, 0)[0]
            _ver, _bucket, _extra, size_len, offs_len, key_len, offset_bits = struct.unpack_from("<HBBBBBB", data, 8)
            pos = (8 + header_size + 0x0F) & ~0x0F
            entries = struct.unpack_from("<I", data, pos)[0]
            pos += 8
            step = key_len + offs_len + size_len
            mask = (1 << offset_bits) - 1
            for i in range(pos, pos + entries - entries % step, step):
                key = data[i:i + key_len]
                if key in self.index:
                    continue
                packed = int.from_bytes(data[i + key_len:i + key_len + offs_len], "big")
                size = int.from_bytes(data[i + key_len + offs_len:i + step], "little")
                self.index[key] = (packed >> offset_bits, packed & mask, size)

    def _read_ekey(self, ekey, encrypted_as_zeros=False):
        where = self.index.get(ekey[:9])
        if not where:
            raise CascError("fichier absent du disque (pas encore téléchargé par le jeu ?)")
        archive, offset, size = where
        with open(os.path.join(self.data_dir, f"data.{archive:03d}"), "rb") as f:
            f.seek(offset)
            raw = f.read(size)
        return _blte(raw[30:], encrypted_as_zeros)

    def _load_encoding(self, data):
        if data[:2] != b"EN":
            raise CascError("fichier encoding illisible")
        ckey_len, ekey_len = data[3], data[4]
        page_kb = int.from_bytes(data[5:7], "big")
        pages = int.from_bytes(data[9:13], "big")
        espec = int.from_bytes(data[18:22], "big")
        pos = 22 + espec
        self._enc_first = [data[pos + i * (ckey_len + 16):pos + i * (ckey_len + 16) + ckey_len] for i in range(pages)]
        self._enc_pages = pos + pages * (ckey_len + 16)
        self._enc, self._enc_page, self._enc_keys = data, page_kb * 1024, (ckey_len, ekey_len)

    def _ekey_for(self, ckey):
        page = bisect.bisect_right(self._enc_first, ckey) - 1
        if page < 0:
            raise CascError("clé de contenu inconnue")
        ckey_len, ekey_len = self._enc_keys
        start = self._enc_pages + page * self._enc_page
        data, i, end = self._enc, start, start + self._enc_page
        while i < end:
            count = data[i]
            if count == 0:
                break
            key = data[i + 6:i + 6 + ckey_len]
            if key == ckey:
                return data[i + 6 + ckey_len:i + 6 + ckey_len + ekey_len]
            i += 6 + ckey_len + count * ekey_len
        raise CascError("clé de contenu absente de l'encodage")

    def _load_root(self, data):
        """Numéros de fichier → clé de contenu (format « MFST » des clients récents, Classic compris)."""
        self._blocks = []                              # (numéros triés, clés à la suite)
        if data[:4] != b"TSFM":
            raise CascError("format de root non géré")
        a, b, c = struct.unpack_from("<III", data, 4)
        if a in (0x18, 0x14) and b in (1, 2):
            header, version, total, named = a, b, c, struct.unpack_from("<I", data, 16)[0]
        else:
            header, version, total, named = 12, 0, a, b
        unnamed_ok = total != named
        pos = header
        while pos + 12 <= len(data):
            count = struct.unpack_from("<I", data, pos)[0]
            if version == 2:
                locale, f1, f2 = struct.unpack_from("<III", data, pos + 4)
                flags = f1 | f2 | (data[pos + 16] << 17)
                pos += 17
            else:
                flags, locale = struct.unpack_from("<II", data, pos + 4)
                pos += 12
            deltas = array("i")
            deltas.frombytes(data[pos:pos + 4 * count])
            pos += 4 * count
            keys = data[pos:pos + 16 * count]
            pos += 16 * count
            if not (unnamed_ok and flags & 0x10000000):
                pos += 8 * count
            if count == 0 or flags & 0x80:              # 0x80 : version « violence réduite », ignorée
                continue
            ids, fid = array("l"), -1
            for d in deltas:
                fid += 1 + d
                ids.append(fid)
            self._blocks.append((ids, keys))

    def _ckeys_for(self, file_id):
        """Clés de contenu d'un numéro : une par variante (langues…), dans l'ordre du fichier root."""
        out = []
        for ids, keys in self._blocks:
            i = bisect.bisect_left(ids, file_id)
            if i < len(ids) and ids[i] == file_id:
                key = keys[i * 16:i * 16 + 16]
                if key not in out:
                    out.append(key)
        return out

    def _ckey_for(self, file_id):
        keys = self._ckeys_for(file_id)
        if not keys:
            raise CascError(f"fichier {file_id} absent de cette version")
        return keys[0]

    # ------------------------------------------------------------------ usage
    def get(self, file_id, encrypted_as_zeros=False):
        """Octets du fichier. Plusieurs variantes (une par langue, ex. tables avec des textes) : la première
        présente sur le disque, c'est-à-dire celle de la langue installée."""
        with self._lock:
            self._open()
            try:
                return self._get(int(file_id), encrypted_as_zeros)
            except CascError:
                if not self._reopen_if_updated():
                    raise
                return self._get(int(file_id), encrypted_as_zeros)

    def _get(self, file_id, encrypted_as_zeros):
        keys = self._ckeys_for(file_id)
        if not keys:
            raise CascError(f"fichier {file_id} absent de cette version")
        error = None
        for key in keys:
            try:
                return self._read_ekey(self._ekey_for(key), encrypted_as_zeros)
            except (CascError, OSError) as exc:
                error = CascError(str(exc)) if isinstance(exc, OSError) else exc
        raise error

    def has(self, file_id):
        """Le fichier existe-t-il dans cette version (sans le lire) ?"""
        with self._lock:
            self._open()
            try:
                self._ckey_for(int(file_id))
                return True
            except CascError:
                return False


def blp_to_png(data):
    from PIL import Image
    image = Image.open(io.BytesIO(data))
    out = io.BytesIO()
    image.convert("RGBA").save(out, "PNG")
    return out.getvalue()


class GameIcons:
    """Icônes du jeu par numéro de fichier, en PNG, avec un cache sur disque. Plusieurs versions installées :
    on essaie celle du personnage, puis les autres (les icônes sont presque toutes communes)."""

    def __init__(self, wow_root, cache_dir):
        self.wow_root, self.cache_dir = wow_root, cache_dir
        self._cascs = {}
        self.last_error = ""

    def _casc(self, product):
        if product not in self._cascs:
            self._cascs[product] = LocalCasc(self.wow_root, product)
        return self._cascs[product]

    def png_path(self, file_id, version_folder=""):
        """Chemin du PNG de l'icône `file_id` (extrait au premier appel), ou None si introuvable."""
        try:
            file_id = int(file_id)
        except (TypeError, ValueError):
            return None
        path = os.path.join(self.cache_dir, f"{file_id}.png")
        if os.path.isfile(path):
            return path
        order = [PRODUCTS.get(version_folder, "")] + [p for p in ("wow", "wowf", "wow_classic", "wow_anniversary",
                                                                  "wow_classic_era")]
        for product in dict.fromkeys(p for p in order if p):
            try:
                png = blp_to_png(self._casc(product).get(file_id))
            except Exception as exc:                   # version absente, fichier absent, image illisible
                self.last_error = f"{product} : {exc}"
                continue
            from atomic_io import write_atomic
            write_atomic(path, png)
            return path
        return None
