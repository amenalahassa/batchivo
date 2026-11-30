"""Modèle 3D du porteur pliable d'escalade, v4 (/preflight design).

Part de la géométrie du croquis v4 validé le 2026-11-29 (porteur_escalade_v4_geom.py : une seule
description des pièces) et ajoute les détails fonctionnels lus dans params.yaml (`design_v4`) :
- faces avant / arrière d'un seul tenant : barre basse + barre haute en U + deux montants,
  fentes des modules dans l'âme, trous de pivot Ø3,4 à travers les deux brides ;
- bras à genou en deux maillons, recouvrement à mi-bois sur le disque du genou, trous Ø3,4 ;
- plateau du sac à crochets ; modules téléphone, écouteurs, gourde à crochets.

Visserie (non imprimée) : vis M3 × 25 ISO 4762 + écrou frein ISO 10511 côté extérieur.

Sorties (exports/) : porteur-escalade.step (assemblage, un solide par pièce imprimée, dans l'ordre
de PIECES), un STL de contrôle par pièce nommé par son code, labels.json pour `codes.py inventory`.
Avec --styles : un STEP par style et par groupe de couleur (exports/styles/), pour les rendus.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build123d import (  # noqa: E402
    Axis,
    Compound,
    Cylinder,
    Polygon,
    Pos,
    Rot,
    chamfer,
    export_step,
    export_stl,
    extrude,
    fillet,
)
import porteur_escalade_v4_geom as G  # noqa: E402
from porteur_escalade_v4_geom import (  # noqa: E402
    ARMS,
    FACE_OF,
    H_ch,
    MODULES,
    OUT,
    PARTS,
    PARAMS,
    SOLIDS,
    Xb,
    Xp,
    Yp,
    Yw_out,
    Z_max,
    hI,
    lw,
    mod,
    p,
    plate1,
    pw,
    stadium,
    v4,
    w,
    z_top,
)

dv = p["design_v4"]
hole = G.PIVOT_HOLE                     # Ø3,4 (vis M3) ou Ø6,4 (goupille, version 2)
PIN = G.PIVOT == "pin"
pin = v4["pivot_pin"]
ga_knee = v4["knee_axial_gap"]["value"] / 2
stack = dv["link_stack"]["value"]
tail = dv["clip_tail"]["value"]
tongue = dv["clip_tongue"]["value"]
bump, bump_d = dv["clip_bump"]["value"], dv["clip_bump"]["diameter"]
CODES = PARAMS.parent / "codes.yaml"


def fuse(shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out + s
    return out


def bore(x, y, z0, z1, d=None):
    """Trou d'axe Z de z0 − 1 à z1 + 1 (traversant). Corrigé le 2026-11-30 : l'ancien perçage
    partait de z0 − 1 + h/2 (Cylinder align=None puis décalé de h/2) ; le bas de chaque pièce
    n'était pas percé (bride basse des U, moitié basse des maillons)."""
    return Pos(x, y, (z0 + z1) / 2) * Cylinder((d or hole) / 2, z1 - z0 + 2)


def teardrop_z(x, y, z0, z1, up_y, d=hole):
    """Trou d'axe Z en goutte, pointe vers up_y (±1) : la face s'imprime à plat, ce trou est alors
    horizontal et son haut ne s'affaisse pas (revue check, correction 4 ; pointe à 90°, pente 45°)."""
    from build123d import Box

    r, L = d / 2, z1 - z0 + 2
    tip = Pos(x, y + up_y * r / 2 ** 0.5, (z0 + z1) / 2) * Rot(0, 0, 45) * Box(r, r, L)
    return bore(x, y, z0, z1, d) + tip


def teardrop_x(x, y, z, d, L, up_y):
    from build123d import Box

    r = d / 2
    tip = Pos(x, y + up_y * r / 2 ** 0.5, z) * Rot(45, 0, 0) * Box(L, r, r)
    return Pos(x, y, z) * Rot(0, 90, 0) * Cylinder(r, L) + tip


