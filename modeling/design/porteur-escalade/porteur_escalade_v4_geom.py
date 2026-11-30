"""Géométrie partagée du porteur pliable d'escalade v4 (croquis validé le 2026-11-29).

Importée par le croquis (porteur-escalade_sketch_v4.py) et par le design (porteur-escalade.py) :
une seule description des pièces, donc le design part exactement de la géométrie validée.
Repère : X le long des barres rigides, Y de l'avant (−) vers l'arrière (+), Z vers le haut,
origine au centre, au sol.
"""
import math
import os
from pathlib import Path

import yaml
from build123d import (
    Box,
    Circle,
    Compound,
    Cylinder,
    Pos,
    Rectangle,
    Rot,
    extrude,
)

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


tab = v4["strap_tab"]
tab_t, tab_h, tab_hole = tab["thickness"], tab["height"], tab["hole"]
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
        # oreille d'attache de la patte de sangle, ancrée 4 mm dans la tête du montant
        xc = s * (Xb + pw / 2)
        block(f"montant_{sn}_{fn}", R(xc - tab_t / 2, y0, xc + tab_t / 2, y1), Z_max - 4,
              Z_max + tab_h, f)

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

# plateau du sac : plaque sur les brides hautes des barres basses, pieds en crochet sous ces brides.
# Mise en place (revue check, constat 11) : deux crochets fixes l'un en face de l'autre ne se posent
# pas. Version par défaut « bayonet » : dents sous les deux brides, encoches dans les brides ; on
# pose le plateau contre les montants de gauche, dents dans les encoches, puis on le glisse de
# `slide` vers la droite jusqu'au cran. Version « clip » (PORTEUR_TRAY=clip) : crochets devant,
# deux languettes souples derrière, déclipsées par le dessus.
LOCK = os.environ.get("PORTEUR_TRAY", v4["tray_lock"]["value"])
# pivots : vis M3 (version 1) ou goupilles imprimées à clip (version 2, PORTEUR_PIVOT=pin)
PIVOT = os.environ.get("PORTEUR_PIVOT", v4["pivot_kind"]["value"])
PIVOT_HOLE = v4["pivot_pin"]["hole"] if PIVOT == "pin" else v4["pivot"]["hole"]
assert LOCK in v4["tray_lock"]["options"], LOCK
bay, clp = v4["tray_bayonet"], v4["tray_clip"]
tx = Xp - lw / 2 - cl
hk = v4["tray_hook_x"]["value"] / 2
reach = v4["tray_hook_reach"]["value"]
ty = Yw_in - cl if LOCK == "bayonet" else Yw_in - cl - reach + 1.7   # clip : recul pour décrocher
_nb, _pt = bay["teeth"], bay["pitch"]
NOTCH_X = [-_pt * (_nb - 1) / 2 + k * _pt for k in range(_nb)]      # symétrique : faces identiques
TEETH_X = [x + bay["slide"] for x in NOTCH_X]                       # position verrouillée
foot_top = H_ch - w - bay["foot_gap"]       # 0,7 sous la bride : cran (baïonnette) ou bascule (clip)
foot_bot = foot_top - w
leg_y = (hI - cl - w, hI - cl)
block("plateau", R(-tx, -ty, tx, ty), tray_z0, tray_z1)
for f in (-1, 1):
    a0, a1 = ys(f, *leg_y)
    if LOCK == "bayonet":
        b0, b1 = ys(f, leg_y[0], hI - cl + reach)
        for t in TEETH_X:
            block("plateau", R(t - bay["tooth"] / 2, a0, t + bay["tooth"] / 2, a1), foot_bot, tray_z0)
            block("plateau", R(t - bay["tooth"] / 2, b0, t + bay["tooth"] / 2, b1), foot_bot, foot_top)
    elif f < 0:                                                       # clip : crochets devant
        b0, b1 = ys(f, leg_y[0], hI - cl + reach)
        block("plateau", R(-hk, a0, hk, a1), foot_bot, tray_z0)
        block("plateau", R(-hk, b0, hk, b1), foot_bot, foot_top)
