"""Croquis 2D coté du porteur pliable d'escalade, v3 : cube à armature (/preflight sketch).

D'après le croquis main de l'utilisateur (2026-11-29) : armature ouverte à nœuds articulés aux
coins, sac à magnésie en haut tenu par un anneau, compartiment bas à porte (écouteurs, brosse,
clés), poches extérieures amovibles (téléphone à gauche, gourde à droite), écrasement à plat en
parallélogramme verrouillé par des jambes de force, portage par sangle.
Toutes les cotes viennent de preflight/work/porteur-escalade/params.yaml (blocs v2 + `cube`).
Repère monde : X largeur (gauche → droite), Y profondeur (avant −, arrière +), Z hauteur, origine
au centre du plateau bas, au sol. Vues verticales = coupes au plan médian des objets (Y = 0 pour
la face, X = 0 pour le côté) ; les montants, situés derrière le plan de coupe, sont vus.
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
    Rectangle,
    Rot,
    Text,
    Unit,
)
from build123d_drafting import Dimension

ROOT = Path(__file__).resolve().parents[3]
PARAMS = ROOT / "preflight" / "work" / "porteur-escalade" / "params.yaml"
OUT = Path(__file__).resolve().parent / "exports"
UNKNOWN = "[À PRÉCISER]"

p = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))
cb = p["cube"]
mod = {m["id"]: m for m in p["modules"]}


def known(v):
    return not (isinstance(v, str) and UNKNOWN in v)


# --- Grandeurs dérivées -----------------------------------------------------------------------
c = p["clearance"]["slide"]["value"]
w = p["wall"]["value"]
fl = p["floor"]["value"]
ratio = p["wall_height_ratio"]["value"]
ps = cb["post_section"]["value"]
pg = cb["post_gap"]["value"]
low_h = cb["lower_height"]["value"]
ring_ratio = cb["bag_ring_ratio"]["value"]
kg = cb["pocket_gap"]["value"]
brace = cb["brace_reach"]["value"]
strap_known = known(cb["strap_width"]["value"])

bag, phone, bottle, buds = mod["bag"], mod["phone"], mod["bottle"], mod["earbuds"]
I = bag["footprint"][0] + 2 * c          # intérieur du cube = sac + jeu
T = I + 2 * w                            # plateau
hT = T / 2
rim_top = fl + ratio * mod[cb["rim_object"]["value"]]["height"]
z_mid0, z_mid1 = fl + low_h, fl + low_h + fl
bag_z0, bag_z1 = z_mid1, z_mid1 + bag["height"]
z_ring1 = z_mid1 + ring_ratio * bag["height"]
z_ring0 = z_ring1 - fl
# pivots des montants (axe Y), montants à bouts arrondis rayon ps/2, posés au sol
zb, zm, zr = ps / 2, (z_mid0 + z_mid1) / 2, z_ring1 - ps / 2
xp = hT - ps / 2                         # axe X des montants
yp0, yp1 = hT + pg, hT + pg + ps         # montants à l'extérieur des plateaux (avant/arrière)

# poche gourde (droite, ronde) et poche téléphone (gauche, étui vertical)
rb_in = bottle["footprint"][0] / 2 + c
rb_out = rb_in + w
xb = hT + kg + w + rb_in                 # centre de la gourde
wb = fl + ratio * bottle["height"]
ph_t, ph_w = phone["footprint"][0] + 2 * c, phone["footprint"][1] + 2 * c
xph1 = -(hT + kg + w)                    # face intérieure côté cube
xph0 = xph1 - ph_t
wph = fl + ratio * phone["height"]
hook_t = fl                              # crochet posé sur la rive du plateau milieu

# berceau des écouteurs, contre la rive gauche du plateau bas
bd_t, bd_w = buds["footprint"][0] + 2 * c, buds["footprint"][1] + 2 * c
xbd0 = -hT + w
xbd1 = xbd0 + bd_t

# --- Formes (Sketch) ----------------------------------------------------------------------------


def R(x0, y0, x1, y1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2) * Rectangle(x1 - x0, y1 - y0)


def C(x, y, r):
    return Pos(x, y) * Circle(r)


def bar(a, b, t):
    """Barre d'épaisseur t entre les centres a et b, bouts arrondis."""
    (x0, y0), (x1, y1) = a, b
    L = math.hypot(x1 - x0, y1 - y0)
    ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
    s = Pos((x0 + x1) / 2, (y0 + y1) / 2) * Rot(0, 0, ang) * Rectangle(L, t)
    return s + C(x0, y0, t / 2) + C(x1, y1, t / 2)


