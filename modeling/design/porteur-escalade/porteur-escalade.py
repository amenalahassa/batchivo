"""Modèle 3D du porteur pliable d'escalade (/preflight design), v0.

Toutes les cotes viennent de preflight/work/porteur-escalade/params.yaml (aucune constante
de conception ici). Géométrie conforme au croquis validé : plateau à rebord, anse à
genouillères à l'aplomb du centre de gravité, barre transversale, rail en queue d'aronde.

Pièces (une par fichier STL, dans leur orientation d'impression) :
  tray, link-lower (x2), link-upper (x2), grip
Volumes d'interface nommés pour /preflight check : fit-slide-<voisin>.
Non modélisé en v0 (cotes inconnues) : fentes de ceinture, trous de corde.
"""

import math
from pathlib import Path

import yaml
from build123d import (
    Align,
    Axis,
    Box,
    Compound,
    Cylinder,
    Location,
    Plane,
    Polygon,
    Pos,
    Rot,
    SlotCenterToCenter,
    chamfer,
    export_step,
    export_stl,
    extrude,
    fillet,
)

ROOT = Path(__file__).resolve().parents[3]
PARAMS = ROOT / "preflight" / "work" / "porteur-escalade" / "params.yaml"
OUT = Path(__file__).resolve().parent / "exports"
p = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))
MIN = (Align.MIN, Align.MIN, Align.MIN)

# --- Grandeurs (mêmes dérivations que le croquis) ------------------------------------------
c = p["clearance"]["slide"]["value"]
w = p["wall"]["value"]
floor = p["floor"]["value"]
ch = p["chamfer_bed"]["value"]
bag_d = p["bag"]["diameter"] + 2 * c
bag_h = p["bag"]["height"]
bot_d = p["bottle"]["diameter"] + 2 * c
bot_h = p["bottle"]["height"]
ph_w = p["phone"]["width"] + 2 * c
ph_t = p["phone"]["thickness"] + 2 * c
ph_h = p["phone"]["length"]
col2 = max(bot_d, ph_w)
L = w + bag_d + w + col2 + w
W = w + bag_d + w
rim = p["tray"]["rim_height"]["value"]

h = p["handle"]
up_b = h["upright_section"]["width"]
up_t = h["upright_section"]["height"]
grip_w = h["grip_section"]["width"]
grip_h = h["grip_section"]["height"]
grip_r = h["grip_section"]["fillet"]
hand = h["hand_clearance"]["value"]
pivot_dz = h["pivot_z_below_rim"]["value"]
hole = h["pivot_hole"]["value"]
nut_af = h["nut_m3"]["across_flats"] + 2 * c
nut_t = h["nut_m3"]["thickness"] + 2 * c
nut_from_end = h["nut_trap_from_end"]["value"]
stop = h["lock"]["stop_tab"]
boss_d = up_b  # le bossage a le diamètre de l'œil de la biellette
boss_l = up_t  # et l'épaisseur d'une biellette

rail = p["module_rail"]

x2 = w + bag_d + w
bag_c = (w + bag_d / 2, W / 2)
bot_c = (x2 + col2 / 2, W - w - bot_d / 2)
ph_x0 = x2 + (col2 - ph_w) / 2
ph_c = (ph_x0 + ph_w / 2, w + ph_t / 2)
m = p["mass"]
masses = [(m["bag"]["value"], bag_c[0]), (m["bottle"]["value"], bot_c[0]),
          (m["phone"]["value"], ph_c[0])]
x_com = sum(mi * xi for mi, xi in masses) / sum(mi for mi, _ in masses)
objects = [(w, w + bag_d, floor + bag_h), (bot_c[0] - bot_d / 2, bot_c[0] + bot_d / 2,
           floor + bot_h), (ph_x0, ph_x0 + ph_w, floor + ph_h)]
z_obj = max(z for a, b, z in objects if a < x_com + grip_w / 2 and b > x_com - grip_w / 2)

z_pivot = rim - pivot_dz
z_bar = z_obj + hand + grip_h / 2  # axe de la barre
link_len = (z_bar - z_pivot) / 2
z_knee = z_pivot + link_len
y_low = -boss_l - up_t  # face extérieure de la biellette basse (côté avant)
y_up = y_low - up_t  # face extérieure de la biellette haute
bar_len = W + 2 * (boss_l + up_t)


