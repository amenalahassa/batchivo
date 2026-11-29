"""Exporte les objets portés (sac, gourde, téléphone, écouteurs) en STEP, à leur place, pour les
rendus de mise en situation (render_styles.py, groupes obj_*)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build123d import Compound, export_step  # noqa: E402

import porteur_escalade_v4_geom as G  # noqa: E402

out = G.OUT / "styles"
out.mkdir(parents=True, exist_ok=True)
groups = {"obj_bag": ["bag"], "obj_bottle": ["bottle"], "obj_phone": ["phone"],
          "obj_earbuds": ["earbuds_1", "earbuds_2"]}
for style in sys.argv[1:] or ["M_prises"]:
    for g, names in groups.items():
        export_step(Compound(children=[G.OBJ_SOLIDS[n] for n in names]), str(out / f"{style}_{g}.step"))
        print(style, g)