# clip : languette dans le plan du plateau (fente autour, en coupe dans part_solid), bec au bout
beam_L, beam_w = clp["beam"]
beam_y = (hI - cl - 0.5 - beam_w, hI - cl - 0.5)
CLIP_X = []
if LOCK == "clip":
    for sx in (-1, 1):
        x0, x1 = clp["x0"], clp["x0"] + beam_L
        CLIP_X.append((sx, x0, x1))
        hx = (x1 - 10, x1)
        X = (min(sx * hx[0], sx * hx[1]), max(sx * hx[0], sx * hx[1]))
        block("plateau", R(X[0], beam_y[0], X[1], beam_y[1]), foot_bot, tray_z0)      # jambe
        block("plateau", R(X[0], beam_y[0], X[1], hI + clp["reach"]), foot_bot,
              H_ch - w - cl)                                                         # bec
        tX = (min(sx * (x1 - clp["tab"][0]), sx * x1), max(sx * (x1 - clp["tab"][0]), sx * x1))
        block("plateau", R(tX[0], beam_y[0], tX[1], beam_y[1]), tray_z1, tray_z1 + clp["tab"][1])
# baïonnette : butées sous la bride haute des barres basses, au bout de la course des dents
STOP_X = (TEETH_X[-1] + bay["tooth"] / 2 + bay["notch_clearance"],
          TEETH_X[-1] + bay["tooth"] / 2 + bay["notch_clearance"] + 3.5)
if LOCK == "bayonet":
    for f, fn in ((-1, "av"), (1, "ar")):
        s0, s1 = ys(f, hI, hI + reach + 1)
        for sx in (-1, 1):                                            # symétrique : faces identiques
            X = (min(sx * STOP_X[0], sx * STOP_X[1]), max(sx * STOP_X[0], sx * STOP_X[1]))
            block(f"barre_bas_{fn}", R(X[0], s0, X[1], s1), foot_bot - 0.5, H_ch - w, f)


# modules : plaque arrière + crochet en haut dans la fente de la barre haute, ergot en bas dans la
# fente basse. Le crochet est posé au fond de sa fente et son rebord descend de `lip_drop` derrière
# l'âme : on soulève le module de `lift`, puis on le tire vers soi (test d'agencement 2026-11-29).
MH = v4["module_hook"]
ARM_H, LIP_D, LIP_T, LIFT = MH["arm"], MH["lip_drop"], MH["lip"], MH["lift"]
HOOK_X: dict[str, list] = {}


def hooks(part, f, xs, top=True):
    for x in xs:
        zb = web_mid - slot_w / 2 + hc                     # ergot : au fond de la fente basse
        k0, k1 = ys(f, Yw_in + cl, Yw_out + cl)
        block(part, R(x - hook_len / 2, k0, x + hook_len / 2, k1), zb, zb + ARM_H)
        if not top:
            continue
        HOOK_X.setdefault(part, []).append((x, f))
        sb = z_top + web_mid - slot_w / 2 + hc             # crochet : au fond de la fente haute
        t0, t1 = ys(f, Yw_in - cl - LIP_T, Yw_out + cl)
        block(part, R(x - hook_len / 2, t0, x + hook_len / 2, t1), sb, sb + ARM_H)
        l0, l1 = ys(f, Yw_in - cl - LIP_T, Yw_in - cl)
        block(part, R(x - hook_len / 2, l0, x + hook_len / 2, l1), sb - LIP_D, sb + ARM_H)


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


def tower(part, f, x0, ix, iy, H, xs):
    """Colonne à deux étages identiques contre la face f (un boîtier par étage, choix utilisateur
    2026-11-29) : chaque étage = fond + façade à mi-hauteur du boîtier, comme les autres poches ;
    flancs et dos sur toute la hauteur H du module. Renvoie (x, y, z du fond de chaque étage)."""
    x1 = x0 + ix + 2 * w
    b0, b1 = ys(f, plate0, plate1)
    block(part, R(x0, b0, x1, b1), 0, H)
    y0, y1 = ys(f, plate1, plate1 + iy + w)
    block(part, R(x0, y0, x0 + w, y1), 0, H)
    block(part, R(x1 - w, y0, x1, y1), 0, H)
    o0, o1 = ys(f, plate1 + iy, plate1 + iy + w)
    floors = []
    for k in range(2):
        z = k * (H / 2 + v4["earbud_ramp"]["value"])   # étage haut remonté : la rampe tient dessous
        block(part, R(x0, y0, x1, y1), z, z + fl)
        block(part, R(x0, o0, x1, o1), z + fl, z + fl + ratio * buds["height"])
        floors.append(z + fl)
    hooks(part, f, xs)
    return x0 + w + cl, ys(f, plate1 + cl, plate1 + iy - cl), floors


