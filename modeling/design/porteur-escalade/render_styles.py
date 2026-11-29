"""Planche de comparaison des styles du porteur v4 : rendus couleur (pyvista, hors écran).

Lit exports/styles/<style>_<groupe>.step (écrits par porteur-escalade.py --styles) et écrit
preflight/work/porteur-escalade/styles/<style>.png et la planche styles_v4.png.
"""

import sys
from pathlib import Path

import numpy as np
import pyvista as pv
from build123d import import_step

HERE = Path(__file__).resolve().parent
SRC = HERE / "exports" / "styles"
DST = HERE.parents[2] / "preflight" / "work" / "porteur-escalade" / "styles"

STYLES = {
    "A_prise": ("A · Prise", "formes douces de prise d'escalade",
                {"cadre": "#d8c3a0", "bras": "#c4552f", "modules": "#efe4cf"}),
    "B_alpin": ("B · Alpin", "chanfreins, ajours triangulés",
                {"cadre": "#3b3f45", "bras": "#f07a1a", "modules": "#5b6068"}),
    "C_mousqueton": ("C · Mousqueton", "deux tons, boucles de sangle",
                     {"cadre": "#1f5fa8", "bras": "#f2c230", "modules": "#2f78c8"}),
    "D_sommet": ("D · Sommet", "montants en pics, silhouette de montagne",
                 {"cadre": "#f1f1ee", "bras": "#2f6b4a", "modules": "#e4e6e1"}),
}
B_COLS = {"cadre": "#3b3f45", "bras": "#f07a1a", "modules": "#5b6068", "sangle": "#d8cfb8",
          "obj_bag": "#f3efe6", "obj_bottle": "#4f9ad6", "obj_phone": "#1c1c1e", "obj_earbuds": "#fafafa"}
MOTIFS = {
    "M_topo": ("1 · Courbes de niveau", "fentes qui suivent les lignes d'un sommet", B_COLS),
    "M_crete": ("2 · Crête", "silhouettes de sommets (celles de D), en rangées", B_COLS),
    "M_prises": ("3 · Prises", "formes de prises posées comme sur un pan", B_COLS),
    "M_mousqueton": ("4 · Mousqueton", "contours de mousquetons, doigt marqué", B_COLS),
}
STYLES.update(MOTIFS)
VIEWS = {"iso": ((420, -560, 420), (0, 0, 75)), "dessus": ((60, -120, 700), (0, 0, 75)),
         "detail": ((330, -330, 260), (95, -80, 125)), "face": ((260, -620, 260), (-20, -110, 55)),
         "genou": ((150, -95, 90), (81, -8, 12)),
         "sangle": ((620, -380, 330), (0, 0, 140)),
         "contexte": ((640, -200, 330), (0, 15, 90))}


def mesh(shape, tol=0.15):
    verts, tris = shape.tessellate(tol, 0.3)
    pts = np.array([(v.X, v.Y, v.Z) for v in verts])
    faces = np.hstack([[3, *t] for t in tris])
    return pv.PolyData(pts, faces).compute_normals(feature_angle=35)


def render(style, view, out, size=(900, 700), zoom=None):
    _, _, cols = STYLES[style]
    pl = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background("#ffffff")
    for g, c in cols.items():
        f = SRC / f"{style}_{g}.step"
        if f.exists():
            pl.add_mesh(mesh(import_step(str(f))), color=c, smooth_shading=True, specular=0.25,
                        ambient=0.25, diffuse=0.8)
    pos, focal = VIEWS[view]
    pl.camera_position = [pos, focal, (0, 0, 1)]
    if view == "detail":
        pl.camera.zoom(1.6)
    elif view == "face":
        pl.camera.zoom(1.9)
    elif view == "genou":
        pl.camera.zoom(2.6)
    else:
        pl.reset_camera()
        pl.camera.zoom(zoom or 1.15)
    pl.enable_anti_aliasing("ssaa")
    pl.screenshot(str(out))
    pl.close()


def main():
    DST.mkdir(parents=True, exist_ok=True)
    only = [a for a in sys.argv[1:] if not a.startswith("--")] or list(STYLES)
    if any(a.endswith("board") for a in sys.argv):
        return
    for st in only:
        for v in VIEWS:
            render(st, v, DST / f"{st}_{v}.png")
            print(st, v)


if __name__ == "__main__":
    main()


def board(out, styles=None, views=("iso", "dessus", "detail"), title=None):
    """Planche : une ligne par style (iso, dessus, détail), titre et description."""
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt

    styles = styles or {k: v for k, v in STYLES.items() if k not in MOTIFS}
    fig, axs = plt.subplots(len(styles), len(views), figsize=(5 * len(views), 4.2 * len(styles)), squeeze=False)
    for r, (st, (name, desc, cols)) in enumerate(styles.items()):
        for c, v in enumerate(views):
            ax = axs[r][c]
            ax.imshow(mpimg.imread(DST / f"{st}_{v}.png"))
            ax.set_xticks([]), ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_visible(False)
            ax.set_title({"iso": "vue 3/4", "dessus": "dessus (plateau)", "detail": "détail montant", "face": "face avant (module)", "genou": "genou (clip)", "sangle": "sangle en Y", "contexte": "en situation"}[v], fontsize=10)
        axs[r][0].set_ylabel(f"{name}\n{desc}", fontsize=13, rotation=0, ha="right", va="center", labelpad=10)
    fig.suptitle(title or "Porteur pliable escalade v4 : propositions de style (géométrie fonctionnelle identique)",
                 fontsize=15)
    fig.tight_layout()
    fig.savefig(out, dpi=90)


if __name__ == "__main__" and "--board" in sys.argv:
    board(DST.parent / "styles_v4.png")
if __name__ == "__main__" and "--motif-board" in sys.argv:
    board(DST.parent / "motifs_v4.png", MOTIFS, ("iso", "face", "dessus"),
          "Style retenu (formes A, couleurs B) : motifs d'ajours escalade à choisir")
if __name__ == "__main__" and "--final-board" in sys.argv:
    board(DST.parent / "design_v4_final.png", {"M_prises": ("Retenu", "formes A, couleurs B, prises", B_COLS)},
          ("sangle", "face", "genou"), "Porteur v4 : style retenu, sangle en Y, modules, clip du genou")
