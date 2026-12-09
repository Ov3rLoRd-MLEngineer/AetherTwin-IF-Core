"""AetherWow3D : moteur 3D local de WoW Assistant (demande d'Ov3rLoRd, 05/12 : « un moteur 3D … un mode fixe
indépendant du reste »). Créatures, animations, personnages, équipement, à partir des fichiers du jeu installé.

Tests sur données fabriquées ici (aucun fichier du jeu dans le dépôt). Le rendu OpenGL est ignoré sans contexte GL
(CI sans carte graphique). Un essai sur le vrai jeu ne tourne que si AETHERWOW3D_WOW_ROOT désigne le dossier du jeu.
"""
from __future__ import annotations

import os
import struct

import numpy as np
import pytest

# --------------------------------------------------------------------------------------------- fabrication

T_OUTER, V_OUTER, KEYS_T, KEYS_V = 0x1C8, 0x1D0, 0x1D8, 0x1E0


def _md20() -> bytes:
    md = bytearray(0x2D0)
    md[0:4] = b"MD20"
    struct.pack_into("<I", md, 4, 274)

    def arr(at, n, off):
        struct.pack_into("<II", md, at, n, off)

    arr(0x1C, 1, 0x130)                                   # séquences
    arr(0x2C, 1, 0x170)                                   # os
    arr(0x3C, 3, 0x200)                                   # sommets
    struct.pack_into("<I", md, 0x44, 1)
    arr(0x50, 1, 0x290)                                   # textures
    arr(0x70, 1, 0x2A0)                                   # matériaux
    arr(0x80, 1, 0x2A4)                                   # texture lookup
    arr(0x88, 1, 0x2A6)                                   # uv lookup
    struct.pack_into("<6f", md, 0xA0, -1, -1, 0, 1, 1, 2)
    arr(0xF0, 1, 0x2A8)                                   # points d'attache
    # séquence 0 : repos, 1000 ms, données intégrées (0x20)
    struct.pack_into("<HHIfIhHIIHH", md, 0x130, 0, 0, 1000, 0.0, 0x20, 0, 0, 0, 0, 0, 0)
    struct.pack_into("<hH", md, 0x130 + 60, -1, 0)
    # os 0 : sans parent, translation linéaire (0,0,0) → (0,0,2) sur la séquence 0
    struct.pack_into("<iIhHI", md, 0x170, -1, 0, -1, 0, 0)
    struct.pack_into("<HhIIII", md, 0x170 + 16, 1, -1, 1, T_OUTER, 1, V_OUTER)
    struct.pack_into("<HhIIII", md, 0x170 + 36, 0, -1, 0, 0, 0, 0)
    struct.pack_into("<HhIIII", md, 0x170 + 56, 0, -1, 0, 0, 0, 0)
    struct.pack_into("<II", md, T_OUTER, 2, KEYS_T)
    struct.pack_into("<II", md, V_OUTER, 2, KEYS_V)
    struct.pack_into("<2I", md, KEYS_T, 0, 1000)
    struct.pack_into("<6f", md, KEYS_V, 0, 0, 0, 0, 0, 2)
    for k, (x, y, z) in enumerate(((0, -1, 0), (0, 1, 0), (0, 0, 2))):    # un triangle face à la caméra
        struct.pack_into("<3f4B4B3f4f", md, 0x200 + k * 48, x, y, z, 255, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0,
                         0.0, 0.0, 0.0, 0.0)
    struct.pack_into("<II", md, 0x290, 11, 0)             # texture de type 11 (variante de créature)
    struct.pack_into("<HH", md, 0x2A0, 0, 0)
    struct.pack_into("<IHH3f", md, 0x2A8, 11, 0, 0, 1.0, 2.0, 3.0)
    return bytes(md)


def m2_file() -> bytes:
    md = _md20()
    sfid = struct.pack("<I", 100)
    return b"MD21" + struct.pack("<I", len(md)) + md + b"SFID" + struct.pack("<I", 4) + sfid


def skin_file() -> bytes:
    data = bytearray(0x84)
    data[0:4] = b"SKIN"
    struct.pack_into("<II", data, 4, 3, 0x30)
    struct.pack_into("<II", data, 12, 3, 0x36)
    struct.pack_into("<II", data, 28, 1, 0x3C)
    struct.pack_into("<II", data, 36, 1, 0x6C)
    struct.pack_into("<3H", data, 0x30, 0, 1, 2)
    struct.pack_into("<3H", data, 0x36, 0, 1, 2)
    struct.pack_into("<6H", data, 0x3C, 0, 0, 0, 3, 0, 3)
    struct.pack_into("<BbHHHHHHHHHHH", data, 0x6C, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0)
    return bytes(data)