# devant : module téléphone et module écouteurs, deux pièces séparées (choix utilisateur
# 2026-11-29 : plus simples à imprimer, on prend l'un sans l'autre). Gourde derrière (f = +1).
ph_ix, ph_iy = phone["footprint"][1] + 2 * cl, phone["footprint"][0] + 2 * cl
bd_ix, bd_iy = buds["footprint"][1] + 2 * cl, buds["footprint"][0] + 2 * cl
x_ph0 = -Xb + w
xph, yph = pocket("module_tel", -1, x_ph0, ph_ix, ph_iy, fl + ratio * phone["height"],
                  [x for x in slot_x if x < 0])
x_bd0 = x_ph0 + ph_ix + 2 * w + p["module_gap"]["value"]
xbd, ybd, bd_floors = tower("module_ecouteurs", -1, x_bd0, bd_ix, bd_iy, plate_top,
                            [x for x in slot_x if x - hook_len / 2 >= x_bd0 + w])
# passage du boîtier dans l'étage bas : au-dessus de la façade, sous le fond de l'étage haut
bd_pass = plate_top / 2 - (fl + ratio * buds["height"]) - buds["height"]
assert bd_pass > 0, f"étage trop bas pour glisser le boîtier : {bd_pass:.1f} mm"
z_bd2 = bd_floors[1]
OBJS["phone"] = [(R(xph, yph[0], xph + phone["footprint"][1], yph[1]), fl, fl + phone["height"])]
OBJS["earbuds_1"] = [(R(xbd, ybd[0], xbd + buds["footprint"][1], ybd[1]), bd_floors[0],
                      bd_floors[0] + buds["height"])]
OBJS["earbuds_2"] = [(R(xbd, ybd[0], xbd + buds["footprint"][1], ybd[1]), z_bd2,
                      z_bd2 + buds["height"])]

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
        if n in MODULES or n in ("plateau", "anneaux_sangle"):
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
    "R6": ["anneaux_sangle", "montant_g_av", "montant_d_av", "montant_g_ar", "montant_d_ar"],
    "R7": ["plateau"],
    "R8": ["barre_bas_av", "barre_bas_ar", "barre_haut_av", "barre_haut_ar"],
    "I1": ["plateau", "barre_haut_av", "barre_haut_ar", "module_tel", "module_ecouteurs",
           "module_gourde"],
    "I2": ["anneaux_sangle"],
}
HANDLE = "anneaux_sangle"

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

masses = {"bag": bag["mass"], "bottle": bottle["mass"], "phone": phone["mass"],
          "earbuds_1": buds["mass"], "earbuds_2": buds["mass"]}
M = sum(masses.values())
cg = tuple(sum(masses[k] * VIEWS["dessus"]["objects"][k].center().__getattribute__(a) for k in masses) / M
           for a in ("X", "Y"))

# --- Sangle : patte en Y de chaque côté, anneau au-dessus du CdG suspendu ----------------------
# Le porteur suspendu s'arrête CdG sous l'anneau. Branche arrière fixe, branche avant réglée par
# une boucle échelle : pour chaque chargement on calcule la longueur avant qui remet l'anneau à
# l'aplomb du CdG (cadre compris), et la bascule si on ne la retouche pas après le réglage « plein ».
rho = v4["frame_density"]["value"] * 1e-6      # kg/mm3
_fm, _fx, _fy, _fz = 0.0, 0.0, 0.0, 0.0
for _n, _bl in PARTS.items():
    for _fp, _z0, _z1 in _bl:
        _m = _fp.area * (_z1 - _z0) * rho
        _fm += _m
        _fx += _m * _fp.center().X
        _fy += _m * _fp.center().Y
        _fz += _m * (_z0 + _z1) / 2
