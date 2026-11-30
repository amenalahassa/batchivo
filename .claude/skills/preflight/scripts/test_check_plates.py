"""Tests du contrôle des plateaux (check_plates.py)."""
import io
import zipfile

import numpy as np
import pytest

import check_plates as cp

shapely = pytest.importorskip("shapely")
trimesh = pytest.importorskip("trimesh")
from shapely.geometry import box  # noqa: E402


def test_parse_transform_row_vector_convention():
    T = cp.parse_transform("0 1 0 -1 0 0 0 0 1 10 20 0")   # rotation de 90° autour de Z + translation
    p = T @ np.array([1, 0, 0, 1])
    assert np.allclose(p[:3], [10, 21, 0])


def test_gcode_usage_counts_relative_extrusion_by_feature():
    g = "\n".join([
        "; filament_diameter: 1.75", "; filament_density: 1.27", "M83",
        "; FEATURE: Custom", "G1 X10 Y10 E10", "; FEATURE: Brim", "G1 X20 E5", "G1 E-1", "G1 E1",
        "; FEATURE: Outer wall", "G1 X30 E20",
    ])
    u = cp.gcode_usage(g)
    gpm = np.pi * 0.875 ** 2 * 1.27 / 1000
    assert u["by_feature_g"]["Brim"] == pytest.approx(5 * gpm, abs=0.01)
    assert set(u["waste_g"]) == {"purge", "bordure"}
    assert u["total_g"] == pytest.approx(35 * gpm, abs=0.02)


def test_first_layer_moves_stops_after_layer_one():
    g = "\n".join(["; CHANGE_LAYER", "; FEATURE: Brim", "G1 X1 Y2 E1", "G1 X3 Y4 E1",
                   "; CHANGE_LAYER", "G1 X9 Y9 E1"])
    assert cp.first_layer_moves(g, "Brim").tolist() == [[1, 2], [3, 4]]


def test_narrow_gaps_finds_only_thin_slots():
    thin = box(0, 0, 10, 20).union(box(10.3, 0, 20, 20))      # fente de 0,3 mm
    wide = box(0, 0, 10, 20).union(box(12, 0, 20, 20))        # fente de 2 mm
    assert cp.narrow_gaps(thin, 0.5)
    assert cp.narrow_gaps(thin, 0.5)[0]["length_mm"] == pytest.approx(20, abs=1)
    assert cp.narrow_gaps(wide, 0.5) == []


def test_object_metrics_tall_and_thin_in_y():
    m = trimesh.creation.box((40, 5, 60))
    m.apply_translation([0, 0, 30])
    poly = cp.base_section(m.vertices, m.faces)
    met = cp.object_metrics(m.vertices, m.faces, poly, "y")
    assert met["height_mm"] == pytest.approx(60, abs=0.1)
    assert met["contact_mm2"] == pytest.approx(200, rel=0.02)
    assert met["base_along_moving_axis_mm"] == pytest.approx(5, abs=0.1)
    assert met["slender_moving_axis"] == pytest.approx(12, abs=0.2)


def _mini_3mf(gcode: str) -> bytes:
    model = """<?xml version="1.0"?><model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
    <resources><object id="1" type="model"><mesh><vertices>
    <vertex x="0" y="0" z="0"/><vertex x="10" y="0" z="0"/><vertex x="0" y="10" z="0"/><vertex x="0" y="0" z="10"/>
    </vertices><triangles><triangle v1="0" v2="2" v3="1"/><triangle v1="0" v2="1" v3="3"/>
    <triangle v1="0" v2="3" v3="2"/><triangle v1="1" v2="2" v3="3"/></triangles></mesh></object></resources>
    <build><item objectid="1" transform="1 0 0 0 1 0 0 0 1 100 50 0"/></build></model>"""
    settings = '<config><object id="1"><metadata key="name" value="SCH-P11.stl"/></object></config>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("3D/3dmodel.model", model)
        z.writestr("Metadata/model_settings.config", settings)
        z.writestr("Metadata/plate_1.gcode", gcode)
        z.writestr("Metadata/slice_info.config", '<config><plate><metadata key="prediction" value="3600"/></plate></config>')
    return buf.getvalue()


