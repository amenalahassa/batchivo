"""Croquis coté du porteur pliable d'escalade, v4 : cage à bras pliants (/preflight sketch).

Retour utilisateur du 2026-11-29 :
- la pièce centrale ne contient que le sac ; les modules (téléphone, écouteurs, gourde) s'accrochent
  dans des fentes, sur les deux faces rigides seulement (avant et arrière) ;
- les étages bas et haut suivent le système de l'image 2 : barre rigide en U + bras à genou qui se
  replie dans le U ; les deux faces rigides se rapprochent et la cage s'aplatit ;
- un plateau accroché aux barres basses (non pliables) porte le sac ;
- pivots : vis M3 + écrou ; objets : pire cas de l'intention.

Toutes les cotes viennent de preflight/work/porteur-escalade/params.yaml (blocs v2 + `v4`).
Repère : X le long des barres rigides, Y de l'avant (−) vers l'arrière (+), Z vers le haut,
origine au centre, au sol. Chaque pièce est décrite par des blocs (contour XY, z bas, z haut) :
la même description produit les solides 3D projetés (vues du dessin, lignes cachées éliminées)
et les coupes 2D lues par le contrôle de concept (VIEWS).
"""

import math
from pathlib import Path

import yaml
from build123d import (
    Box,
    Circle,
    Compound,
    Cylinder,
    Draft,
    Edge,
    ExportDXF,
    ExportSVG,
    LineType,
    Pos,
    Rectangle,
    Rot,
    Text,
    Unit,
    extrude,
)
from build123d_drafting import Dimension

ROOT = Path(__file__).resolve().parents[3]
PARAMS = ROOT / "preflight" / "work" / "porteur-escalade" / "params.yaml"
OUT = Path(__file__).resolve().parent / "exports"
UNKNOWN = "[À PRÉCISER]"

p = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))
v4 = p["v4"]
mod = {m["id"]: m for m in p["modules"]}


def known(v):
    return not (isinstance(v, str) and UNKNOWN in v)


# --- Grandeurs dérivées -------------------------------------------------------------------------
cl = p["clearance"]["slide"]["value"]          # 0,2 glissant
pg = v4["layer_gap"]["value"]                  # 0,3 entre couches
w = p["wall"]["value"]                         # 2,7
fl = p["floor"]["value"]
ratio = p["wall_height_ratio"]["value"]
lw, lh = v4["link_width"]["value"], v4["link_height"]["value"]
pw = v4["post_width"]["value"]
hc = v4["hook_clearance"]["value"]
slot = p["spine"]["slot"]
slot_l, slot_w = slot["length"], slot["width"]
slot_x = v4["slot_x"]["value"]
hook_len = slot_l - 2 * hc
hook_h = slot_w - 2 * hc
bag, phone, bottle, buds = mod["bag"], mod["phone"], mod["bottle"], mod["earbuds"]

hI = (bag["footprint"][0] + 2 * cl) / 2        # demi-intérieur 75,2
cheek = v4["tray_cheeks"]["value"]
Xp = hI + (w + cl if cheek else 0) + lw / 2    # axe des bras (X)
Yp = hI + lw / 2                               # pivots des bras (Y) = longueur d'un maillon
Yw_in = Yp + lw / 2 + pg                       # face intérieure de l'âme du U
Yw_out = Yw_in + w
Xb = Xp + lw / 2 + pg                          # demi-longueur des barres
H_ch = 2 * w + 2 * lh + 3 * pg                 # hauteur du U
LA, LB = (w + pg, w + pg + lh), (w + 2 * pg + lh, w + 2 * pg + 2 * lh)   # couches des bras
tray_z0, tray_z1 = H_ch, H_ch + fl
bag_z0, bag_z1 = tray_z1, tray_z1 + bag["height"]
# étage haut : son dessus arrive aux 4/5 de la hauteur du sac (choix utilisateur)
top_ratio = v4["top_level_ratio"]["value"]
z_top = tray_z1 + top_ratio * bag["height"] - (2 * w + 2 * lh + 3 * pg)
Z_max = z_top + H_ch
web_mid = w + (H_ch - 2 * w) / 2               # milieu de l'âme, depuis le bas du U
Yfold = Yw_out - hI                            # profondeur d'une face repliée (U fermé)

draft = Draft(font_size=4.0, decimal_precision=1, display_units=False)


# --- Contours 2D -------------------------------------------------------------------------------
def R(x0, y0, x1, y1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2) * Rectangle(x1 - x0, y1 - y0)


def C(x, y, r):
    return Pos(x, y) * Circle(r)


def stadium(a, b, t):
    (x0, y0), (x1, y1) = a, b
    L = math.hypot(x1 - x0, y1 - y0)
    ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
    return (Pos((x0 + x1) / 2, (y0 + y1) / 2) * Rot(0, 0, ang) * Rectangle(L, t)
            + C(x0, y0, t / 2) + C(x1, y1, t / 2))


# --- Pièces : listes de blocs (contour XY, z0, z1) ---------------------------------------------
PARTS: dict[str, list] = {}
OBJS: dict[str, list] = {}
FACE_OF: dict[str, int] = {}       # -1 face avant, +1 face arrière (mouvement de repli)