# --- Faces rigides : barres en U + montants, trous de pivot à travers les brides -------------
def face(f, post=None):
    fn = "av" if f < 0 else "ar"
    names = [n for n in PARTS if FACE_OF.get(n) == f]
    shapes = [SOLIDS[n] for n in names if not n.startswith("montant") or post is None]
    if post is not None:
        for s in (-1, 1):
            shapes.append(post(s, f))
            fp, z0, z1 = PARTS[f"montant_{'g' if s < 0 else 'd'}_{fn}"][-1]   # oreille de sangle
            shapes.append(Pos(0, 0, z0) * extrude(fp, amount=z1 - z0))
    shape = fuse(shapes)
    # face imprimée à plat, extérieur sur le plateau : le haut d'impression est vers -f (l'intérieur)
    for s in (-1, 1):                       # œil de l'oreille, axe X, pour le mousqueton
        shape = shape - teardrop_x(s * (Xb + pw / 2), f * G.y_tab, G.z_eye, G.tab_hole, pw + 4, -f)
    if PIN:
        shape = fuse([shape] + pin_bosses(f))
    for z0 in (0.0, z_top):
        for s in (-1, 1):
            shape = shape - teardrop_z(s * Xp, f * Yp, z0, z0 + H_ch, -f)
            if PIN:   # tête encastrée en haut, ergots encastrés en bas : rien ne dépasse
                cb = pin["cb_depth"]
                shape = shape - teardrop_z(s * Xp, f * Yp, z0 + H_ch - cb + 1, z0 + H_ch, -f,
                                           d=pin["head_cb"])
                shape = shape - teardrop_z(s * Xp, f * Yp, z0, z0 + cb - 1, -f, d=pin["barb_cb"])
    return shape, f"face_{fn}"


def link_z(name, f):
    """Tranche (z) du maillon d'un bras qui touche la face f : maillon avant (bas) côté avant,
    maillon arrière (haut) côté arrière, comme dans links()."""
    s, z0, z1 = ARMS[name]
    zm = z0 + stack * (z1 - z0)
    return (z0, zm - ga_knee) if f < 0 else (zm + ga_knee, z1)


def pin_bosses(f):
    """Version 2 : remplit les couches vides du U autour de chaque pivot (le maillon garde sa
    tranche, à 0,3 de jeu). La goupille est tenue sur toute sa longueur : elle ne plie plus, elle
    ne travaille qu'en cisaillement (params.yaml, pivot_pin)."""
    out = []
    for name, (s, _, _) in ARMS.items():
        z0 = 0.0 if "_bas_" in name else z_top
        lz0, lz1 = link_z(name, f)
        for a, b in ((z0 + w, lz0 - G.pg), (lz1 + G.pg, z0 + H_ch - w)):
            if b - a > 0.4:
                from build123d import Box

                fp = stadium((s * Xp, f * Yp), (s * Xp, f * (G.Yw_in + 10)), lw)
                ya, yb = G.hI - 1, G.Yw_in + 0.5               # sans dépasser l'âme du U
                clip = Pos(s * Xp, f * (ya + yb) / 2, (a + b) / 2) * Box(lw + 2, yb - ya, b - a + 2)
                out.append((Pos(0, 0, a) * extrude(fp, amount=b - a)) & clip)
    return out


def make_pin(L, slot_len):
    """Goupille à clip, axe Z, de z = 0 (bout à ergots) à z = L (tête) ; fendue en deux lames
    (±y) sur slot_len ; ergots sur ±y, rampe d'entrée en bas, face de retenue en haut ; méplat
    en −x pour l'impression couchée (lames dans le plan des couches)."""
    from build123d import Box, Cone

    r, cb = pin["d"] / 2, pin["cb_depth"]
    shaft = Pos(0, 0, (L - pin["head_t"]) / 2) * Cylinder(r, L - pin["head_t"])
    head = Pos(0, 0, L - pin["head_t"] / 2) * Cylinder(pin["head_d"] / 2, pin["head_t"])
    rb, bl = pin["barb_d"] / 2, pin["barb_len"]
    z_b = (cb - bl) / 2                                    # ergot centré dans le lamage
    ramp = Pos(0, 0, z_b + bl / 4) * Cone(r, rb, bl / 2)
    ring = Pos(0, 0, z_b + 3 * bl / 4) * Cylinder(rb, bl / 2)
    barbs = (ramp + ring) & (Pos(0, 0, z_b + bl / 2) * Box(3.0, 2 * rb + 1, bl))
    body = shaft + head + barbs
    body = body - Pos(0, 0, slot_len / 2 - 0.5) * Box(2 * pin["head_d"], pin["slot_w"], slot_len + 1)
    flat = r - pin["flat"]
    return body - Pos(-flat - 10, 0, L / 2) * Box(20, 40, L + 2)            # méplat : x > −flat