FRAME_MASS = _fm
FRAME = {"mass_kg": _fm, "cg": (_fx / _fm, _fy / _fm)}   # lu par le contrôle K6
_omass = {"bag": bag["mass"], "bottle": bottle["mass"], "phone": phone["mass"],
          "earbuds_1": buds["mass"], "earbuds_2": buds["mass"]}


def load_cg(keys):
    m, sy, sz = _fm, _fy, _fz
    for k in keys:
        fp, z0, z1 = OBJS[k][0]
        m += _omass[k]
        sy += _omass[k] * fp.center().Y
        sz += _omass[k] * (z0 + z1) / 2
    return m, sy / m, sz / m


LOADS = {"plein": list(_omass), "sans gourde": [k for k in _omass if k != "bottle"],
         "sac seul": ["bag"], "vide": []}
y_tab = (hI + Yw_out) / 2
z_eye = Z_max + tab_h / 2
Lb = v4["bridle_back_leg"]["value"]


def apex_for(y_a):
    """Anneau à l'aplomb de y_a avec la branche arrière tendue : (y, z, longueur avant)."""
    z_a = z_eye + math.sqrt(Lb ** 2 - (y_tab - y_a) ** 2)
    return y_a, z_a, math.hypot(y_a + y_tab, z_a - z_eye)


BRIDLE = {}
_, cy_full, cz_full = load_cg(LOADS["plein"])
y_ring, z_ring, Lf_full = apex_for(cy_full)
for _k, _keys in LOADS.items():
    _m, _cy, _cz = load_cg(_keys)
    BRIDLE[_k] = {"masse": round(_m, 3), "cdg_y": round(_cy, 1),
                  "branche_avant": round(apex_for(_cy)[2]),
                  "bascule_sans_reglage": round(math.degrees(math.atan2(y_ring - _cy, z_ring - _cz)), 1)}
for s in (-1, 1):
    xc = s * (Xb + pw / 2)
    block("anneaux_sangle", R(xc - 2, y_ring - 12.5, xc + 2, y_ring + 12.5), z_ring - 2, z_ring + 2)
VIEWS["dessus"]["parts"]["anneaux_sangle"] = plan(PARTS["anneaux_sangle"])   # vue de dessus


def leg_solids():
    """Branches de sangle (non imprimées) : rubans de 25 × 1 mm, pour les vues."""
    from build123d import Box as _Box

    out = []
    for s in (-1, 1):
        xc = s * (Xb + pw / 2)
        for yt in (-y_tab, y_tab):
            L = math.hypot(y_ring - yt, z_ring - z_eye)
            ang = math.degrees(math.atan2(z_ring - z_eye, y_ring - yt))
            out.append(Pos(xc, (yt + y_ring) / 2, (z_eye + z_ring) / 2) * Rot(ang, 0, 0) * _Box(1, L, 25))
    return out


OPEN_ITEMS = [
    "ÉCART ACCEPTÉ (utilisateur, 2026-11-29) : pas de joues ; l'étage haut (barres et bras) tient "
    f"le sac de {z_top - tray_z1:.0f} à {top_ratio * bag['height']:.0f} mm, au-dessus de son centre de "
    "gravité (80 mm), jusqu'aux 4/5 de sa hauteur. Le contrôle K3 ne compte que les parois qui "
    "partent de la moitié basse : il signale face:bag (bras) ; côté barres, 0,8",
    "genou : verrou par clip (choix utilisateur 2026-11-29) ; butée gardée en option pour une autre "
    "version ; maillons superposés (deux demi-épaisseurs) pour plier à plat",
    "sangle 25 mm, 4 attaches en haut des montants + patte en Y réglable de chaque côté (choix "
    "utilisateur 2026-11-29) ; quincaillerie : anneau D, boucle échelle, 2 mini-mousquetons par côté",
    "modules : crochet en haut dans la fente de la barre haute, ergot en bas dans la fente basse ; "
    "verrouillage contre l'arrachement à éprouver",
    "module écouteurs : une seule paire de fentes sous lui (x = 60) : crochet haut + ergot bas ; "
    "jeu de rotation à éprouver",
    f"module écouteurs : deux étages identiques ; le boîtier entre au-dessus de la façade de l'étage bas "
    f"avec {bd_pass:.1f} mm de marge sous l'étage haut",
    f"sangle : branche arrière {Lb:.0f} mm fixe ; branche avant {BRIDLE['plein']['branche_avant']} mm "
    f"(plein) à {BRIDLE['sans gourde']['branche_avant']} mm (sans gourde), réglée à la boucle échelle ; "
    f"sans réglage, bascule de {BRIDLE['sans gourde']['bascule_sans_reglage']}° sans gourde",
    "plié : plateau et modules retirés ; les deux U se ferment l'un contre l'autre",
]