def block(part, fp, z0, z1, face=0):
    PARTS.setdefault(part, []).append((fp, z0, z1))
    if face:
        FACE_OF[part] = face


def ys(f, a, b):
    """Intervalle |y| ∈ [a, b] du côté f (−1 avant, +1 arrière)."""
    return (-b, -a) if f < 0 else (a, b)


LEVELS = (("bas", 0.0), ("haut", z_top))
for f, fn in ((-1, "av"), (1, "ar")):
    for lv, z0 in LEVELS:
        name = f"barre_{lv}_{fn}"
        y0, y1 = ys(f, hI, Yw_out)
        block(name, R(-Xb, y0, Xb, y1), z0, z0 + w, f)                     # bride basse
        block(name, R(-Xb, y0, Xb, y1), z0 + H_ch - w, z0 + H_ch, f)       # bride haute
        a0, a1 = ys(f, Yw_in, Yw_out)
        block(name, R(-Xb, a0, Xb, a1), z0 + w, z0 + H_ch - w, f)          # âme (fentes en 3D)
    for s, sn in ((-1, "g"), (1, "d")):
        y0, y1 = ys(f, hI, Yw_out)
        block(f"montant_{sn}_{fn}", R(s * Xb if s > 0 else -Xb - pw, y0,
                                      s * Xb + pw if s > 0 else -Xb, y1), 0, Z_max, f)

# bras à genou : maillon avant + maillon arrière, couche A à gauche, B à droite
ARMS = {}
for lv, z0 in LEVELS:
    for s, sn in ((-1, "g"), (1, "d")):
        la = LA if s < 0 else LB
        name = f"bras_{lv}_{sn}"
        pf, pb, kn = (s * Xp, -Yp), (s * Xp, Yp), (s * Xp, 0.0)
        ARMS[name] = (s, z0 + la[0], z0 + la[1])
        block(name, stadium(pf, kn, lw), z0 + la[0], z0 + la[1])
        block(name, stadium(kn, pb, lw), z0 + la[0], z0 + la[1])

# plateau du sac : plaque sur les brides hautes des barres basses, crochets sous ces brides,
# joues latérales (côtés des bras) jusqu'à mi-hauteur du sac
ty = Yw_in - cl
tx = Xp - lw / 2 - cl
hk = v4["tray_hook_x"]["value"] / 2
reach = v4["tray_hook_reach"]["value"]
block("plateau", R(-tx, -ty, tx, ty), tray_z0, tray_z1)
for f in (-1, 1):
    a0, a1 = ys(f, hI - cl - w, hI - cl)
    block("plateau", R(-hk, a0, hk, a1), H_ch - w - pg - w, tray_z0)               # jambe
    b0, b1 = ys(f, hI - cl - w, hI - cl + reach)
    block("plateau", R(-hk, b0, hk, b1), H_ch - w - pg - w, H_ch - w - cl)        # pied
if cheek:
    for s in (-1, 1):
        block("plateau", R(min(s * hI, s * (hI + w)), -(hI - cl), max(s * hI, s * (hI + w)),
                           hI - cl), tray_z1, tray_z1 + ratio * bag["height"])


# modules : plaque arrière + crochets dans les fentes haute et basse + poche
def hooks(part, f, xs):
    for x in xs:
        z = z_top + web_mid
        t0, t1 = ys(f, Yw_in - 2 * w, Yw_out + cl)
        block(part, R(x - hook_len / 2, t0, x + hook_len / 2, t1), z - hook_h / 2, z + hook_h / 2)
        l0, l1 = ys(f, Yw_in - 2 * w, Yw_in - cl)
        block(part, R(x - hook_len / 2, l0, x + hook_len / 2, l1), z_top + w + 1, z + hook_h / 2)
        z = web_mid
        k0, k1 = ys(f, Yw_in + cl, Yw_out + cl)
        block(part, R(x - hook_len / 2, k0, x + hook_len / 2, k1), z - hook_h / 2, z + hook_h / 2)


plate0, plate1 = Yw_out + cl, Yw_out + cl + w
plate_top = z_top + web_mid + hook_h / 2


def pocket(part, f, x0, ix, iy, wall_h, xs):
    """Poche rectangulaire ix (X) × iy (Y) contre la face f, à partir de x0."""
    x1 = x0 + ix + 2 * w
    b0, b1 = ys(f, plate0, plate1)
    block(part, R(x0, b0, x1, b1), 0, plate_top)
    y0, y1 = ys(f, plate1, plate1 + iy + w)
    block(part, R(x0, y0, x1, y1), 0, fl)
    block(part, R(x0, y0, x0 + w, y1), fl, wall_h)
    block(part, R(x1 - w, y0, x1, y1), fl, wall_h)
    o0, o1 = ys(f, plate1 + iy, plate1 + iy + w)
    block(part, R(x0, o0, x1, o1), fl, wall_h)
    hooks(part, f, xs)
    return (x0 + w + cl, ys(f, plate1 + cl, plate1 + iy - cl))