def scene_of_triangle():
    from aetherwow3d.creature import build_scene
    from aetherwow3d.m2 import Model, Skin
    model = Model(m2_file())
    red = (1, 1, b"\xff\x00\x00\xff")
    return model, build_scene(model, Skin(skin_file()), {11: "rouge"}, None, None, "essai", {"rouge": red})


# --------------------------------------------------------------------------------------------- tables

DBD = """COLUMNS
int ID
float Scale
string Name
int<Foo::ID> FooID

LAYOUT 0000ABCD, 1234ABCD
BUILD 1.0.0.1
$id$ID<32>
Scale
Name
FooID<u16>[2]
$noninline,relation$ParentID<32>
"""


def test_dbd_definition_columns_by_layout() -> None:
    from aetherwow3d.db2 import DB2Error, Definition

    d = Definition(DBD)
    cols = d.columns(0x1234ABCD)
    assert [c["name"] for c in cols] == ["ID", "Scale", "Name", "FooID", "ParentID"]
    assert cols[0]["id"] and cols[3]["unsigned"] and cols[3]["bits"] == 16 and cols[3]["array"] == 2
    assert not cols[4]["inline"] and cols[4]["relation"]
    assert d.types["Scale"] == "float" and d.types["Name"] == "string"
    with pytest.raises(DB2Error):
        d.columns(0xDEADBEEF)


def test_casc_takes_the_installed_language_variant() -> None:
    """Une table avec des textes existe en une variante par langue : la première présente sur le disque gagne."""
    from array import array

    from casc_local import CascError, LocalCasc

    casc = LocalCasc("inexistant")
    casc._ready = True
    casc._blocks = [(array("l", [5]), b"A" * 16), (array("l", [5, 9]), b"B" * 16 + b"C" * 16)]
    casc._ekey_for = lambda ckey: ckey

    def read(ekey, encrypted_as_zeros=False):
        if ekey == b"A" * 16:
            raise CascError("fichier absent du disque")
        return ekey[:1]

    casc._read_ekey = read
    assert casc.get(5) == b"B" and casc.get(9) == b"C"
    assert casc.has(5) and not casc.has(6)
    with pytest.raises(CascError):
        casc.get(6)


# --------------------------------------------------------------------------------------------- modèles

def test_m2_and_skin_are_read() -> None:
    from aetherwow3d.m2 import Model, Skin

    model = Model(m2_file())
    assert model.version == 274 and model.skin_ids == [100] and len(model.vertices) == 3
    assert model.textures[0]["type"] == 11 and model.materials == [(0, 0)]
    assert model.attachments[11] == (0, (1.0, 2.0, 3.0))
    skin = Skin(skin_file())
    assert list(skin.indices) == [0, 1, 2] and skin.sections[0]["icount"] == 3
    assert skin.batches[0]["tex_count"] == 1


def test_creature_scene_uses_variation_texture() -> None:
    _model, scene = scene_of_triangle()
    assert len(scene.parts) == 1 and scene.parts[0].texture == "rouge"
    assert scene.textures["rouge"][2] == b"\xff\x00\x00\xff"
    assert scene.bounds == (0.0, -1.0, 0.0, 0.0, 1.0, 2.0)


def test_geoset_filter_picks_one_variant_per_group() -> None:
    from aetherwow3d.creature import geoset_filter

    ids = [0, 1, 100, 101, 102, 200, 302]
    assert geoset_filter(ids) == {0, 1, 101, 200, 302}
    assert geoset_filter(ids, {1: 2, 2: 5}) == {0, 1, 102, 302}     # groupe 2 : variante absente


def test_skeleton_interpolates_bone_translation() -> None:
    from aetherwow3d.anim import Skeleton
    from aetherwow3d.m2 import Model

    skeleton = Skeleton(None, Model(m2_file()))
    assert skeleton.find(0) == 0 and skeleton.available() == [(0, "Repos")]
    pose = skeleton.pose(0, 500)
    assert pose.shape == (1, 4, 4) and pose[0][2, 3] == pytest.approx(1.0)
    assert skeleton.pose(0, 1500)[0][2, 3] == pytest.approx(1.0)        # bouclé sur la durée
    assert np.allclose(skeleton.pose(None, 0)[0], np.eye(4))


