"""Tests des fonctions pures de sim.py (sans MuJoCo ni build123d)."""
import json
import math

import numpy as np
import pytest

import sim


def test_bid_by_index_and_solid():
    bodies = [{"id": 0, "solids": [3, 4]}, {"id": 1, "solids": [7]}]
    assert sim._bid(1, bodies) == 1
    assert sim._bid({"solid": 7}, bodies) == 1
    assert sim._bid({"solid": 4}, bodies) == 0
    with pytest.raises(StopIteration):
        sim._bid({"solid": 99}, bodies)


def test_dedup_keeps_longest_span_per_axis():
    short = {"body_a": 0, "body_b": 1, "p0": [0, 0, 14], "p1": [0, 0, 16], "axis": [0, 0, 1]}
    long_ = {"body_a": 1, "body_b": 0, "p0": [0, 0, 7.5], "p1": [0, 0, 15], "axis": [0, 0, -1]}
    other = {"body_a": 0, "body_b": 1, "p0": [135, 0, 0], "p1": [135, 0, 7], "axis": [0, 0, 1]}
    out = sim._dedup_pivots([short, long_, other])
    assert len(out) == 2
    assert long_ in out and other in out and short not in out


def test_with_masses_combines_mass_com_and_inertia():
    b = {"mass_g": 1000.0, "com_mm": [0, 0, 0], "inertia_kgm2": np.zeros((3, 3)).tolist()}
    M, c, I = sim._with_masses(b, [{"mass_kg": 1.0, "point_mm": [1000, 0, 0]}])
    assert M == pytest.approx(2.0)
    assert c == pytest.approx([0.5, 0, 0])
    # deux masses de 1 kg à ±0,5 m de l'axe x : Iyy = Izz = 2 × 1 × 0,25
    assert I[1, 1] == pytest.approx(0.5) and I[2, 2] == pytest.approx(0.5) and I[0, 0] == pytest.approx(0)


def test_with_masses_no_extra_is_identity():
    I0 = np.diag([1e-4, 2e-4, 3e-4])
    b = {"mass_g": 50.0, "com_mm": [10, 20, 30], "inertia_kgm2": I0.tolist()}
    M, c, I = sim._with_masses(b, [])
    assert M == pytest.approx(0.05) and c == pytest.approx([0.01, 0.02, 0.03]) and I == pytest.approx(I0)


def test_payload_xml_has_explicit_inertia():
    xml = sim._payload_xml({"name": "sac", "shape": "box", "size_mm": [100, 100, 100], "pos_mm": [0, 0, 50],
                            "mass_kg": {"value": 0.39, "provenance": "assumed"}})
    assert '<inertial pos="0 0 0" mass="0.39"' in xml
    cyl = sim._payload_xml({"name": "g", "shape": "cylinder", "size_mm": [73, 200], "pos_mm": [0, 0, 0],
                            "mass_kg": 1.18})
    assert 'type="cylinder"' in cyl and 'mass="1.18"' in cyl


def test_gate_refuses_without_validated_check():
    with pytest.raises(SystemExit, match="check"):
        sim._check_gate({})
    with pytest.raises(SystemExit):
        sim._check_gate({"check": {"review_id": "x", "validated": False}})
    sim._check_gate({"check": {"review_id": "x", "validated": True}})  # ne lève rien


def test_events_sorted_with_release_and_lost():
    ev = sim._events([("pv0 axe↔bague", (12.5, 0.8))], (30.0, 0.6), 0.5, {"sac": 0.9}, (1.2, 4.0))
    assert [e["kind"] for e in ev] == ["release", "peak", "peak", "lost", "fold"]
    assert ev[2]["pivot"] == "pv0" and ev[2]["value_n"] == 12.5