# --- Solides 3D des pièces ---------------------------------------------------------------------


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
    if name.startswith("barre_bas") and LOCK == "bayonet":
        shape = bayonet_face(shape, FACE_OF[name])
    if name == "plateau":
        shape = tray_cuts(shape)
    if name in HOOK_X:
        shape = lip_chamfers(shape, name)
    if name.startswith("barre_bas"):
        shape = detent_holes(shape, FACE_OF[name])
    if name == "module_ecouteurs":
        shape = earbud_ramp(shape)
    if name.startswith("bras"):
        s, za, zb_ = ARMS[name]
        for py in (-Yp, 0.0, Yp):
            shape = shape - Pos(s * Xp, py, za - 1) * Cylinder(PIVOT_HOLE / 2, zb_ - za + 2)
    return shape


def _cap(x, y, z, d, h):
    """Calotte sphérique de diamètre d et de hauteur h posée en z."""
    from build123d import Sphere

    r = (d * d / 4 + h * h) / (2 * h)
    return (Pos(x, y, z + h - r) * Sphere(r)) & (Pos(x, y, z + h / 2) * Box(d + 1, d + 1, h))


def bayonet_face(shape, f):
    """Encoches des dents dans la bride haute de la barre basse, crans du plateau sur la bride."""
    nw = bay["tooth"] + 2 * bay["notch_clearance"]
    y0, y1 = ys(f, hI - 1, hI - cl + reach + bay["notch_clearance"])
    for x in NOTCH_X:
        shape = shape - Pos(x, (y0 + y1) / 2, H_ch - w / 2) * Box(nw, y1 - y0, w + 1)
    dt = bay["detent"]
    for sx in (-1, 1):
        shape = shape + _cap(sx * dt["x"], f * (hI + Yw_in) / 2, H_ch, dt["diameter"], dt["height"])
    return shape


# Cran des modules (revue simulation f659d9f2, question 1) : une calotte sur la plaque du module,
# face à l'âme de la barre basse, sous chaque crochet haut, qui clique dans un trou de l'âme. Au repos
# elle est dans le trou ; pour décrocher, on soulève de LIFT : la calotte sort du trou en forçant
# un peu (0,3 mm d'engagement), puis passe dans l'ouverture de la fente basse.
DET = v4["module_detent"]
Z_DET = (w + web_mid - slot_w / 2) / 2          # milieu de l'âme libre sous la fente basse


def _cap_y(x, y0, z, d, h, direction):
    """Calotte de diamètre d et de hauteur h posée sur le plan y = y0, bombée vers `direction` (±1)."""
    from build123d import Sphere

    r = (d * d / 4 + h * h) / (2 * h)
    ball = Pos(x, y0 + direction * (h - r), z) * Sphere(r)
    return ball & (Pos(x, y0 + direction * h / 2, z) * Box(d + 1, h, d + 1))


def module_detents(shape, part):
    """Calottes du cran. Appelée APRÈS trim_hooks (porteur-escalade.py) : sa boîte, qui arrondit
    les crochets dans l'épaisseur de l'âme, raserait la calotte."""
    for x, f in HOOK_X[part]:
        shape = shape + _cap_y(x, f * plate0, Z_DET, DET["diameter"], DET["height"], -f)
    return shape