def test_palette_blp_alpha_is_decoded() -> None:
    from aetherwow3d.scene import decode_texture

    head = bytearray(148)
    head[0:4] = b"BLP2"
    struct.pack_into("<I", head, 4, 1)
    head[8], head[9] = 1, 8                                # palette, alpha sur 8 bits
    struct.pack_into("<II", head, 12, 2, 1)
    struct.pack_into("<I", head, 20, 148 + 1024)
    palette = bytearray(1024)
    palette[0:4] = bytes((0, 0, 255, 0))                   # BGRA : rouge
    palette[4:8] = bytes((255, 0, 0, 0))                   # bleu
    data = bytes(head) + bytes(palette) + bytes((0, 1)) + bytes((255, 0))
    w, h, rgba = decode_texture(data)
    assert (w, h) == (2, 1) and rgba == bytes((255, 0, 0, 255, 0, 0, 255, 0))


# --------------------------------------------------------------------------------------------- personnages

def test_texture_layers_blend_and_sections() -> None:
    from aetherwow3d.character import Characters, blend

    dst = np.full((1, 1, 4), 0.5, np.float32)
    half_white = np.array([[[1, 1, 1, 0.5]]], np.float32)
    assert blend(dst, half_white, 1)[0, 0, 0] == pytest.approx(0.75)
    assert blend(dst, np.array([[[0, 0, 0, 1]]], np.float32), 4)[0, 0, 0] == pytest.approx(0.0)
    assert blend(dst, np.array([[[0.2, 0.2, 0.2, 0.0]]], np.float32), 0)[0, 0, 0] == pytest.approx(0.2)
    sections = {0: (0, 0, 256, 128), 3: (256, 0, 256, 128)}
    assert Characters._rect(-1, sections, 512, 256) == (0, 0, 512, 256)
    assert Characters._rect(1 << 3, sections, 512, 256) == (256, 0, 256, 128)
    assert Characters._rect((1 << 0) | (1 << 3), sections, 512, 256) == (0, 0, 512, 128)
    assert Characters._rect(1 << 7, sections, 512, 256) is None


def test_character_geosets_defaults_and_helmet() -> None:
    from aetherwow3d.character import Characters, Look

    look = Look({}, None, None)
    look.geosets = {0: {0, 2}, 13: 2}
    ch = Characters(None)
    ids = [0, 2, 5, 1301, 1302, 1700, 1701, 3201, 3202, 401, 402]
    assert ch.shown(look, ids) == {0, 2, 1302, 3202, 401}           # lueur des yeux cachée, visage complet
    look.hidden_groups = {0, 4}
    assert ch.shown(look, ids) == {0, 1302, 3202}                   # casque : plus de cheveux, gants cachés
    assert ch.shown(look, ids, body=False) == {1302, 3202}          # modèle d'équipement : jamais le corps


def test_equipment_picks_file_for_race_and_gender() -> None:
    from aetherwow3d.items import _pick

    class Info:
        rows = {1: {"RaceID": 0, "GenderIndex": 3}, 2: {"RaceID": 0, "GenderIndex": 1},
                3: {"RaceID": 4, "GenderIndex": 1}, 4: {"RaceID": 2, "GenderIndex": 0}}

        def row(self, fid):
            return self.rows.get(fid)

    assert _pick([1, 2, 3, 4], Info(), 4, 1) == 3                   # race et sexe exacts
    assert _pick([1, 2, 4], Info(), 1, 1) == 2                      # sexe
    assert _pick([1, 4], Info(), 1, 0) == 1                         # tous
    assert _pick([4], Info(), 1, 1) is None                         # autre race : exclu
    assert _pick([7, 8], None, 1, 0) == 7


def test_equipment_geosets_and_layers_from_display() -> None:
    from aetherwow3d.character import Look
    from aetherwow3d.items import Equipment

    class Table:
        def __init__(self, rows):
            self._rows = rows

        def row(self, rid):
            return self._rows.get(rid)

    class FakeAssets:
        def table(self, name):
            if name == "ItemDisplayInfo":
                return Table({50: {"ID": 50, "GeosetGroup": [1, 0, 2, 0, 0, 0], "ModelResourcesID": [0, 0],
                                   "ModelMaterialResourcesID": [0, 0], "HelmetGeosetVis": [0, 0]}})
            raise KeyError(name)

        def rows_by(self, table, column):
            if table == "ItemDisplayInfoMaterialRes":
                return {50: [{"ComponentSection": 3, "MaterialResourcesID": 9}]}
            return {}

    class FakeCharacters:
        assets = FakeAssets()

        def material_files(self, res):
            return [777] if res == 9 else []

    look = Look({}, None, None)
    Equipment(FakeCharacters()).apply(look, [[5, 50]], race=1, gender=0)
    assert look.geosets == {8: 2, 13: 3}                            # manches, robe
    assert look.layers == [(104, 1, 1 << 3, 1, 777)]               # torse (haut), par-dessus la peau


