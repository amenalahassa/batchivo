"""Tests du test d'agencement (assembly.py) sur des pièces simples."""
import numpy as np
import trimesh

import assembly as A


def box(size, center):
    m = trimesh.creation.box(extents=size)
    m.apply_translation(center)
    return m


def cup():
    """Gobelet ouvert en haut : fond + 4 parois, intérieur 20 × 20, de z 0 à 22."""
    parts = [box((24, 24, 2), (0, 0, 1)), box((2, 24, 22), (-11, 0, 11)), box((2, 24, 22), (11, 0, 11)),
             box((20, 2, 22), (0, -11, 11)), box((20, 2, 22), (0, 11, 11))]
    return trimesh.util.concatenate(parts)


def run(meshes, seq, **kw):
    cfg = {"sequence": seq, "step_mm": 0.5, "free_travel_mm": 30, **kw}
    A.load_parts = lambda c, b: meshes   # noqa: E731 — maillages fournis par le test
    return A.run(cfg, None)


def test_peg_in_open_cup_leaves_upward():
    meshes = {"CUP": cup(), "PEG": box((10, 10, 10), (0, 0, 7))}
    res = run(meshes, [{"name": "gobelet", "parts": ["CUP"]},
                       {"name": "cheville", "parts": ["PEG"], "removable": True,
                        "path": [{"translate": [0, 0, 30]}]}])
    peg = res["steps"][1]
    assert peg["free_directions"]["+Z"] is None
    assert peg["free_directions"]["+X"] == ["CUP"]
    assert not peg["trapped"]
    assert A.verdict(peg)[0] == "ok"


def test_peg_under_lid_is_trapped():
    lid = box((24, 24, 2), (0, 0, 23))
    meshes = {"CUP": trimesh.util.concatenate([cup(), lid]), "PEG": box((10, 10, 10), (0, 0, 7))}
    res = run(meshes, [{"name": "boîte", "parts": ["CUP"]},
                       {"name": "cheville", "parts": ["PEG"], "removable": True}])
    peg = res["steps"][1]
    assert peg["trapped"]
    assert A.verdict(peg)[0] == "bloquant"


def test_resting_contact_is_not_a_collision():
    """Une plaque posée sur un bloc (jeu nul) glisse sur lui sans « collision »."""
    meshes = {"BASE": box((40, 40, 10), (0, 0, 5)), "PLATE": box((10, 10, 2), (0, 0, 11))}
    res = run(meshes, [{"name": "socle", "parts": ["BASE"]},
                       {"name": "plaque", "parts": ["PLATE"], "removable": True,
                        "path": [{"translate": [8, 0, 0]}]}])
    assert A.verdict(res["steps"][1])[0] == "ok"
    assert res["steps"][1]["free_directions"]["-Z"] == ["BASE"]


def test_hook_under_lip_needs_slide_then_lift():
    """Crochet en L sous un rebord : monter tout droit bloque, glisser puis monter passe."""
    rail = trimesh.util.concatenate([box((40, 4, 20), (0, 12, 10)), box((40, 10, 2), (0, 8, 19))])
    hook = trimesh.util.concatenate([box((10, 2, 8), (0, 1, 18)), box((10, 6, 2), (0, 4, 15))])
    meshes = {"RAIL": rail, "HOOK": hook}
    straight = run(meshes, [{"name": "rail", "parts": ["RAIL"]},
                            {"name": "crochet", "parts": ["HOOK"], "removable": True,
                             "path": [{"translate": [0, 0, 20]}]}])
    g, why = A.verdict(straight["steps"][1])
    assert g == "bloquant" and "RAIL" in why
    slide = run(meshes, [{"name": "rail", "parts": ["RAIL"]},
                         {"name": "crochet", "parts": ["HOOK"], "removable": True,
                          "path": [{"translate": [0, -6, 0]}, {"translate": [0, 0, 20]}]}])
    assert A.verdict(slide["steps"][1])[0] == "ok"


def test_flip_is_flagged_for_removable_parts():
    meshes = {"BASE": box((40, 40, 2), (0, 0, -20)), "PART": box((10, 10, 10), (0, 0, 5))}
    res = run(meshes, [{"name": "socle", "parts": ["BASE"]},
                       {"name": "pièce", "parts": ["PART"], "removable": True,
                        "path": [{"rotate": {"axis": [1, 0, 0], "point": [0, 0, 5], "deg": 180}}]}])
    assert A.verdict(res["steps"][1])[0] == "haute"