def test_read_3mf_places_objects_and_check_plate(tmp_path):
    f = tmp_path / "p.gcode.3mf"
    f.write_bytes(_mini_3mf("M83\n; FEATURE: Custom\nG1 X0 Y0 E10\n; FEATURE: Outer wall\nG1 X1 E10\n"))
    d = cp.read_3mf(f)
    assert d["objects"][0]["name"] == "SCH-P11.stl"
    assert np.allclose(d["objects"][0]["V"].min(axis=0), [100, 50, 0])
    p = cp.check_plate(f, dict(cp.DEFAULT_POLICY), {"SCH-P11": {"kind": "latte", "role": "load"}})
    assert p["time_h"] == 1.0 and p["waste_g"]["purge"] > 0
    assert p["objects"][0]["kind"] == "latte"


def _plate(name, grams, kind, role="fit", lot=None, fill=10.0, variant="v"):
    return {"file": name, "grams": grams, "time_h": grams / 30, "fill_pct": fill, "variant": variant,
            "waste_g": {"purge": 1.0},
            "objects": [{"kind": kind, "role": role, "lot": lot, "base_long_mm": 100}]}


def test_plan_prints_tests_then_one_of_each_kind():
    plates = [_plate("e", 100, "éprouvette", lot="eprouvettes"), _plate("a1", 300, "traverse"),
              _plate("a2", 200, "traverse"), _plate("b1", 150, "montant"), _plate("c", 50, "tuile", role="none")]
    pl = cp.plan(plates)
    ph = {x["name"]: x for x in pl["par_etapes"]["phases"]}
    assert ph["éprouvettes"]["plates"] == ["e"]
    assert sorted(ph["premier exemplaire"]["plates"]) == ["a2", "b1"]
    assert pl["tout_d_un_coup"]["grams_before_validation"] == 650
    assert pl["par_etapes"]["grams_before_validation"] == 100


def test_merge_candidates_same_variant_low_fill():
    plates = [_plate("x", 10, "t", fill=20), _plate("y", 10, "t", fill=30), _plate("z", 10, "t", fill=30, variant="w")]
    m = cp.merge_candidates(plates)
    assert m[0]["plates"] == ["x", "y"] and len(m) == 1


def test_diagonal_room_two_slats_full_three_do_not_fit():
    lat = {"base_long_mm": 296.0, "base_short_mm": 20.0}
    d = cp.diagonal_room([lat, lat], [254, 254], 6.0)
    assert d["fits"] and d["one_more_fits"] is False
    assert cp.diagonal_room([{"base_long_mm": 100.0, "base_short_mm": 20.0}], [254, 254], 6.0) is None


def test_repack_estimate_moves_small_plate_into_corners():
    def obj(L, W):
        return {"footprint_long_mm": L, "footprint_short_mm": W, "base_long_mm": L, "base_short_mm": W}
    plates = [{"file": "a", "variant": "s", "diagonal": {"fits": True}, "objects": [obj(332, 21.8)]},
              {"file": "b", "variant": "s", "diagonal": None, "objects": [obj(72, 20)] * 6}]
    r = cp.repack_estimate(plates, [254, 254], 6.0)
    assert r == [{"variant": "s", "plates_now": 2, "plates_min": 1}]


def test_settings_checks_top_cooling_calibration():
    pol = dict(cp.DEFAULT_POLICY)
    ok = {"layer_height": "0.2", "top_shell_layers": "5", "top_shell_thickness": "1",
          "slow_down_for_layer_cooling": ["1"], "slow_down_layer_time": ["12"],
          "filament_settings_id": ["PETG - Calibrated"]}
    f, info = cp.settings_checks(ok, pol)
    assert f == [] and info["top_mm"] == 1.0
    bad = dict(ok, top_shell_layers="2", top_shell_thickness="0", slow_down_for_layer_cooling=["0"],
               filament_settings_id=["Generic PETG"])
    rules = {x["rule"] for x in cp.settings_checks(bad, pol)[0]}
    assert rules == {"slice.top.thickness", "slice.min-layer-time", "print.calibration"}
