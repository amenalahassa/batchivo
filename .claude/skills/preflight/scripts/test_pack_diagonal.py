"""Tests du rangement en diagonale (pack_diagonal.py)."""
import math

import pytest

import pack_diagonal as pd

S, G = 254.0, 6.0


def P(i, L, W):
    return {"id": i, "L": L, "W": W}


def test_limit_is_half_the_spare_chord():
    assert pd.limit(296, 256) == pytest.approx((256 * math.sqrt(2) - 296) / 2)


def test_two_slats_fit_three_do_not():
    pl = pd.pack([P(f"l{k}", 296, 20) for k in range(3)], S, G)
    assert [sum(len(s["parts"]) for s in p) for p in pl] == [2, 1]


def test_short_parts_fill_the_corners():
    longs = [P("m1", 332, 21.8)]
    shorts = [P(f"h{k}", 72, 20) for k in range(6)] + [P(f"g{k}", 30, 8) for k in range(6)]
    pl = pd.pack(longs, S, G)
    assert pd.fits_all(pl, shorts, S, G) is not None


def test_spacer_joins_crossbar_off_centre():
    # traverse 260 × 49 et entretoise 280 × 20 : centrées côte à côte ça ne tient pas, décalées oui
    pl = pd.pack([P("t", 260, 49), P("e", 280, 20)], S, G)
    assert len(pl) == 1


def test_place_keeps_every_corner_on_the_bed():
    pl = pd.pack([P("t", 260, 49), P("e", 280, 20), P("h", 72, 20)], S, G)
    poses = pd.place(pl[0], S, G, offset=1)
    dims = {"t": (260, 49), "e": (280, 20), "h": (72, 20)}
    for k, (x, y, a) in poses.items():
        L, W = dims[k]
        r = math.radians(a)
        for su in (-1, 1):
            for sv in (-1, 1):
                cx = x + su * L / 2 * math.cos(r) - sv * W / 2 * math.sin(r)
                cy = y + su * L / 2 * math.sin(r) + sv * W / 2 * math.cos(r)
                assert 1 - 1e-6 <= cx <= 255 + 1e-6 and 1 - 1e-6 <= cy <= 255 + 1e-6


def test_too_long_raises():
    with pytest.raises(ValueError):
        pd.pack([P("x", 400, 10)], S, G)