def tray_bottom_face(dx=0.0, dz=0.0):
    s = R(-hT, 0, hT, fl) + R(-hT, fl, -hT + w, rim_top) + R(hT - w, fl, hT, rim_top)
    return Pos(dx, dz) * s


def tray_mid_face(dx=0.0, dz=0.0):
    return Pos(dx, dz) * R(-hT, z_mid0, hT, z_mid1)


def ring_face(dx=0.0, dz=0.0):
    return Pos(dx, dz) * (R(-hT, z_ring0, -I / 2, z_ring1) + R(I / 2, z_ring0, hT, z_ring1))


# Vue de face (coupe Y = 0), axes (X, Z)
face_parts = {
    "plateau_bas": tray_bottom_face(),
    "berceau_ecouteurs": R(xbd1, fl, xbd1 + w, rim_top),
    "plateau_milieu": tray_mid_face(),
    "anneau": ring_face(),
    "montant_bas_g": bar((-xp, zb), (-xp, zm), ps),
    "montant_bas_d": bar((xp, zb), (xp, zm), ps),
    "montant_haut_g": bar((-xp, zm), (-xp, zr), ps),
    "montant_haut_d": bar((xp, zm), (xp, zr), ps),
    "jambe_de_force_g": bar((-xp + ps / 2, zb + brace), (-xp + ps / 2 + brace, zb), ps / 2),
    "jambe_de_force_d": bar((xp - ps / 2, zb + brace), (xp - ps / 2 - brace, zb), ps / 2),
    "poche_gourde": R(xb - rb_out, 0, xb + rb_out, fl) + R(xb - rb_out, fl, xb - rb_in, wb)
    + R(xb + rb_in, fl, xb + rb_out, wb) + R(hT - 2 * w, z_mid1, xb - rb_in, z_mid1 + hook_t),
    "poche_tel": R(xph0 - w, 0, xph1 + w, fl) + R(xph0 - w, fl, xph0, wph)
    + R(xph1, fl, xph1 + w, wph) + R(xph1, z_mid1, -hT + 2 * w, z_mid1 + hook_t),
}
face_objs = {
    "bag": R(-bag["footprint"][0] / 2, bag_z0, bag["footprint"][0] / 2, bag_z1),
    "bottle": R(xb - bottle["footprint"][0] / 2, fl, xb + bottle["footprint"][0] / 2,
                fl + bottle["height"]),
    "phone": R(xph0 + c, fl, xph1 - c, fl + phone["height"]),
    "earbuds": R(xbd0 + c, fl, xbd1 - c, fl + buds["height"]),
}

# Vue de côté (coupe X = 0), axes (Y, Z)
side_parts = {
    "plateau_bas": R(-hT, 0, hT, fl) + R(hT - w, fl, hT, rim_top),
    "porte": R(-hT, fl, -hT + w, rim_top),
    "plateau_milieu": R(-hT, z_mid0, hT, z_mid1),
    "anneau": R(-hT, z_ring0, -I / 2, z_ring1) + R(I / 2, z_ring0, hT, z_ring1),
    "montant_bas_av": R(-yp1, 0, -yp0, zm + ps / 2),
    "montant_bas_ar": R(yp0, 0, yp1, zm + ps / 2),
    "montant_haut_av": R(-yp1, zm - ps / 2, -yp0, z_ring1),
    "montant_haut_ar": R(yp0, zm - ps / 2, yp1, z_ring1),
}
side_objs = {"bag": R(-bag["footprint"][0] / 2, bag_z0, bag["footprint"][0] / 2, bag_z1)}

# Vue de dessus, axes (X, Y)
top_parts = {
    "anneau": R(-hT, -hT, hT, hT) - C(0, 0, I / 2),
    "rails_sangle": R(-hT, hT - w, hT, hT) + R(-hT, -hT, hT, -hT + w),
    "poche_gourde": C(xb, 0, rb_out) - C(xb, 0, rb_in),
    "poche_tel": R(xph0 - w, -ph_w / 2 - w, xph1 + w, ph_w / 2 + w) - R(xph0, -ph_w / 2, xph1, ph_w / 2),
    "berceau_ecouteurs": R(xbd0, -bd_w / 2 - w, xbd1 + w, -bd_w / 2) + R(xbd0, bd_w / 2, xbd1 + w, bd_w / 2 + w)
    + R(xbd1, -bd_w / 2, xbd1 + w, bd_w / 2),
}
for sx in (-1, 1):
    for sy in (-1, 1):
        top_parts[f"montant_{'g' if sx < 0 else 'd'}_{'av' if sy < 0 else 'ar'}"] = R(
            sx * xp - ps / 2, sy * (yp0 + yp1) / 2 - ps / 2, sx * xp + ps / 2, sy * (yp0 + yp1) / 2 + ps / 2)