def _tiny_model(tmp_path):
    """Deux cubes de 20 mm liés par un pivot vertical, le premier tenu à la main."""
    trimesh = pytest.importorskip("trimesh")
    out = tmp_path / "out"
    (out / "meshes").mkdir(parents=True)
    bodies = []
    for b, x in enumerate((0.0, 30.0)):
        box = trimesh.creation.box(extents=(20, 20, 20))
        box.apply_translation((x, 0, 0))
        box.export(out / "meshes" / f"body{b:02d}_h00.stl")
        bodies.append({"id": b, "solids": [b], "members": ["cube"], "names": ["cube"], "mass_g": 8.0,
                       "com_mm": [x, 0, 0], "inertia_kgm2": (np.eye(3) * 5e-7).tolist(),
                       "hulls": [f"body{b:02d}_h00.stl"],
                       "bbox_mm": [[x - 10, -10, -10], [x + 10, 10, 10]], "stl": f"body{b:02d}.stl"})
    pivots = [{"a": "cube", "b": "cube", "body_a": 0, "body_b": 1, "gap_mm": 0.3, "p0": [15, 0, -5],
               "p1": [15, 0, 5], "axis": [0, 0, 1]}]
    (out / "bodies.json").write_text(json.dumps({"bodies": bodies, "pivots": pivots}), encoding="utf-8")
    cfg = {"name": "cubes", "_out": out, "_dir": tmp_path, "friction": 0.3, "floor_z_mm": -200,
           "grip": {"body": {"solid": 0}, "point_mm": [0, 0, 10]},
           "check": {"review_id": "test", "validated": True},
           "video": {"fps": 10, "width": 320, "height": 240},
           "scenarios": {"porter": {"settle_s": 0.05, "duration_s": 0.1},
                         "lacher": {"settle_s": 0.05, "duration_s": 0.2}}}
    sim.write_mjcf(cfg, bodies, pivots)
    return cfg, out


def test_render_writes_video_and_timeline(tmp_path):
    pytest.importorskip("mujoco")
    pytest.importorskip("imageio_ffmpeg")
    cfg, out = _tiny_model(tmp_path)
    assert sim.cmd_render(cfg) == 0
    for name in ("porter", "lacher"):
        assert (out / "videos" / f"{name}.mp4").stat().st_size > 1000
        tl = json.loads((out / "videos" / f"{name}.json").read_text(encoding="utf-8"))
        assert tl["scenario"] == name and tl["fps"] == 10 and "results" in tl
    lacher = json.loads((out / "videos" / "lacher.json").read_text(encoding="utf-8"))
    assert any(e["kind"] == "release" for e in lacher["events"])
    res = json.loads((out / "results.json").read_text(encoding="utf-8"))
    assert res["check"]["weight_n"] == pytest.approx(0.016 * 9.81, abs=0.01)


def test_fusion_sweep_script_fills_template_and_compiles(tmp_path):
    import ast
    cfg = {"_out": tmp_path, "fusion": {"parameter": "A1", "unit": "deg", "values": [0, 35, 70],
                                        "min_interference_mm3": 1}}
    txt = sim.fusion_sweep_script(cfg)
    assert "@@" not in txt
    assert 'PARAM = "A1"' in txt and "VALUES = [0.0, 35.0, 70.0]" in txt
    ast.parse(txt)
    with pytest.raises(SystemExit):
        sim.fusion_sweep_script({"_out": tmp_path, "fusion": {}})


def test_summarize_sweep_finds_first_collision_and_ignores_use_pose():
    data = {"parameter": "A1", "steps": [
        {"value": 0, "interferences": [{"a": "plateau", "b": "longeron", "volume_mm3": 2.0}]},
        {"value": 35, "interferences": [{"a": "plateau", "b": "longeron", "volume_mm3": 2.0}]},
        {"value": 70, "interferences": [{"a": "plateau", "b": "longeron", "volume_mm3": 22.7},
                                        {"a": "bras", "b": "os", "volume_mm3": 5.0}]}]}
    s = sim.summarize_sweep(data, use_value=0)
    assert s["in_use_pose"] == [("plateau", "longeron")]
    assert [c["a"] for c in s["collisions"]] == ["bras"] and s["collisions"][0]["first_value"] == 70
    assert s["free_values"] == [0, 35]