def test_rotation_point_follows_the_part():
    poses = A.path_poses([{"translate": [10, 0, 0]},
                          {"rotate": {"axis": [0, 0, 1], "point": [0, 0, 0], "deg": 90}}], 1.0, 5.0)
    T = poses[-1][0]
    # le point (0,0,0) de la pièce, déplacé en (10,0,0), est le centre de la rotation : il reste fixe
    assert np.allclose(T @ np.array([0, 0, 0, 1.0]), [10, 0, 0, 1])


def test_hardware_blocks_and_flex_is_reported():
    meshes = {"BASE": box((40, 40, 10), (0, 0, 5)), "PLATE": box((10, 10, 2), (0, 0, 11)),
              "LIP": box((2, 10, 4), (8, 0, 12))}
    hw = [{"name": "tête de vis", "box": {"size": [2, 10, 4], "center": [-8, 0, 12]}}]
    blocked = run(meshes, [{"name": "socle", "parts": ["BASE", "LIP"]},
                           {"name": "plaque", "parts": ["PLATE"], "removable": True,
                            "path": [{"translate": [-8, 0, 0]}]}], hardware=hw)
    g, why = A.verdict(blocked["steps"][1])
    assert g == "bloquant" and "tête de vis" in why
    flexed = run(meshes, [{"name": "socle", "parts": ["BASE", "LIP"]},
                          {"name": "plaque", "parts": ["PLATE"], "removable": True, "flex": ["LIP"],
                           "path": [{"translate": [8, 0, 0]}]}], hardware=hw)
    assert A.verdict(flexed["steps"][1])[0] == "à vérifier"


def test_clash_at_rest_is_blocking():
    meshes = {"BASE": box((40, 40, 10), (0, 0, 5)), "PEG": box((10, 10, 10), (0, 0, 9))}
    res = run(meshes, [{"name": "socle", "parts": ["BASE"]},
                       {"name": "cheville", "parts": ["PEG"], "removable": True,
                        "path": [{"translate": [0, 0, 30]}]}])
    g, why = A.verdict(res["steps"][1])
    assert g == "bloquant" and "interférence" in why


def test_removal_follows_reverse_order():
    """Un gobelet amovible avec une cheville dedans : on sort la cheville d'abord, puis le gobelet."""
    meshes = {"BASE": box((60, 60, 2), (0, 0, -1)), "CUP": cup(), "PEG": box((10, 10, 10), (0, 0, 7))}
    res = run(meshes, [{"name": "socle", "parts": ["BASE"]},
                       {"name": "gobelet", "parts": ["CUP"], "removable": True,
                        "path": [{"translate": [0, 0, 40]}]},
                       {"name": "cheville", "parts": ["PEG"], "removable": True,
                        "path": [{"translate": [0, 0, 30]}]}])
    assert [A.verdict(r)[0] for r in res["steps"][1:]] == ["ok", "ok"]


def test_flex_max_accepts_a_detent_but_not_a_wall():
    def case(bump_h):
        bump = trimesh.creation.icosphere(subdivisions=3, radius=1.5)   # un cran en dôme
        bump.apply_translation((8, 0, 10 + bump_h - 1.5))
        meshes = {"BASE": box((40, 40, 10), (0, 0, 5)), "PLATE": box((10, 10, 2), (0, 0, 11)),
                  "BUMP": bump if bump_h < 1 else box((1, 10, bump_h), (8, 0, 10 + bump_h / 2))}
        res = run(meshes, [{"name": "socle", "parts": ["BASE", "BUMP"]},
                           {"name": "plaque", "parts": ["PLATE"], "removable": True,
                            "flex": ["BUMP"], "flex_max_mm": 0.5,
                            "path": [{"translate": [10, 0, 0]}]}])
        return A.verdict(res["steps"][1])[0]

    assert case(0.3) == "à vérifier"   # un cran de 0,3 mm : la pièce force un peu et passe
    assert case(3.0) == "bloquant"     # un vrai mur, même déclaré souple, bloque


def test_penetration_depth_is_measured_not_overestimated():
    plate = box((10, 10, 2), (0, 0, 11))
    dome = trimesh.creation.icosphere(subdivisions=3, radius=1.5)
    dome.apply_translation((0, 0, 10 + 0.3 - 1.5))          # dépasse de 0,3 sous la plaque
    assert 0.2 < A.penetration_mm(plate, np.eye(4), dome) < 0.4