top_objs = {
    "bag": C(0, 0, bag["footprint"][0] / 2),
    "bottle": C(xb, 0, bottle["footprint"][0] / 2),
    "phone": R(xph0 + c, -phone["footprint"][1] / 2, xph1 - c, phone["footprint"][1] / 2),
    "earbuds": R(xbd0 + c, -buds["footprint"][1] / 2, xbd1 - c, buds["footprint"][1] / 2),
}

VIEWS = {
    "face": {"axes": ("X", "Z"), "parts": face_parts, "objects": face_objs},
    "cote": {"axes": ("Y", "Z"), "parts": side_parts, "objects": side_objs},
    "dessus": {"axes": ("X", "Y"), "parts": top_parts, "objects": top_objs},
}

# --- État replié : parallélogramme, tous les montants basculent vers +X -----------------------
# Le plateau milieu descend jusqu'à poser sur le rebord du plateau bas ; l'anneau pose sur le
# plateau milieu. Mouvement rigide autour des pivots (zb, zm, zr) ; poches et objets retirés.
L1, L2 = zm - zb, zr - zm
zm_f = rim_top + (zm - z_mid0)
dz1 = zm_f - zb
dx1 = math.sqrt(L1 ** 2 - dz1 ** 2)
zr_f = (rim_top + fl) + (zr - z_ring0)
dz2 = zr_f - zm_f
dx2 = math.sqrt(L2 ** 2 - dz2 ** 2)
FOLDED = {"face": {"axes": ("X", "Z"), "parts": {
    "plateau_bas": tray_bottom_face(),
    "plateau_milieu": tray_mid_face(dx1, zm_f - zm),
    "anneau": ring_face(dx1 + dx2, zr_f - zr),
    "montant_bas_g": bar((-xp, zb), (-xp + dx1, zm_f), ps),
    "montant_bas_d": bar((xp, zb), (xp + dx1, zm_f), ps),
    "montant_haut_g": bar((-xp + dx1, zm_f), (-xp + dx1 + dx2, zr_f), ps),
    "montant_haut_d": bar((xp + dx1, zm_f), (xp + dx1 + dx2, zr_f), ps),
}, "objects": {}}}
fold_parts = list(FOLDED["face"]["parts"].values())
fold_H = max(s.bounding_box().max.Y for s in fold_parts) - min(s.bounding_box().min.Y for s in fold_parts)
fold_L = max(s.bounding_box().max.X for s in fold_parts) - min(s.bounding_box().min.X for s in fold_parts)

SERVES = {
    "R1": ["anneau", "plateau_milieu"],
    "R2": ["poche_tel"],
    "R3": ["poche_gourde"],
    "R4": ["plateau_bas", "berceau_ecouteurs", "porte"],
    "R5": ["montant_bas_g", "montant_bas_d", "montant_haut_g", "montant_haut_d",
           "jambe_de_force_g", "jambe_de_force_d"],
    "R6": ["rails_sangle"],
    "R7": ["porte"],
    "R8": ["poche_tel", "poche_gourde"],
    "I1": ["anneau", "poche_gourde", "poche_tel", "berceau_ecouteurs", "plateau_bas"],
    "I2": ["rails_sangle"],
    "I5": ["poche_gourde", "poche_tel", "plateau_bas"],
}
HANDLE = "rails_sangle"

JOINTS = {}
for side, sx in (("g", -1), ("d", 1)):
    JOINTS[f"pivot_bas_{side}"] = {"kind": "hinge", "parts": [f"montant_bas_{side}"],
                                   "point": (sx * xp, 0, zb), "axis": (0, 1, 0),
                                   "range": (0, round(90 - math.degrees(math.asin(dz1 / L1)), 1))}
    JOINTS[f"pivot_milieu_{side}"] = {"kind": "hinge", "parts": [f"montant_haut_{side}", "plateau_milieu"],
                                      "point": (sx * xp, 0, zm), "axis": (0, 1, 0), "range": (0, 90)}
    JOINTS[f"pivot_haut_{side}"] = {"kind": "hinge", "parts": ["anneau"],
                                    "point": (sx * xp, 0, zr), "axis": (0, 1, 0), "range": (0, 90)}