# téléphone et écouteurs devant (f = −1), gourde derrière (f = +1) ; les fentes sont les mêmes
ph_ix, ph_iy = phone["footprint"][1] + 2 * cl, phone["footprint"][0] + 2 * cl
bd_ix, bd_iy = buds["footprint"][1] + 2 * cl, buds["footprint"][0] + 2 * cl
x_ph0 = -Xb + w
xph, yph = pocket("module_tel", -1, x_ph0, ph_ix, ph_iy, fl + ratio * phone["height"],
                  [x for x in slot_x if x < 0])
x_bd0 = x_ph0 + ph_ix + 2 * w + p["module_gap"]["value"]
xbd, ybd = pocket("module_ecouteurs", -1, x_bd0, bd_ix, bd_iy, fl + ratio * buds["height"],
                  [x for x in slot_x if x > x_bd0 + hook_len / 2])
OBJS["phone"] = [(R(xph, yph[0], xph + phone["footprint"][1], yph[1]), fl, fl + phone["height"])]
OBJS["earbuds"] = [(R(xbd, ybd[0], xbd + buds["footprint"][1], ybd[1]), fl, fl + buds["height"])]

rb_in = bottle["footprint"][0] / 2 + cl
rb_out = rb_in + w
yb = plate1 + rb_out
block("module_gourde", R(-rb_out, plate0, rb_out, plate1), 0, plate_top)
block("module_gourde", C(0, yb, rb_out), 0, fl)
block("module_gourde", C(0, yb, rb_out) - C(0, yb, rb_in), fl, fl + ratio * bottle["height"])
hooks("module_gourde", 1, [x for x in slot_x if abs(x) + hook_len / 2 <= rb_out])
OBJS["bottle"] = [(C(0, yb, bottle["footprint"][0] / 2), fl, fl + bottle["height"])]
OBJS["bag"] = [(C(0, 0, bag["footprint"][0] / 2), bag_z0, bag_z1)]

MODULES = ("module_tel", "module_ecouteurs", "module_gourde")
POSTS = [n for n in PARTS if n.startswith("montant")]


# --- Coupes 2D pour le contrôle de concept -----------------------------------------------------
def cut(blocks, axis, at):
    """Coupe verticale : axis 'Y' → plan Y = at (vue X,Z) ; 'X' → plan X = at (vue Y,Z)."""
    out = None
    for fp, z0, z1 in blocks:
        strip = R(-1e4, at - 0.05, 1e4, at + 0.05) if axis == "Y" else R(at - 0.05, -1e4, at + 0.05, 1e4)
        inter = fp & strip
        for fc in (inter.faces() if inter is not None else []):
            b = fc.bounding_box()
            lo, hi = (b.min.X, b.max.X) if axis == "Y" else (b.min.Y, b.max.Y)
            if hi - lo < 1e-3:
                continue
            r = R(lo, z0, hi, z1)
            out = r if out is None else out + r
    return out


def seen(blocks, axis):
    """Pièce vue au-delà du plan de coupe : silhouette projetée."""
    out = None
    for fp, z0, z1 in blocks:
        b = fp.bounding_box()
        lo, hi = (b.min.X, b.max.X) if axis == "Y" else (b.min.Y, b.max.Y)
        r = R(lo, z0, hi, z1)
        out = r if out is None else out + r
    return out


def section(axis, at, behind=()):
    parts, objs = {}, {}
    for n, bl in PARTS.items():
        s = seen(bl, axis) if n in behind else cut(bl, axis, at)
        if s is not None:
            parts[n] = s
    for n, bl in OBJS.items():
        s = cut(bl, axis, at)
        if s is not None:
            objs[n] = s
    return parts, objs


def plan(blocks):
    out = None
    for fp, _, _ in blocks:
        out = fp if out is None else out + fp
    return out


y_front = (yph[0] + yph[1]) / 2
fp_, fo_ = section("Y", 0.0, POSTS)
fa_, fao_ = section("Y", y_front, POSTS)
cp_, co_ = section("X", 0.0, POSTS + ["module_ecouteurs"])
VIEWS = {
    "face": {"axes": ("X", "Z"), "parts": fp_, "objects": fo_},
    "face_avant": {"axes": ("X", "Z"), "parts": fa_, "objects": fao_},
    "cote": {"axes": ("Y", "Z"), "parts": cp_, "objects": co_},
    "dessus": {"axes": ("X", "Y"), "parts": {n: plan(b) for n, b in PARTS.items()},
               "objects": {n: plan(b) for n, b in OBJS.items()}},
}


# --- État replié : les faces se rapprochent, les bras se rangent dans les U --------------------
def fold_blocks(t=1.0):
    """Blocs repliés à la fraction t de la course (sans plateau ni modules)."""
    y_end = Yfold - w - pg - lw / 2         # pivot replié (|y|)
    yk = Yp - t * (Yp - y_end)              # pivot à la fraction t
    shift = Yp - yk                         # translation de chaque face vers le centre
    dxk = math.sqrt(Yp ** 2 - yk ** 2)
    fb = {}
    for n, bl in PARTS.items():
        if n in MODULES or n == "plateau":
            continue
        if n in ARMS:
            s, z0, z1 = ARMS[n]
            kn = (s * Xp - s * dxk, 0.0)
            fb[n] = [(stadium((s * Xp, -yk), kn, lw), z0, z1), (stadium(kn, (s * Xp, yk), lw), z0, z1)]
        else:
            f = FACE_OF[n]
            fb[n] = [(Pos(0, -f * shift) * fp, z0, z1) for fp, z0, z1 in bl]
    return fb, dxk, yk