def pins():
    """Les 12 goupilles posées : 8 aux faces (toute la hauteur du U), 4 aux genoux (deux maillons)."""
    out = []
    face_pin = make_pin(H_ch, pin["slot_face"])
    for name, (s, za, zb) in ARMS.items():
        z0 = 0.0 if "_bas_" in name else z_top
        for f in (-1, 1):
            out.append((Pos(s * Xp, f * Yp, z0) * face_pin, "goupille_face"))
        out.append((Pos(s * Xp, 0, za) * make_pin(zb - za, pin["slot_knee"]), "goupille_genou"))
    return out


# --- Bras : deux maillons superposés + clip du genou ------------------------------------------
# Maillon avant en bas, maillon arrière en haut, chacun la moitié de l'épaisseur du bras : ils se
# croisent au genou et plient à plat l'un sur l'autre. Le maillon arrière se prolonge au-delà du
# genou par une queue posée sur le maillon avant ; amincie, elle fait languette, et son ergot tombe
# dans une encoche du maillon avant bras tendu. Pour plier : soulever le bout de la languette.
def links(name):
    s, z0, z1 = ARMS[name]
    zm = z0 + stack * (z1 - z0)
    ga = v4["knee_axial_gap"]["value"] / 2           # jeu axial au genou (revue check, correction 6)
    x = s * Xp
    y_bump = -(tail - lw / 2)               # centre du bout arrondi de la queue
    av = Pos(0, 0, z0) * extrude(stadium((x, -Yp), (x, 0.0), lw), amount=zm - ga - z0)
    av = av - Pos(x, y_bump, zm - bump - 0.2) * Cylinder(bump_d / 2 + 0.2, 2 * (bump + 0.2))   # encoche
    ar = Pos(0, 0, zm + ga) * extrude(stadium((x, y_bump), (x, Yp), lw), amount=z1 - zm - ga)
    root = lw / 2 + 0.5                     # la languette commence au bord du disque du genou
    ar = ar - Pos(x, (-root + y_bump - lw / 2) / 2, (zm + z1 - tongue) / 2 - 0.5) * _box(
        lw + 2, -y_bump + lw / 2 - root, z1 - tongue - zm + 1)
    zb = zm - bump
    ar = ar + Pos(x, y_bump, (zb + z1 - tongue) / 2) * Cylinder(bump_d / 2, z1 - tongue - zb)    # ergot
    for y in (-Yp, 0.0):
        av = av - bore(x, y, z0, zm - ga)
    for y in (0.0, Yp):
        ar = ar - bore(x, y, zm + ga, z1)
    if PIN:   # genou : ergots encastrés sous le maillon avant, tête encastrée sur le maillon arrière
        cb = pin["cb_depth"]
        av = av - Pos(x, 0, z0 - 1 + (cb + 1) / 2) * Cylinder(pin["barb_cb"] / 2, cb + 1)
        ar = ar - Pos(x, 0, z1 + 1 - (cb + 1) / 2) * Cylinder(pin["head_cb"] / 2, cb + 1)
    return [(av, f"{name}_av"), (ar, f"{name}_ar")]


def _circle(r, n=48):
    import math

    return [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)]


# --- Gourde : le gobelet ne touche la plaque que sur une ligne au croquis ; un pont les soude ---
def gourde():
    rb_in = mod["bottle"]["footprint"][0] / 2 + p["clearance"]["slide"]["value"]
    rb_out = rb_in + w
    yb = plate1 + rb_out
    h = p["floor"]["value"] + p["wall_height_ratio"]["value"] * mod["bottle"]["height"]
    bridge = Pos(0, (plate1 - 0.5 + yb) / 2, h / 2) * _box(1.2 * rb_out, yb - plate1 + 0.5, h)
    return SOLIDS["module_gourde"] + bridge - Pos(0, yb, p["floor"]["value"] + h / 2) * Cylinder(rb_in, h)


KIND = {"face": "face", "bras": "maillon", "plateau": "plateau du sac",
        "module_tel": "module téléphone", "module_ecouteurs": "module écouteurs",
        "module_gourde": "module gourde",
        "boucle": "boucle de sangle", "goupille_face": "goupille de face",
        "goupille_genou": "goupille de genou"}


def kind(label):
    k = next(v for key, v in KIND.items() if label.startswith(key))
    return f"{k} {'avant' if label.endswith('_av') else 'arrière'}" if k == "maillon" else k


