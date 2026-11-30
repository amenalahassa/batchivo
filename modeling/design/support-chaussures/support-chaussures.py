"""Modèle 3D du support à chaussures modulaire (/preflight design), v2.

v2 (revue d5b505bc du 2026-11-30) : 2 niveaux, 4 lattes par baie, vis du cadre têtes dans des
poches de la traverse et écrous dans les montants (montants imprimés face intérieure au plateau),
tuiles en entonnoir vers la barque.

Part du croquis v2.1 validé le 2026-11-30 (preflight/work/support-chaussures) et des choix de
montage de l'utilisateur (même jour) :
- montants 2 × 2 cm + traverse en I (traverse en haut, âme, rail de barque en bas) + entretoise
  arrière, assemblés par vis M3 ISO 4762 + écrou ISO 4032 ;
- butée de barque : ergot sur le côté gauche de la barque, languette souple à presser au bout
  du rail (on sort la barque sans l'incliner) ;
- empilage : goujons dans les 6 montants + 2 clips sur les montants extérieurs avant ;
- panier posé par le dessus sur la traverse extérieure (queues d'aronde), soulevé pour l'enlever.

Toutes les cotes viennent de params.yaml (mm). Repère : x largeur (gauche < 0), y profondeur
(0 = avant, 300 = mur), z hauteur (0 = sol).

Sorties (exports/) : support-chaussures.step (un solide par pièce imprimée), un STL par pièce,
pieces.json (nom, type, niveau, face posée), labels.json (volume → type, pour codes.py).
"""

import json
import math
import sys
from pathlib import Path

import yaml
from build123d import (
    Box,
    Compound,
    Cylinder,
    Plane,
    Polygon,
    Pos,
    Rot,
    export_step,
    export_stl,
    extrude,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARAMS = ROOT / "preflight" / "work" / "support-chaussures" / "params.yaml"
OUT = HERE / "exports"

P = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))
D_ = P["design"]
C = D_["clearance"]                      # fit.slide.clearance, par côté

t = P["bar"]                             # section des montants et traverses
B, D, HC = P["bay_width"], P["depth"], P["clear_height"]
TX, TY = P["tray"]
SW, ST = P["slat"]
NL = P["levels"]
W_WEB = D_["web"]
BOLT = D_["bolt"]

# Empilement d'un niveau (cotes depuis le bas du niveau), comme le croquis
z_rail0, z_rail1 = P["rail_z"], P["rail_z"] + P["rail_t"]
z_tray0, z_tray1 = z_rail1, z_rail1 + P["tray_h"]
z_tileF0 = z_tray1 + P["tile_gap"]
z_tileS0 = z_tileF0 + P["tile_t"]
z_trav0 = z_tileS0 + P["tile_t"] + P["tile_gap"]
z_trav1 = z_trav0 + P["traverse_h"]
z_slat1 = z_trav1 + ST
LH = z_slat1 + HC
TOP_POST = P["top_post_h"]
assert abs(TOP_POST - z_slat1) < 1e-6, "top_post_h doit valoir le dessus des lattes"

XF = [-(B + t), 0.0, B + t]              # axes des 3 cadres
BAYS = [-(B + t) / 2, (B + t) / 2]
reach = P["rail_reach"]
lip = D_["lip"]
y_tray0 = (D - TY) / 2 + lip["d"] / 2
y_tray1 = y_tray0 + TY
ov = 5                                    # recouvrement tuile / barque (croquis)
u_tray = (B + t) / 2 - TX / 2             # bord de barque, compté depuis l'axe du cadre de gauche

# Lattes : entre les montants avant et arrière (le croquis en mettait 10 qui touchaient les montants)
n_slats = P["slats_per_bay"]
gap = ((D - 2 * t) - n_slats * SW) / (n_slats - 1)      # lattes aux deux bouts, fentes égales
y_slat0 = t
SLAT_Y = [y_slat0 + k * (SW + gap) for k in range(n_slats)]
GAP_Y = [y + SW + gap / 2 for y in SLAT_Y[:-1]]

# Visserie
z_bolt_c = D_["bolt_z"]["cadre"]
z_bolt_e = D_["bolt_z"]["entretoise"]
nut_af, nut_m = BOLT["nut_s"] + 2 * C, BOLT["nut_m"] + 2 * C
cb_d, cb_h = BOLT["head_d"] + 2 * C, BOLT["head_h"] + C
nd = D_["nut_depth"]
PW = D_["pocket_wall"]


