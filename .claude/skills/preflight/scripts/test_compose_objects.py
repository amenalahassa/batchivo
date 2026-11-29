"""Tests de la composition d'objets sur un rendu (compose_objects.py)."""
import numpy as np
from PIL import Image

import compose_objects as co


def _save(tmp_path, name, arr, mode):
    p = tmp_path / name
    Image.fromarray(arr.astype(np.uint8), mode).save(p)
    return p


def test_fill_holes_closes_a_ring():
    m = np.zeros((10, 10), bool)
    m[2:8, 2:8] = True
    m[4:6, 4:6] = False
    filled = co.fill_holes(m)
    assert filled[4:6, 4:6].all()
    assert not filled[0, 0]
    assert filled.sum() == 36


def test_cutout_white_background_fills_light_object(tmp_path):
    # Un objet blanc cerné d'un contour gris sur fond blanc : l'intérieur doit rester opaque.
    img = np.full((40, 40, 3), 250)
    img[10:30, 10:30] = 120
    img[12:28, 12:28] = 248
    out = co.cutout(_save(tmp_path, "o.png", img, "RGB"))
    a = np.asarray(out)[..., 3]
    assert out.size == (20, 20)
    assert a[10, 10] == 255


def test_cutout_keeps_existing_alpha(tmp_path):
    rgba = np.zeros((30, 30, 4))
    rgba[5:15, 8:20] = (255, 255, 255, 255)
    out = co.cutout(_save(tmp_path, "a.png", rgba, "RGBA"))
    assert out.size == (12, 10)


def test_place_only_where_visible():
    base = Image.new("RGBA", (20, 20), (0, 0, 0, 255))
    obj = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
    full = np.zeros((20, 20), bool)
    full[5:15, 5:15] = True
    vis = full.copy()
    vis[5:15, 10:15] = False  # la moitié droite est cachée par le cadre
    out = np.asarray(co.place(base, obj, full, vis))
    assert tuple(out[8, 7][:3]) == (255, 0, 0)
    assert tuple(out[8, 12][:3]) == (0, 0, 0)
    assert tuple(out[2, 2][:3]) == (0, 0, 0)


def test_place_height_keeps_aspect():
    base = Image.new("RGBA", (40, 40), (0, 0, 0, 255))
    obj = Image.new("RGBA", (5, 10), (0, 255, 0, 255))
    full = np.zeros((40, 40), bool)
    full[10:30, 0:40] = True
    out = np.asarray(co.place(base, obj, full, full, fit="height"))
    row = out[20, :, 1] == 255
    assert row.sum() == 10  # 20 px de haut → 10 px de large, centré
    assert row[15] and row[24] and not row[14]
