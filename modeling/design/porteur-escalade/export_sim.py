"""Sources de /preflight simulate pour le porteur v4.

- sim/usage.step et sim/pliage.step : l'assemblage tel qu'exporté. Le genou a 0,2 mm de jeu axial
  dans la CAO (correction 6) : sim.yaml le ferme (fuse_distance 0,25 = clip verrouillé),
  sim_pliage.yaml le laisse libre (pivot).
- sim/objets/*.stl : les objets portés, pour le test d'agencement.
- sim/geometry.json : positions et tailles des objets portés, point d'accroche de la sangle, pour
  remplir sim.yaml.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build123d import Compound, export_step, export_stl, import_step  # noqa: E402

import porteur_escalade_v4_geom as G  # noqa: E402

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[2] / "preflight" / "work" / "porteur-escalade" / "sim"
SIM.mkdir(parents=True, exist_ok=True)

sol = import_step(str(HERE / "exports" / "porteur-escalade.step")).solids()
export_step(Compound(children=list(sol)), str(SIM / "usage.step"))
export_step(Compound(children=list(sol)), str(SIM / "pliage.step"))

geo = {"ring_mm": [0.0, round(G.y_ring, 2), round(G.z_ring, 2)], "objects": {}}
for n, s in G.OBJ_SOLIDS.items():
    bb = s.bounding_box()
    c = s.center()
    geo["objects"][n] = {"center_mm": [round(c.X, 2), round(c.Y, 2), round(c.Z, 2)],
                         "size_mm": [round(bb.size.X, 2), round(bb.size.Y, 2), round(bb.size.Z, 2)],
                         "z_min_mm": round(bb.min.Z, 2)}
# objets portés, un STL chacun, pour le test d'agencement (scripts/assembly.py)
od = SIM / "objets"
od.mkdir(exist_ok=True)
# coins verticaux arrondis comme les vrais objets (iPhone en coque, boîtier AirPods : r ≥ 6) ;
# une boîte à angles vifs toucherait les congés intérieurs des poches sans que ce soit réel
for n, s in G.OBJ_SOLIDS.items():
    if n != "bag" and n != "bottle":
        from build123d import Axis, fillet

        s = fillet(s.edges().filter_by(Axis.Z), radius=6)
    export_stl(s, str(od / f"{n}.stl"))
(SIM / "geometry.json").write_text(json.dumps(geo, indent=1), encoding="utf-8")
print(json.dumps(geo, indent=1))
