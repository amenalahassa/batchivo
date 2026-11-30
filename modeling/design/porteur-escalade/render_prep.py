"""Maillages pour les rendus Blender du porteur (/preflight render), version 2 (goupilles).

Écrit renders/mesh/<pose>/<groupe>__<nom>.stl :
- pose « ouvert » : l'assemblage tel qu'exporté (exports_pin/porteur-escalade.step), plus la
  sangle et les objets portés (volumes de substitution du croquis, à leur vraie place) ;
- pose « plie » : mêmes pièces repliées par des mouvements rigides. Les faces se rapprochent
  jusqu'au pivot replié (|y| = y_end du croquis), chaque maillon tourne autour de son pivot de
  face, le genou rentre vers le centre ; le plateau du sac est retiré (on plie à vide).

Groupes = couleurs : cadre, bras, modules, sangle, obj_<objet>.
"""

import math
import os
from pathlib import Path

os.environ.setdefault("PORTEUR_PIVOT", "pin")

import numpy as np  # noqa: E402
import porteur_escalade_v4_geom as G  # noqa: E402
import trimesh  # noqa: E402
from build123d import export_stl, import_step  # noqa: E402

HERE = Path(__file__).resolve().parent
STEP = HERE / "exports_pin" / "porteur-escalade.step"
OUT = HERE / "renders" / "mesh"

# ordre des solides du STEP (codes_pin.yaml) : nom, groupe, côté (−1 avant, +1 arrière, 0 bras)
ORDER = (["face_av", "face_ar"]
         + [f"{a}_{m}" for a in ("bras_bas_g", "bras_bas_d", "bras_haut_g", "bras_haut_d")
            for m in ("av", "ar")]
         + ["plateau", "module_tel", "module_ecouteurs", "module_gourde"]
         + [f"goupille_{k}_{a}" for a in ("bras_bas_g", "bras_bas_d", "bras_haut_g", "bras_haut_d")
            for k in ("face_av", "face_ar", "genou")])


def to_mesh(shape):
    tmp = OUT / "_tmp.stl"
    export_stl(shape, str(tmp), tolerance=0.05, angular_tolerance=0.2)
    m = trimesh.load_mesh(tmp)
    tmp.unlink()
    return m


def group(name):
    if name.startswith(("face", "plateau")):
        return "cadre"
    if name.startswith("module"):
        return "modules"
    return "bras"


def fold_transforms():
    """Mouvements rigides de la pose repliée, par nom de pièce."""
    # |y| du pivot replié (croquis), plus 2,7 mm : avec les modules, la simulation du pliage
    # s'arrête là (encombrement 160,7 mm) ; au-delà, les maillons hauts avant mordent dans les
    # modules avant
    yk = G.Yfold - G.w - G.pg - G.lw / 2 + 2.7
    dy = G.Yp - yk                                  # chaque face avance de dy vers le centre
    dx = math.sqrt(G.Yp ** 2 - yk ** 2)             # le genou rentre de dx
    T = {}

    def move(v):
        M = np.eye(4)
        M[:3, 3] = v
        return M

    def rot_about(px, py, ang):
        return (move((px, py, 0)) @ trimesh.transformations.rotation_matrix(ang, (0, 0, 1))
                @ move((-px, -py, 0)))

    T["face_av"] = T["module_tel"] = T["module_ecouteurs"] = move((0, dy, 0))
    T["face_ar"] = T["module_gourde"] = move((0, -dy, 0))
    for a, (s, _, _) in G.ARMS.items():
        x = s * G.Xp
        # maillon avant : de (0, +Yp) à (−s·dx, +yk) depuis le pivot avant
        a_av = math.atan2(yk, -s * dx) - math.pi / 2
        T[f"{a}_av"] = rot_about(x, -yk, a_av) @ move((0, dy, 0))
        # maillon arrière : de (0, −Yp) à (−s·dx, −yk) depuis le pivot arrière
        a_ar = math.atan2(-yk, -s * dx) + math.pi / 2
        T[f"{a}_ar"] = rot_about(x, yk, a_ar) @ move((0, -dy, 0))
        T[f"goupille_face_av_{a}"] = T["face_av"]
        T[f"goupille_face_ar_{a}"] = T["face_ar"]
        T[f"goupille_genou_{a}"] = T[f"{a}_av"]
    return T


def main():
    sol = import_step(str(STEP)).solids()
    assert len(sol) == len(ORDER), (len(sol), len(ORDER))
    parts = {n: to_mesh(s) for n, s in zip(ORDER, sol)}
    extra = {"sangle__anneaux": to_mesh(G.SOLIDS["anneaux_sangle"])}
    for i, s in enumerate(G.leg_solids()):
        extra[f"sangle__patte_{i}"] = to_mesh(s)
    objs = {f"obj_{k.split('_')[0]}__{k}": to_mesh(s) for k, s in G.OBJ_SOLIDS.items()}

    d = OUT / "ouvert"
    d.mkdir(parents=True, exist_ok=True)
    for n, m in parts.items():
        m.export(d / f"{group(n)}__{n}.stl")
    for n, m in {**extra, **objs}.items():
        m.export(d / f"{n}.stl")

    d = OUT / "plie"
    d.mkdir(parents=True, exist_ok=True)
    T = fold_transforms()
    for n, m in parts.items():
        if n == "plateau":
            continue
        mm = m.copy()
        mm.apply_transform(T[n])
        mm.export(d / f"{group(n)}__{n}.stl")
    print("ouvert", len(parts) + len(extra) + len(objs), "plié", len(parts) - 1)


if __name__ == "__main__":
    main()