STEEP = 1.05   # pente des goussets un peu au-delà de 45° : le porte-à-faux reste sous la limite

# Tuiles en entonnoir vers la barque (revue 2026-11-30) : bord bas au-dessus de la lèvre de la barque,
# pente la plus forte qui laisse la tuile avant sous les lattes (tile_gap).
TT = P["tile_t"]
U_LOW = u_tray + ov                       # bord bas des tuiles de côté (compté depuis l'axe du cadre)
Y_F, Y_B = y_tray0 + ov, y_tray1 - ov     # bords bas des tuiles avant et arrière
Z_T = z_tileF0                            # dessous de la tuile de côté à son bord bas
SLOPE = (z_trav1 - P["tile_gap"] - (Z_T + 2 * TT + C)) / Y_F
assert SLOPE > 0


def z_side_bottom(u):
    """Dessous de la tuile de côté (plan) à la distance u de l'axe du cadre."""
    return Z_T + SLOPE * (U_LOW - u)

# --- Primitives ---------------------------------------------------------------------------------
def box(x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    z0, z1 = sorted((z0, z1))
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def prism_x(pts_yz, x0, x1):
    """Prisme le long de X : polygone (y, z) extrudé de x0 à x1."""
    x0, x1 = sorted((x0, x1))
    pl = Plane(origin=(x0, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    return extrude(pl * Polygon(*pts_yz, align=None), amount=x1 - x0, dir=(1, 0, 0))


def prism_y(pts_xz, y0, y1):
    """Prisme le long de Y : polygone (x, z) extrudé de y0 à y1."""
    y0, y1 = sorted((y0, y1))
    pl = Plane(origin=(0, y0, 0), x_dir=(1, 0, 0), z_dir=(0, 1, 0))   # local y = -Z
    return extrude(pl * Polygon(*[(x, -z) for x, z in pts_xz], align=None), amount=y1 - y0, dir=(0, 1, 0))


def prism_z(pts_xy, z0, z1):
    z0, z1 = sorted((z0, z1))
    return Pos(0, 0, z0) * extrude(Polygon(*pts_xy, align=None), amount=z1 - z0, dir=(0, 0, 1))


def hole(axis, c, a0, a1, d, up=None):
    """Trou d'axe X, Y ou Z entre a0 et a1. `up` : direction du haut à l'impression si le trou y
    est horizontal → goutte de 110° (dfam.hole.horizontal-teardrop)."""
    a0, a1 = sorted((a0, a1))
    L, r = a1 - a0, d / 2
    if axis == "x":
        cyl = Pos((a0 + a1) / 2, c[0], c[1]) * Rot(0, 90, 0) * Cylinder(r, L)
    elif axis == "y":
        cyl = Pos(c[0], (a0 + a1) / 2, c[1]) * Rot(90, 0, 0) * Cylinder(r, L)
    else:
        cyl = Pos(c[0], c[1], (a0 + a1) / 2) * Cylinder(r, L)
    if up is None:
        return cyl
    half = math.radians(55)
    tip, phi = r / math.sin(half), math.radians(90 - 55)
    tri = [(tip, 0), (r * math.cos(phi), r * math.sin(phi)), (r * math.cos(phi), -r * math.sin(phi))]
    ax = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis]
    org = {"x": (a0, c[0], c[1]), "y": (c[0], a0, c[1]), "z": (c[0], c[1], a0)}[axis]
    pl = Plane(origin=org, x_dir=up, z_dir=ax)
    return cyl + extrude(pl * Polygon(*tri, align=None), amount=L, dir=ax)


def house(xc, yb, w, sign, z0, z1, grow=0.0):
    """Prisme vertical à section « maison » : carré w puis toit à 45° vers `sign`·Y.
    Imprimé couché, le toit est en haut : pas de plafond à ponter."""
    w2 = w / 2 + grow
    yb = yb - sign * grow
    pts = [(xc - w2, yb), (xc + w2, yb), (xc + w2, yb + sign * 2 * w2),
           (xc, yb + sign * (2 + STEEP) * w2), (xc - w2, yb + sign * 2 * w2)]
    if sign < 0:
        pts = pts[::-1]
    return prism_z(pts, z0, z1)


# --- Pièces -------------------------------------------------------------------------------------
PIECES = []   # (forme, nom, type, niveau, face posée, normale de la face posée)


def add(shape, name, kind, lv, bed, bed_dir=(0, 0, -1)):
    n = math.sqrt(sum(c * c for c in bed_dir))
    PIECES.append((shape, name, kind, lv, bed, [round(c / n, 4) for c in bed_dir]))


def montant(lv, i, side):
    zb = lv * LH
    top = lv == NL - 1
    H = TOP_POST if top else LH
    xa = XF[i]
    front = side == "av"
    y0, y1 = (0, t) if front else (D - t, D)
    s = box(xa - t / 2, xa + t / 2, y0, y1, zb, zb + H)
    # imprimé face intérieure sur le plateau : le haut à l'impression est vers l'extérieur
    yi, so_y = (t, -1) if front else (D - t, 1)                # face intérieure, sens vers l'extérieur
    up = (0, so_y, 0)
    dw = D_["dowel"]
    yb, sg = yi + so_y * dw["inset"], so_y                      # toit du logement vers le haut
    s -= house(xa, yb, dw["w"], sg, zb - 1, zb + dw["len"] / 2 + 0.5, grow=C)
    if not top:
        s -= house(xa, yb, dw["w"], sg, zb + H - dw["len"] / 2 - 0.5, zb + H + 1, grow=C)
    # vis de la traverse (option 3 de la revue) : tête dans la traverse, trou borgne et écrou ici.
    # L'écrou glisse par le flanc côté baie ; il tire vers la face intérieure (le fond de la fente,
    # posé au plateau) ; le toit de la fente est en pointe : pas de pont.
    zc = zb + z_bolt_c
    s -= hole("y", (xa, zc), yi - so_y, yi + so_y * (D_["bolt_len"]["cadre"] - PW + 1), BOLT["hole"])
    yn = yi + so_y * nd
    sx = -1 if i == 2 else 1                                   # flanc par où entre l'écrou
    hf, hz = nut_m / 2, nut_af / 2
    slot = [(yn - so_y * hf, zc - hz), (yn + so_y * hf, zc - hz), (yn + so_y * (hf + hz * STEEP), zc),
            (yn + so_y * hf, zc + hz), (yn - so_y * hf, zc + hz)]
    s -= prism_x(slot, xa - sx * nut_af / math.sqrt(3), xa + sx * (t / 2 + 1))
    if not front:
        # vis d'entretoise le long de X, écrou glissé depuis la face arrière
        ze = zb + z_bolt_e
        for sgn, yy in entretoise_bolts(i):
            face = xa + sgn * t / 2                          # face du montant côté entretoise
            xn = face - sgn * nd                             # centre de l'écrou
            s -= hole("x", (yy, ze), face + sgn, xn - sgn * 6, BOLT["hole"], up=up)
            s -= box(xn - nut_m / 2, xn + nut_m / 2, yy - nut_af / 2, D + 1, ze - nut_af / 2, ze + nut_af / 2)
    cl = D_["clip"]
    if front and i != 1:
        so = -1 if i == 0 else 1                             # côté extérieur
        xo = xa + so * t / 2
        if not top:
            # bras de clip : collé sur la face extérieure, dépasse du haut de L
            arm = box(xo, xo + so * cl["e"], t - cl["w"], t, zb + H - cl["L"], zb + H + cl["L"])
            zt = zb + H + cl["L"]
            b = cl["bump"]
            # profil (x, z) : face d'accroche plate en bas, rampe à 45° en haut pour l'emboîtement
            bump = prism_y([(xo, zt - 4), (xo - so * b, zt - 4), (xo - so * b, zt - 3), (xo, zt - 3 + b)],
                           t - cl["w"], t)
            s = s + arm + bump
        if lv > 0:
            # logement du clip du niveau du dessous
            zt = zb + cl["L"]
            s -= box(xo + so * 1, xo - so * (cl["bump"] + C), t - cl["w"] - C, t + 1,
                     zt - 4 - C, zt - 3 + cl["bump"] + C)
    nm = f"montant {'avant' if front else 'arrière'} {['gauche', 'milieu', 'droite'][i]}"
    add(s, nm, "montant haut" if top else "montant", lv, "face intérieure", (0, -so_y, 0))


def entretoise_bolts(i):
    """(sens vers l'entretoise, y de la vis) pour le montant arrière i."""
    if i == 0:
        return [(1, D - t / 2)]
    if i == 2:
        return [(-1, D - t / 2)]
    return [(-1, D - t / 2 - 4), (1, D - t / 2 + 4)]


def cadre(lv, i):
    zb = lv * LH
    xa = XF[i]
    sides = {0: [1], 1: [-1, 1], 2: [-1]}[i]                # côtés qui donnent sur une baie
    y0, y1 = t, D - t
    s = box(xa - t / 2, xa + t / 2, y0, y1, zb + z_trav0, zb + z_trav1)
    s += box(xa - W_WEB / 2, xa + W_WEB / 2, y0, y1, zb + z_rail0, zb + z_trav0)
    r_lo = xa - (reach + t / 2 if -1 in sides else t / 2)
    r_hi = xa + (reach + t / 2 if 1 in sides else t / 2)
    s += box(r_lo, r_hi, y0, y1, zb + z_rail0, zb + z_rail1)
    w2 = W_WEB / 2
    for sg in (-1, 1):
        g = (t / 2 - w2) * STEEP                            # gousset sous la traverse
        s += prism_y([(xa + sg * w2, zb + z_trav0 - g), (xa + sg * t / 2, zb + z_trav0),
                      (xa + sg * w2, zb + z_trav0)], y0, y1)
    led = D_["ledge"]
    for sg in sides:
        # rebord sur le flanc de la traverse, sous le dessous incliné de la tuile de côté
        u0_, u1 = t / 2, t / 2 + led
        zl = zb + z_side_bottom(u1) - led * STEEP
        assert zl >= zb + z_trav0, "le rebord des tuiles doit rester sur le flanc de la traverse"
        s += prism_y([(xa + sg * u0_, zb + z_side_bottom(u0_)), (xa + sg * u0_, zl),
                      (xa + sg * u1, zb + z_side_bottom(u1))], y0, y1)
        rb = D_["rib"]
        uo = u_tray - C
        s += box(xa + sg * (uo - rb["w"]), xa + sg * uo, y0, y1, zb + z_rail1, zb + z_rail1 + rb["h"])
        # plots entre les lattes
        for yg in GAP_Y:
            s += box(xa + sg * (t / 2 - P["slat_bearing"]), xa + sg * t / 2, yg - gap / 2 + C,
                     yg + gap / 2 - C, zb + z_trav1, zb + z_trav1 + D_["peg_h"])
    if 1 in sides:
        # languette de butée (côté gauche de la baie à droite de ce cadre)
        tg, hl = D_["tongue"], D_["heel"]
        # fente de 1 mm de chaque côté (une fente plus fine se soude au premier niveau :
        # plate.first-layer.gap) ; il reste 0,2 de paroi sous la nervure
        u1 = u_tray - C - D_["rib"]["w"] - 1.2                  # à 1,2 de la nervure
        u0 = u1 - tg["w"]
        ya, yr = 25.0, 25.0 + tg["L"]
        s -= box(xa + u0 - 1, xa + u1 + 1.0, ya - 1, yr, zb + z_rail0 - 1, zb + z_rail1 + 1)
        # languette au bas du rail : imprimée sur le plateau, elle plie vers le bas sous le rail
        zt_ = zb + z_rail0 + tg["e"]
        s += box(xa + u0, xa + u1, ya, yr + 1, zb + z_rail0, zt_)
        yh = ya + hl["ramp"]
        s += prism_x([(ya, zt_), (yh, zb + hl["top"]), (yh + hl["len"], zb + hl["top"]),
                      (yh + hl["len"], zt_)], xa + u0, xa + u1)
    # vis vers les montants avant et arrière : tête dans une poche ouverte par le dessus (comme
    # l'entretoise), trou en goutte dans la paroi d'about
    zc = zb + z_bolt_c
    pl = D_["bolt_len"]["cadre"] + BOLT["head_h"] + 1
    for ye, sg in ((y0, 1), (y1, -1)):
        s -= hole("y", (xa, zc), ye - 1, ye + sg * (PW + 1), BOLT["hole"], up=(0, 0, 1))
        s -= box(xa - cb_d / 2, xa + cb_d / 2, ye + sg * PW, ye + sg * (PW + pl), zc - cb_d / 2,
                 zb + z_trav1 + D_["peg_h"] + 1)          # traverse aussi les plots : pas de plafond
    if i != 1:
        # queues d'aronde du panier, face extérieure
        so = -1 if i == 0 else 1
        dv = D_["dovetail"]
        xo = xa + so * t / 2
        for yc in dv["y"]:
            s += prism_z([(xo, yc - dv["neck"] / 2), (xo + so * dv["depth"], yc - dv["head"] / 2),
                          (xo + so * dv["depth"], yc + dv["head"] / 2), (xo, yc + dv["neck"] / 2)]
                         [:: 1 if so > 0 else -1], zb + z_trav0, zb + z_trav1)
            g = (t / 2 + dv["depth"] - w2) * STEEP
            s += prism_y([(xa + so * w2, zb + z_trav0 - g), (xa + so * (t / 2 + dv["depth"]), zb + z_trav0),
                          (xa + so * w2, zb + z_trav0)], yc - dv["head"] / 2, yc + dv["head"] / 2)
    nm = f"traverse {['gauche', 'milieu', 'droite'][i]}"
    add(s, nm, "traverse milieu" if i == 1 else "traverse extérieure", lv, "rail sur le plateau")


def entretoise(lv, j):
    zb = lv * LH
    xl, xr = XF[j] + t / 2, XF[j + 1] - t / 2
    s = box(xl, xr, D - t, D, zb + z_trav0, zb + z_trav1)
    ze = zb + z_bolt_e
    wall = 6.0
    for xe, sgn, i in ((xl, 1, j), (xr, -1, j + 1)):
        yy = next(y for d, y in entretoise_bolts(i) if d == sgn)
        s -= hole("x", (yy, ze), xe - 1, xe + sgn * (wall + 1), BOLT["hole"], up=(0, 0, 1))
        pl = D_["bolt_len"]["entretoise"] + BOLT["head_h"] + 1
        assert wall == PW
        s -= box(xe + sgn * wall, xe + sgn * (wall + pl), yy - cb_d / 2, yy + cb_d / 2, ze - cb_d / 2,
                 zb + z_trav1 + 1)
    add(s, f"entretoise {'gauche' if j == 0 else 'droite'}", "entretoise", lv, "dessous")


def lattes(lv, j):
    zb = lv * LH
    x0 = XF[j] + t / 2 - P["slat_bearing"]
    x1 = XF[j + 1] - t / 2 + P["slat_bearing"]
    for k, y in enumerate(SLAT_Y):
        add(box(x0, x1, y, y + SW, zb + z_trav1, zb + z_slat1), f"latte {k + 1} baie "
            f"{'gauche' if j == 0 else 'droite'}", "latte", lv, "face large")


def tuiles(lv, j):
    """Tuiles en entonnoir : chaque tuile descend vers la barque ; les coins de la tuile de côté
    descendent aussi vers l'avant ou l'arrière (surface = la plus haute des deux pentes) ; les
    tuiles avant et arrière reposent sur ces coins, 0,2 au-dessus."""
    zb = lv * LH
    bay = "gauche" if j == 0 else "droite"
    y_end = D - t - C
    u0 = t / 2 + C
    hi = zb + Z_T + TT
    for sg, xa, nm in ((1, XF[j], "gauche"), (-1, XF[j + 1], "droite")):
        xs = (xa + sg * u0, xa + sg * U_LOW)
        main = prism_y([(xs[1], zb + Z_T), (xs[1], hi), (xs[0], hi + SLOPE * (U_LOW - u0)),
                        (xs[0], zb + z_side_bottom(u0))], 0, y_end)
        above = prism_y([(xs[1], zb + Z_T), (xs[1], zb + Z_T + 80), (xs[0], zb + Z_T + 80),
                         (xs[0], zb + z_side_bottom(u0))], 0, y_end)
        ramp_f = prism_x([(0, hi - 80), (Y_F, hi - 80), (Y_F, hi), (0, hi + SLOPE * Y_F)], *xs)
        ramp_b = prism_x([(Y_B, hi - 80), (y_end, hi - 80), (y_end, hi + SLOPE * (y_end - Y_B)), (Y_B, hi)],
                         *xs)
        s = main + (ramp_f & above) + (ramp_b & above)
        add(s, f"tuile {nm} baie {bay}", "tuile de côté", lv, "dessous incliné", (-sg * SLOPE, 0, -1))
    xl, xr = XF[j] + u_tray, XF[j + 1] - u_tray
    lo = hi + C
    for front in (True, False):
        if front:
            sec = [(0, lo + SLOPE * Y_F), (Y_F, lo), (Y_F, lo + TT), (0, lo + TT + SLOPE * Y_F)]
            cut = (y_tray0, Y_F + 1)
        else:
            sec = [(Y_B, lo), (y_end, lo + SLOPE * (y_end - Y_B)), (y_end, lo + TT + SLOPE * (y_end - Y_B)),
                   (Y_B, lo + TT)]
            cut = (Y_B - 1, y_tray1)
        s = prism_x(sec, xl, xr)
        # au-dessus du bord de la barque, la tuile ne recouvre pas la tuile de côté
        s -= box(xl - 1, xl + ov, cut[0], cut[1], lo - 1, lo + TT + 30)
        s -= box(xr + 1, xr - ov, cut[0], cut[1], lo - 1, lo + TT + 30)
        add(s, f"tuile {'avant' if front else 'arrière'} baie {bay}", "tuile avant/arrière", lv,
            "dessous incliné", (0, -SLOPE if front else SLOPE, -1))


def barque(lv, j):
    zb = lv * LH
    xb = BAYS[j]
    x0, x1 = xb - TX / 2, xb + TX / 2
    w = P.get("tray_wall", 1.8)
    s = box(x0, x1, y_tray0, y_tray1, zb + z_tray0, zb + z_tray1)
    s -= box(x0 + w, x1 - w, y_tray0 + w, y_tray1 - w, zb + z_tray0 + D_["tray_bottom"], zb + z_tray1 + 1)
    # lèvre : gousset à 45° sous la prise
    yl = y_tray0 - lip["d"] + (z_tray1 - lip["h"] - z_tray0) / STEEP      # pied du gousset
    s += prism_x([(y_tray0 - lip["d"], zb + z_tray1 - lip["h"]), (min(yl, y_tray0), zb + z_tray0),
                  (y_tray0, zb + z_tray0), (y_tray0, zb + z_tray1), (y_tray0 - lip["d"], zb + z_tray1)],
                 xb - lip["w"] / 2, xb + lip["w"] / 2)
    # ergot de butée, côté gauche : bloc posé sur le rail + pont de 3,4 au-dessus de la nervure
    eg, tr = D_["ergot"], P["tray_travel"]
    xa = XF[j]
    yh = 25.0 + D_["heel"]["ramp"] + D_["heel"]["len"]           # face arrière du talon
    ye = yh + tr
    ub = u_tray - C - D_["rib"]["w"] - C                         # bord extérieur de la nervure − jeu
    s += box(xa + u_tray - eg["out"], xa + ub, ye, ye + eg["len"], zb + z_tray0, zb + eg["z1"])
    s += box(xa + ub, xa + u_tray, ye, ye + eg["len"], zb + eg["z0"], zb + eg["z1"])
    add(s, f"barque baie {'gauche' if j == 0 else 'droite'}", "barque", lv, "fond")


def panier(so):
    """Panier demi-cercle contre la traverse extérieure du niveau 1 (so = -1 gauche, +1 droite)."""
    xa = XF[0 if so < 0 else 2]
    xo = xa + so * (t / 2 + C)                                  # jeu contre la face des montants
    R, Hh, wl = P["basket_r"], P["basket_h"], P["basket_wall"]
    yc = (D_["dovetail"]["y"][0] + D_["dovetail"]["y"][1]) / 2
    z0, z1 = z_trav0 + C, z_slat1 + Hh - ST      # comme le croquis ; pend sur les queues d'aronde
    cyl = Pos(xo, yc, (z0 + z1) / 2) * Cylinder(R, z1 - z0)
    half = box(xo, xo + so * (R + 1), yc - R - 1, yc + R + 1, z0 - 1, z1 + 1)
    s = cyl & half
    inner = (Pos(xo, yc, (z0 + wl + z1 + 1) / 2) * Cylinder(R - wl, z1 + 1 - z0 - wl)) & \
        box(xo + so * wl, xo + so * (R + 1), yc - R, yc + R, z0 + wl, z1 + 2)
    s -= inner
    dv, bb = D_["dovetail"], D_["basket_boss"]
    for y in dv["y"]:
        s += box(xo, xo + so * bb, y - dv["head"] / 2 - 4, y + dv["head"] / 2 + 4, z0, z1)
        n2, h2 = dv["neck"] / 2 + C, dv["head"] / 2 + C
        dd = dv["depth"] + C
        tz = z_trav1                                             # plafond de la rainure au repos
        groove = prism_z([(xo, y - n2), (xo + so * dd, y - h2), (xo + so * dd, y + h2), (xo, y + n2)]
                         [:: 1 if so > 0 else -1], z0 - 1, tz)
        roof = prism_x([(y - h2, tz), (y + h2, tz), (y, tz + h2)], xo, xo + so * dd)
        s -= groove + roof
    add(s, f"panier {'gauche' if so < 0 else 'droit'}", "panier", 0, "fond")


def goujon(lv, i, side):
    zt = (lv + 1) * LH
    dw = D_["dowel"]
    front = side == "av"
    yi, so_y = (t, -1) if front else (D - t, 1)
    s = house(XF[i], yi + so_y * dw["inset"], dw["w"], so_y, zt - dw["len"] / 2, zt + dw["len"] / 2)
    add(s, f"goujon {'avant' if front else 'arrière'} {['gauche', 'milieu', 'droite'][i]}", "goujon",
        lv, "face plate", (0, -so_y, 0))


def build():
    PIECES.clear()
    for lv in range(NL):
        for i in range(3):
            for side in ("av", "ar"):
                montant(lv, i, side)
            cadre(lv, i)
        for j in range(2):
            entretoise(lv, j)
            lattes(lv, j)
            tuiles(lv, j)
            barque(lv, j)
        if lv < NL - 1:
            for i in range(3):
                for side in ("av", "ar"):
                    goujon(lv, i, side)
    for so in P["baskets"]:
        panier(-1 if so == "left" else 1)
    return PIECES


def main():
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*.stl"):
        f.unlink()
    pieces = build()
    solids, meta, labels = [], [], {}
    bed = P["bed_mm"]
    for n, (shape, name, kind, lv, face, bed_dir) in enumerate(pieces):
        sl = shape.solids()
        assert len(sl) == 1, f"{name} niveau {lv + 1} : {len(sl)} solides"
        so = sl[0]
        so.label = f"{name} n{lv + 1}"
        solids.append(so)
        bb = so.bounding_box()
        ext = sorted((bb.size.X, bb.size.Y, bb.size.Z))
        fits = ext[2] <= bed or (ext[2] + ext[1]) / math.sqrt(2) <= bed
        meta.append({"i": n, "name": name, "kind": kind, "level": lv + 1, "bed_face": face, "bed_dir": bed_dir,
                     "volume_cm3": round(so.volume / 1000, 2), "extents": [round(e, 1) for e in ext],
                     "fits_bed": fits, "valid": so.is_valid})
        labels[f"{so.volume / 1000:.2f}"] = kind
        export_stl(so, str(OUT / f"{n:03d}.stl"))
    export_step(Compound(children=solids, label="support-chaussures"), str(OUT / "support-chaussures.step"))
    # rack monté, pour la revue (pièce « assemblage »)
    export_stl(Compound(children=solids), str(OUT / "assemblage.stl"))
    (OUT / "pieces.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
    bad = [m for m in meta if not m["fits_bed"] or not m["valid"]]
    vol = sum(m["volume_cm3"] for m in meta)
    print(f"{len(meta)} pièces, {vol:.0f} cm3 ; hors plateau ou invalides : {bad or 'aucune'}")
    kinds = {}
    for m in meta:
        k = kinds.setdefault(m["kind"], [0, 0.0, m["extents"]])
        k[0] += 1
        k[1] += m["volume_cm3"]
    for k, (nb, v, ext) in kinds.items():
        print(f"  {k:22s} × {nb:3d}  {v:8.1f} cm3  {ext}")


if __name__ == "__main__":
    sys.exit(main())
