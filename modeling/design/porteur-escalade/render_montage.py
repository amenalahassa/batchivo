"""Planche « montage » du porteur v4 : coupes 2D tirées de la CAO, pour montrer comment se posent le
plateau (baïonnette, version clip) et un module.

Chaque coupe est l'intersection d'une pièce avec une tranche fine ; les contours sont tracés en
matplotlib, cadre en gris, plateau en orange, module en bleu, quincaillerie en noir.
Sortie : preflight/work/porteur-escalade/design/montage.png
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from build123d import Box, Pos, import_step  # noqa: E402
from matplotlib.patches import Polygon as MPoly  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "preflight" / "work" / "porteur-escalade" / "design"
GRAY, ORANGE, BLUE = "#aeb6bf", "#e07b39", "#3f8fbf"


def solids(d):
    return import_step(str(HERE / d / "porteur-escalade.step")).solids()


def cut(shape, axis, at, shift=(0, 0, 0)):
    """Contours de la coupe de `shape` par le plan axis = at, en coordonnées 2D du plan."""
    big = 2000
    size = {"x": (0.02, big, big), "y": (big, 0.02, big)}[axis]
    pos = {"x": (at, 0, 0), "y": (0, at, 0)}[axis]
    sl = Pos(*shift) * shape & (Pos(*pos) * Box(*size))
    polys = []
    for f in (sl.faces() if sl is not None else []):
        n = f.normal_at()
        if abs(n.X if axis == "x" else n.Y) < 0.9:
            continue
        for k, wire in enumerate([f.outer_wire()] + list(f.inner_wires())):
            pts = []
            for e in wire.edges():
                for t in range(9):
                    p = e.position_at(t / 8)
                    pts.append((p.Y, p.Z) if axis == "x" else (p.X, p.Z))
            polys.append((pts, k > 0))
    return polys


def draw(ax, polys, color):
    for pts, hole in polys:
        ax.add_patch(MPoly(pts, closed=True, fc="white" if hole else color, ec="black", lw=0.4))


def panel(ax, title, xlim, ylim, items):
    for polys, color in items:
        draw(ax, polys, color)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=9, loc="left")
    ax.tick_params(labelsize=7)


def main():
    b, c = solids("exports"), solids("exports_clip")
    face_av, face_ar, tray = b[0], b[1], b[10]
    fig, axs = plt.subplots(3, 2, figsize=(13, 10.5))
    y_t = -77.5                                            # tranche : bride avant et dents
    panel(axs[0, 0], "1. Baïonnette verrouillée (coupe à y = -77,5, vue de l'avant)\n"
          "les dents orange passent SOUS le rebord gris", (-95, 95), (8, 30),
          [(cut(face_av, "y", y_t), GRAY), (cut(tray, "y", y_t), ORANGE)])
    panel(axs[0, 1], "2. Pose : plateau poussé de 12,2 mm vers la gauche\n"
          "chaque dent est en face d'une encoche : on pose, puis on glisse à droite",
          (-95, 95), (8, 30),
          [(cut(face_av, "y", y_t), GRAY), (cut(tray, "y", y_t, (-12.2, 0, 0)), ORANGE)])
    xc = 0.2                                               # tranche au milieu d'une dent
    panel(axs[1, 0], "3. Baïonnette, coupe de côté (x = 0,2)\n"
          "dent sous le rebord avant et arrière ; cran de 0,5 mm qui tient en place",
          (-95, 95), (-2, 30),
          [(cut(face_av, "x", xc), GRAY), (cut(face_ar, "x", xc), GRAY), (cut(tray, "x", xc), ORANGE)])
    xclip = 35.0                                           # tranche dans le bec de la languette
    panel(axs[1, 1], "4. Version clip, coupe à x = 35 : crochet devant, languette derrière\n"
          "on pousse le poussoir vers l'avant, le bec sort de sous le rebord",
          (-95, 95), (-2, 40),
          [(cut(c[0], "x", xclip), GRAY), (cut(c[1], "x", xclip), GRAY), (cut(c[10], "x", xclip), ORANGE)])
    xm = 60.0                                              # tranche au milieu d'un crochet de module
    panel(axs[2, 0], "5. Crochet de module, en place (coupe x = 60)\n"
          "le crochet repose au fond de la fente, son rebord descend derrière l'âme",
          (-100, -78), (125, 158), [(cut(face_av, "x", xm), GRAY), (cut(b[12], "x", xm), BLUE)])
    panel(axs[2, 1], "6. Soulevé de 2,5 mm : le rebord passe la fente, on tire vers soi",
          (-100, -78), (125, 158),
          [(cut(face_av, "x", xm), GRAY), (cut(b[12], "x", xm, (0, 0, 2.5)), BLUE)])
    fig.tight_layout()
    f = OUT / "montage.png"
    fig.savefig(f, dpi=130)
    print(f)


if __name__ == "__main__":
    main()