def test_coacd_settings_refines_only_named_body():
    cfg = {"coacd_threshold": 0.04, "coacd_max_hulls": 24,
           "coacd_bodies": {"module gourde": {"threshold": 0.015, "max_hulls": 64}}}
    assert sim.coacd_settings(cfg, ["face", "module gourde"]) == (0.015, 64)
    assert sim.coacd_settings(cfg, ["face", "module téléphone"]) == (0.04, 24)
    assert sim.coacd_settings({}, ["face"]) == (0.04, 24)


def test_pivot_span_overlap_or_whole_stack():
    # axe dans une chape : recouvrement
    assert sim.pivot_span([0.0, 2.0], [10.0, 6.0]) == (2.0, 6.0)
    # maillons empilés avec 0,2 mm de jeu : toute l'épaisseur des deux, pas une rotule
    assert sim.pivot_span([3.0, 7.1], [6.9, 11.0]) == (3.0, 11.0)
    # ergot du clip qui descend de 0,5 mm dans le maillon du dessous : toujours empilés
    assert sim.pivot_span([3.0, 6.4], [6.9, 11.0]) == (3.0, 11.0)


def test_resolve_geometry_reads_object_centers(tmp_path):
    (tmp_path / "geometry.json").write_text(json.dumps(
        {"objects": {"earbuds_2": {"center_mm": [47.6, -104.15, 115.13]}}}), encoding="utf-8")
    cfg = {"_dir": tmp_path,
           "attached_masses": [{"name": "e2", "point_mm": "geometry:earbuds_2"}],
           "payloads": [{"name": "x", "pos_mm": [0, 0, 1]}]}
    sim.resolve_geometry(cfg)
    assert cfg["attached_masses"][0]["point_mm"] == [47.6, -104.15, 115.13]
    assert cfg["payloads"][0]["pos_mm"] == [0, 0, 1]
    cfg["payloads"][0]["pos_mm"] = "geometry:inconnu"
    with pytest.raises(SystemExit):
        sim.resolve_geometry(cfg)


def test_unlabeled_volumes_flags_revised_parts():
    assert sim.unlabeled_volumes({"88.38": "face"}, [88.381, 88.38]) == []
    assert sim.unlabeled_volumes({"88.38": "face"}, [88.38, 90.12]) == ["90.12"]


def test_pivot_constraint_is_stiff_but_stable():
    # défaut souple : les forces lues dans des boucles fermées restent justes
    assert sim.pivot_constraint_attrs({"timestep_s": 2e-4}) == 'solref="0.002 1"'
    stiff = {"timestep_s": 2e-4, "pivot_stiffness": "stiff"}
    assert sim.pivot_constraint_attrs(stiff) == 'solref="0.0005 1" solimp="0.99 0.999 0.0001"'
    # pas de temps plus grand : la constante de temps suit (≥ 2,5 pas)
    assert sim.pivot_constraint_attrs({**stiff, "timestep_s": 1e-3}).startswith('solref="0.0025 1"')


def test_excluded_pairs_self_collision_keeps_only_pivot_pairs():
    pivots = [{"body_a": 0, "body_b": 2}, {"body_a": 2, "body_b": 3}, {"body_a": 3, "body_b": 1}]
    frame = {0, 1, 2, 3}
    assert len(sim.excluded_pairs({}, frame, pivots)) == 6          # défaut : rien ne se touche
    pairs = sim.excluded_pairs({"self_collision": True}, frame, pivots)
    assert pairs == [(0, 2), (1, 3), (2, 3)]                         # les faces 0 et 1 se touchent


