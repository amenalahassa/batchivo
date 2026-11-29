"""Croquis 2D coté du porteur pliable d'escalade, v2 (/preflight sketch).

Épine à fentes + modules accrochés (sac, téléphone, gourde, écouteurs), parois rabattables à
mi-hauteur au moins, anse à deux montants plantés aux bouts de l'épine.
Toutes les cotes viennent de preflight/work/porteur-escalade/params.yaml.
Une cote "[À PRÉCISER]" est dessinée en pointillé et étiquetée « ? ».
Vues : face (déplié), dessus (épine et modules), détail de côté d'un module (relevé / replié).
"""

import math
from pathlib import Path

import yaml
from build123d import (
    Circle,
    Compound,
    Draft,
    Edge,
    ExportDXF,
    ExportSVG,
    LineType,
    Location,
    Pos,
    Text,
    Unit,
)
from build123d_drafting import Dimension

ROOT = Path(__file__).resolve().parents[3]
PARAMS = ROOT / "preflight" / "work" / "porteur-escalade" / "params.yaml"
OUT = Path(__file__).resolve().parent / "exports"
UNKNOWN = "[À PRÉCISER]"

p = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))


def known(v):
    return not (isinstance(v, str) and UNKNOWN in v)


# --- Grandeurs dérivées -----------------------------------------------------------------------
c = p["clearance"]["slide"]["value"]
w = p["wall"]["value"]
floor = p["floor"]["value"]
ratio = p["wall_height_ratio"]["value"]
gap = p["module_gap"]["value"]
sp = p["spine"]
sp_w, sp_t = sp["width"]["value"], sp["thickness"]["value"]
slot_l, slot_w, pitch = sp["slot"]["length"], sp["slot"]["width"], sp["slot"]["pitch"]
seg_max = sp["segment_max"]["value"]
flap_t = p["flap"]["thickness"]["value"]
h = p["handle"]
up_b, up_t = h["upright_section"]["width"], h["upright_section"]["height"]
grip_d = h["grip_diameter"]["value"]
hand = h["hand_clearance"]["value"]
grip_joint_known = known(h["grip_joint"]["value"])

base = sp_t + floor  # fond du module : rainure de l'épine + fond
mods = []
x = up_b + gap  # zone du montant à chaque bout
for mdef in p["modules"]:
    ix, iy = (v + 2 * c for v in mdef["footprint"])
    ox, oy = ix + 2 * w, iy + 2 * w
    wall_h = base + ratio * mdef["height"]
    mods.append(dict(d=mdef, x0=x, ox=ox, oy=oy, ix=ix, iy=iy, wall_h=wall_h,
                     top=base + mdef["height"]))
    x += ox + gap
spine_len = x + up_b - gap + gap
n_seg = math.ceil(spine_len / seg_max)
seg_len = spine_len / n_seg
z_obj = max(m["top"] for m in mods)
z_grip = z_obj + hand + grip_d / 2
upright_len = z_grip - sp_t
link_len = upright_len / 2
Ymax = max(m["oy"] for m in mods)

draft = Draft(font_size=4.0, decimal_precision=1, display_units=False)
solid, dashed, notes, dims = [], [], [], []


def seg(a, b, dash=False):
    (dashed if dash else solid).append(Edge.make_line(a, b))


def rect(x0, y0, x1, y1, dash=False):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    for a, b in zip(pts, pts[1:]):
        seg(a, b, dash)


def circle(x, y, r, dash=False):
    (dashed if dash else solid).extend(Circle(r).moved(Location((x, y))).edges())


def note(txt, x, y, size=4.0):
    notes.append(Pos(x, y) * Text(txt, font_size=size, align=None))


def dim(a, b, side, dist, label=None):
    dims.append(Dimension(a, b, side=side, distance=dist, draft=draft, label=label))


# --- Vue de face (XZ), déplié --------------------------------------------------------------------
rect(0, 0, spine_len, sp_t)  # épine (au sol, logée sous les modules)
for k in range(1, n_seg):
    seg((k * seg_len, 0), (k * seg_len, sp_t), dash=True)
for m in mods:
    x0, x1 = m["x0"], m["x0"] + m["ox"]
    rect(x0, 0, x1, m["wall_h"])  # module : fond + parois relevées
    seg((x0 + w, base), (x1 - w, base))  # fond intérieur
    rect(x0 + w + c, base, x1 - w - c, m["top"], dash=True)  # objet
    note(m["d"]["id"], x0 + 2, m["wall_h"] + 4, 3.5)
    dim((x1, 0), (x1, m["wall_h"]), "right", 4)
for xp in (0, spine_len - up_b):  # montants à genouillère
    rect(xp, sp_t, xp + up_b, sp_t + link_len)
    rect(xp, sp_t + link_len, xp + up_b, z_grip)
    circle(xp + up_b / 2, sp_t + link_len, 2.5)
rect(0, z_grip - grip_d / 2, spine_len, z_grip + grip_d / 2)  # barre de préhension
if not grip_joint_known:
    seg((spine_len / 2, z_grip - grip_d / 2), (spine_len / 2, z_grip + grip_d / 2), dash=True)
    note("jonction ?", spine_len / 2 + 3, z_grip + grip_d / 2 + 3, 3.5)
dim((0, 0), (spine_len, 0), "below", 14)
dim((0, 0), (0, z_grip), "left", 14)
dim((spine_len + 18, z_obj), (spine_len + 18, z_grip - grip_d / 2), "right", 4)
note("FACE — déplié ; parois ≥ mi-hauteur de chaque objet ; la main glisse sur la barre "
     "jusqu'au point d'équilibre", 0, z_grip + grip_d / 2 + 18, 5)

