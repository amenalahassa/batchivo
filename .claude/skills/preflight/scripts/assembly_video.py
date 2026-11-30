"""/preflight simulate — vidéos du test d'agencement : chaque pièce amovible se pose, puis s'enlève.

Rendu cinématique (pas de physique) avec MuJoCo : chaque pièce est un corps « mocap » placé à la
main. Pour une étape amovible de `sequence` :
1. la pièce part du bout de son geste (hors du produit) et le parcourt à l'envers : le montage ;
2. une pause en place ;
3. elle refait son geste : le retrait.
Les pièces posées avant elle sont en gris, la quincaillerie en noir, la pièce qui bouge en orange ;
les pièces posées après elle ne sont pas montrées (on démonte dans l'ordre inverse).

Une vidéo par étape (`<dossier>/<n>_<nom>.mp4`) et un JSON à côté (durée, repères « en place »,
« début du retrait », verdict de assembly.py), au format des vidéos de `sim.py` pour Batchivo.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np
import trimesh

GRAY, ORANGE, BLACK = "0.72 0.74 0.77 1", "0.88 0.48 0.22 1", "0.15 0.15 0.15 1"


def _slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:40]


def _quat(R: np.ndarray) -> np.ndarray:
    q = trimesh.transformations.quaternion_from_matrix(np.vstack([np.c_[R, [0, 0, 0]], [0, 0, 0, 1]]))
    return q  # (w, x, y, z), l'ordre de MuJoCo


def build_xml(meshes: dict, mesh_dir: Path, width: int, height: int) -> tuple[str, list[str]]:
    mesh_dir.mkdir(parents=True, exist_ok=True)
    assets, bodies, names = [], [], []
    for k, (name, m) in enumerate(meshes.items()):
        f = mesh_dir / f"m{k:02d}.stl"
        m.export(f)
        assets.append(f'<mesh name="m{k:02d}" file="{f.name}" scale=".001 .001 .001"/>')
        bodies.append(f'<body name="p{k:02d}" mocap="true"><geom type="mesh" mesh="m{k:02d}" '
                      f'contype="0" conaffinity="0" rgba="{GRAY}"/></body>')
        names.append(name)
    xml = f"""<mujoco>
  <compiler meshdir="{mesh_dir.as_posix()}"/>
  <visual><global offwidth="{width}" offheight="{height}"/>
    <headlight ambient=".45 .45 .45" diffuse=".55 .55 .55" specular=".1 .1 .1"/></visual>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1=".93 .95 .97" rgb2=".7 .74 .8" width="64" height="64"/>
    {''.join(assets)}</asset>
  <worldbody>
    <light pos="0.3 -0.4 1.5" dir="-0.2 0.3 -1" directional="true" diffuse=".6 .6 .6"/>
    {''.join(bodies)}
  </worldbody>
</mujoco>"""
    return xml, names


def _frames_for_step(poses: list[np.ndarray], fps: int, move_s: float, hold_s: float):
    """Indices de poses : aller à l'envers (montage), pause, retour (retrait)."""
    n = max(2, int(move_s * fps))
    idx = np.linspace(len(poses) - 1, 0, n).round().astype(int)
    hold = [0] * int(hold_s * fps)
    back = idx[::-1]
    return list(idx) + hold + list(back), len(idx), len(idx) + len(hold)


def render_videos(cfg: dict, base: Path, res: dict, out: Path, fps: int = 30,
                  width: int = 960, height: int = 540) -> list[Path]:
    import imageio.v2 as iio
    import mujoco

    from assembly import hardware_meshes, load_parts, path_poses, verdict

    meshes = load_parts(cfg, base)
    hw = hardware_meshes(cfg)
    meshes.update(hw)
    out.mkdir(parents=True, exist_ok=True)
    xml, names = build_xml(meshes, out / "meshes", width, height)
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    renderer = mujoco.Renderer(m, height=height, width=width)
    cam = mujoco.MjvCamera()
    vc = cfg.get("video", {})
    cam.azimuth, cam.elevation = vc.get("azimuth", 135), vc.get("elevation", -25)
    lo = np.min([mm.bounds[0] for mm in meshes.values()], axis=0)
    hi = np.max([mm.bounds[1] for mm in meshes.values()], axis=0)
    span = float(np.linalg.norm(hi - lo)) / 1000
    st, sd = cfg.get("step_mm", 0.5), cfg.get("step_deg", 1.0)
    files, placed = [], set(hw)
    steps = {r["name"]: r for r in res["steps"]}
    for k, s in enumerate(cfg["sequence"]):
        group = set(s["parts"])
        if not (s.get("removable") and s.get("path")):
            placed |= group
            continue
        poses = [T for T, _ in path_poses(s["path"], st, sd)]
        seq, t_in, t_out = _frames_for_step(poses, fps, vc.get("move_s", 2.0), vc.get("hold_s", 0.8))
        moving = [i for i, n in enumerate(names) if n in group]
        visible = {i for i, n in enumerate(names) if n in placed or n in group}
        for i in range(len(names)):
            m.geom_rgba[i] = [float(c) for c in (ORANGE if i in moving else BLACK if names[i] in hw
                                                 else GRAY).split()]
            if i not in visible:
                m.geom_rgba[i][3] = 0.0
        center = np.mean([meshes[names[i]].bounds.mean(axis=0) for i in moving], axis=0) / 1000
        cam.lookat[:] = center
        cam.distance = vc.get("distance_factor", 1.3) * span
        f = out / f"{k:02d}_{_slug(s['name'])}.mp4"
        with iio.get_writer(f, fps=fps, codec="libx264", quality=7, macro_block_size=1) as w:
            for pi in seq:
                T = poses[pi]
                for i in moving:
                    d.mocap_pos[i] = T[:3, 3] / 1000
                    d.mocap_quat[i] = _quat(T[:3, :3])
                mujoco.mj_forward(m, d)
                renderer.update_scene(d, camera=cam)
                w.append_data(renderer.render())
        for i in moving:  # remettre en place pour les étapes suivantes
            d.mocap_pos[i] = 0
            d.mocap_quat[i] = [1, 0, 0, 0]
        g, why = verdict(steps[s["name"]])
        meta = {"scenario": f"montage_{_slug(s['name'])}", "variant": "montage", "fps": fps,
                "duration_s": round(len(seq) / fps, 2),
                "camera": {"azimuth": cam.azimuth, "elevation": cam.elevation},
                "results": {"gesture": s.get("gesture"), "verdict": g, "detail": why},
                "events": [{"t": round(t_in / fps, 2), "kind": "placed", "label": "en place"},
                           {"t": round(t_out / fps, 2), "kind": "release", "label": "début du retrait"}]}
        f.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        files.append(f)
        placed |= group
    renderer.close()
    return files
