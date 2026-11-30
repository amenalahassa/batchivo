"""Cotes hors-tout sur la vue « cotes » (renders/vente/cotes.png + cotes.json de render_blender.py).

Dimensions lues sur la géométrie exportée (exports/*.stl), en cm (mm entre parenthèses).
Usage : uv run --with pillow --with trimesh --with numpy python annotate_dims.py
"""

import json
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
EX = HERE / "exports"
V = HERE / "renders" / "vente"
PIECES = json.loads((EX / "pieces.json").read_text(encoding="utf-8"))


def extents():
    b = np.array([trimesh.load(EX / f"{p['i']:03d}.stl").bounds for p in PIECES])
    lo, hi = b[:, 0].min(0), b[:, 1].max(0)
    frame = [j for j, p in enumerate(PIECES) if p["kind"] != "panier"]
    flo, fhi = b[frame, 0].min(0), b[frame, 1].max(0)
    return hi - lo, fhi - flo


def cm(mm):
    return f"{mm / 10:.1f}".replace(".", ",") + f" cm ({mm:.0f} mm)"


def font(size):
    for f in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def dim(dr, a, b, off, text, f, vertical=False):
    """Cote entre a et b décalée de `off` px, avec lignes d'attache et flèches."""
    a, b = np.array(a), np.array(b)
    n = np.array([1, 0]) if vertical else np.array([0, 1])
    pa, pb = a + n * off, b + n * off
    col = (30, 30, 30)
    for p, q in ((a, pa), (b, pb)):
        dr.line([tuple(p), tuple(q + n * np.sign(off) * 12)], fill=col, width=2)
    dr.line([tuple(pa), tuple(pb)], fill=col, width=3)
    u = (pb - pa) / np.linalg.norm(pb - pa)
    w = np.array([-u[1], u[0]])
    for p, s in ((pa, 1), (pb, -1)):
        tip = [tuple(p), tuple(p + s * u * 22 + w * 8), tuple(p + s * u * 22 - w * 8)]
        dr.polygon(tip, fill=col)
    mid = (pa + pb) / 2
    box = dr.textbbox((0, 0), text, font=f)
    tw, th = box[2] - box[0], box[3] - box[1]
    if vertical:
        pos = (mid[0] + 18 if off > 0 else mid[0] - tw - 24, mid[1] - th / 2)
    else:
        pos = (mid[0] - tw / 2, mid[1] + 14 if off > 0 else mid[1] - th - 18)
    dr.rectangle([pos[0] - 6, pos[1] - 4, pos[0] + tw + 6, pos[1] + th + 10], fill=(255, 255, 255))
    dr.text(pos, text, fill=col, font=f)


def main():
    (W, D, H), (FW, _, _) = extents()
    px = json.loads((V / "cotes.json").read_text(encoding="utf-8"))
    rgba = Image.open(V / "cotes.png").convert("RGBA")
    pad = 360  # marge à gauche pour la cote de hauteur
    im = Image.new("RGB", (rgba.width + pad, rgba.height), (255, 255, 255))
    im.paste(rgba, (pad, 0), mask=rgba.split()[3])
    px = {k: [x + pad, y] for k, (x, y) in px.items()}
    dr = ImageDraw.Draw(im)
    f, fs = font(46), font(36)
    dim(dr, px["l_g"], px["l_d"], 110, f"{cm(W)} avec paniers", f)
    dim(dr, px["c_g"], px["c_d"], 210, f"{cm(FW)} sans paniers", fs)
    # hauteur à gauche (place pour le texte) : même hauteur que les points de droite
    left = px["l_g"][0]
    dim(dr, (left, px["h_b"][1]), (left, px["h_h"][1]), -90, f"{cm(H)}", f, vertical=True)
    dr.text((60, 60), f"Profondeur : {cm(D)}", fill=(30, 30, 30), font=f)
    im.save(V / "cotes_annotees.png")
    print(json.dumps({"largeur_mm": round(float(W), 1), "largeur_cadre_mm": round(float(FW), 1),
                      "profondeur_mm": round(float(D), 1), "hauteur_mm": round(float(H), 1)}))


if __name__ == "__main__":
    main()