FB, dxk, yk = fold_blocks()
FB_HALF, dxk_half, yk_half = fold_blocks(0.5)
FOLDED = {
    "dessus_mi_course": {"axes": ("X", "Y"), "parts": {n: plan(b) for n, b in FB_HALF.items()},
                         "objects": {}},
    "dessus": {"axes": ("X", "Y"), "parts": {n: plan(b) for n, b in FB.items()}, "objects": {}},
    "cote": {"axes": ("Y", "Z"), "parts": {n: seen(b, "X") for n, b in FB.items()}, "objects": {}},
}

SERVES = {
    "R1": ["plateau", "barre_haut_av", "barre_haut_ar", "bras_haut_g", "bras_haut_d"],
    "R2": ["module_tel"],
    "R3": ["module_gourde"],
    "R4": ["module_ecouteurs"],
    "R5": ["bras_bas_g", "bras_bas_d", "bras_haut_g", "bras_haut_d",
           "barre_bas_av", "barre_bas_ar", "barre_haut_av", "barre_haut_ar"],
    "R6": ["barre_haut_ar"],
    "R7": ["plateau"],
    "R8": ["barre_bas_av", "barre_bas_ar", "barre_haut_av", "barre_haut_ar"],
    "I1": ["plateau", "barre_haut_av", "barre_haut_ar", "module_tel", "module_ecouteurs",
           "module_gourde"],
    "I2": ["barre_haut_ar"],
}
HANDLE = "barre_haut_ar"

JOINTS = {}
for n, (s, z0, z1) in ARMS.items():
    zc = (z0 + z1) / 2
    sn = n.rsplit("_", 1)[1]
    lv = n.split("_")[1]
    for fn, f in (("av", -1), ("ar", 1)):
        JOINTS[f"pivot_{lv}_{sn}_{fn}"] = {"kind": "hinge", "parts": [n, f"barre_{lv}_{fn}"],
                                           "point": (s * Xp, f * Yp, zc), "axis": (0, 0, 1),
                                           "range": (0, round(90 - math.degrees(math.asin(yk / Yp)), 1))}
    JOINTS[f"genou_{lv}_{sn}"] = {"kind": "hinge", "parts": [n], "point": (s * Xp, 0, zc),
                                  "axis": (0, 0, 1), "range": (0, 180)}
JOINTS["face_arriere"] = {"kind": "slide", "parts": [n for n, f in FACE_OF.items() if f > 0],
                          "direction": (0, -1, 0), "travel": round(2 * (Yw_out - Yfold), 1)}

masses = {"bag": bag["mass"], "bottle": bottle["mass"], "phone": phone["mass"], "earbuds": buds["mass"]}
M = sum(masses.values())
cg = tuple(sum(masses[k] * VIEWS["dessus"]["objects"][k].center().__getattribute__(a) for k in masses) / M
           for a in ("X", "Y"))

OPEN_ITEMS = [
    "ÉCART ACCEPTÉ (utilisateur, 2026-11-29) : pas de joues ; l'étage haut (barres et bras) tient "
    f"le sac de {z_top - tray_z1:.0f} à {top_ratio * bag['height']:.0f} mm, au-dessus de son centre de "
    "gravité (80 mm), jusqu'aux 4/5 de sa hauteur. Le contrôle K3 ne compte que les parois qui "
    "partent de la moitié basse : il signale face:bag (bras) ; côté barres, 0,8",
    "verrou du genou bras tendu : butée + clip, à choisir au design",
    "genou : les deux maillons d'un bras se recouvrent à mi-épaisseur (mi-bois) ; détail au design",
    f"sangle : attaches aux bouts de la barre haute arrière ; CdG des objets à y = {cg[1]:.0f} mm "
    "(gourde pleine) ; largeur de sangle ?",
    "modules : crochet en haut dans la fente de la barre haute, ergot en bas dans la fente basse ; "
    "verrouillage contre l'arrachement à éprouver",
    "plié : plateau et modules retirés ; les deux U se ferment l'un contre l'autre",
]

# =================================================================================================
# Dessin : solides 3D projetés (comme l'image 1) + détail, cotes et tableau des paramètres
# =================================================================================================


def solids(blocks):
    out = []
    for fp, z0, z1 in blocks:
        out.append(Pos(0, 0, z0) * extrude(fp, amount=z1 - z0))
    return out


def slot_tool(x, y, z):
    core = Pos(x, y, z) * Box(slot_l - slot_w, 2 * w + 2, slot_w)
    ends = [Pos(x + sx * (slot_l - slot_w) / 2, y, z) * Rot(90, 0, 0) * Cylinder(slot_w / 2, 2 * w + 2)
            for sx in (-1, 1)]
    return core + ends[0] + ends[1]