JOINTS["porte"] = {"kind": "hinge", "parts": ["porte"], "point": (0, -hT, fl),
                   "axis": (1, 0, 0), "range": (0, 90)}

# Centre de gravité des objets (vue de dessus) : où le coulisseau de sangle se place
masses = {"bag": bag["mass"], "bottle": bottle["mass"], "phone": phone["mass"], "earbuds": buds["mass"]}
M = sum(masses.values())
cg_x = sum(masses[k] * top_objs[k].center().X for k in masses) / M

OPEN_ITEMS = [
    f"anneau du sac à mi-hauteur du sac ({ring_ratio:g} × {bag['height']} mm, règle utilisateur) : "
    "le sac dépasse de 80 mm au-dessus du cube ; à monter au ras du sac si tu le veux entièrement dedans",
    f"hauteur du compartiment bas {low_h} mm (design) : écouteurs debout ; brosse et clés à vérifier",
    f"sangle : deux coulisseaux sur les rives avant/arrière de l'anneau, à l'aplomb du CdG "
    f"des objets (x = {cg_x:.1f} mm, gourde à droite) ; largeur de sangle ?",
    "liaison des montants bas et haut au pivot milieu : chape (fourche) à choisir au design",
    "jambe de force : verrou par goupille ou clip au pied ; à éprouver (choc 1,22 m)",
    "porte = rebord avant du plateau bas rabattable ; verrou à choisir",
    "accroche des poches : crochet posé sur la rive du plateau milieu + appui au sol ; "
    "glissière ou clip à choisir au design",
    "plié : sac, poches et objets retirés avant pliage",
]

# --- Dessin SVG / DXF ---------------------------------------------------------------------------
draft = Draft(font_size=4.0, decimal_precision=1, display_units=False)
solid, dashed, notes, dims = [], [], [], []


def place(shapes, dx, dy, dash=False):
    for s in shapes:
        (dashed if dash else solid).extend(e.moved(Location((dx, dy, 0))) for e in s.edges())


def note(txt, x, y, size=4.0):
    notes.append(Pos(x, y) * Text(txt, font_size=size, align=None))


def dim(a, b, side, dist, label=None):
    dims.append(Dimension(a, b, side=side, distance=dist, draft=draft, label=label))


x_min, x_max = xph0 - w, xb + rb_out

# Face (0, 0)
place(face_parts.values(), 0, 0)
place(face_objs.values(), 0, 0, dash=True)
for n, o in face_objs.items():
    b = o.bounding_box()
    note(n, b.min.X + 2, b.max.Y + 3, 3.5)
for x in (-xp, xp):
    for z in (zb, zm, zr):
        solid.extend(Circle(p["handle"]["pivot_hole"]["value"] / 2).moved(Location((x, z))).edges())
strap_top = z_ring1 + 60
for sy in (-1, 1):  # sangle (vue de face : les deux brins se confondent)
    dashed.append(Edge.make_line((cg_x, z_ring1), (cg_x + sy * 0.01, strap_top)))
note("sangle" + ("" if strap_known else " (largeur ?)") + f" - coulisseau à x = {cg_x:.0f} (CdG)",
     x_min - 75, strap_top + 6, 3.5)
note("<- jambe de force", -xp + ps / 2 + brace + 14, fl + 8, 3.0)
dim((x_min, 0), (x_max, 0), "below", 22)
dim((-hT, 0), (hT, 0), "below", 10)
dim((-hT, z_mid1), (-hT, z_ring1), "left", 26)
dim((-hT + w, fl), (-hT + w, rim_top), "left", 14, )
dim((xb + rb_out, 0), (xb + rb_out, wb), "right", 8)
dim((xph0 - w, 0), (xph0 - w, wph), "left", 8)
dim((hT, z_mid1), (hT, z_mid0 - low_h + fl), "right", 4, label=f"{low_h:g}")
note("FACE (coupe Y = 0) - déplié ; objets en pointillé ; anneau à mi-hauteur du sac ; "
     "poches amovibles accrochées au plateau milieu", x_min, bag_z1 + 30, 5)