def trim_hooks(m):
    """Arrondit les crochets d'un module dans l'épaisseur de l'âme : la fente est oblongue
    (bouts en demi-cercle), le crochet extrudé est rectangulaire, et ses quatre coins entraient
    dans la face (check 2026-11-29 : 48 à 96 mm³ d'interférence par module). Dans l'âme, le
    crochet devient l'oblong de la fente réduit du jeu ; hors de l'âme, rien ne change."""
    from build123d import Box, Cylinder

    bb = m.bounding_box()
    L, Wd = G.slot_l - 2 * G.hc, G.slot_w - 2 * G.hc
    # deux zones : dans l'âme, le crochet tient dans la fente au repos ET soulevé ; en dedans (rebord),
    # il ne passe la fente que soulevé (test d'agencement 2026-11-29)
    zones = [(G.Yw_in, G.Yw_out + 0.02, True), (G.Yw_in - G.cl - G.LIP_T - 0.5, G.Yw_in, False)]
    sites = [(f, z, x, zone) for f in (-1, 1)
             if bb.min.Y - 1 < f * (G.Yw_in + G.Yw_out) / 2 < bb.max.Y + 1
             for z in (G.web_mid, G.z_top + G.web_mid) for zone in zones
             for x in G.slot_x if bb.min.X - G.slot_l < x < bb.max.X + G.slot_l]
    for f, z, x, (y0, y1, at_rest) in sites:
        yc, depth = f * (y0 + y1) / 2, y1 - y0
        box = Pos(x, yc, z) * Box(G.slot_l + 4, depth, G.slot_w + 10)
        keep = Pos(x, yc, z) * Box(L - Wd, depth + 1, Wd)
        for sx in (-1, 1):
            keep = keep + Pos(x + sx * (L - Wd) / 2, yc, z) * Rot(90, 0, 0) * Cylinder(Wd / 2, depth + 1)
        lifted = Pos(0, 0, -G.LIFT) * keep
        keep = keep & lifted if at_rest else lifted
        out = m - (box - keep)
        if len(out.solids()) == 1 and out.is_valid:
            m = out.solids()[0]
    return m


# --- Pièces imprimées (ordre = ordre des solides dans le STEP) --------------------------------
def build(style=None):
    st = STYLES.get(style, {})
    pieces = [face(-1, st.get("post")), face(1, st.get("post"))]
    for n in ARMS:
        pieces += links(n)
    tray = SOLIDS["plateau"]
    pieces.append((st["tray"](tray) if "tray" in st else tray, "plateau"))
    for n in MODULES:
        m = SOLIDS[n] if n != "module_gourde" else gourde()
        m = st["module"](m, n) if "module" in st else m
        # après le style : ses congés d'arêtes concaves rajoutent de la matière dans la fente
        pieces.append((G.module_detents(trim_hooks(m), n), n))   # cran après la taille des crochets
    if PIN:
        pieces += pins()
    for extra, label in st.get("extras", lambda: [])():
        pieces.append((extra, label))
    return pieces


# =================================================================================================
# Styles proposés (rendus de comparaison ; aucun ne change une cote fonctionnelle)
# =================================================================================================
def post_box(s, f):
    x0 = Xb if s > 0 else -Xb - pw
    y0, y1 = (hI, Yw_out) if f > 0 else (-Yw_out, -hI)
    return Pos(x0 + pw / 2, (y0 + y1) / 2, Z_max / 2) * _box(pw, y1 - y0, Z_max)


def _box(x, y, z):
    from build123d import Box

    return Box(x, y, z)


def safe(op, shape, *a, **k):
    try:
        out = op(*a, **k)
        return out if out.is_valid else shape
    except Exception:  # noqa: BLE001 — un congé impossible garde l'arête vive
        return shape


# A. « Prise » : formes douces de prise d'escalade, montants arrondis, plateau à grands rayons
def post_round(s, f):
    b = post_box(s, f)
    b = safe(fillet, b, b.edges().filter_by(Axis.Z), radius=5)
    return safe(fillet, b, b.edges().group_by(Axis.Z)[-1], radius=4)


def tray_round(t):
    return safe(fillet, t, t.edges().filter_by(Axis.Z).group_by(Axis.Z)[-1]
                .filter_by(lambda e: e.length > 4), radius=3)