def part_solid(name, blocks):
    sol = solids(blocks)
    shape = sol[0]
    for s in sol[1:]:
        shape = shape + s
    if name.startswith("barre"):
        f = FACE_OF[name]
        z0 = 0.0 if "_bas_" in name else z_top
        for x in slot_x:
            shape = shape - slot_tool(x, f * (Yw_in + w / 2), z0 + web_mid)
    if name.startswith("bras"):
        s, za, zb_ = ARMS[name]
        for py in (-Yp, 0.0, Yp):
            shape = shape - Pos(s * Xp, py, za - 1) * Cylinder(v4["pivot"]["hole"] / 2, zb_ - za + 2)
    return shape


SOLIDS = {n: part_solid(n, b) for n, b in PARTS.items()}
OBJ_SOLIDS = {n: solids(b)[0] for n, b in OBJS.items()}
FOLD_SOLIDS = {n: part_solid(n, b) if not n.startswith("bras") else Compound(children=solids(b))
               for n, b in FB.items()}
HALF_SOLIDS = {n: part_solid(n, b) if not n.startswith("bras") else Compound(children=solids(b))
               for n, b in FB_HALF.items()}

visible, phantom, annot = [], [], []
far = 3000


def project(shapes, origin, up, place, phantom_shapes=()):
    """Projette (lignes cachées éliminées) ; place la vue en `place` ; renvoie une fonction
    monde → page pour coter et légender."""
    comp = Compound(children=list(shapes))
    vis, _ = comp.project_to_viewport(origin, viewport_up=up, look_at=(0, 0, 0))
    vb = Compound(children=list(vis)).bounding_box()
    dx, dy = place[0] - vb.min.X, place[1] - vb.min.Y
    visible.extend(e.moved(Pos(dx, dy, 0)) for e in vis)
    if phantom_shapes:
        pv, _ = Compound(children=list(phantom_shapes)).project_to_viewport(
            origin, viewport_up=up, look_at=(0, 0, 0))
        phantom.extend(e.moved(Pos(dx, dy, 0)) for e in pv)

    # projection orthographique : d = direction de visée, u = haut, r = d × u
    n = math.sqrt(sum(c * c for c in origin))
    d = [-c / n for c in origin]
    k = sum(a * b for a, b in zip(up, d))
    u = [a - k * b for a, b in zip(up, d)]
    nu = math.sqrt(sum(c * c for c in u))
    u = [c / nu for c in u]
    r = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]

    def to_page(pt):
        return (sum(a * b for a, b in zip(pt, r)) + dx, sum(a * b for a, b in zip(pt, u)) + dy)

    return vb.size.X, vb.size.Y, to_page


def note(txt, x, y, size=4.0):
    annot.append(Pos(x, y) * Text(txt, font_size=size, align=None))
    return annot[-1]


DIMS, NOTES = [], []


def dim(a, b, side, dist, label=None):
    d = Dimension(a, b, side=side, distance=dist, draft=draft, label=label)
    annot.append(d)
    DIMS.append(d)


def label(txt, x, y, size=4.0):
    NOTES.append(note(txt, x, y, size))


frame = [s for n, s in SOLIDS.items()]
objs3d = list(OBJ_SOLIDS.values())
GAP = 70

# FACE (regard vers +Y) ---------------------------------------------------------------------------
W1, H1, face_pg = project(frame, (0, -far, 0), (0, 0, 1), (0, 0), objs3d)
pa, pb = face_pg((-Xb - pw, -Yw_out, 0)), face_pg((Xb + pw, -Yw_out, 0))
dim(pa, pb, "below", 14)
dim(face_pg((-Xb - pw, -Yw_out, 0)), face_pg((-Xb - pw, -Yw_out, Z_max)), "left", 16)
dim(face_pg((Xb + pw, -Yw_out, 0)), face_pg((Xb + pw, -Yw_out, z_top)), "right", 22)
label("FACE (vue de l'avant) - modules téléphone et écouteurs accrochés aux fentes ; "
      "objets en pointillé", 0, H1 + 70, 5)

# CÔTÉ (regard vers −X) ---------------------------------------------------------------------------
X2 = W1 + GAP + 40
W2, H2, side_pg = project(frame, (far, 0, 0), (0, 0, 1), (X2, 0), objs3d)
ymin = -(plate1 + bd_iy + w)
ymax = yb + rb_out
dim(side_pg((Xb + pw, ymin, 0)), side_pg((Xb + pw, ymax, 0)), "below", 14)
dim(side_pg((Xb + pw, -Yw_out, 0)), side_pg((Xb + pw, Yw_out, 0)), "below", 26)
dim(side_pg((Xb + pw, -Yw_out, 0)), side_pg((Xb + pw, -Yw_out, tray_z1)), "left", 10)
dim(side_pg((Xb + pw, Yw_out, z_top)), side_pg((Xb + pw, Yw_out, Z_max)), "right", 10)
label("CÔTÉ (vue de droite) - module téléphone devant, gourde derrière ; même fentes des deux côtés",
      X2, H1 + 70, 5)

