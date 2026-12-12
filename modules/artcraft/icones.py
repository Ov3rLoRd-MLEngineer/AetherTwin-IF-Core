"""Icônes officielles des outils externes, prises dans les fichiers déjà installés sur ce PC.

Rien n'est téléchargé : l'icône d'un programme Windows est lue dans ses ressources (format PE : groupe d'icônes
RT_GROUP_ICON → images RT_ICON, réassemblées en fichier .ico), celle d'une interface web dans son favicon, celle
d'une application du Microsoft Store dans les logos de son paquet. Le résultat (PNG 128 px) reste sur ce PC
(`data/artcraft/icons/outils/`) : ces logos appartiennent à leurs auteurs, rien n'est versé au dépôt.

Lecteur PE écrit avec la seule bibliothèque standard (aucune dépendance) : le programme est projeté en mémoire
(seules les pages utiles sont lues, même pour un exécutable de plusieurs centaines de Mo) et tout fichier qui ne
ressemble pas à un exécutable est refusé.
"""
from __future__ import annotations

import io
import mmap
import struct
from pathlib import Path

RT_ICON, RT_GROUP_ICON = 3, 14
SIZE = 128


class PEError(ValueError):
    pass


def _sections(data) -> tuple[int, list[tuple[int, int, int, int]]]:
    """(RVA de la table des ressources, sections [(rva, taille virtuelle, offset fichier, taille brute)])."""
    if data[:2] != b"MZ":
        raise PEError("pas un exécutable Windows")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise PEError("en-tête PE absent")
    count, opt_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dirs = opt + (96 if magic == 0x10B else 112 if magic == 0x20B else -1)
    if dirs < opt:
        raise PEError("en-tête optionnel inconnu")
    res_rva = struct.unpack_from("<I", data, dirs + 2 * 8)[0]      # répertoire n° 2 : ressources
    table = opt + opt_size
    sections = []
    for i in range(count):
        vsize, rva, rsize, roff = struct.unpack_from("<IIII", data, table + i * 40 + 8)
        sections.append((rva, max(vsize, rsize), roff, rsize))
    return res_rva, sections


def _offset(sections, rva: int) -> int:
    for start, size, off, _raw in sections:
        if start <= rva < start + size:
            return rva - start + off
    raise PEError("adresse hors des sections")


def _entries(data, base: int, directory: int) -> list[tuple[int, int, bool]]:
    """Entrées d'un répertoire de ressources : (id, offset relatif, est un sous-répertoire)."""
    named, ids = struct.unpack_from("<HH", data, base + directory + 12)
    out = []
    for i in range(named + ids):
        name, target = struct.unpack_from("<II", data, base + directory + 16 + i * 8)
        out.append((name, target & 0x7FFFFFFF, bool(target & 0x80000000)))
    return out


def _resources(data) -> dict[int, dict[int, bytes]]:
    """{type: {id: données}} pour RT_ICON et RT_GROUP_ICON (première langue de chaque ressource)."""
    res_rva, sections = _sections(data)
    if not res_rva:
        return {}
    base = _offset(sections, res_rva)
    out: dict[int, dict[int, bytes]] = {}
    for rtype, sub, is_dir in _entries(data, base, 0):
        if rtype not in (RT_ICON, RT_GROUP_ICON) or not is_dir:
            continue
        for rid, langs, is_dir2 in _entries(data, base, sub):
            if not is_dir2:
                continue
            lang = _entries(data, base, langs)
            if not lang or lang[0][2]:
                continue
            rva, size = struct.unpack_from("<II", data, base + lang[0][1])
            off = _offset(sections, rva)
            out.setdefault(rtype, {})[rid & 0xFFFF] = data[off:off + size]
    return out


def exe_ico(path: Path) -> bytes | None:
    """Fichier .ico du premier groupe d'icônes d'un programme (None s'il n'en a pas)."""
    with open(path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as data:
        try:
            res = _resources(data)
        except (struct.error, IndexError) as exc:
            raise PEError(f"programme illisible ({exc})") from exc
    groups, icons = res.get(RT_GROUP_ICON, {}), res.get(RT_ICON, {})
    if not groups:
        return None
    group = groups[sorted(groups)[0]]
    count = struct.unpack_from("<H", group, 4)[0]
    parts, entries = [], []
    for i in range(count):
        w, h, colors, _r, planes, bits, _size, icon_id = struct.unpack_from("<BBBBHHIH", group, 6 + i * 14)
        if icon_id in icons:
            entries.append((w, h, colors, planes, bits, icons[icon_id]))
    if not entries:
        return None
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    table = b""
    for w, h, colors, planes, bits, blob in entries:
        table += struct.pack("<BBBBHHII", w, h, colors, 0, planes, bits, len(blob), offset)
        parts.append(blob)
        offset += len(blob)
    return header + table + b"".join(parts)


def web_favicon(path: Path, limit: int = 64 * 1024 * 1024) -> bytes | None:
    """Icône d'une interface web rangée dans un programme (fichiers compressés en gzip, comme llama-server).

    La première icône .ico d'au plus 64 px au dessin clair (la variante pour fond sombre) ; None sinon.
    Rien n'est exécuté : le fichier est seulement lu.
    """
    import zlib

    from PIL import Image, ImageStat

    data = path.read_bytes()[:limit]
    start = data.find(b"\x1f\x8b\x08")
    while start != -1:
        try:
            raw = zlib.decompressobj(31).decompress(data[start:start + 4 * 1024 * 1024], 1024 * 1024)
        except zlib.error:
            raw = b""
        if raw[:4] == b"\x00\x00\x01\x00":
            try:
                with Image.open(io.BytesIO(raw)) as img:
                    if max(w for w, _ in img.ico.sizes()) <= 64:
                        rgba = img.convert("RGBA")
                        mask = rgba.getchannel("A").point(lambda a: 255 if a > 128 else 0)
                        if mask.getbbox() and ImageStat.Stat(rgba.convert("L"), mask).mean[0] > 128:
                            return raw
            except (OSError, ValueError):
                pass
        start = data.find(b"\x1f\x8b\x08", start + 3)
    return None


def to_png(source: Path | bytes, size: int = SIZE) -> bytes:
    """Image (ico, png, exe) → PNG carré de `size` px, la plus grande image disponible d'abord."""
    from PIL import Image

    if isinstance(source, Path) and source.suffix.lower() in (".exe", ".dll"):
        ico = exe_ico(source)
        if ico is None:
            raise PEError("ce programme n'a pas d'icône")
        source = ico
    raw = source if isinstance(source, bytes) else source.read_bytes()
    with Image.open(io.BytesIO(raw)) as img:
        if img.format == "ICO":
            best = max(img.ico.sizes(), key=lambda s: s[0] * s[1])
            img = img.ico.getimage(best)
        img = img.convert("RGBA")
        box = img.getchannel("A").getbbox()      # logos livrés avec de grandes marges transparentes : recadrés
        if box:
            img = img.crop(box)
        scale = size / max(img.width, img.height)
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
        square = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        square.paste(img, ((size - img.width) // 2, (size - img.height) // 2), img)
        out = io.BytesIO()
        square.save(out, "PNG")
        return out.getvalue()
