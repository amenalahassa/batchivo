"""Analyse géométrique du porte-sac v3 exporté de Fusion (/preflight adopt + check).

Lit preflight/work/porte-sac-v3/source/{porte-sac-v3.step, stl/*.stl, parts.json, params.json}
et écrit preflight/work/porte-sac-v3/check/measures.json :
  - assemblage : solides, positions, encombrement ;
  - par pièce unique : dimensions, volume, orientation d'impression retenue (plus grande face
    plane au plateau), surface en porte-à-faux > 45°, épaisseur minimale (rayons), contact plateau,
    taille contre le plateau de l'A1.
"""

import json
from pathlib import Path

import numpy as np
import trimesh
from build123d import import_step

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "preflight" / "work" / "porte-sac-v3" / "source"
OUT = ROOT / "preflight" / "work" / "porte-sac-v3" / "check"
OUT.mkdir(parents=True, exist_ok=True)
BED = 256.0
LINE = 0.45  # largeur d'extrusion buse 0,4 (dfam.wall.extrusion-multiple)
OVERHANG_DEG = 45.0  # dfam.overhang.default

# --- Assemblage -------------------------------------------------------------------------------
asm = import_step(SRC / "porte-sac-v3.step")
solids = asm.solids()
bb = asm.bounding_box()
assembly = {
    "n_solids": len(solids),
    "bbox_mm": [round(v, 1) for v in (bb.size.X, bb.size.Y, bb.size.Z)],
    "solids": [],
}
for so in solids:
    b = so.bounding_box()
    assembly["solids"].append({
        "label": so.label, "volume_cm3": round(so.volume / 1000, 2),
        "size": [round(v, 1) for v in (b.size.X, b.size.Y, b.size.Z)],
        "min": [round(v, 1) for v in (b.min.X, b.min.Y, b.min.Z)],
    })


# --- Pièces uniques (STL Fusion) ----------------------------------------------------------------
def best_orientation(m):
    """Orientation d'impression : la plus grande face plane posée sur le plateau."""
    facets = m.facets
    areas = m.facets_area
    if len(facets) == 0:
        return np.eye(4), None
    k = int(np.argmax(areas))
    n = m.facets_normal[k]
    T = trimesh.geometry.align_vectors(n, [0, 0, -1])
    return T, float(areas[k])


def min_thickness(m, n_samples=4000):
    """Épaisseur locale : rayon lancé vers l'intérieur depuis des points de surface."""
    pts, fid = trimesh.sample.sample_surface_even(m, n_samples, seed=1)
    normals = m.face_normals[fid]
    origins = pts - normals * 1e-3
    locs, idx_ray, _ = m.ray.intersects_location(origins, -normals, multiple_hits=False)
    d = np.full(len(pts), np.inf)
    d[idx_ray] = np.linalg.norm(locs - origins[idx_ray], axis=1)
    d = d[np.isfinite(d)]
    return d


parts = json.loads((SRC / "parts.json").read_text(encoding="utf-8"))
report = []
for p in parts:
    path = SRC / "stl" / p["file"]
    m = trimesh.load(path, force="mesh")
    T, bed_face = best_orientation(m)
    m2 = m.copy()
    m2.apply_transform(T)
    m2.apply_translation(-m2.bounds[0])
    size = m2.bounds[1] - m2.bounds[0]
    n = m2.face_normals
    c = m2.triangles_center
    down = n[:, 2] < -np.cos(np.radians(90 - OVERHANG_DEG))  # plus de 45° de la verticale
    above = c[:, 2] > 0.2
    ov = m2.area_faces[down & above].sum()
    th = min_thickness(m2)
    thin = th[th < 2 * LINE]
    between = th[(th > LINE * 1.05) & (th < 2 * LINE * 0.95)]
    rec = {
        "part": p["part"], "body": p["body"], "count": p["count"], "file": p["file"],
        "volume_cm3": round(abs(m.volume) / 1000, 2), "watertight": bool(m.is_watertight),
        "print_size_mm": [round(v, 1) for v in size],
        "fits_bed": bool(size[0] <= BED and size[1] <= BED and size[2] <= BED),
        "bed_contact_cm2": round((bed_face or 0) / 100, 2),
        "overhang_area_cm2": round(ov / 100, 2),
        "overhang_share": round(ov / m2.area, 3),
        "thickness_p1_mm": round(float(np.percentile(th, 1)), 2) if len(th) else None,
        "thickness_min_mm": round(float(th.min()), 2) if len(th) else None,
        "share_below_2_lines": round(len(thin) / max(len(th), 1), 3),
        "share_between_1_and_2_lines": round(len(between) / max(len(th), 1), 3),
    }
    report.append(rec)
    m2.export(OUT / f"oriented_{p['file']}")
    print(json.dumps(rec, ensure_ascii=False))

json.dump({"assembly": assembly, "parts": report,
           "params": json.loads((SRC / "params.json").read_text(encoding="utf-8"))},
          open(OUT / "measures.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("ASSEMBLY", assembly["n_solids"], "solides,", assembly["bbox_mm"])
