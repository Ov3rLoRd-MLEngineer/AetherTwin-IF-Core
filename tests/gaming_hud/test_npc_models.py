"""Modèles 3D des PNJ : formes cachées au repos, repos en alias, PNJ « personnage » (race + équipement)."""
from __future__ import annotations

import struct
from types import SimpleNamespace

import numpy as np


def _model_with_two_colors(alpha_first: int, alpha_second: int) -> SimpleNamespace:
    """Modèle minimal : deux couleurs dont l'opacité au repos (séquence 0, intégrée) vaut les valeurs données."""
    md = bytearray(1024)
    struct.pack_into("<II", md, 0x48, 2, 0x100)                 # M2Color[2]
    struct.pack_into("<II", md, 0x58, 0, 0)                     # aucun poids de texture
    for k, alpha in enumerate((alpha_first, alpha_second)):
        track = 0x100 + k * 40 + 20                             # piste d'opacité
        times, values = 0x200 + k * 64, 0x220 + k * 64
        struct.pack_into("<Hh", md, track, 0, -1)
        struct.pack_into("<II", md, track + 4, 1, times)
        struct.pack_into("<II", md, track + 12, 1, values)
        struct.pack_into("<II", md, times, 1, 0x300 + k * 16)
        struct.pack_into("<II", md, values, 1, 0x308 + k * 16)
        struct.pack_into("<I", md, 0x300 + k * 16, 0)
        struct.pack_into("<h", md, 0x308 + k * 16, alpha)
    return SimpleNamespace(md=bytes(md), anim_files={}, transparency_lookup=[])


class _Skeleton:
    def __init__(self, assets, model):
        self.sequences = [SimpleNamespace(id=0, variation=0, flags=0x20, index=0)]
        self.global_loops = []

    def find(self, anim_id=0):
        return 0

    def _resolve(self, index):
        return index


def _skin(colors):
    return SimpleNamespace(batches=[{"color": c, "weight": 0xFFFF} for c in colors])


def test_shapes_transparent_at_rest_are_hidden(monkeypatch) -> None:
    from aetherwow3d import anim
    from aetherwow3d.creature import rest_hidden

    monkeypatch.setattr(anim, "Skeleton", _Skeleton)
    model = _model_with_two_colors(32767, 0)                    # la 2e forme (effet de sort) est invisible
    assert rest_hidden(None, model, _skin([0, 1, 1])) == {1, 2}


def test_nothing_hidden_when_every_shape_would_vanish(monkeypatch) -> None:
    from aetherwow3d import anim
    from aetherwow3d.creature import rest_hidden

    monkeypatch.setattr(anim, "Skeleton", _Skeleton)
    assert rest_hidden(None, _model_with_two_colors(0, 0), _skin([0, 1])) == set()


def test_build_scene_skips_hidden_batches() -> None:
    from aetherwow3d.creature import build_scene

    verts = np.zeros(3, dtype=[("pos", "<f4", 3), ("weights", "u1", 4), ("bones", "u1", 4),
                               ("normal", "<f4", 3), ("uv", "<f4", 4)])
    model = SimpleNamespace(vertices=verts, texture_lookup=[], textures=[], materials=[], uv_lookup=[],
                            bounds=(0, 0, 0, 1, 1, 1))
    skin = SimpleNamespace(vertex_map=np.zeros(0, np.uint32), indices=np.array([0, 1, 2], np.uint32),
                           sections=[{"id": 0, "istart": 0, "icount": 3}],
                           batches=[{"section": 0, "texture": 0, "material": 0, "uv": 0, "layer": 0}] * 2)
    assert len(build_scene(model, skin, {}).parts) == 2
    assert len(build_scene(model, skin, {}, hidden={1}).parts) == 1


def test_rest_animation_stays_playable_when_it_is_an_alias() -> None:
    from aetherwow3d.anim import SEQ_ALIAS, Skeleton

    sk = Skeleton.__new__(Skeleton)
    sk.sequences = [SimpleNamespace(index=0, id=127, flags=0, name="Animation 127"),
                    SimpleNamespace(index=1, id=0, flags=SEQ_ALIAS, name="Repos"),
                    SimpleNamespace(index=2, id=0, flags=0, name="Repos")]
    assert sk.available() == [(0, "Animation 127"), (1, "Repos")]


def test_character_npc_uses_its_race_and_equipment(monkeypatch) -> None:
    from aetherwow3d import character
    from aetherwow3d.creature import display_scene

    calls = []

    class _Characters:
        def __init__(self, assets):
            pass

        def npc_look(self, extra_id, caption=""):
            calls.append(extra_id)
            return "look"

        def scene(self, look):
            return SimpleNamespace(look=look)

    monkeypatch.setattr(character, "Characters", _Characters)
    assets = SimpleNamespace(table=lambda name: SimpleNamespace(
        row=lambda rid: {"ModelID": 1, "ExtendedDisplayInfoID": 152248}))
    assert display_scene(assets, 107560).look == "look" and calls == [152248]