def test_world_bbox_of_a_box_mesh(tmp_path):
    mujoco = pytest.importorskip("mujoco")
    import trimesh

    trimesh.creation.box(extents=(10, 20, 30)).export(tmp_path / "b.stl")
    xml = (f'<mujoco><compiler meshdir="{tmp_path.as_posix()}"/><asset><mesh name="b" file="b.stl" '
           'scale=".001 .001 .001"/></asset><worldbody><body name="b0" pos="0.1 0 0"><freejoint/>'
           '<geom type="mesh" mesh="b"/></body></worldbody></mujoco>')
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    bb = sim.world_bbox_mm(m, d)
    assert np.allclose(bb["size"], [10, 20, 30], atol=0.2)
    assert abs(bb["min"][0] - 95) < 0.2


def test_fea_solid_explains_a_stale_volume():
    class V:
        def __init__(self, x, y, z):
            self.X, self.Y, self.Z = x, y, z

    class S:
        def __init__(self, vol, c):
            self.volume, self._c = vol * 1000, V(*c)

        def center(self):
            return self._c

    sol = [S(88.94, (0, -83.5, 78)), S(88.94, (0, 83.5, 78)), S(4.2, (81, -40, 5))]
    assert sim.fea_solid(sol, {"name": "o", "volume_cm3": 88.94, "near_mm": [0, 83.5, 78]}) is sol[1]
    with pytest.raises(SystemExit, match="88.94"):
        sim.fea_solid(sol, {"name": "o", "volume_cm3": 88.38})


def test_push_scale_delays_and_ramps():
    assert sim.push_scale(0.1, {}) == 1.0
    p = {"start_s": 0.3, "ramp_s": 0.5}
    assert sim.push_scale(0.2, p) == 0.0
    assert abs(sim.push_scale(0.55, p) - 0.5) < 1e-9
    assert sim.push_scale(2.0, p) == 1.0


def _cabinet(tmp_path, pull_n):
    """Meuble posé au sol (caisson 100 × 200 × 300 mm, 2 kg) avec un tiroir en coulisse de 50 mm
    en haut, tiré vers l'avant (−Y). Basculement autour de l'arête avant : 2,2 kg × g × 0,1 m
    = 2,2 N·m contre F × 0,27 m : 5 N tient, 60 N bascule."""
    trimesh = pytest.importorskip("trimesh")
    out = tmp_path / f"out{pull_n}"
    (out / "meshes").mkdir(parents=True)
    specs = [((100, 200, 300), (0, 0, 150), 2000.0), ((80, 180, 30), (0, 0, 270), 200.0)]
    bodies = []
    for b, (ext, c, g) in enumerate(specs):
        box = trimesh.creation.box(extents=ext)
        box.apply_translation(c)
        box.export(out / "meshes" / f"body{b:02d}_h00.stl")
        m = g / 1000
        inertia = np.diag([m * (ext[1] ** 2 + ext[2] ** 2), m * (ext[0] ** 2 + ext[2] ** 2),
                     m * (ext[0] ** 2 + ext[1] ** 2)]) / 12 * 1e-6
        bodies.append({"id": b, "solids": [b], "members": [f"p{b}"], "names": [f"p{b}"], "mass_g": g,
                       "com_mm": list(c), "inertia_kgm2": inertia.tolist(), "hulls": [f"body{b:02d}_h00.stl"],
                       "bbox_mm": [[c[i] - ext[i] / 2 for i in range(3)], [c[i] + ext[i] / 2 for i in range(3)]],
                       "stl": f"body{b:02d}.stl"})
    (out / "bodies.json").write_text(json.dumps({"bodies": bodies, "pivots": []}), encoding="utf-8")
    cfg = {"name": "meuble", "_out": out, "_dir": tmp_path, "friction": 0.5, "standing": True,
           "wall": {"point_mm": [0, 101, 0], "normal": [0, -1, 0]},
           "sliders": [{"name": "tiroir", "body": 1, "parent": 0, "axis": [0, -1, 0], "range_mm": [0, 50]}],
           "check": {"review_id": "test", "validated": True},
           "scenarios": {"tirer": {"settle_s": 0.2, "duration_s": 0.8,
                                   "push": [{"body": 1, "dir": [0, -1, 0], "force_n": pull_n,
                                             "point_mm": [0, -90, 270], "ramp_s": 0.1}]}}}
    sim.write_mjcf(cfg, bodies, [])
    return cfg, out