# DESSUS (regard vers −Z) -------------------------------------------------------------------------
Y3 = -(ymax - ymin) - GAP - 40
W3, H3, top_pg = project(frame, (0, 0, far), (0, 1, 0), (0, Y3), objs3d)
dim(top_pg((-Xb - pw, ymin, Z_max)), top_pg((Xb + pw, ymin, Z_max)), "below", 12)
dim(top_pg((Xb + pw, ymin, Z_max)), top_pg((Xb + pw, ymax, Z_max)), "right", 14)
dim(top_pg((-hI, 0, Z_max)), top_pg((hI, 0, Z_max)), "above", 4, f"{2 * hI:.1f}")
label("DESSUS - étage haut ; bras tendus, genou au milieu de chaque côté", 0, Y3 + H3 + 30, 5)

# ISO déplié, avec légende des pièces ----------------------------------------------------------------
X4, Y4 = X2 + W2 + GAP + 40, -40
W4, H4, iso_pg = project(frame, (far, -far * 1.2, far * 0.9), (0, 0, 1), (X4, Y4), objs3d)
CALLOUTS = [
    ("barre_haut_ar", (0, Yw_out, z_top + H_ch), "1 barre rigide en U, fentes (x4)"),
    ("montant_d_av", (Xb + pw, -Yw_out, Z_max * 0.6), "2 montant (face rigide)"),
    ("bras_haut_d", (Xp, -Yp / 2, z_top + LB[1]), "3 bras à genou (rangé dans le U)"),
    ("plateau", (-hI + 10, -hI + 10, tray_z1), "4 plateau du sac (amovible)"),
    ("module_tel", (x_ph0 + 20, -(plate1 + ph_iy + w), fl + 50), "5 module téléphone"),
    ("module_ecouteurs", (x_bd0 + 40, -(plate1 + bd_iy + w), fl + 15), "6 module écouteurs"),
    ("module_gourde", (rb_out, yb, fl + 80), "7 module gourde"),
]
cx, cy = X4 + W4 / 2, Y4 + H4 / 2
for i, (_, pt, txt) in enumerate(CALLOUTS):
    px, py = iso_pg(pt)
    vx, vy = px - cx, py - cy
    n = math.hypot(vx, vy) or 1.0
    # numéro posé hors de la silhouette, dans la direction centre → point
    t = max((W4 / 2 + 18) / abs(vx) if vx else 1e9, 0) if abs(vx) / W4 >= abs(vy) / H4 else (H4 / 2 + 14) / abs(vy)
    qx, qy = cx + vx * t, cy + vy * t
    annot.append(Edge.make_line((px, py), (qx, qy)))
    label(txt.split(" ", 1)[0], qx + (2 if vx >= 0 else -6), qy - 1.5, 5)
for i, (_, _, txt) in enumerate(CALLOUTS):
    label(txt, X4 - 120, Y4 + H4 - 20 - i * 12, 4)
label("ISO - déplié (sac, téléphone, écouteurs, gourde en pointillé)", X4, Y4 + H4 + 24, 5)

# REPLIÉ : iso + dessus -------------------------------------------------------------------------------
Y5 = Y3
fold = list(FOLD_SOLIDS.values())
W5, H5, fold_top = project(fold, (0, 0, far), (0, 1, 0), (X2 + 20, Y5 + 40))
dim(fold_top((-Xb - pw, -Yfold, Z_max)), fold_top((Xb + pw, -Yfold, Z_max)), "below", 12)
dim(fold_top((Xb + pw, -Yfold, Z_max)), fold_top((Xb + pw, Yfold, Z_max)), "right", 10)
label("REPLIÉ (dessus) - les bras sont rangés dans les U, faces l'une contre l'autre",
      X2 + 20, Y5 + 40 + H5 + 26, 5)
W6, H6, fold_iso = project(fold, (far, -far * 1.2, far * 0.9), (0, 0, 1), (X4, Y5 + 10))
label("REPLIÉ (iso) - plateau et modules retirés", X4, Y5 + 10 + H6 + 18, 5)
X7 = X2 + 20 + W5 + 60
W7, H7, fold_side = project(fold, (far, 0, 0), (0, 0, 1), (X7, Y5 + 40))
dim(fold_side((Xb + pw, Yfold, 0)), fold_side((Xb + pw, Yfold, Z_max)), "right", 10)
label("REPLIÉ (côté)", X7, Y5 + 40 + H7 + 12, 5)
Y8 = Y5 + 40 + H5 + 90
y_half = Yw_out - (Yp - yk_half)
W8, H8, half_top = project(list(HALF_SOLIDS.values()), (0, 0, far), (0, 1, 0), (X2 + 60, Y8))
label(f"REPLIÉ À MI-COURSE (dessus) - profondeur {2 * y_half:.1f} ; faces rapprochées de {Yp - yk_half:.1f} chacune ; "
      f"genoux rentrés de {dxk_half:.1f} vers le centre", X2 + 60, Y8 + H8 + 14, 5)

