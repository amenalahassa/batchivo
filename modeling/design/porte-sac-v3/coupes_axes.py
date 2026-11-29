"""Coupes horizontales des pièces d'articulation du v3 : diamètres des cercles par hauteur."""
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "preflight" / "work" / "porte-sac-v3" / "source" / "stl"


def rings(m, z):
    sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        return []
    out = []
    for e in sec.discrete:
        c = e[:, :2].mean(axis=0)
        r = np.linalg.norm(e[:, :2] - c, axis=1)
        kind = "cercle" if r.std() < 0.05 * r.mean() else "contour"
        out.append(f"{kind} c=({c[0]:.1f},{c[1]:.1f}) "
                   + (f"Ø{2 * r.mean():.2f}" if kind == "cercle" else
                      f"{np.ptp(e[:, 0]):.1f}x{np.ptp(e[:, 1]):.1f}"))
    return out


for name, axis_up in [("Axe_Bot_Axe_Bot", None), ("Axe_Top_Axe_Top", None),
                      ("Width_Axe_connector_Corps1", None), ("Side_Connector_Corps1", None),
                      ("Bone_Corps1", None), ("Top_Support_Corps1", None)]:
    m = trimesh.load(SRC / f"{name}.stl", force="mesh")
    # axe des pivots = dimension qui vaut 15 ou 7.5 et apparaît sur un disque : on prend Z Fusion
    lo, hi = m.bounds[:, 2]
    print(f"== {name} bounds={m.bounds.round(2).tolist()}")
    for z in np.linspace(lo + 0.05, hi - 0.05, 9):
        print(f"  z={z:7.2f}: " + " | ".join(rings(m, z)))