def module_round(m, n):
    """Bords arrondis du module : grands rayons aux coins hauts du dos, coins verticaux et
    arêtes hautes des parois adoucis (rayon réduit si le congé ne passe pas)."""
    bb = m.bounding_box()
    top = [e for e in m.edges().filter_by(Axis.Y) if e.center().Z > bb.max.Z - 0.5
           and min(abs(e.center().X - bb.min.X), abs(e.center().X - bb.max.X)) < 0.5]
    for r in (8, 5, 3):
        out = safe(fillet, m, top, radius=r)
        if out is not m:
            m = out
            break
    vert = [e for e in m.edges().filter_by(Axis.Z) if e.length > 6]
    for r in (2.0, 1.2):
        out = safe(fillet, m, vert, radius=r)
        if out is not m:
            m = out
            break
    lips = [e for e in m.edges().filter_by(Axis.X) if e.center().Z > 4 and e.length > 6]
    return safe(fillet, m, lips, radius=1.0)


# B. « Alpin » : arêtes chanfreinées, ajours triangulés dans le plateau et les poches
def post_chamfer(s, f):
    b = post_box(s, f)
    b = safe(chamfer, b, b.edges().filter_by(Axis.Z), length=2.5)
    return safe(chamfer, b, b.edges().group_by(Axis.Z)[-1], length=3)