# AXES DES PIVOTS (vis M3, axe vertical Z) -------------------------------------------------------------
# marque d'axe : cercle Ø6 + croix ; axe vu en iso : trait mixte vertical ; flèches de rotation à mi-course


def axis_mark(pg, x, y, z):
    cx, cy = pg((x, y, z))
    annot.extend(Edge.make_circle(3).moved(Pos(cx, cy, 0)).edges())
    annot.append(Edge.make_line((cx - 5, cy), (cx + 5, cy)))
    annot.append(Edge.make_line((cx, cy - 5), (cx, cy + 5)))
    return cx, cy


def rot_arrow(cx, cy, r, a0, a1):
    """Arc fléché de a0 à a1 (degrés) autour de (cx, cy)."""
    am = (a0 + a1) / 2
    pt = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in (a0, am, a1)]
    annot.append(Edge.make_three_point_arc((*pt[0], 0), (*pt[1], 0), (*pt[2], 0)))
    sgn = 1 if a1 > a0 else -1
    tang = math.radians(a1 + sgn * 90)
    for da in (150, -150):
        ang = tang + math.radians(da)
        annot.append(Edge.make_line(pt[2], (pt[2][0] + 3 * math.cos(ang), pt[2][1] + 3 * math.sin(ang))))


def pivots(yy, xk):
    """Pivots d'un étage : (nom, x, y) pour les deux bras, pivots de bout en ±yy, genou en ±xk."""
    out = []
    for s, sn in ((-1, "g"), (1, "d")):
        out += [(f"pivot avant {sn}", s * Xp, -yy), (f"genou {sn}", s * xk, 0.0),
                (f"pivot arrière {sn}", s * Xp, yy)]
    return out


AXIS_VIEWS = ((top_pg, Yp, Xp, "déplié"), (half_top, yk_half, Xp - dxk_half, "mi-course"),
              (fold_top, yk, Xp - dxk, "plié"))
for pg_, yy, xk, tag in AXIS_VIEWS:
    for _, x, y in pivots(yy, xk):
        axis_mark(pg_, x, y, Z_max)

# légendes des trois axes du bras gauche (vue de dessus dépliée et vue à mi-course)
for pg_, yy, xk, left_x in ((top_pg, Yp, Xp, top_pg((-Xb - pw, 0, 0))[0] - 70),
                            (half_top, yk_half, Xp - dxk_half, half_top((-Xb - pw, 0, 0))[0] - 70)):
    for name, x, y in pivots(yy, xk)[:3]:
        cx, cy = pg_((x, y, Z_max))
        ly = cy + (8 if y > 0 else -8 if y < 0 else 0)
        annot.append(Edge.make_line((cx - 4, cy), (left_x + 52, ly + 1.5)))
        label(name.rsplit(" ", 1)[0] + " (Z)", left_x, ly, 3.8)

# flèches de rotation à mi-course, bras gauche : pivots de bout et genou
pa_ = half_top((-Xp, -yk_half, Z_max))
pr_ = half_top((-Xp, yk_half, Z_max))
pk_ = half_top((-(Xp - dxk_half), 0, Z_max))
th = math.degrees(math.atan2(yk_half, dxk_half))        # angle du maillon / axe X
rot_arrow(*pa_, 18, 90, th + 12)                          # maillon avant : se couche vers le centre
rot_arrow(*pr_, 18, -90, -th - 12)                        # maillon arrière : idem
rot_arrow(*pk_, 14, 140, 220)                             # genou : se referme
label("flèches : rotation au repli", half_top((-Xb - pw, 0, 0))[0] - 70, pk_[1] - 22, 3.8)

# iso : axes verticaux en trait mixte aux 12 pivots
for lv, z0 in LEVELS:
    for _, x, y in pivots(Yp, Xp):
        phantom.append(Edge.make_line(iso_pg((x, y, z0 - 10)), iso_pg((x, y, z0 + H_ch + 10))))
label("axes des pivots (vis M3, verticaux) en pointillé : 3 par bras, 12 en tout", X4, Y4 + H4 + 14, 4)

# DÉTAIL 2:1 : coupe d'un pivot (bras dans le U, vis M3) ---------------------------------------------
S = 4.0
DX, DY = 0, Y3 - 190
u0, u1 = 0.0, (Yw_out - hI) * S          # largeur du U en coupe (y)
h = H_ch * S


def drect(x0, y0, x1, y1):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    visible.extend(Edge.make_line(a, b) for a, b in zip(pts, pts[1:]))


drect(DX, DY, DX + u1, DY + w * S)                                   # bride basse
drect(DX, DY + h - w * S, DX + u1, DY + h)                           # bride haute
drect(DX + u1 - w * S, DY + w * S, DX + u1, DY + h - w * S)          # âme
for (a, b), tag in ((LA, "couche A : bras gauche"), (LB, "couche B : bras droit")):
    drect(DX + (Yw_in - hI - pg - lw) * S, DY + a * S, DX + (Yw_in - hI - pg) * S, DY + b * S)
    label(tag, DX + u1 + 14, DY + (a + b) / 2 * S - 2, 3.5)
