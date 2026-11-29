"""Croquis 2D coté du porte-sac v3 (conception de l'utilisateur, exportée de Fusion).

Vues projetées (lignes cachées éliminées) de la vraie géométrie : face, dessus, côté, et détail de
l'articulation (axe + bague). Cotes hors-tout mesurées ; cotes de conception lues dans les
paramètres Fusion (params.json). Sortie : exports/porte-sac-v3_sketch.{svg,dxf}.
"""

import json
from pathlib import Path

from build123d import (
    Compound,
    Draft,
    ExportDXF,
    ExportSVG,
    LineType,
    Pos,
    Text,
    Unit,
    import_step,
    import_stl,
)
from build123d_drafting import Dimension

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "preflight" / "work" / "porte-sac-v3" / "source"
OUT = Path(__file__).resolve().parent / "exports"
P = json.loads((SRC / "params.json").read_text(encoding="utf-8"))
mm = {k: v["mm"] for k, v in P.items()}

asm = import_step(SRC / "porte-sac-v3.step")
bb = asm.bounding_box()
draft = Draft(font_size=4.0, decimal_precision=1, display_units=False)
visible, hidden, annot = [], [], []
GAP = 60


def project(shape, origin, up, place):
    """Projette `shape` vu depuis `origin` (direction vers le centre), place la vue en `place`."""
    vis, hid = shape.project_to_viewport(origin, viewport_up=up)
    vb = Compound(children=list(vis)).bounding_box()
    dx, dy = place[0] - vb.min.X, place[1] - vb.min.Y
    visible.extend(e.moved(Pos(dx, dy, 0)) for e in vis)
    hidden.extend(e.moved(Pos(dx, dy, 0)) for e in hid)
    return vb.size.X, vb.size.Y


def note(txt, x, y, size=4.5):
    annot.append(Pos(x, y) * Text(txt, font_size=size, align=None))


def dim(a, b, side, dist, label=None):
    annot.append(Dimension(a, b, side=side, distance=dist, draft=draft, label=label))


c = bb.center()
far = 2000
# Vue de face : on regarde selon -X (longueur Y à l'horizontale, hauteur Z verticale)
w1, h1 = project(asm, (c.X + far, c.Y, c.Z), (0, 0, 1), (0, 0))
dim((0, 0), (w1, 0), "below", 12)
dim((0, 0), (0, h1), "left", 12)
note("FACE — téléphone | cage repliable (ciseaux) | gourde", 0, h1 + 14, 5)

# Vue de dessus : on regarde selon -Z
w2, h2 = project(asm, (c.X, c.Y, c.Z + far), (1, 0, 0), (0, -h1 - GAP - 150))
y2 = -h1 - GAP - 150
dim((0, y2), (w2, y2), "below", 12)
dim((w2, y2), (w2, y2 + h2), "right", 12)
note("DESSUS — ciseaux à 70° (A1), cage pour le sac", 0, y2 + h2 + 10, 5)

# Vue de côté : on regarde selon -Y
w3, h3 = project(asm, (c.X, c.Y + far, c.Z), (0, 0, 1), (w1 + GAP + 40, 0))
x3 = w1 + GAP + 40
dim((x3, 0), (x3 + w3, 0), "below", 12)
note("CÔTÉ", x3, h1 + 14, 5)

# Détail de l'articulation, échelle 4:1 (axe à tête + bague)
S = 4
# les maillages STL ne se projettent pas : on prend les solides B-rep de l'assemblage
by_vol = sorted(asm.solids(), key=lambda s: s.volume)
pin = next(s for s in by_vol if abs(s.volume / 1000 - 1.77) < 0.02).scale(S)
cap = next(s for s in by_vol if abs(s.volume / 1000 - 0.77) < 0.02).scale(S)
pin = pin.moved(Pos(-pin.bounding_box().center()))
cap = cap.moved(Pos(-cap.bounding_box().center()))
xd, yd = x3, y2
wp, hp = project(pin, (0, far, 0), (0, 0, 1), (xd, yd))
wc, hc = project(cap, (0, far, 0), (0, 0, 1), (xd + wp + 40, yd))
note(f"DÉTAIL 4:1 — axe : base Ø{mm['D1']:.1f}, col Ø5,7 (mesuré), tête Ø10,95 (mesuré)",
     xd, yd + max(hp, hc) + 22, 4.5)
note(f"bague : passage Ø6,3 (mesuré) ; congé des axes O2 = {mm['O2']} ; jeu col/bague 0,3",
     xd, yd + max(hp, hc) + 12, 4.5)
dim((xd, yd), (xd + wp, yd), "below", 10, f"Ø{wp / S:.1f}")
dim((xd + wp, yd), (xd + wp, yd + hp), "right", 8, f"{hp / S:.1f}")

# Cartouche des paramètres Fusion utiles
lines = [f"{k} = {v['expression']}  ({v['mm']:.2f} mm){'  ' + v['comment'] if v['comment'] else ''}"
         for k, v in P.items() if k not in ("A1",)]
lines.append(f"A1 = {P['A1']['expression']}  (angle de mouvement)")
for i, t in enumerate(lines):
    note(t, 0, y2 - 40 - i * 6, 3.5)
note("PARAMÈTRES FUSION (Climbing Bag Holder_v3, version 19)", 0, y2 - 30, 4.5)

OUT.mkdir(exist_ok=True)
svg = ExportSVG(unit=Unit.MM, line_weight=0.25, margin=10)
dxf = ExportDXF(unit=Unit.MM)
for name, shapes, lw, lt in (("visible", visible, 0.3, LineType.CONTINUOUS),
                             ("hidden", hidden, 0.15, LineType.ISO_DASH),
                             ("annot", annot, 0.18, LineType.CONTINUOUS)):
    svg.add_layer(name, line_weight=lw, line_type=lt)
    svg.add_shape(shapes, layer=name)
    dxf.add_layer(name, line_type=lt)
    dxf.add_shape(shapes, layer=name)
svg.write(OUT / "porte-sac-v3_sketch.svg")
dxf.write(OUT / "porte-sac-v3_sketch.dxf")
print("hors-tout", [round(v, 1) for v in (bb.size.X, bb.size.Y, bb.size.Z)],
      "vues", [round(v, 1) for v in (w1, h1, w2, h2, w3, h3)])
