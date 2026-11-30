"""Éprouvettes du support à chaussures (revue d5b505bc, 2026-11-30), à imprimer avant le rack.

Chaque éprouvette est un morceau découpé dans la vraie pièce (même géométrie, même face posée) :
1. rail + languette de butée : bout de la traverse du milieu, niveau 1 (SCH-P06) ;
2. coulisseau : coin gauche de la barque avec son ergot (SCH-P39), à faire glisser sur le rail
   jusqu'à la languette ;
3. clip d'empilage : haut d'un montant avant extérieur (bras de clip, logement de goujon) +
   montant du module haut (logement du clip) + un goujon ;
4. grille de jeux : 5 logements de goujon, jeu de 0,10 à 0,30 par pas de 0,05 (de gauche à
   droite), autour du jeu du plan (fit.slide.clearance 0,2) ; sert aussi à régler la
   compensation du pied d'éléphant ;
5. coin de tuiles : coin de la tuile de côté et de la tuile avant, posés sur l'éprouvette 1,
   pour verser de l'eau et voir si elle file vers la barque.

Sortie : exports/eprouvettes/*.stl et eprouvettes.json (face posée de chaque morceau).
"""

import importlib.util
import json
import sys
from pathlib import Path

from build123d import export_stl

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("m", HERE / "support-chaussures.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
OUT = HERE / "exports" / "eprouvettes"


def piece(name, kind, lv=0):
    return next(p for p in m.PIECES if p[1] == name and p[2] == kind and p[3] == lv)


def one(shape, label):
    sl = shape.solids()
    assert len(sl) == 1, f"{label} : {len(sl)} solides"
    return sl[0]


def main():
    m.build()
    OUT.mkdir(parents=True, exist_ok=True)
    xa = m.XF[1]
    tg, hl = m.D_["tongue"], m.D_["heel"]
    res = []

    trav = piece("traverse milieu", "traverse milieu")
    y_end = 25 + tg["L"] + 15                                  # 1,5 cm au-delà du pied de la languette
    rail = trav[0] & m.box(xa - 15, xa + m.u_tray + 15, m.t - 1, y_end, -1, 200)
    res.append(("1_rail_languette", one(rail, "rail"), trav[5]))

    tray = piece("barque baie droite", "barque")
    x0 = m.BAYS[1] - m.TX / 2
    ye = 25 + hl["ramp"] + hl["len"] + m.P["tray_travel"]
    sled = tray[0] & m.box(x0 - m.D_["ergot"]["out"] - 1, x0 + 40, ye - 15, ye + 30, -1, 200)
    res.append(("2_coulisseau", one(sled, "coulisseau"), tray[5]))

    post = piece("montant avant gauche", "montant")
    H = m.LH
    top_lo = post[0] & m.box(-1000, 1000, -1, m.t + 1, H - 40, H + 100)
    res.append(("3a_montant_clip", one(top_lo, "montant clip"), post[5]))
    post_hi = piece("montant avant gauche", "montant haut", m.NL - 1)
    res.append(("3b_montant_haut", one(post_hi[0], "montant haut"), post_hi[5]))
    dw = piece("goujon avant gauche", "goujon")
    res.append(("3c_goujon", one(dw[0], "goujon"), dw[5]))

    d = m.D_["dowel"]
    grid = m.box(0, 70, 0, 20, 0, 15)
    for k, c in enumerate((0.10, 0.15, 0.20, 0.25, 0.30)):
        # même logement que le montant : axe vertical, toit vers le haut de l'impression (+Y)
        grid -= m.house(7 + k * 14, 20 - 4, d["w"], -1, -1, 16, grow=c)
    res.append(("4_grille_jeux", one(grid, "grille"), [0, 1, 0]))

    for nm, kind, cut in (("tuile gauche baie droite", "tuile de côté", (xa - 20, xa + 60, -1, 70)),
                          ("tuile avant baie droite", "tuile avant/arrière", (xa, xa + 90, -1, 70))):
        tl = piece(nm, kind)
        res.append((f"5_coin_{'cote' if 'côté' in kind else 'avant'}",
                    one(tl[0] & m.box(cut[0], cut[1], cut[2], cut[3], -1, 200), nm), tl[5]))

    meta = []
    for name, so, bed_dir in res:
        export_stl(so, str(OUT / f"{name}.stl"))
        bb = so.bounding_box()
        meta.append({"name": name, "bed_dir": bed_dir, "volume_cm3": round(so.volume / 1000, 2),
                     "size_mm": [round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1)]})
    (OUT / "eprouvettes.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    vol = sum(x["volume_cm3"] for x in meta)
    print(f"{len(meta)} éprouvettes, {vol:.1f} cm3 ({vol * 1.27:.0f} g de PETG plein)")
    for x in meta:
        print(f"  {x['name']:20s} {x['volume_cm3']:6.2f} cm3  {x['size_mm']}")


if __name__ == "__main__":
    sys.exit(main())
