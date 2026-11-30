"""Éprouvettes du porteur pliable d'escalade (révision 3, 2026-11-30), à imprimer avant le porteur.

Chaque éprouvette est un morceau découpé dans la vraie pièce (exports/porteur-escalade.step) :
même géométrie, même face posée au plateau que la pièce entière (check/check.json).

1. oreille : tête du montant droit de la face avant (PE-P01) avec l'oreille de sangle de 6 mm ;
   essai de traction vers l'anneau (sim : 212 N avec le coefficient 2) ;
2. pivot : coin haut droit de la face avant (PE-P01) avec son trou de pivot, plus le maillon
   avant haut droit entier (PE-P09) et une vis M3 ; essai : 270 N dans le pivot, puis pliage
   répété ;
3. cran : barre basse de la face avant (PE-P01) autour du trou du cran à x = −60, plus le crochet
   du module téléphone (PE-P16) à la même place ; essai : accrocher et décrocher à la main.

Sortie : exports/eprouvettes/*.stl et eprouvettes.json (face posée de chaque morceau).
"""

import json
from pathlib import Path

import porteur_escalade_v4_geom as G
from build123d import Box, Pos, export_stl, import_step

HERE = Path(__file__).resolve().parent
STEP = HERE / "exports" / "porteur-escalade.step"
OUT = HERE / "exports" / "eprouvettes"
W = HERE.parents[2] / "preflight" / "work" / "porteur-escalade"
SOLID = {"PE-P01": 0, "PE-P09": 8, "PE-P16": 11}        # ordre des solides (codes.yaml)


def cut(shape, x0, x1, y0, y1, z0, z1):
    """La plus grosse partie de `shape` dans la boîte : un seul morceau imprimable."""
    b = Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)
    parts = (shape & b).solids()
    return max(parts, key=lambda s: s.volume)


def main():
    sol = import_step(str(STEP)).solids()
    check = json.loads((W / "check" / "check.json").read_text(encoding="utf-8"))
    orient = {p["code"]: p["orientation"] for p in check["parts"]}
    face, link, phone = (sol[SOLID[c]] for c in ("PE-P01", "PE-P09", "PE-P16"))
    for c, s in (("PE-P01", face), ("PE-P09", link), ("PE-P16", phone)):
        vol = next(p["volume_cm3"] for p in check["parts"] if p["code"] == c)
        assert abs(s.volume / 1000 - vol) < 0.05, (c, s.volume / 1000, vol)

    piv = G.JOINTS["pivot_haut_d_av"]["point"]              # (81,2 ; −81,2 ; z)
    xe = G.Xb + G.pw / 2                                    # axe de l'oreille droite
    res = [
        ("1_oreille", "PE-P01", cut(face, xe - 25, xe + 25, -100, -60, G.Z_max - 35, G.Z_max + 40)),
        ("2_pivot_face", "PE-P01", cut(face, piv[0] - 30, piv[0] + 30, -100, -60,
                                       piv[2] - 25, piv[2] + 25)),
        ("2_pivot_maillon", "PE-P09", link),
        ("3_cran_barre", "PE-P01", cut(face, -85, -35, -100, -60, -1, 25)),
        ("3_cran_module", "PE-P16", cut(phone, -80, -40, -130, -80, -1, 25)),
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    meta = []
    for name, code, s in res:
        export_stl(s, str(OUT / f"{name}.stl"))
        bb = s.bounding_box()
        meta.append({"name": name, "from": code, "orientation": orient[code],
                     "volume_cm3": round(s.volume / 1000, 2),
                     "size_mm": [round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1)]})
        print(name, code, meta[-1]["volume_cm3"], "cm³", meta[-1]["size_mm"])
    (OUT / "eprouvettes.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                          encoding="utf-8")


if __name__ == "__main__":
    main()
