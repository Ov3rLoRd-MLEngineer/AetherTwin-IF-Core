"""Un modèle de créature vide (PNJ « invisible » dans les fichiers du jeu) donne un message, jamais un plantage."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest


class _Table:
    def __init__(self, rows):
        self._rows = rows

    def row(self, rid):
        return self._rows.get(rid)


class _Assets:
    def table(self, name):
        return {"CreatureDisplayInfo": _Table({142161: {"ModelID": 1731, "TextureVariationFileDataID": [0, 0, 0, 0]}}),
                "CreatureModelData": _Table({1731: {"FileDataID": 124640}})}[name]

    def model(self, fid):
        return SimpleNamespace(skin_ids=[477079], vertices=np.zeros(0))

    def skin(self, fid):
        return SimpleNamespace(sections=[], vertex_map=np.zeros(0, int))

    def rows_by(self, table, column):
        return {}


def test_empty_creature_model_raises_a_readable_error() -> None:
    from aetherwow3d.creature import CreatureError, display_scene

    with pytest.raises(CreatureError, match="aucun maillage"):
        display_scene(_Assets(), 142161)


def test_view_reports_an_upload_failure_instead_of_crashing() -> None:
    pygame = pytest.importorskip("pygame")
    from aetherwow3d.view import EngineView

    view = EngineView.__new__(EngineView)
    import threading
    view._lock, view._gpu, view._wanted, view._shown_key = threading.Lock(), None, "k", None
    view.error, view.status = "", ""

    class _Renderer:
        def upload(self, scene):
            raise ValueError("modèle sans maillage : rien à afficher")

    view.renderer = _Renderer()
    view._built = ("k", SimpleNamespace(), None)
    message = view.draw(pygame.Surface((10, 10)), pygame.Rect(0, 0, 10, 10))
    assert "sans maillage" in message and view._gpu is None