def test_standing_furniture_drawer_hits_stop_without_tipping(tmp_path):
    pytest.importorskip("mujoco")
    cfg, out = _cabinet(tmp_path, 5.0)
    assert sim.cmd_run(cfg) == 0
    r = json.loads((out / "results.json").read_text(encoding="utf-8"))["scenarios"]["tirer"]
    assert r["sliders"]["sl_tiroir"]["travel_mm"][1] == pytest.approx(50, abs=1)
    assert r["sliders"]["sl_tiroir"]["stop_peak_n"] > 0
    assert r["tilt_max_deg"] < 3
    assert r["tipped"] is False
    assert any(k.startswith("floor") or k.endswith("floor") for k in r["contact_peak_n"])


def test_standing_furniture_tips_under_a_hard_pull(tmp_path):
    pytest.importorskip("mujoco")
    cfg, out = _cabinet(tmp_path, 60.0)
    assert sim.cmd_run(cfg) == 0
    r = json.loads((out / "results.json").read_text(encoding="utf-8"))["scenarios"]["tirer"]
    assert r["tilt_max_deg"] > 10
    # renversé : arrêt peu après (after_tip_s), pas une chute qui continue jusqu'à la fin
    assert r["tipped"] is True and r["tipped_t"] is not None


def test_tilt_deg():
    assert sim.tilt_deg(np.eye(3)) == pytest.approx(0)
    c, s_ = np.cos(np.radians(30)), np.sin(np.radians(30))
    assert sim.tilt_deg([[1, 0, 0], [0, c, -s_], [0, s_, c]]) == pytest.approx(30)


def test_speed_driven_pull_reaches_stop_gently(tmp_path):
    pytest.importorskip("mujoco")
    cfg, out = _cabinet(tmp_path, 5.0)
    cfg["scenarios"]["tirer"]["push"][0]["speed_mm_s"] = 300
    cfg["scenarios"]["tirer"]["duration_s"] = 1.0
    sim.write_mjcf(cfg, json.loads((out / "bodies.json").read_text())["bodies"], [])
    assert sim.cmd_run(cfg) == 0
    r = json.loads((out / "results.json").read_text(encoding="utf-8"))["scenarios"]["tirer"]
    assert r["sliders"]["sl_tiroir"]["travel_mm"][1] == pytest.approx(50, abs=1.5)
    assert r["tilt_max_deg"] < 3


def test_mjid_follows_names_when_sliders_are_nested():
    mujoco = pytest.importorskip("mujoco")
    xml = ('<mujoco><worldbody><body name="b0"><freejoint/><geom size=".01"/>'
           '<body name="b2"><joint type="slide" axis="0 1 0"/><geom size=".01"/></body></body>'
           '<body name="b1"><freejoint/><geom size=".01"/></body></worldbody></mujoco>')
    m = mujoco.MjModel.from_xml_string(xml)
    bodies = [{"id": k, "solids": [k]} for k in range(3)]
    assert mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, sim._mjid(m, 2, bodies)) == "b2"
    assert mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, sim._mjid(m, {"solid": 1}, bodies)) == "b1"


