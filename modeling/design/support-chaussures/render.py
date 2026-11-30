"""Rendus couleur du modèle (pyvista hors écran) : vue 3/4 et détails de montage."""
import json
import sys
from pathlib import Path

import pyvista as pv

HERE = Path(__file__).resolve().parent
EX = HERE / "exports"
meta = json.loads((EX / "pieces.json").read_text(encoding="utf-8"))
COL = {"montant": "#3a3a3a", "montant haut": "#3a3a3a", "traverse extérieure": "#555555",
       "traverse milieu": "#555555", "entretoise": "#555555", "latte": "#8a8a8a",
       "tuile avant/arrière": "#6b8fb3", "tuile de côté": "#6b8fb3", "barque": "#c7d8e8",
       "goujon": "#d9822b", "panier": "#9bbf7a"}


def scene(sel, cam, out, size=(1800, 1400), moved=None, title=None, zoom=1.0):
    pl = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background("white")
    for x in meta:
        if not sel(x):
            continue
        m = pv.read(str(EX / f"{x['i']:03d}.stl"))
        if moved and x["i"] in moved:
            m = m.translate(moved[x["i"]], inplace=False)
        pl.add_mesh(m, color=COL[x["kind"]], smooth_shading=False, show_edges=False,
                    specular=0.2)
    pl.camera_position = cam
    pl.camera.zoom(zoom)
    if title:
        pl.add_text(title, font_size=14, color="black")
    pl.enable_anti_aliasing("ssaa")
    pl.screenshot(str(out))
    pl.close()


R = HERE / "renders"
R.mkdir(exist_ok=True)
allp = lambda x: True
scene(allp, [(-1500, -1700, 1300), (0, 150, 330), (0, 0, 1)], R / "1_iso.png", zoom=1.7,
      title="Support à chaussures v2 - 2 niveaux, 4 lattes par baie, tuiles en entonnoir")
# barque gauche du niveau 1 tirée jusqu'à la butée
tray = next(x["i"] for x in meta if x["kind"] == "barque" and x["level"] == 1 and "gauche" in x["name"])
lv1 = lambda x: x["level"] == 1 and x["kind"] not in ("latte",)
scene(lv1, [(-700, -700, 350), (-150, 60, 30), (0, 0, 1)], R / "2_barque_butee.png",
      moved={tray: (0, -200, 0)}, title="Niveau 1 sans lattes - barque gauche tirée de 20 cm, en butée")
scene(lambda x: x["level"] == 1 and x["kind"] in ("traverse extérieure", "traverse milieu", "montant"),
      [(-200, -260, 120), (-290, 40, 20), (0, 0, 1)], R / "3_languette.png", zoom=1.0,
      title="Languette de butée au bout du rail (à presser pour sortir la barque)")
scene(lambda x: x["level"] in (1, 2) and x["kind"] in ("montant", "montant haut", "goujon") and x["name"].startswith("montant avant gauche") or (x["kind"] == "goujon" and x["level"] == 1),
      [(-700, -400, 420), (-300, 10, 312), (0, 0, 1)], R / "4_clip.png", zoom=2.5,
      moved={x["i"]: (0, 0, 60) for x in meta if x["level"] == 2},
      title="Empilage : goujons + clip (niveau 2 soulevé de 6 cm)")
bk = next(x["i"] for x in meta if x["kind"] == "panier" and "gauche" in x["name"])
scene(lambda x: x["level"] == 1 and x["kind"] in ("traverse extérieure", "montant", "panier") and
      (x["kind"] != "panier" or x["i"] == bk) and (x["kind"] == "panier" or "gauche" in x["name"]),
      [(-900, -500, 500), (-330, 165, 80), (0, 0, 1)], R / "5_panier.png", zoom=1.3,
      moved={bk: (-60, 0, 60)}, title="Panier : rainures en queue d'aronde sur la traverse extérieure")
scene(lambda x: x["level"] == 1 and x["kind"] in ("tuile avant/arrière", "tuile de côté", "barque",
                                                 "traverse extérieure", "traverse milieu", "montant"),
      [(-450, -420, 420), (-150, 80, 30), (0, 0, 1)], R / "6_tuiles.png", zoom=1.2,
      title="Tuiles en entonnoir : tout descend vers la barque (lattes enlevées)")
scene(lambda x: x["level"] == 1 and x["kind"] in ("traverse milieu", "montant") and
      (x["kind"] != "montant" or x["name"] == "montant avant milieu"),
      [(120, -160, 260), (0, 25, 50), (0, 0, 1)], R / "7_vis_cadre.png", zoom=1.0,
      title="Vis du cadre : tête dans la poche de la traverse, écrou glissé dans le montant")
print("ok")
