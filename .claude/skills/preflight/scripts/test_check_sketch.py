"""Tests du contrôle de croquis (check_sketch.py) : équilibre K6 avec la masse du produit."""
import textwrap

import check_sketch

CASE = {"bed_mm": 256,
        "objects": {"bottle": {"shape": "round", "mass_kg": 1.0}},
        "requirements": {},
        "implicit": {"I2": {"kind": "balance", "max_offset_ratio": 0.1}}}

SCRIPT = """
from build123d import Pos, Rectangle
VIEWS = {"dessus": {"axes": ("X", "Y"),
                    "parts": {"cadre": Pos(0, 0) * Rectangle(200, 200),
                              "poignee": Pos(0, {hy}) * Rectangle(200, 4)},
                    "objects": {"bottle": Pos(0, 80) * Rectangle(10, 10)}}}
HANDLE = "poignee"
{frame}
"""


def _run(tmp_path, hy, frame=""):
    p = tmp_path / "s.py"
    p.write_text(textwrap.dedent(SCRIPT.replace("{hy}", str(hy)).replace("{frame}", frame)), encoding="utf-8")
    return check_sketch.check("t", p, case=CASE)


def test_k6_counts_frame_mass(tmp_path):
    # poignée au-dessus de la bouteille seule : passe si l'on oublie le cadre (1 kg centré)…
    r = _run(tmp_path, 80)
    assert r["K6_fail"] is False and r["K6_frame_ignored"] is True
    # …mais le CdG réel (bouteille + cadre) est à y = 40 : la poignée à 80 est trop loin
    r = _run(tmp_path, 80, 'FRAME = {"mass_kg": 1.0, "cg": (0, 0)}')
    assert r["K6_fail"] is True and r["K6_frame_ignored"] is False


def test_k6_passes_over_true_cg(tmp_path):
    r = _run(tmp_path, 40, 'FRAME = {"mass_kg": 1.0, "cg": (0, 0)}')
    assert r["K6_fail"] is False


BED_SCRIPT = """
from build123d import Pos, Rectangle
VIEWS = {"dessus": {"axes": ("X", "Y"),
                    "parts": {"latte": Pos(0, 0) * Rectangle(300, 20),
                              "plaque": Pos(0, 100) * Rectangle(280, 150),
                              "petite": Pos(0, 200) * Rectangle(100, 100)},
                    "objects": {}}}
"""


def test_k5_long_thin_part_fits_diagonally(tmp_path):
    p = tmp_path / "b.py"
    p.write_text(BED_SCRIPT, encoding="utf-8")
    r = check_sketch.check("t", p, case={"bed_mm": 256, "objects": {}, "requirements": {}, "implicit": {}})
    # latte 300 × 20 : (300 + 20)/√2 = 226 ≤ 256 → en diagonale ; plaque 280 × 150 : 304 > 256 → trop grande
    assert r["K5_diagonal"] == ["latte 300 × 20"]
    assert r["K5_over_bed"] == ["plaque 280"]
    assert r["n_fail"] == 1
