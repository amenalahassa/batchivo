"""Regroupe les 46 solides du v3 en unités d'impression.

Deux solides qui se touchent (distance < 0,01 mm) sont fusionnés : ce sont des corps Fusion séparés
mais une seule pièce imprimée. Les composantes qui ne se touchent pas mais sont emboîtées
(axe dans bague, jeu O2) restent des coques distinctes du même fichier : impression en place.
Sortie : slice/units/*.stl + units.json (composition, contacts, jeux mesurés).
"""
import itertools
import json
from pathlib import Path

from build123d import Compound, export_stl, import_step

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "preflight" / "work" / "porte-sac-v3"
OUT = WORK / "slice" / "units"
OUT.mkdir(parents=True, exist_ok=True)
NAMES = {0.77: "bague", 1.77: "axe", 3.43: "bras", 13.78: "longeron", 13.79: "longeron",
         9.42: "os", 4.15: "support", 19.19: "porte-support", 14.49: "plateau-sac",
         41.46: "module-tel", 125.61: "module-gourde"}
sol = import_step(WORK / "source" / "porte-sac-v3.step").solids()
lab = [NAMES.get(round(s.volume / 1000, 2), f"{s.volume / 1000:.2f}") for s in sol]
parent = list(range(len(sol)))


def find(i):
    while parent[i] != i:
        i = parent[i]
    return i


near = []
for i, j in itertools.combinations(range(len(sol)), 2):
    if not sol[i].bounding_box().overlaps(sol[j].bounding_box(), 0.5):
        continue
    d = sol[i].distance_to(sol[j])
    if d < 0.01:
        parent[find(i)] = find(j)
    elif d < 1.0:
        near.append((i, j, round(d, 3)))
groups = {}
for i in range(len(sol)):
    groups.setdefault(find(i), []).append(i)
units = []
for k, idx in enumerate(sorted(groups.values(), key=lambda g: -len(g))):
    fused = sol[idx[0]]
    for i in idx[1:]:
        fused = fused.fuse(sol[i])
    bb = fused.bounding_box()
    units.append({"id": k, "members": sorted(lab[i] for i in idx), "idx": idx,
                  "zmin": round(bb.min.Z, 1), "zmax": round(bb.max.Z, 1),
                  "size": [round(v, 1) for v in (bb.size.X, bb.size.Y, bb.size.Z)],
                  "volume_cm3": round(fused.volume / 1000, 2), "shape": fused})
owner = {i: u["id"] for u in units for i in u["idx"]}
clear = [{"a": lab[i], "b": lab[j], "unit_a": owner[i], "unit_b": owner[j], "gap_mm": d}
         for i, j, d in near if owner[i] != owner[j]]
for u in units:
    export_stl(u["shape"], str(OUT / f"unit_{u['id']:02d}.stl"), tolerance=0.01, angular_tolerance=0.1)
    del u["shape"]
(OUT / "units.json").write_text(json.dumps({"units": units, "clearances": clear}, indent=1,
                                           ensure_ascii=False), encoding="utf-8")
for u in units:
    print(u["id"], u["size"], u["zmin"], u["zmax"], u["volume_cm3"], {m: u["members"].count(m) for m in set(u["members"])})
print("jeux entre unités :", sorted({(c["a"], c["b"], c["gap_mm"]) for c in clear}))