def detent_holes(shape, f):
    for part, sites in HOOK_X.items():
        for x, ff in sites:
            if ff == f:
                shape = shape - Pos(x, f * (Yw_in + Yw_out) / 2, Z_DET) * Rot(90, 0, 0) * Cylinder(
                    DET["hole"] / 2, Yw_out - Yw_in + 2)
    return shape


def _diamond_x(x0, x1, y, z, leg):
    """Prisme carré tourné de 45° autour de X, centré sur l'arête (y, z) : demi-diagonale = leg."""
    a = leg * math.sqrt(2)
    return Pos((x0 + x1) / 2, y, z) * Rot(45, 0, 0) * Box(x1 - x0, a, a)


def lip_chamfers(shape, part):
    """Dessous du rebord des crochets en pente à 45° (revue check, correction 3) : imprimé debout,
    le rebord ne surplombe plus ; sa face d'accroche (côté âme) ne change pas."""
    for x, f in HOOK_X[part]:
        y_in = f * (Yw_in - cl - LIP_T)
        zlb = z_top + web_mid - slot_w / 2 + hc - LIP_D
        shape = shape - _diamond_x(x - hook_len / 2 - 1, x + hook_len / 2 + 1, y_in, zlb, LIP_T)
    return shape


def earbud_ramp(shape):
    """Rampe à 45° sous le plancher de l'étage haut, le long du dos (revue check, correction 2)."""
    d = v4["earbud_ramp"]["value"]
    x0, x1 = x_bd0 + w, x_bd0 + bd_ix + w
    zf = bd_floors[1] - fl                                  # dessous du plancher haut
    tri = _diamond_x(x0, x1, -plate1, zf, d) & (Pos((x0 + x1) / 2, -plate1 - d / 2, zf - d / 2)
                                                 * Box(x1 - x0, d, d))
    return shape + tri


def tray_cuts(shape):
    if LOCK == "bayonet":
        dt = bay["detent"]
        for sx in (-1, 1):
            for f in (-1, 1):
                shape = shape - Pos(sx * dt["x"], f * (hI + Yw_in) / 2, tray_z0 + fl / 2) * Cylinder(
                    dt["hole"] / 2, fl + 2)
        # passage des têtes de vis des pivots bas (Ø 5,5) quand le plateau est poussé à gauche
        hx = -Xp + bay["slide"]
        for f in (-1, 1):
            y0, y1 = ys(f, Yp - 3.5, ty + 1)
            shape = shape - Pos(min(hx + 3.5, -tx + 9.5) - 5, (y0 + y1) / 2, tray_z0 + fl / 2) * Box(
                10 + 2 * 3.5, y1 - y0, fl + 2)
    if LOCK == "clip":
        sl = clp["slot"]
        for sx, x0, x1 in CLIP_X:
            xa, xb = sorted((sx * x0, sx * (x1 + 0.5)))
            for ya, yb in ((beam_y[0] - sl, beam_y[0]), (beam_y[1], hI - cl)):
                shape = shape - Pos((xa + xb) / 2, (ya + yb) / 2, tray_z0 + fl / 2) * Box(
                    xb - xa, yb - ya, fl + 2)
            xe = sx * (x1 + 0.25)
            shape = shape - Pos(xe, (beam_y[0] - sl + hI - cl) / 2, tray_z0 + fl / 2) * Box(
                0.5, hI - cl - beam_y[0] + sl, fl + 2)
            # rampe du bec : chanfrein à 45° sous l'arête extérieure, il s'efface en passant la bride
            r = clp["reach"] + 0.2
            xm = sx * (x1 - 5)
            ramp = Pos(xm, hI + clp["reach"], foot_bot) * Rot(45, 0, 0) * Box(10.2, r * 1.42 * 2, r * 1.42 * 2)
            shape = shape - ramp
    return shape


SOLIDS = {n: part_solid(n, b) for n, b in PARTS.items()}
OBJ_SOLIDS = {n: solids(b)[0] for n, b in OBJS.items()}
FOLD_SOLIDS = {n: part_solid(n, b) if not n.startswith("bras") else Compound(children=solids(b))
               for n, b in FB.items()}
HALF_SOLIDS = {n: part_solid(n, b) if not n.startswith("bras") else Compound(children=solids(b))
               for n, b in FB_HALF.items()}