# Côté : à droite de la face
DX_S = x_max + 120
place(side_parts.values(), DX_S, 0)
place(side_objs.values(), DX_S, 0, dash=True)
dim((DX_S - yp1, 0), (DX_S + yp1, 0), "below", 10)
dim((DX_S - I / 2, z_ring1), (DX_S + I / 2, z_ring1), "above", 8, label=f"Ø {I:.1f}")
dim((DX_S - yp1, 0), (DX_S - yp1, z_ring1), "left", 12)
note("<- porte", DX_S - hT + w + 4, rim_top + 6, 3.5)
note("CÔTÉ (coupe X = 0) - porte du bas avant, rabattable", DX_S - yp1, bag_z1 + 30, 5)

# Dessus : sous la face (1er dièdre)
DY_T = -(hT + 140)
place(top_parts.values(), 0, DY_T)
place(top_objs.values(), 0, DY_T, dash=True)
dim((x_min, DY_T - yp1), (x_max, DY_T - yp1), "below", 14)
dim((x_max, DY_T - yp1), (x_max, DY_T + yp1), "right", 10)
dim((-I / 2, DY_T), (I / 2, DY_T), "above", 4, label=f"Ø {I:.1f}")
note("rails de sangle (avant / arrière)", -hT, DY_T + hT + 16, 3.5)
note("DESSUS - anneau, nœuds aux 4 coins, poches gauche et droite", x_min, DY_T + yp1 + 30, 5)

# Replié : sous la vue de côté
DX_F, DY_F = 0, DY_T - yp1 - 110
place(fold_parts, DX_F, DY_F)
fx0 = DX_F + min(s.bounding_box().min.X for s in fold_parts)
fz0 = DY_F + min(s.bounding_box().min.Y for s in fold_parts)
dim((fx0, fz0), (fx0 + fold_L, fz0), "below", 10)
dim((fx0 + fold_L, fz0), (fx0 + fold_L, fz0 + fold_H), "right", 8)
note("REPLIÉ (face) - parallélogramme écrasé, poches retirées", fx0, fz0 + fold_H + 18, 5)

OUT.mkdir(exist_ok=True)
layers = (("solid", solid, 0.35, LineType.CONTINUOUS), ("dashed", dashed, 0.3, LineType.DASHED),
          ("annot", notes + dims, 0.18, LineType.CONTINUOUS))
if __name__ != "__bench__":
    svg = ExportSVG(unit=Unit.MM, line_weight=0.35, margin=10)
    dxf = ExportDXF(unit=Unit.MM)
    for name, shapes, lw, lt in layers:
        svg.add_layer(name, line_weight=lw, line_type=lt)
        svg.add_shape(Compound(children=shapes), layer=name)
        dxf.add_layer(name, line_type=lt)
        dxf.add_shape(Compound(children=shapes), layer=name)
    svg.write(OUT / "porteur-escalade_sketch_v3.svg")
    dxf.write(OUT / "porteur-escalade_sketch_v3.dxf")

print(f"cube plateau {T:.1f} ; hors-tout X {x_max - x_min:.1f} (poches) ; Y {2 * yp1:.1f} ; "
      f"anneau à z={z_ring1:.1f} ; sac jusqu'à {bag_z1:.1f}")
print(f"poche gourde Ø{2 * rb_out:.1f} paroi {wb:.1f} ; poche tél {ph_t + 2 * w:.1f}×{ph_w + 2 * w:.1f} "
      f"paroi {wph:.1f} ; rebord bas {rim_top:.1f}")
print(f"replié {fold_L:.1f} × {fold_H:.1f} (face) × {2 * yp1:.1f} ; CdG objets x={cg_x:.1f}")

# --- Contrôle de mise en page (cotes et étiquettes) -------------------------------------------
# Même contrôle que lint_drawing de build123d-mcp en mode session (helpers build123d_drafting),
# appliqué ici car le serveur n'exécute pas ce script (imports de fichiers bloqués).
if __name__ != "__bench__":
    import warnings

    OBST = []  # boîtes des segments du dessin (une courbe est découpée, sa boîte entière masquerait tout)
    for e in solid:
        pts = [e.position_at(t / 24) for t in range(25)]
        OBST += [(min(a.X, b.X), min(a.Y, b.Y), max(a.X, b.X), max(a.Y, b.Y)) for a, b in zip(pts, pts[1:])]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from build123d_drafting import find_interferences, lint_drawing

        LINT = list(lint_drawing(dims)) + list(find_interferences(dims + notes, obstacles=OBST))
    for i in LINT:
        print(f"LINT {i.severity}: {i.code} - {i.message}")
    print(f"LINT total {len(LINT)}")
