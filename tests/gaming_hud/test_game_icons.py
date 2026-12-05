"""Icônes lues dans les fichiers du jeu installé (demande d'Ov3rLoRd, 05/12 : « aller à la source, le jeu est
installé »). Le lecteur CASC ne télécharge rien et n'écrit rien dans le dossier du jeu."""
from __future__ import annotations

import io
import os
import zlib
from pathlib import Path

import pytest


def blte(*chunks: bytes) -> bytes:
    header = bytearray(b"BLTE")
    table = bytearray([0x0F]) + len(chunks).to_bytes(3, "big")
    for c in chunks:
        table += len(c).to_bytes(4, "big") + (0).to_bytes(4, "big") + bytes(16)
    header += (8 + len(table)).to_bytes(4, "big") + table
    return bytes(header) + b"".join(chunks)


def test_blte_chunks_are_decoded() -> None:
    from casc_local import CascError, _blte

    assert _blte(blte(b"N" + b"abc", b"Z" + zlib.compress(b"def"))) == b"abcdef"
    assert _blte(b"BLTE" + bytes(4) + b"Nxyz") == b"xyz"
    with pytest.raises(CascError):
        _blte(blte(b"E" + bytes(8)))


def png_icon() -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGBA", (8, 8), (120, 40, 200, 255)).save(out, "PNG")
    return out.getvalue()


def test_game_icon_is_used_before_wowhead(tmp_path: Path, monkeypatch) -> None:
    import casc_local
    from wowhead import IconCache

    class FakeCasc:
        def __init__(self, root, product):
            self.product = product

        def get(self, file_id):
            if self.product != "wow" or file_id != 136096:
                raise casc_local.CascError("absent")
            return b"blp"

    monkeypatch.setattr(casc_local, "LocalCasc", FakeCasc)
    monkeypatch.setattr(casc_local, "blp_to_png", lambda data: png_icon())
    cache = IconCache(cache_dir=str(tmp_path / "icons"), names_file=str(tmp_path / "names.json"), enabled=False)
    cache.game_icons = casc_local.GameIcons(str(tmp_path), str(tmp_path / "icons_jeu"))
    os.makedirs(cache.cache_dir, exist_ok=True)
    cache._download("icon", 136096)                                   # pas de réseau : icônes en ligne coupées
    assert cache._names["icon:136096"] == "jeu_136096"
    assert (tmp_path / "icons" / "jeu_136096.jpg").read_bytes()[:2] == b"\xff\xd8"
    with pytest.raises(ValueError):
        cache._download("icon", 999)                                  # absente du jeu, et pas de Wowhead


GAME = Path("F:/World of Warcraft")


@pytest.mark.skipif(not (GAME / ".build.info").is_file(), reason="jeu installé absent (CI)")
def test_real_game_icon_from_every_installed_version(tmp_path: Path) -> None:
    from casc_local import PRODUCTS, GameIcons

    icons = GameIcons(str(GAME), str(tmp_path))
    for folder in PRODUCTS:
        if (GAME / folder).is_dir():
            path = icons.png_path(136096, folder)                     # spell_nature_starfall
            assert path and Path(path).read_bytes()[:4] == b"\x89PNG", icons.last_error