def tray_truss(t):
    bb = t.bounding_box()
    tri = []
    step, r = 26.0, 9.0
    ny, nx = int(bb.size.Y / step), int(bb.size.X / step)
    for i in range(-nx, nx + 1):
        for j in range(-ny // 2 - 1, ny // 2 + 2):
            up = (i + j) % 2 == 0
            cx, cy = i * step / 2 * 1.0 + 0, j * step * 0.87
            if abs(cx) + r > bb.max.X - 10 or abs(cy) + r > bb.max.Y - 10:
                continue
            pts = [(0, r), (-r * 0.87, -r / 2), (r * 0.87, -r / 2)] if up else \
                  [(0, -r), (-r * 0.87, r / 2), (r * 0.87, r / 2)]
            tri.append(Pos(cx, cy, bb.min.Z - 1) * extrude(Polygon(*pts), amount=bb.size.Z + 2))
    return t - fuse(tri) if tri else t


def module_truss(m, n):
    """Rangée de triangles alternés ajourés dans la paroi extérieure des poches."""
    if n == "module_gourde":
        return m
    o = {"module_tel": mod["phone"], "module_ecouteurs": mod["earbuds"]}.get(n)
    if o is None:
        return m
    fl_ = p["floor"]["value"]
    wall_h = fl_ + p["wall_height_ratio"]["value"] * o["height"]
    bb = m.bounding_box()
    r = min(9.0, (wall_h - fl_) * 0.3)
    y_wall = bb.min.Y + w / 2
    rows = max(1, int((wall_h - fl_ - 6) / (1.9 * r)))
    cuts = []
    for row in range(rows):
        zc = fl_ + 3 + r * 0.95 + row * 1.9 * r
        k = 0
        xc = bb.min.X + w + 4 + r * 0.87
        while xc + r * 0.87 < bb.max.X - w - 4:
            up = (k + row) % 2 == 0
            pts = [(0, r), (-r * 0.87, -r / 2), (r * 0.87, -r / 2)] if up else                   [(0, -r), (-r * 0.87, r / 2), (r * 0.87, r / 2)]
            dz = -r / 4 if up else r / 4
            cuts.append(Pos(xc, y_wall, zc + dz) * Rot(90, 0, 0) * extrude(Polygon(*pts), amount=w + 1, both=True))
            xc += r * 0.87 + 1.6
            k += 1
    return m - fuse(cuts) if cuts else m


# C. « Mousqueton » : deux tons, boucles de sangle en mousqueton aux bouts de la barre haute
def carabiners():
    out = []
    zc = z_top + H_ch / 2
    for s in (-1, 1):
        x0 = s * (Xb + pw)
        ring = extrude(stadium((0, 0), (s * 22, 0), 18), amount=w * 2) - extrude(
            stadium((0, 0), (s * 22, 0), 18 - 2 * 4.5), amount=w * 2)
        ring = Pos(x0, Yw_out - w, zc) * Rot(90, 0, 0) * ring.moved(Pos(0, 0, -w))
        out.append((ring, f"boucle_sangle_{'g' if s < 0 else 'd'}"))
    return out


# D. « Sommet » : montants qui finissent en pic, silhouette de montagne ajourée sur les poches
def post_peak(s, f):
    b = post_box(s, f)
    b = safe(fillet, b, b.edges().filter_by(Axis.Z), radius=2)
    x0 = Xb + pw / 2 if s > 0 else -Xb - pw / 2
    y0, y1 = (hI, Yw_out) if f > 0 else (-Yw_out, -hI)
    peak = Pos(x0, y0, Z_max) * Rot(-90, 0, 0) * extrude(
        Polygon((-pw / 2, 0), (pw / 2, 0), (0, -14)), amount=y1 - y0)
    return b + peak


def mountain(m, n):
    """Silhouette de montagne ajourée dans la paroi extérieure des poches (pas dans la plaque)."""
    if n == "module_gourde":
        return m
    o = {"module_tel": mod["phone"], "module_ecouteurs": mod["earbuds"]}.get(n)
    if o is None:
        return m
    fl_ = p["floor"]["value"]
    wall_h = fl_ + p["wall_height_ratio"]["value"] * o["height"]
    bb = m.bounding_box()
    h = min(wall_h - fl_ - 6, (bb.size.X - 2 * w - 12) / 2, 34)
    xc = (bb.min.X + bb.max.X) / 2
    pts = [(-h, 0), (-h * 0.35, h * 0.75), (-h * 0.1, h * 0.5), (h * 0.3, h), (h, 0)]
    cut = Pos(xc, bb.min.Y + w / 2, fl_ + 3) * Rot(90, 0, 0) * extrude(
        Polygon(*pts, align=None), amount=w + 1, both=True)
    return m - cut


# =================================================================================================
# Motifs d'ajours « escalade » (style retenu : formes A, couleurs B ; motif à choisir)
# Chaque générateur rend des polygones (u, v) qui remplissent un rectangle W × H centré en 0.
# =================================================================================================
import math  # noqa: E402
import random  # noqa: E402


def _arc_slot(curve, t0, t1, width, n=24):
    """Fente de largeur `width` le long d'une courbe paramétrée (u(t), v(t)), t ∈ [t0, t1]."""
    pts = [curve(t0 + (t1 - t0) * k / n) for k in range(n + 1)]
    left, right = [], []
    for k, (u, v) in enumerate(pts):
        a, b = pts[max(k - 1, 0)], pts[min(k + 1, n)]
        du, dv = b[0] - a[0], b[1] - a[1]
        L = math.hypot(du, dv) or 1.0
        nu, nv = -dv / L * width / 2, du / L * width / 2
        left.append((u + nu, v + nv))
        right.append((u - nu, v - nv))
    return left + right[::-1]


def motif_topo(W, H):
    """Courbes de niveau d'un sommet : fentes coupées de ponts pour que rien ne se détache."""
    out = []
    cx, cy = W * 0.12, -H * 0.05
    rmax = 0.5 * min(W, H) * 0.95
    for k in range(1, 6):
        r0 = rmax * k / 5.4

        def c(t, r0=r0, k=k):
            r = r0 * (1 + 0.13 * math.sin(3 * t + k * 0.5) + 0.06 * math.sin(5 * t + 1.3))
            return (cx + r * math.cos(t) * W / min(W, H), cy + r * math.sin(t) * H / min(W, H) * 0.95)
        gap = 0.45 if k > 1 else 0.9
        for j in range(3):
            t0 = j * 2 * math.pi / 3 + gap / 2 + k * 0.4
            out.append(_arc_slot(c, t0, t0 + 2 * math.pi / 3 - gap, 2.4, 40))
    return [o for o in out if all(abs(u) < W / 2 - 1 and abs(v) < H / 2 - 1 for u, v in o)]


def _peak(x, base, h):
    return [(x - base / 2, 0), (x - base * 0.18, h * 0.75), (x - base * 0.05, h * 0.5),
            (x + base * 0.15, h), (x + base / 2, 0)]


def motif_crete(W, H):
    """Ligne de crête : silhouettes de sommets de tailles variées, en rangées."""
    out, rows = [], max(1, int(H // 34))
    rh = H / rows
    for r in range(rows):
        x, k = -W / 2 + 3, 0
        while True:
            base = (22, 30, 18, 26)[(k + r) % 4] * min(1.0, rh / 34)
            if x + base > W / 2 - 3:
                break
            h = base * (0.75 if k % 2 else 0.95)
            y0 = -H / 2 + r * rh + (rh - h) / 2
            out.append([(u, v + y0) for u, v in _peak(x + base / 2, base, h)])
            x += base + 3.5
            k += 1
    return out


def motif_prises(W, H, seed=7):
    """Prises d'escalade : formes douces et irrégulières, posées comme sur un pan."""
    rnd = random.Random(seed)
    out, step = [], 19.0
    nx, ny = max(1, int(W // step)), max(1, int(H // step))
    for i in range(nx):
        for j in range(ny):
            r0 = rnd.uniform(4.0, 6.5)
            cx = -W / 2 + step * (i + 0.5) + rnd.uniform(-2.5, 2.5) + (W - nx * step) / 2
            cy = -H / 2 + step * (j + 0.5) + rnd.uniform(-2.5, 2.5) + (H - ny * step) / 2
            a, b, p1, p2 = rnd.uniform(0.15, 0.3), rnd.uniform(0.05, 0.15), rnd.uniform(0, 6), rnd.uniform(0, 6)
            ang = rnd.uniform(0, math.pi)
            pts = []
            for k in range(28):
                t = 2 * math.pi * k / 28
                r = r0 * (1 + a * math.sin(2 * t + p1) + b * math.sin(3 * t + p2))
                u, v = r * math.cos(t) * 1.25, r * math.sin(t) * 0.85
                pts.append((cx + u * math.cos(ang) - v * math.sin(ang), cy + u * math.sin(ang) + v * math.cos(ang)))
            out.append(pts)
    return out


def motif_mousqueton(W, H):
    """Mousquetons en D : contour en fente, doigt (ouverture) marqué par une coupure."""
    out = []
    h = min(H - 6, 34.0)
    w_ = h * 0.62
    cols = max(1, int((W - 4) // (w_ + 5)))
    x0 = -(cols - 1) * (w_ + 5) / 2

    def d_shape(t, xc):
        # super-ellipse asymétrique : dos droit à gauche, ventre large à droite
        c, s_ = math.cos(t), math.sin(t)
        u = (abs(c) ** 0.55) * math.copysign(1, c) * w_ / 2 * (1.15 if c > 0 else 0.85)
        v = (abs(s_) ** 0.8) * math.copysign(1, s_) * h / 2 * (1 - 0.12 * max(c, 0))
        return (xc + u, v)
    for k in range(cols):
        xc = x0 + k * (w_ + 5)
        tilt = 1 if k % 2 else -1
        pts = _arc_slot(lambda t, xc=xc: d_shape(t, xc), 0.35, 2 * math.pi - 0.35, 2.2, 60)
        out.append([(u, v * 1.0 + tilt * 0.0) for u, v in pts])
        gate = _arc_slot(lambda t, xc=xc: d_shape(t, xc), -0.2, 0.2, 2.2, 6)
        out.append(gate)
    return out


MOTIFS = {"topo": motif_topo, "crete": motif_crete, "prises": motif_prises, "mousqueton": motif_mousqueton}


def _cutters(polys, place, depth):
    tools = []
    for pts in polys:
        try:
            tools.append(place * extrude(Polygon(*pts, align=None), amount=depth, both=True))
        except Exception:  # noqa: BLE001 — polygone dégénéré : on le saute
            pass
    return tools


def cut_each(shape, tools):
    """Retire les outils un par un ; un outil qui casse le solide (vide, invalide, morcelé) est sauté."""
    vol = shape.volume
    for tl in tools:
        try:
            out = shape - tl
        except Exception:  # noqa: BLE001
            continue
        sols = out.solids()
        if len(sols) == 1 and out.is_valid and 0.5 * vol < out.volume < shape.volume:
            shape = sols[0]
    return shape


def cut_tray(t, motif):
    W, H = 2 * (G.tx - 14), 2 * (G.ty - 14)
    if G.LOCK == "clip":
        H = 2 * (G.beam_y[0] - G.clp["slot"] - 6)          # ajours loin des languettes
    tools = _cutters(MOTIFS[motif](W, H), Pos(0, 0, (G.tray_z0 + G.tray_z1) / 2), G.fl)
    return cut_each(t, tools)


def cut_module(m, n, motif):
    """Ajours dans la paroi extérieure : poche du téléphone et étage haut des écouteurs."""
    fl_, rr = G.fl, G.ratio
    zones = []
    if n == "module_tel":
        y = -(G.plate1 + G.ph_iy + w / 2)
        zones.append((G.x_ph0 + w + 5, G.x_ph0 + G.ph_ix + w - 5, fl_ + 5,
                      fl_ + rr * mod["phone"]["height"] - 5, y))
    yb = -(G.plate1 + G.bd_iy + w / 2)
    for zf in (G.bd_floors if n == "module_ecouteurs" else []):
        zones.append((G.x_bd0 + w + 4, G.x_bd0 + G.bd_ix + w - 4, zf + 3,
                      zf + rr * mod["earbuds"]["height"] - 3, yb))
    tools = []
    for x0, x1, z0, z1, yy in zones:
        W, H = x1 - x0, z1 - z0
        if W < 10 or H < 10:
            continue
        place = Pos((x0 + x1) / 2, yy, (z0 + z1) / 2) * Rot(90, 0, 0)
        tools += _cutters(MOTIFS[motif](W, H), place, w + 1)
    return cut_each(m, tools)


def motif_style(motif):
    return {"post": post_round, "tray": lambda t: cut_tray(tray_round(t), motif),
            "module": lambda m, n: cut_module(module_round(m, n), n, motif)}


STYLES = {
    "A_prise": {"post": post_round, "tray": tray_round, "module": module_round},
    "B_alpin": {"post": post_chamfer, "tray": tray_truss, "module": module_truss},
    "C_mousqueton": {"extras": carabiners},
    "D_sommet": {"post": post_peak, "module": mountain},
}
MOTIF_STYLES = {f"M_{k}": motif_style(k) for k in MOTIFS}
STYLES.update(MOTIF_STYLES)
# style retenu (utilisateur, 2026-11-29) : formes A, couleurs B, ajours « prises » ;
# « courbes de niveau » et « crête » gardés en option pour une autre version
FINAL = "M_prises"
COLOR_GROUP = {"face": "cadre", "bras": "bras", "plateau": "cadre", "module": "modules",
               "boucle": "bras", "goupille": "bras"}


def group_of(label):
    return next(g for k, g in COLOR_GROUP.items() if label.startswith(k))


def main():
    # version par défaut : plateau à baïonnette ; PORTEUR_TRAY=clip → exports_clip/ (alternative)
    # version 2 (PORTEUR_PIVOT=pin) : goupilles imprimées → exports_pin/
    out = OUT if G.LOCK == "bayonet" else OUT.parent / f"exports_{G.LOCK}"
    if G.PIVOT == "pin":
        out = OUT.parent / ("exports_pin" if G.LOCK == "bayonet" else f"exports_{G.LOCK}_pin")
    out.mkdir(exist_ok=True)
    codes = {}
    if CODES.exists():
        import yaml

        cy = yaml.safe_load(CODES.read_text(encoding="utf-8"))
        codes = {i: pc["code"] for pc in cy["pieces"] for i in pc["solids"]}
    pieces = build(FINAL)
    solids = []
    labels = {}
    for i, (shape, label) in enumerate(pieces):
        assert len(shape.solids()) == 1, f"{label} : {len(shape.solids())} solides"
        sol = shape.solids()[0]
        code = codes.get(i) if not label.startswith("goupille") else None
        sol.label = f"{code} {label}" if code else label
        labels[f"{sol.volume / 1000:.2f}"] = kind(label)
        solids.append(sol)
        export_stl(sol, str(out / f"{code or label}.stl"))
        print(f"{i:2d} {code or '-':8s} {label:22s} {sol.volume / 1000:7.2f} cm3 valid={sol.is_valid}")
    export_step(Compound(children=solids, label="porteur-escalade"), str(out / "porteur-escalade.step"))
    (out / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
    bb = Compound(children=solids).bounding_box()
    print(f"assemblage {bb.size.X:.1f} × {bb.size.Y:.1f} × {bb.size.Z:.1f} ; {len(solids)} pièces")

    if "--styles" in sys.argv:
        sd = out / "styles"
        sd.mkdir(exist_ok=True)
        todo = MOTIF_STYLES if "--motifs" in sys.argv else STYLES
        for st in todo:
            groups = {}
            for shape, label in build(st):
                groups.setdefault(group_of(label), []).append(shape)
            groups["sangle"] = G.leg_solids() + [SOLIDS["anneaux_sangle"]]   # non imprimé
            for g, shapes in groups.items():
                export_step(Compound(children=shapes), str(sd / f"{st}_{g}.step"))
            print("style", st, {g: len(v) for g, v in groups.items()})


if __name__ == "__main__":
    main()
