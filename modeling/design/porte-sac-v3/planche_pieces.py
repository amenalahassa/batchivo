"""Planche de contrôle : chaque pièce unique du v3 (STL Fusion) en vue iso et en coupe médiane."""
from pathlib import Path

import matplotlib
import numpy as np
import trimesh

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "preflight" / "work" / "porte-sac-v3" / "source" / "stl"
OUT = ROOT / "preflight" / "work" / "porte-sac-v3" / "check"
files = sorted(SRC.glob("*.stl"))
fig = plt.figure(figsize=(18, 4.2 * len(files) / 2))
light = np.array([0.4, -0.5, 0.75]) / np.linalg.norm([0.4, -0.5, 0.75])
for i, f in enumerate(files):
    m = trimesh.load(f, force="mesh")
    m.apply_translation(-m.bounds.mean(axis=0))
    ax = fig.add_subplot(len(files) // 2 + 1, 4, 2 * i + 1, projection="3d")
    shade = 0.35 + 0.65 * np.clip(m.face_normals @ light, 0, 1)
    pc = Poly3DCollection(m.triangles, facecolors=np.c_[shade * 0.55, shade * 0.62, shade * 0.7], linewidths=0)
    ax.add_collection3d(pc)
    r = m.extents.max() / 2
    for setter in (ax.set_xlim, ax.set_ylim, ax.set_zlim):
        setter(-r, r)
    ax.view_init(25, -60)
    ax.set_axis_off()
    ax.set_title(f"{f.stem}  {m.extents.round(1)}", fontsize=8)
    # coupe médiane perpendiculaire à la plus petite dimension
    axis = int(np.argmin(m.extents))
    normal = np.eye(3)[axis]
    sec = m.section(plane_origin=[0, 0, 0], plane_normal=normal)
    ax2 = fig.add_subplot(len(files) // 2 + 1, 4, 2 * i + 2)
    if sec is not None:
        planar, _ = sec.to_planar()
        for e in planar.discrete:
            ax2.plot(e[:, 0], e[:, 1], "k-", lw=0.7)
    ax2.set_aspect("equal")
    ax2.set_title(f"coupe médiane ⟂ {'XYZ'[axis]} (mm)", fontsize=8)
    ax2.tick_params(labelsize=6)
    ax2.grid(True, lw=0.2)
fig.tight_layout()
fig.savefig(OUT / "planche_pieces.png", dpi=80)
print(OUT / "planche_pieces.png")