# --- Vue de dessus (XY) : épine à fentes et emprise des modules --------------------------------
oy0 = -Ymax / 2 - 140
yc = oy0  # axe de l'épine
rect(0, yc - sp_w / 2, spine_len, yc + sp_w / 2)
xs = up_b + gap + pitch / 2
while xs + slot_l / 2 < spine_len - up_b - gap:
    rect(xs - slot_l / 2, yc - slot_w / 2, xs + slot_l / 2, yc + slot_w / 2)
    xs += pitch
for k in range(1, n_seg):
    seg((k * seg_len, yc - sp_w / 2), (k * seg_len, yc + sp_w / 2), dash=True)
    note("joint", k * seg_len + 2, yc + sp_w / 2 + 3, 3.5)
for m in mods:
    x0 = m["x0"]
    rect(x0, yc - m["oy"] / 2, x0 + m["ox"], yc + m["oy"] / 2, dash=True)
    if m["d"]["shape"] == "round":
        circle(x0 + m["ox"] / 2, yc, m["ix"] / 2, dash=True)
    else:
        rect(x0 + w, yc - m["iy"] / 2, x0 + w + m["ix"], yc + m["iy"] / 2, dash=True)
dim((0, yc - Ymax / 2), (spine_len, yc - Ymax / 2), "below", 10)
dim((spine_len, yc - sp_w / 2), (spine_len, yc + sp_w / 2), "right", 8)
dim((up_b + gap + pitch / 2 - slot_l / 2, yc + slot_w / 2),
    (up_b + gap + pitch / 2 + slot_l / 2, yc + slot_w / 2), "above", 26)
dim((up_b + gap + pitch / 2, yc - slot_w / 2), (up_b + gap + 3 * pitch / 2, yc - slot_w / 2),
    "below", 26)
bag = mods[0]
dim((bag["x0"], yc + bag["oy"] / 2), (bag["x0"] + bag["ox"], yc + bag["oy"] / 2), "above", 6)
note(f"DESSUS — épine en {n_seg} segments de {seg_len:.1f} ; fentes pour les crochets des "
     "modules ; modules en pointillé", 0, yc + Ymax / 2 + 22, 5)

# --- Détail de côté (YZ) d'un module (sac) : relevé et replié -----------------------------------
dx = spine_len + 70
ylo, yhi = dx, dx + bag["oy"]
ymid = (ylo + yhi) / 2
rect(ylo, 0, yhi, base)  # fond
rect(ymid - sp_w / 2, 0, ymid + sp_w / 2, sp_t, dash=True)  # épine dans la rainure
for sx in (-1, 1):  # crochets dans les fentes
    hx = ymid + sx * (slot_w / 2 + 6)
    seg((ymid + sx * 4, sp_t), (ymid + sx * 4, sp_t - 5))
rect(ylo, base, ylo + flap_t, bag["wall_h"])  # volets relevés
rect(yhi - flap_t, base, yhi, bag["wall_h"])
rect(ylo + w + c, base, yhi - w - c, bag["top"], dash=True)  # sac
circle(ylo, base, 1.5)
circle(yhi, base, 1.5)
dim((ylo, 0), (yhi, 0), "below", 10)
dim((yhi, 0), (yhi, bag["wall_h"]), "right", 6)
dim((ylo, base), (ylo, bag["top"]), "left", 8)
note("charnière", ylo - 30, base + 3, 3.5)
note("CÔTÉ — module sac relevé", ylo, bag["top"] + 14, 5)
fold_h = base + 4 * flap_t  # pire cas : quatre volets empilés à plat
rect(ylo, -70, yhi, -70 + fold_h)
for k in range(4):
    seg((ylo + 2, -70 + base + k * flap_t), (yhi - 2, -70 + base + k * flap_t), dash=True)
dim((yhi, -70), (yhi, -70 + fold_h), "right", 6)
note("CÔTÉ — module sac replié (4 volets à plat, pire cas)", ylo, -70 + fold_h + 10, 4)

# --- Export ---------------------------------------------------------------------------------------
OUT.mkdir(exist_ok=True)
layers = (("solid", solid, 0.35, LineType.CONTINUOUS), ("dashed", dashed, 0.3, LineType.DASHED),
          ("annot", notes + dims, 0.18, LineType.CONTINUOUS))
svg = ExportSVG(unit=Unit.MM, line_weight=0.35, margin=10)
dxf = ExportDXF(unit=Unit.MM)
for name, shapes, lw, lt in layers:
    svg.add_layer(name, line_weight=lw, line_type=lt)
    svg.add_shape(Compound(children=shapes), layer=name)
    dxf.add_layer(name, line_type=lt)
    dxf.add_shape(Compound(children=shapes), layer=name)
svg.write(OUT / "porteur-escalade_sketch.svg")
dxf.write(OUT / "porteur-escalade_sketch.dxf")

for m in mods:
    print(f"{m['d']['id']:8s} module {m['ox']:.1f} x {m['oy']:.1f}, paroi {m['wall_h']:.1f}, "
          f"objet jusqu'à {m['top']:.1f}")
print(f"épine {spine_len:.1f} en {n_seg} segments de {seg_len:.1f} ; barre à z={z_grip:.1f} ; "
      f"biellette {link_len:.1f} ; module sac replié {fold_h:.1f}")
