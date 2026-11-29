"""Colle des photos d'objets (fond blanc uni) sur un rendu, à la place des volumes de substitution.

Chaque objet a deux masques rendus dans la caméra du rendu :
- <nom>_full.png : silhouette entière du volume (donne la place et la taille) ;
- <nom>_vis.png : la partie visible derrière le cadre (l'objet n'est collé que là, donc les
  barres et parois devant lui restent devant).

Usage :
    python compose_objects.py --base rendu.png --masks dossier_masques --out compose.png \
        --place phone=telephone.png --place bag=sac.png --place earbuds_1=boitier.png ...

Le résultat sert d'entrée unique à une retouche `image_edit` qui harmonise lumière et décor
(voir kb/images-ia.md, section 4).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def cutout(path: Path, tol: float = 28.0) -> Image.Image:
    """Détoure un objet photographié sur fond clair uni : alpha = écart à la couleur du fond.

    La couleur du fond est la médiane des quatre bandes de bord. Le détourage est progressif
    (entre tol et 3 × tol) pour garder des bords doux ; renvoie l'image recadrée sur l'objet.
    """
    src = Image.open(path)
    if src.mode in ("RGBA", "LA") or "transparency" in src.info:
        # Déjà détouré (capacité background_remove) : c'est la voie fiable pour un objet clair
        # sur fond clair, que le détourage par couleur ci-dessous ne sait pas fermer.
        rgba = src.convert("RGBA")
        box = rgba.getchannel("A").point(lambda v: 255 if v > 127 else 0).getbbox()
        if box is None:
            raise ValueError(f"{path}: image entièrement transparente")
        return rgba.crop(box)
    img = np.asarray(src.convert("RGB")).astype(float)
    h, w, _ = img.shape
    b = max(4, min(h, w) // 40)
    border = np.concatenate([img[:b].reshape(-1, 3), img[-b:].reshape(-1, 3),
                             img[:, :b].reshape(-1, 3), img[:, -b:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    d = np.sqrt(((img - bg) ** 2).sum(axis=2))
    alpha = np.clip((d - tol) / (2 * tol), 0, 1)
    # Un objet clair sur fond clair (sac blanc, boîtier d'écouteurs) n'a que son contour qui se
    # détache : on remplit l'intérieur de ce contour, sinon le rendu dessous transparaît.
    alpha = np.maximum(alpha, fill_holes(alpha > 0.5))
    ys, xs = np.nonzero(alpha > 0.5)
    if len(xs) == 0:
        raise ValueError(f"{path}: aucun objet trouvé sur le fond")
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = np.dstack([img, alpha * 255]).astype(np.uint8)[y0:y1, x0:x1]
    return Image.fromarray(rgba, "RGBA")


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """Remplit les trous d'un masque : tout ce que le fond, inondé depuis le bord, n'atteint pas."""
    from PIL import ImageDraw

    h, w = mask.shape
    # .copy() : une image créée par fromarray partage le tampon numpy, et floodfill n'y écrit pas.
    pad = Image.fromarray(np.pad(mask, 1).astype(np.uint8) * 255, "L").copy()
    ImageDraw.floodfill(pad, (0, 0), 128)
    outside = np.asarray(pad)[1:h + 1, 1:w + 1] == 128
    return (~outside).astype(float)


def bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def place(base: Image.Image, obj: Image.Image, full: np.ndarray, vis: np.ndarray,
          fit: str = "stretch") -> Image.Image:
    """Met l'objet à l'échelle de la silhouette entière et le colle là où il est visible.

    fit="stretch" : l'objet remplit exactement la boîte de la silhouette (le volume de
    substitution a déjà les proportions de l'objet réel) ; fit="height" : garde les proportions de
    la photo, hauteur imposée, centré et posé sur le bas de la boîte.
    """
    x0, y0, x1, y1 = bbox(full)
    bw, bh = x1 - x0, y1 - y0
    if fit == "height":
        w = max(1, round(obj.width * bh / obj.height))
        obj = obj.resize((w, bh), Image.LANCZOS)
        x0 = x0 + (bw - w) // 2
    else:
        obj = obj.resize((bw, bh), Image.LANCZOS)
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    layer.paste(obj, (x0, y0))
    a = np.asarray(layer).copy()
    a[..., 3] = (a[..., 3].astype(float) * vis).astype(np.uint8)
    return Image.alpha_composite(base, Image.fromarray(a, "RGBA"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, type=Path)
    ap.add_argument("--masks", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--place", action="append", default=[], help="nom=photo.png[:height]")
    ap.add_argument("--tol", type=float, default=28.0)
    args = ap.parse_args()

    out = Image.open(args.base).convert("RGBA")
    for spec in args.place:
        name, photo = spec.split("=", 1)
        fit = "stretch"
        if photo.endswith(":height"):
            photo, fit = photo[: -len(":height")], "height"
        full = np.asarray(Image.open(args.masks / f"{name}_full.png").convert("L")) > 127
        vis = np.asarray(Image.open(args.masks / f"{name}_vis.png").convert("L")) > 127
        out = place(out, cutout(Path(photo), args.tol), full, vis, fit)
        print(f"{name}: {photo} ({fit})")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.convert("RGB").save(args.out)
    print("écrit", args.out)


if __name__ == "__main__":
    main()