# --------------------------------------------------------------------------------------------- appli

def test_engine_view_mouse_controls() -> None:
    pygame = pytest.importorskip("pygame")
    from aetherwow3d.view import EngineView

    pygame.display.init()                                  # touches Ctrl lues par pygame
    view = EngineView("inexistant", "inexistant")
    rect = pygame.Rect(0, 0, 200, 200)
    E = pygame.event.Event
    assert not view.handle_event(E(pygame.MOUSEBUTTONDOWN, button=1, pos=(300, 10)), rect)
    assert view.handle_event(E(pygame.MOUSEBUTTONDOWN, button=1, pos=(50, 50)), rect)
    yaw = view.yaw
    assert view.handle_event(E(pygame.MOUSEMOTION, pos=(100, 50), rel=(50, 0), buttons=(1, 0, 0)), rect)
    assert view.yaw > yaw
    assert view.handle_event(E(pygame.MOUSEBUTTONUP, button=1, pos=(100, 50)), rect)
    assert view.handle_event(E(pygame.MOUSEWHEEL, x=0, y=1), rect, (10, 10))
    assert view.zoom > 1.0
    assert not view.handle_event(E(pygame.MOUSEWHEEL, x=0, y=1), rect, (500, 10))
    assert not view.handle_event(E(pygame.MOUSEBUTTONDOWN, button=1, pos=(50, 50)), None)


def test_engine_view_waits_for_community_data(tmp_path) -> None:
    from aetherwow3d import view as view_mod

    calls = []
    view_mod_fetch = view_mod.fetch_community_data
    try:
        view_mod.fetch_community_data = lambda cache: calls.append(cache)
        v = view_mod.EngineView("inexistant", str(tmp_path))
        v.show({"kind": "model", "id": 1}, "_retail_")
        if v._data_thread is not None:
            v._data_thread.join(5)
        assert calls == [str(tmp_path)] and v._wanted is None       # redemandé une fois les données là
        assert "téléchargement" in v.status.lower() or v.status == ""
    finally:
        view_mod.fetch_community_data = view_mod_fetch
    assert not view_mod.community_data_ready(str(tmp_path))


def test_settings_default_engine_is_local() -> None:
    import settings

    assert settings.DEFAULTS["model3d"] == {"enabled": False, "engine": "aetherwow3d"}


def test_gl_render_of_a_triangle() -> None:
    pytest.importorskip("moderngl")
    from aetherwow3d.render import Renderer

    try:
        renderer = Renderer()
    except Exception as exc:                                # pas de contexte OpenGL (CI)
        pytest.skip(f"OpenGL indisponible : {exc}")
    _model, scene = scene_of_triangle()
    gpu = renderer.upload(scene)
    pixels = np.frombuffer(renderer.draw(gpu, (64, 64), yaw=0.0, pitch=0.0), np.uint8).reshape(64, 64, 4)
    renderer.release(gpu)
    drawn = pixels[pixels[..., 3] > 0]
    assert len(drawn) > 50 and drawn[:, 0].mean() > 3 * drawn[:, 2].mean()   # rouge, éclairé


# --------------------------------------------------------------------------------------------- vrai jeu (local)

@pytest.mark.skipif(not os.environ.get("AETHERWOW3D_WOW_ROOT"), reason="jeu installé non désigné")
def test_real_game_creature_and_character() -> None:
    from aetherwow3d.assets import Assets
    from aetherwow3d.character import Characters
    from aetherwow3d.creature import display_scene
    from aetherwow3d.view import community_data_ready

    cache = os.path.join(os.path.dirname(__file__), "..", "..", "modules", "gaming_hud", "app", "cache", "aetherwow3d")
    if not community_data_ready(cache):
        pytest.skip("définitions et liste des fichiers pas encore téléchargées")
    assets = Assets(os.environ["AETHERWOW3D_WOW_ROOT"], "_retail_", cache)
    scene = display_scene(assets, 2410)                    # cheval
    assert len(scene.parts) >= 1 and scene.textures
    ch = Characters(assets)
    look = ch.look(1, 0)
    assert ch.scene(look).skeleton.bones


def test_animation_arrows_go_back_and_forth_and_wrap() -> None:
    from aetherwow3d.view import EngineView
    view = EngineView("inexistant", "inexistant")
    view.animations = [(0, "Repos"), (4, "Marche"), (5, "Course")]
    view.animation = 0
    view.previous_animation()
    assert view.animation_name() == "Course"                    # ‹ depuis la première : la dernière
    view.next_animation()
    view.next_animation()
    assert view.animation_name() == "Marche"