# ============================================ force FEA depuis les soudures
def test_fea_force_from_weld_takes_worst_scenario_and_sums_at_same_scenario():
    res = {"scenarios": {
        "a": {"weld_peak_n": {"l1": [10.0, 0.5], "l2": [4.0, 0.5]}},
        "b": {"weld_peak_n": {"l1": [8.0, 0.5], "l2": [9.0, 0.5]}},
        "chute": {"weld_peak_n": {"l1": [300.0, 0.1]}}}}
    F, src = sim.fea_force({"name": "x", "force_from_weld": "l1", "from_scenarios": ["a", "b"]}, res)
    assert F == 10.0 and "(a)" in src
    F, src = sim.fea_force({"name": "x", "force_from_weld": ["l1", "l2"], "share": 0.5,
                            "from_scenarios": ["a", "b"]}, res)
    assert F == 8.5 and "(b)" in src          # 17 N au même scénario b, pas 10 + 9


def test_fea_force_from_weld_unknown_name_stops():
    with pytest.raises(SystemExit):
        sim.fea_force({"name": "x", "force_from_weld": "nope"}, {"scenarios": {"a": {"weld_peak_n": {}}}})


def test_fea_force_fixed_and_pivot():
    assert sim.fea_force({"force_n": 12}, {})[0] == 12
    res = {"scenarios": {"s": {"pivot_peak_n": {"crochet 1": 20.0}}}}
    assert sim.fea_force({"force_from_pivot": "crochet"}, res)[0] == 10.0


def test_fea_force_from_weld_max_of_identical_parts():
    res = {"scenarios": {"a": {"weld_peak_n": {"l1": [10.0, 0.5], "l2": [14.0, 0.5]}}}}
    F, src = sim.fea_force({"name": "x", "force_from_weld": ["l1", "l2"], "combine": "max"}, res)
    assert F == 14.0 and "plus chargée" in src


def test_box_mask_accepts_two_supports():
    pts = np.array([[0, 0, 0], [5, 0, 0], [10, 0, 0]], float)
    two = [[[-1, -1, -1], [1, 1, 1]], [[9, -1, -1], [11, 1, 1]]]
    assert sim.box_mask(pts, two).tolist() == [True, False, True]
    assert sim.box_mask(pts, two[0]).tolist() == [True, False, False]


def test_drop_force_energy():
    # h = 0 : charge posée d'un coup, 2 × le poids ; sinon m·g·(1 + √(1 + 2kh/mg))
    assert sim.drop_force(1.0, 0.0, 10.0) == pytest.approx(2 * 9.81)
    w = 1.88 * 9.81
    assert sim.drop_force(1.88, 50, 16.0) == pytest.approx(w * (1 + math.sqrt(1 + 2 * 16 * 50 / w)))
    assert sim.fea_force({"name": "x", "drop": {"mass_kg": 1, "height_mm": 1}}, {})[0] == 1.0


def test_dropped_payload_is_not_lost_after_its_expected_fall():
    mujoco = pytest.importorskip("mujoco")
    m = mujoco.MjModel.from_xml_string(
        '<mujoco><worldbody><geom type="plane" size="1 1 .1"/><body name="ref" pos=".5 0 0"><geom size=".01" contype="0" conaffinity="0"/></body>'
        '<body name="pl_b" pos="0 0 .07"><freejoint/><geom type="box" size=".02 .02 .02"/></body>'
        '</worldbody></mujoco>')
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    start = {"b": d.xpos[2] * 1000}
    ref = (1, d.xipos[1] * 1000)
    for _ in range(40):                      # en pleine chute : pas encore « perdue »
        mujoco.mj_step(m, d)
    assert sim._payload_state(m, d, {"payloads": [{"name": "b", "drop_mm": 50}]}, start, ref)["b"]["drift_mm"] < 1
    for _ in range(2000):
        mujoco.mj_step(m, d)
    fell = sim._payload_state(m, d, {"payloads": [{"name": "b"}]}, start, ref)["b"]["drift_mm"]
    ok = sim._payload_state(m, d, {"payloads": [{"name": "b", "drop_mm": 50}]}, start, ref)["b"]["drift_mm"]
    assert fell == pytest.approx(50, abs=2) and ok < 2