def teardrop_y(x, z, y0, length, d):
    """Trou horizontal selon Y en goutte (dfam.hole.horizontal-teardrop), pointe vers +Z."""
    r = d / 2
    cyl = Cylinder(r, length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    tip = r / math.cos(math.radians(45))  # goutte à 90° au sommet : dans 100–120° côté prudent
    tri = extrude(Polygon((-r * math.cos(math.radians(45)), r * math.sin(math.radians(45))),
                          (r * math.cos(math.radians(45)), r * math.sin(math.radians(45))),
                          (0, tip), align=None), length)
    return Location((x, y0, z), (-90, 0, 0)) * (cyl + tri.moved(Location((0, 0, 0))))


# --- Plateau ---------------------------------------------------------------------------------
tray = Box(L, W, rim, align=MIN)
tray = chamfer(tray.edges().group_by(Axis.Z)[0], ch)
fit_bag = Pos(*bag_c, floor) * Cylinder(bag_d / 2, rim, align=(Align.CENTER, Align.CENTER, Align.MIN))
fit_bottle = Pos(*bot_c, floor) * Cylinder(bot_d / 2, rim, align=(Align.CENTER, Align.CENTER, Align.MIN))
fit_phone = Pos(ph_x0, w, floor) * Box(ph_w, ph_t, rim, align=MIN)
tray = tray - fit_bag - fit_bottle - fit_phone

# Bossages des pivots (faces avant et arrière, à l'aplomb de G), trou en goutte, écrou piégé
for y_face, sgn in ((0, -1), (W, 1)):
    # rotation de -sgn·90° autour de X : l'axe +Z du cylindre pointe vers l'extérieur (sgn·Y)
    boss = Location((x_com, y_face, z_pivot), (-sgn * 90, 0, 0)) * Cylinder(
        boss_d / 2, boss_l, align=(Align.CENTER, Align.CENTER, Align.MIN))
    tray = tray + boss
y_start = -boss_l
tray = tray - teardrop_y(x_com, z_pivot, y_start, W + 2 * boss_l, hole)
for y_mid in (-boss_l / 2, W + boss_l / 2):  # fente d'écrou ouverte vers le haut
    tray = tray - Pos(x_com, y_mid, z_pivot) * Box(nut_af, nut_t, rim,
                                                   align=(Align.CENTER, Align.CENTER, Align.MIN))

# Rail des modules : queue d'aronde verticale sur la face x = 0, côté sac
dt = Polygon((0, -rail["neck"] / 2), (-rail["depth"], -rail["top"] / 2),
             (-rail["depth"], rail["top"] / 2), (0, rail["neck"] / 2), align=None)
fit_rail = Pos(0, W / 2, 0) * extrude(dt, rim, dir=(0, 0, 1))
tray = tray + fit_rail


# --- Biellettes (dessinées à plat : longueur selon X, épaisseur selon Z) --------------------
def link(with_stop):
    body = extrude(SlotCenterToCenter(link_len, up_b), up_t)
    body = Pos(link_len / 2, 0, 0) * body
    for x in (0, link_len):
        body = body - Pos(x, 0, 0) * Cylinder(hole / 2, up_t, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if with_stop:  # butée de genouillère : dépasse dans le plan de la biellette haute
        body = body + Pos(link_len - up_b / 2, up_b / 2, 0) * Box(
            up_b, stop, 2 * up_t, align=MIN)
    return body


link_lower = link(True)
link_upper = link(False)

# --- Barre de préhension (dessinée à plat, longueur selon Y) --------------------------------
grip = Box(grip_w, bar_len, grip_h, align=(Align.CENTER, Align.MIN, Align.MIN))
grip = fillet(grip.edges().filter_by(Axis.Y).group_by(Axis.Z)[-1], grip_r)
grip = chamfer(grip.edges().group_by(Axis.Z)[0], ch)
for y0, d in ((0, 1), (bar_len, -1)):
    depth = nut_from_end + nut_t + up_t
    bore = Location((0, y0, grip_h / 2), (-90 * d, 0, 0)) * Cylinder(
        hole / 2, depth, align=(Align.CENTER, Align.CENTER, Align.MIN))
    trap = Pos(0, y0 + d * nut_from_end, grip_h / 2) * Box(
        nut_af, nut_t, grip_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
    grip = grip - bore - trap

# --- Assemblage, anse ouverte (pour l'aperçu et le STEP) -----------------------------------
def assembled_link(part, z0, y_min, front):
    """Biellette debout : longueur selon +Z depuis z0 (axe du trou bas), corps de y_min à
    y_min + up_t. Après rotation le corps occupe y ∈ [-up_t, 0] et la butée déborde vers -Y
    (vers l'extérieur à l'avant) ; à l'arrière on la retourne pour qu'elle déborde vers +Y."""
    upright = Rot(0, 0, 90) * (Rot(0, -90, 0) * part)
    if not front:
        upright = upright.mirror(Plane.XZ)  # corps y ∈ [0, up_t], butée vers +Y
        return Pos(x_com, y_min, z0) * upright
    return Pos(x_com, y_min + up_t, z0) * upright


asm_parts = {"tray": tray}
for side, y_wall in (("front", 0), ("back", W)):
    front = side == "front"
    y_lo = (y_wall - boss_l - up_t) if front else (y_wall + boss_l)
    y_hi = (y_lo - up_t) if front else (y_lo + up_t)
    asm_parts[f"link-lower-{side}"] = assembled_link(link_lower, z_pivot, y_lo, front)
    asm_parts[f"link-upper-{side}"] = assembled_link(link_upper, z_knee, y_hi, front)
asm_parts["grip"] = Pos(x_com, -boss_l - up_t, z_bar - grip_h / 2) * grip

for name, part in asm_parts.items():
    part.label = name
interfaces = {"fit-slide-bag": fit_bag, "fit-slide-bottle": fit_bottle,
              "fit-slide-phone": fit_phone, "fit-slide-module-rail": fit_rail}
for name, part in interfaces.items():
    part.label = name

# --- Export -----------------------------------------------------------------------------------
OUT.mkdir(exist_ok=True)
assembly = Compound(label="porteur-escalade", children=list(asm_parts.values()))
export_step(assembly, OUT / "porteur-escalade.step")
export_step(Compound(label="interfaces", children=list(interfaces.values())),
            OUT / "porteur-escalade_interfaces.step")
for name, part in (("tray", tray), ("link-lower", link_lower), ("link-upper", link_upper),
                   ("grip", grip)):
    export_stl(part, OUT / f"porteur-escalade_{name}.stl")

for name, part in (("tray", tray), ("link-lower", link_lower), ("link-upper", link_upper),
                   ("grip", grip)):
    bb = part.bounding_box()
    print(f"{name:11s} valide={part.is_valid} volume={part.volume / 1000:7.1f} cm3 "
          f"bbox={bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f}")
bb = assembly.bounding_box()
print(f"assemblage ouvert {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} ; "
      f"G x={x_com:.1f} ; biellette {link_len:.1f} ; barre {bar_len:.1f} ; axe barre z={z_bar:.1f}")
