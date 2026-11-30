"""Tests des contrôles de pièces (check_parts.py), sur des maillages simples."""
import numpy as np
import pytest

import check_parts as cp

trimesh = pytest.importorskip("trimesh")


@pytest.mark.parametrize("d", list(cp.DIRS))
def test_rot_to_down_sends_direction_to_minus_z(d):
    R = cp.rot_to_down(cp.DIRS[d])
    assert np.allclose(R @ np.array(cp.DIRS[d]), [0, 0, -1])
    assert np.isclose(np.linalg.det(R), 1.0)


def test_overhang_excludes_bed_and_walls():
    normals = np.array([[0, 0, -1], [0, 0, -1], [1, 0, 0], [0, -0.5, -0.866], [0, -0.866, -0.5]])
    cz = np.array([0.0, 10.0, 5.0, 5.0, 5.0])
    ov = cp.overhang_faces(normals, cz, zmin=0.0)
    # plateau non, plafond oui, paroi non, 60° depuis la verticale oui, 30° non
    assert ov.tolist() == [False, True, False, True, False]


def _bridge_box():
    """Pavé 40 × 20 × 10 avec un tunnel 40 × 12 × 4 traversant selon X : plafond de 12 mm."""
    outer = trimesh.creation.box((40, 20, 10))
    tunnel = trimesh.creation.box((42, 12, 4))
    tunnel.apply_translation((0, 0, -1))
    return outer.difference(tunnel)


def test_orientation_and_bridge_span():
    m = _bridge_box()
    best = cp.choose_orientation(m, (256, 256, 256), forced="-z")
    br = cp.bridges(best["mesh"], best["overhang_mask"])
    assert br, "le plafond du tunnel doit être vu comme un pont"
    assert br[0]["span_mm"] == pytest.approx(12, abs=0.5)


def test_inclined_bed_face_by_normal():
    # Un coin de 30° : posé sur sa face inclinée (normale donnée), rien à supporter.
    a = np.radians(30)
    plate = trimesh.creation.box((40, 20, 3))
    plate.apply_transform(trimesh.transformations.rotation_matrix(a, (0, 1, 0)))
    n = np.array([-np.sin(a), 0, -np.cos(a)])   # dessous de la plaque après rotation
    assert np.allclose(cp.as_dir(",".join(str(c) for c in n * 2)), n)
    best = cp.choose_orientation(plate, (256, 256, 256), ",".join(str(c) for c in n))
    assert best["support_mm2"] < 1.0
    assert best["bed_contact_mm2"] > 0.9 * 40 * 20
    with pytest.raises(ValueError):
        cp.as_dir("1,0")


def test_choose_orientation_prefers_no_support():
    # Un « T » : posé sur sa barre large, rien à supporter ; tête en bas, la barre surplombe.
    stem = trimesh.creation.box((10, 10, 30))
    bar = trimesh.creation.box((40, 10, 5))
    bar.apply_translation((0, 0, -17.5))
    t = trimesh.util.concatenate([stem, bar])
    t = t.union(t)  # un seul corps étanche
    best = cp.choose_orientation(t, (256, 256, 256))
    assert best["support_mm2"] < 1.0


def test_bed_fit_flag():
    wide = trimesh.creation.box((300, 300, 10))
    best = cp.choose_orientation(wide, (256, 256, 256))
    assert best["fits_bed"] is False


def test_long_thin_part_fits_diagonally():
    # latte de 30 cm : trop longue à plat, tient en travers du plateau ((300 + 10)/√2 ≈ 219)
    long = trimesh.creation.box((300, 10, 10))
    best = cp.choose_orientation(long, (256, 256, 256))
    assert best["fits_bed"] is True and best["bed_fit"] == "diagonal"
    assert cp.bed_fit([250, 100, 10], (256, 256, 256)) == "flat"
    assert cp.bed_fit([260, 200, 10], (256, 256, 256)) is None


def test_diagonal_parts_get_their_own_plate():
    parts = [{"code": "A", "footprint": [10, 330], "bed_fit": "diagonal"},
             {"code": "B", "footprint": [12, 330], "bed_fit": "diagonal"},
             {"code": "C", "footprint": [50, 50], "bed_fit": "flat"}]
    plates = cp.pack_plates(parts, (256, 256, 256))
    assert ["A"] in plates and ["B"] in plates and ["C"] in plates


def test_diagonal_parts_share_a_plate_side_by_side():
    # lattes 296 × 20 : L + l + 2|o| ≤ 256·√2 ≈ 362 → 2 lattes par plateau (o = ±12,5)
    parts = [{"code": f"L{i}", "footprint": [20, 296], "bed_fit": "diagonal"} for i in range(5)]
    plates = cp.pack_plates(parts, (256, 256, 256))
    assert [len(p) for p in plates] == [2, 2, 1]


def test_wall_findings_classes():
    th = np.array([0.3, 0.6, 0.6, 1.35, 2.7, np.nan])
    w = cp.wall_findings(th, 0.45)
    assert w["frac_below_1_line"] == pytest.approx(1 / 5)
    assert w["frac_between_1_2_lines"] == pytest.approx(2 / 5)


def test_wall_thickness_of_plate():
    plate = trimesh.creation.box((50, 50, 2.7))
    th = cp.wall_thickness(plate, n=400)
    t = th[~np.isnan(th)]
    assert np.median(t) == pytest.approx(2.7, abs=0.05)


def test_bed_chamfer_detects_sharp_box():
    m = trimesh.creation.box((20, 20, 5))
    m.apply_translation((0, 0, 2.5))
    r = cp.bed_chamfer(m)
    assert r["edges"] > 0 and r["frac_vertical"] == 1.0


def test_pack_plates_splits_when_full():
    parts = [{"code": f"P{i}", "footprint": [200, 120]} for i in range(3)]
    plates = cp.pack_plates(parts, (256, 256, 256))
    assert sorted(len(p) for p in plates) == [1, 2]
    assert sum(len(p) for p in plates) == 3


def test_thin_features_finds_fin_and_post():
    import trimesh

    base = trimesh.creation.box((40, 40, 4))
    base.apply_translation([0, 0, 2])
    fin = trimesh.creation.box((20, 0.3, 6))        # nervure de 0,3 mm : trop fine
    fin.apply_translation([0, 10, 7])
    post = trimesh.creation.cylinder(radius=0.75, height=8, sections=24)   # plot de 1,5 mm
    post.apply_translation([-10, -10, 8])
    m = trimesh.util.concatenate([base, fin, post])
    r = cp.thin_features(m)
    assert r["fins"] and r["fins"][0]["height_mm"] >= 2
    assert r["posts"] and r["posts"][0]["severity"] == "attention"
    assert r["posts"][0]["short_mm"] == pytest.approx(1.5, abs=0.1)


def test_thin_features_ignores_roof_apex_and_corners():
    import trimesh

    # prisme « maison » couché : toit à 45°, sommet fin sur une couche seulement
    pts = [(x, y, z) for x in (0, 30) for (y, z) in ((0, 0), (8, 0), (8, 6), (4, 10), (0, 6))]
    roof = trimesh.convex.convex_hull(np.array(pts, float))
    r = cp.thin_features(roof)
    assert r["fins"] == [] and r["posts"] == []
