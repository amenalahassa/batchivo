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
    GeomType,
    Polygon,
    Pos,
    Rot,
    chamfer,
    export_step,
    export_stl,
    extrude,
    fillet,
)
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
hole = v4["pivot"]["hole"]
lap = dv["knee_lap"]["value"]
relief = dv["knee_relief"]["value"]
CODES = PARAMS.parent / "codes.yaml"


def fuse(shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out + s
    return out


def bore(x, y, z0, z1):
    return Pos(x, y, z0 - 1) * Cylinder(hole / 2, z1 - z0 + 2, align=None).moved(Pos(0, 0, (z1 - z0 + 2) / 2))


# --- Faces rigides : barres en U + montants, trous de pivot à travers les brides -------------
def face(f, post=None):
    fn = "av" if f < 0 else "ar"
    names = [n for n in PARTS if FACE_OF.get(n) == f]
    shapes = [SOLIDS[n] for n in names if not n.startswith("montant") or post is None]
    if post is not None:
        for s in (-1, 1):
            shapes.append(post(s, f))
    shape = fuse(shapes)
    for z0 in (0.0, z_top):
        for s in (-1, 1):
            shape = shape - bore(s * Xp, f * Yp, z0, z0 + H_ch)
    return shape, f"face_{fn}"


# --- Bras : deux maillons à mi-bois sur le genou ----------------------------------------------
def links(name):
    s, z0, z1 = ARMS[name]
    zm = z0 + lap * (z1 - z0)
    kn = (s * Xp, 0.0)
    out = []
    for f in (-1, 1):
        end = (s * Xp, f * Yp)
        shape = Pos(0, 0, z0) * extrude(stadium(end, kn, lw), amount=z1 - z0)
        # maillon avant : garde la moitié basse au genou ; maillon arrière : la moitié haute
        za, zb = (zm, z1 + 1) if f < 0 else (z0 - 1, zm)
        shape = shape - Pos(kn[0], 0, za) * extrude(
            Pos(0, 0) * Polygon(*_circle(lw / 2 + relief), align=None), amount=zb - za)
        for y in (f * Yp, 0.0):
            shape = shape - bore(s * Xp, y, z0, z1)
        out.append((shape, f"{name}_{'av' if f < 0 else 'ar'}"))
    return out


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


KIND = {"face": "face", "bras": "maillon", "plateau": "plateau du sac", "module_tel": "module téléphone",
        "module_ecouteurs": "module écouteurs", "module_gourde": "module gourde",
        "boucle": "boucle de sangle"}


def kind(label):
    k = next(v for key, v in KIND.items() if label.startswith(key))
    return f"{k} {'avant' if label.endswith('_av') else 'arrière'}" if k == "maillon" else k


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
        pieces.append((st["module"](m, n) if "module" in st else m, n))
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
    top = m.edges().filter_by(Axis.Z)
    return safe(fillet, m, [e for e in top if e.length > 6], radius=1.2)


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
    o = {"module_tel": mod["phone"], "module_ecouteurs": mod["earbuds"]}[n]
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
    o = {"module_tel": mod["phone"], "module_ecouteurs": mod["earbuds"]}[n]
    fl_ = p["floor"]["value"]
    wall_h = fl_ + p["wall_height_ratio"]["value"] * o["height"]
    bb = m.bounding_box()
    h = min(wall_h - fl_ - 6, (bb.size.X - 2 * w - 12) / 2, 34)
    xc = (bb.min.X + bb.max.X) / 2
    pts = [(-h, 0), (-h * 0.35, h * 0.75), (-h * 0.1, h * 0.5), (h * 0.3, h), (h, 0)]
    cut = Pos(xc, bb.min.Y + w / 2, fl_ + 3) * Rot(90, 0, 0) * extrude(
        Polygon(*pts, align=None), amount=w + 1, both=True)
    return m - cut


STYLES = {
    "A_prise": {"post": post_round, "tray": tray_round, "module": module_round},
    "B_alpin": {"post": post_chamfer, "tray": tray_truss, "module": module_truss},
    "C_mousqueton": {"extras": carabiners},
    "D_sommet": {"post": post_peak, "module": mountain},
}
COLOR_GROUP = {"face": "cadre", "bras": "bras", "plateau": "cadre", "module": "modules",
               "boucle": "bras"}


def group_of(label):
    return next(g for k, g in COLOR_GROUP.items() if label.startswith(k))


def main():
    OUT.mkdir(exist_ok=True)
    codes = {}
    if CODES.exists():
        import yaml

        cy = yaml.safe_load(CODES.read_text(encoding="utf-8"))
        codes = {i: pc["code"] for pc in cy["pieces"] for i in pc["solids"]}
    pieces = build()
    solids = []
    labels = {}
    for i, (shape, label) in enumerate(pieces):
        assert len(shape.solids()) == 1, f"{label} : {len(shape.solids())} solides"
        sol = shape.solids()[0]
        code = codes.get(i)
        sol.label = f"{code} {label}" if code else label
        labels[f"{sol.volume / 1000:.2f}"] = kind(label)
        solids.append(sol)
        export_stl(sol, str(OUT / f"{code or label}.stl"))
        print(f"{i:2d} {code or '-':8s} {label:22s} {sol.volume / 1000:7.2f} cm3 valid={sol.is_valid}")
    export_step(Compound(children=solids, label="porteur-escalade"), str(OUT / "porteur-escalade.step"))
    (OUT / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
    bb = Compound(children=solids).bounding_box()
    print(f"assemblage {bb.size.X:.1f} × {bb.size.Y:.1f} × {bb.size.Z:.1f} ; {len(solids)} pièces")

    if "--styles" in sys.argv:
        sd = OUT / "styles"
        sd.mkdir(exist_ok=True)
        for st in STYLES:
            groups = {}
            for shape, label in build(st):
                groups.setdefault(group_of(label), []).append(shape)
            for g, shapes in groups.items():
                export_step(Compound(children=shapes), str(sd / f"{st}_{g}.step"))
            print("style", st, {g: len(v) for g, v in groups.items()})


if __name__ == "__main__":
    main()