xs = DX + (Yw_in - hI - pg - lw / 2) * S
hole = v4["pivot"]["hole"]
phantom.append(Edge.make_line((xs - hole / 2 * S, DY - 6), (xs - hole / 2 * S, DY + h + 6)))
phantom.append(Edge.make_line((xs + hole / 2 * S, DY - 6), (xs + hole / 2 * S, DY + h + 6)))
n_main = len(DIMS)
dim((DX, DY), (DX + u1, DY), "below", 10, f"{Yw_out - hI:.1f}")
dim((DX + u1, DY), (DX + u1, DY + h), "right", 40, f"{H_ch:.1f}")
dim((xs - hole / 2 * S, DY + h), (xs + hole / 2 * S, DY + h), "above", 10, f"Ø{hole}")
DETAIL_DIMS = DIMS[n_main:]
del DIMS[n_main:]
label("DÉTAIL 4:1 - coupe d'un pivot : U de la barre, deux couches de bras, vis M3 + écrou",
      DX, DY + h + 34, 4.5)
label(f"jeu entre couches {pg} ; maillon {lw} × {lh} ; pivot à {Yp:.1f} de l'axe = longueur "
      "d'un maillon", DX, DY + h + 24, 4)

# PARAMÈTRES ------------------------------------------------------------------------------------------
TX, TY = X2 + 20, DY + h + 30
rows = [
    "PARAMÈTRES (params.yaml, blocs v2 et v4)",
    f"intérieur sac {2 * hI:.1f} (sac Ø{bag['footprint'][0]} + 2 × jeu {cl})",
    f"maillon de bras {lw} × {lh} ; couches A {LA[0]:.1f}-{LA[1]:.1f}, B {LB[0]:.1f}-{LB[1]:.1f}",
    f"U des barres : hauteur {H_ch:.1f}, profondeur {Yw_out - hI:.1f}, paroi {w}",
    f"axe des bras x = ±{Xp:.1f} ; pivots y = ±{Yp:.1f} ; barres {2 * Xb:.1f} + montants {pw}",
    f"plateau z {tray_z0:.1f}-{tray_z1:.1f} ; étage haut z {z_top:.1f}-{Z_max:.1f} "
    f"(4/5 de la hauteur du sac)",
    f"fentes {slot_l} × {slot_w} à x = {', '.join(str(x) for x in slot_x)} ; crochets "
    f"{hook_len:.1f} × {hook_h:.1f}",
    f"poches : téléphone {ph_ix:.1f} × {ph_iy:.1f}, écouteurs {bd_ix:.1f} × {bd_iy:.1f}, "
    f"gourde Ø{2 * rb_in:.1f} ; parois à mi-hauteur de l'objet",
    f"plié : {2 * (Xb + pw):.1f} × {2 * Yfold:.1f} × {Z_max:.1f}",
    "pivots : vis M3 + écrou, trou Ø3,4 ; verrou du genou ?" if not known(v4["knee_lock"]["value"])
    else "pivots : vis M3 + écrou",
]
for i, r in enumerate(rows):
    label(r, TX, TY - i * 9, 4.5 if i == 0 else 3.8)

if __name__ != "__bench__":
    OUT.mkdir(exist_ok=True)
    layers = (("visible", visible, 0.3, LineType.CONTINUOUS),
              ("objets", phantom, 0.25, LineType.DASHED),
              ("annot", annot, 0.18, LineType.CONTINUOUS))
    svg = ExportSVG(unit=Unit.MM, line_weight=0.3, margin=10)
    dxf = ExportDXF(unit=Unit.MM)
    for name, shapes, lw_, lt in layers:
        svg.add_layer(name, line_weight=lw_, line_type=lt)
        svg.add_shape(Compound(children=shapes), layer=name)
        dxf.add_layer(name, line_type=lt)
        dxf.add_shape(Compound(children=shapes), layer=name)
    svg.write(OUT / "porteur-escalade_sketch_v4.svg")
    dxf.write(OUT / "porteur-escalade_sketch_v4.dxf")

    import warnings

    OBST = []
    for e in visible:
        n = 2 if e.geom_type.name == "LINE" else 12
        pts = [e.position_at(t / n) for t in range(n + 1)]
        OBST += [(min(a.X, b.X), min(a.Y, b.Y), max(a.X, b.X), max(a.Y, b.Y)) for a, b in zip(pts, pts[1:])]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from build123d_drafting import find_interferences, lint_drawing

        LINT = (list(lint_drawing(DIMS)) + list(lint_drawing(DETAIL_DIMS, drawing_scale=S))
                + list(find_interferences(DIMS + DETAIL_DIMS + NOTES, obstacles=OBST)))
    for i in LINT:
        print(f"LINT {i.severity}: {i.code} - {i.message}")
    print(f"LINT total {len(LINT)}")

print(f"cage {2 * (Xb + pw):.1f} × {2 * Yw_out:.1f} × {Z_max:.1f} ; hors-tout Y {ymax - ymin:.1f} ; "
      f"plié {2 * (Xb + pw):.1f} × {2 * Yfold:.1f} ; genou replié à x = ±{Xp - dxk:.2f} ; "
      f"CdG ({cg[0]:.1f}, {cg[1]:.1f})")
