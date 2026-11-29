"""Géométrie partagée du porteur pliable d'escalade v4 (croquis validé le 2026-11-29).

Importée par le croquis (porteur-escalade_sketch_v4.py) et par le design (porteur-escalade.py) :
une seule description des pièces, donc le design part exactement de la géométrie validée.
Repère : X le long des barres rigides, Y de l'avant (−) vers l'arrière (+), Z vers le haut,
origine au centre, au sol.
"""
import math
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
def hooks(part, f, xs, top=True):
    for x in xs:
        z = z_top + web_mid
        if not top:
            k0, k1 = ys(f, Yw_in + cl, Yw_out + cl)
            block(part, R(x - hook_len / 2, k0, x + hook_len / 2, k1), web_mid - hook_h / 2,
                  web_mid + hook_h / 2)
            continue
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
        z = k * H / 2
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
