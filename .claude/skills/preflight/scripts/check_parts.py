"""Contrôles mesurés des pièces imprimées d'un assemblage STEP (/preflight check).

Pour chaque solide du STEP (codes de codes.yaml) :
- maillage : étanche, un seul corps (mesh.*) ;
- orientation d'impression : la face posée qui minimise la surface à supporter, sauf orientation
  imposée par le plan (--orient PE-P01=-y) ; tenue sur le plateau de l'imprimante ;
- porte-à-faux au-delà de dfam.overhang.default (45° depuis la verticale) et ponts au-delà de
  dfam.bridge.max (5 mm), mesurés sur les faces tournées vers le bas, hors plateau ;
- parois : épaisseur mesurée par lancer de rayons ; une paroi entre une et deux lignes
  (dfam.wall.extrusion-multiple) ou sous une ligne est signalée ;
- trous cylindriques : horizontaux (dfam.hole.horizontal-teardrop) ou verticaux petits
  (dfam.hole.vertical-undersize) dans l'orientation retenue ;
- chanfrein au plateau (dfam.chamfer.bed) : arêtes du contact plateau tenues par une paroi
  verticale ;
- détails fins (dfam.feature.min-xy, < 0,5 mm dans le plan) et plots isolés fragiles
  (dfam.pin.min), sur des coupes horizontales, s'ils durent au moins 2 mm de haut ;
puis, sur l'assemblage : interférences et jeux entre pièces voisines, et répartition des pièces
par plateau.

Usage :
    python check_parts.py --step model.step --codes codes.yaml --out check/ \
        [--bed 256 256 256] [--line 0.45] [--orient PE-P01=-y | PE-P02=0.4,0,-0.9 ...] [--density 1.27]
Écrit check/check.json ; le rapport check.md se rédige à partir de ce fichier.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

OVERHANG_DEG = 45.0  # dfam.overhang.default
BRIDGE_MM = 5.0  # dfam.bridge.max
DIRS = {"-z": (0, 0, -1), "+z": (0, 0, 1), "-y": (0, -1, 0), "+y": (0, 1, 0),
        "-x": (-1, 0, 0), "+x": (1, 0, 0)}


def as_dir(d: str) -> tuple[float, float, float]:
    """Direction de la face posée : un axe (« -y ») ou une normale « x,y,z » (face inclinée)."""
    if d in DIRS:
        return DIRS[d]
    v = np.array([float(c) for c in d.split(",")])
    if v.shape != (3,) or np.linalg.norm(v) == 0:
        raise ValueError(f"direction invalide : {d}")
    return tuple(v / np.linalg.norm(v))


# ---------------------------------------------------------------- orientation (sans CAO)

def rot_to_down(d: tuple[float, float, float]) -> np.ndarray:
    """Rotation 3×3 qui amène la direction d (face posée) sur -Z."""
    a = np.asarray(d, float)
    b = np.array([0.0, 0.0, -1.0])
    v = np.cross(a, b)
    c = float(a @ b)
    if np.allclose(v, 0):
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * (1 / (1 + c))


def overhang_faces(normals: np.ndarray, centers_z: np.ndarray, zmin: float,
                   limit_deg: float = OVERHANG_DEG, bed_tol: float = 0.3) -> np.ndarray:
    """Faces tournées vers le bas au-delà de la limite, hors faces posées sur le plateau.

    L'angle se mesure depuis la verticale : une face horizontale vers le bas fait 90°.
    """
    nz = normals[:, 2]
    angle_from_vertical = np.degrees(np.arcsin(np.clip(-nz, -1, 1)))
    on_bed = centers_z < zmin + bed_tol
    return (angle_from_vertical > limit_deg) & ~on_bed


def score_orientation(mesh, d: str) -> dict:
    m = mesh.copy()
    R = np.eye(4)
    R[:3, :3] = rot_to_down(as_dir(d))
    m.apply_transform(R)
    zmin = m.bounds[0, 2]
    ov = overhang_faces(m.face_normals, m.triangles_center[:, 2], zmin)
    bed = (m.triangles_center[:, 2] < zmin + 0.3) & (m.face_normals[:, 2] < -0.99)
    ext = m.bounds[1] - m.bounds[0]
    return {"dir": d, "support_mm2": float(m.area_faces[ov].sum()),
            "bed_contact_mm2": float(m.area_faces[bed].sum()), "extent_mm": ext.tolist(),
            "mesh": m, "overhang_mask": ov}


def bed_fit(extent, bed) -> str | None:
    """« flat » si l'empreinte tient à plat, « diagonal » si une pièce longue et fine tient en
    travers du plateau ((L + l)/√2 ≤ côté, plateau carré), None sinon."""
    lo, hi = sorted(extent[:2])
    if extent[2] > bed[2]:
        return None
    if hi <= max(bed[:2]) and lo <= min(bed[:2]):
        return "flat"
    if (hi + lo) / math.sqrt(2) <= min(bed[:2]):
        return "diagonal"
    return None


def choose_orientation(mesh, bed: tuple[float, float, float], forced: str | None = None) -> dict:
    """Face posée qui tient sur le plateau et minimise la surface à supporter.

    À surface égale (à 1 cm² près), on préfère le plus grand contact au plateau.
    """
    cands = [score_orientation(mesh, forced)] if forced else [score_orientation(mesh, d)
                                                               for d in DIRS]
    for c in cands:
        c["bed_fit"] = bed_fit(c["extent_mm"], bed)
        c["fits_bed"] = c["bed_fit"] is not None
    ok = [c for c in cands if c["fits_bed"]] or cands
    return min(ok, key=lambda c: (round(c["support_mm2"] / 100), -c["bed_contact_mm2"]))


def bridges(m, mask: np.ndarray) -> list[dict]:
    """Zones horizontales vers le bas (ponts ou plafonds) : leur plus petite portée en XY."""
    import trimesh

    flat = mask & (m.face_normals[:, 2] < -0.95)
    idx = np.nonzero(flat)[0]
    if len(idx) == 0:
        return []
    adj = m.face_adjacency
    keep = flat[adj[:, 0]] & flat[adj[:, 1]]
    groups = trimesh.graph.connected_components(adj[keep], nodes=idx, min_len=1)
    out = []
    for g in groups:
        pts = m.triangles[g].reshape(-1, 3)
        ext = pts.max(axis=0) - pts.min(axis=0)
        span = float(min(ext[0], ext[1]))
        out.append({"span_mm": span, "area_mm2": float(m.area_faces[g].sum()),
                    "z_mm": float(pts[:, 2].mean()), "center": pts.mean(axis=0).tolist()})
    return sorted(out, key=lambda b: -b["span_mm"])


def wall_thickness(m, n: int = 3000, seed: int = 0) -> np.ndarray:
    """Épaisseur locale : distance le long de -normale jusqu'à la face opposée."""
    pts, fi = m.sample(n, return_index=True, seed=seed) if _sample_has_seed() else m.sample(
        n, return_index=True)
    dirs = -m.face_normals[fi]
    origins = pts + dirs * 1e-3
    locs, ray_idx, _ = m.ray.intersects_location(origins, dirs, multiple_hits=False)
    th = np.full(len(pts), np.nan)
    th[ray_idx] = np.linalg.norm(locs - origins[ray_idx], axis=1)
    return th


def _sample_has_seed() -> bool:
    import inspect

    import trimesh

    return "seed" in inspect.signature(trimesh.sample.sample_surface).parameters


def wall_findings(th: np.ndarray, line: float) -> dict:
    """Classe les épaisseurs : sous une ligne, entre une et deux lignes (à éviter)."""
    t = th[~np.isnan(th)]
    if len(t) == 0:
        return {"min_mm": None}
    lw = line
    thin = t < 0.95 * lw
    between = (t > 1.05 * lw) & (t < 0.95 * 2 * lw)
    return {"min_mm": float(np.percentile(t, 1)), "p5_mm": float(np.percentile(t, 5)),
            "median_mm": float(np.median(t)), "frac_below_1_line": float(thin.mean()),
            "frac_between_1_2_lines": float(between.mean())}


def bed_chamfer(m) -> dict:
    """Arêtes du contact plateau : part tenue par une paroi verticale (pas de chanfrein)."""
    zmin = m.bounds[0, 2]
    adj = m.face_adjacency
    nz = m.face_normals[:, 2]
    cz = m.triangles_center[:, 2]
    bed = (cz < zmin + 0.3) & (nz < -0.99)
    a, b = adj[:, 0], adj[:, 1]
    edge = bed[a] ^ bed[b]
    other = np.where(bed[a], b, a)[edge]
    if len(other) == 0:
        return {"edges": 0, "frac_vertical": None}
    vertical = np.abs(m.face_normals[other, 2]) < 0.1
    return {"edges": int(len(other)), "frac_vertical": float(vertical.mean())}


# ---------------------------------------------------------------- trous (CAO)

def thin_features(m, xy_min: float = 0.5, post_min: float = 2.0, post_weak: float = 5.0,
                  persist_mm: float = 2.0, step: float = 0.4) -> dict:
    """Détails trop fins dans le plan (dfam.feature.min-xy : < 0,5 mm ne s'imprime pas) et
    plots isolés fragiles (dfam.pin.min : < 2 mm à éviter, < 5 mm = parois seules), sur des coupes
    horizontales dans l'orientation d'impression. Seul ce qui dure au moins `persist_mm` de
    hauteur au même endroit compte : un sommet de toit, un chanfrein ou une face inclinée donnent
    des tranches fines sur une ou deux couches seulement, ce n'est pas un défaut."""
    from shapely.affinity import affine_transform
    from shapely.geometry import Polygon

    z0, z1 = float(m.bounds[0][2]), float(m.bounds[1][2])
    if z1 - z0 <= 0.2:
        return {"fins": [], "posts": []}
    zs = np.arange(z0 + step / 2, z1, step)
    if len(zs) > 400:
        zs = np.linspace(z0 + step / 2, z1 - step / 2, 400)
    dz = float(zs[1] - zs[0]) if len(zs) > 1 else step
    fins: dict = {}
    posts: dict = {}

    def to3(g, T):
        c = affine_transform(g.centroid, [T[0, 0], T[0, 1], T[1, 0], T[1, 1], T[0, 3], T[1, 3]])
        return round(c.x), round(c.y), c

    for z in zs:
        sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        if sec is None:
            continue
        p2, T = sec.to_2D()
        for poly in p2.polygons_full:
            if not isinstance(poly, Polygon) or poly.area < 1e-3:
                continue
            rest = poly.difference(poly.buffer(-xy_min / 2).buffer(xy_min / 2))
            for g in getattr(rest, "geoms", [rest]):
                if g.area >= xy_min ** 2:               # au-delà de l'arrondi d'un angle
                    kx, ky, c = to3(g, T)
                    f = fins.setdefault((kx, ky), {"xy": [round(c.x, 1), round(c.y, 1)], "zs": [],
                                                   "area_mm2": 0.0})
                    f["zs"].append(float(z - z0))
                    f["area_mm2"] = max(f["area_mm2"], round(float(g.area), 2))
            r = poly.minimum_rotated_rectangle
            xs, ys = r.exterior.coords.xy
            e = sorted(float(np.hypot(xs[k + 1] - xs[k], ys[k + 1] - ys[k])) for k in range(4))
            if e[-1] < post_weak:
                kx, ky, c = to3(poly, T)
                q = posts.setdefault((kx, ky), {"xy": [round(c.x, 1), round(c.y, 1)], "zs": [],
                                                "short_mm": e[0], "long_mm": e[-1]})
                q["zs"].append(float(z - z0))
                q["short_mm"], q["long_mm"] = min(q["short_mm"], e[0]), max(q["long_mm"], e[-1])

    def lasting(d):
        out = []
        for v in d.values():
            h = (len(v.pop("zs")) * dz) if v.get("zs") else 0.0
            if h >= persist_mm:
                out.append({**v, "height_mm": round(h, 1)})
        return out

    fl = lasting(fins)
    pl = lasting(posts)
    for q in pl:
        q["short_mm"], q["long_mm"] = round(q["short_mm"], 2), round(q["long_mm"], 2)
        q["severity"] = "attention" if q["short_mm"] < post_min else "info"
    return {"fins": sorted(fl, key=lambda x: -x["area_mm2"])[:10],
            "posts": sorted(pl, key=lambda x: x["short_mm"])[:10]}


def holes(solid, R: np.ndarray, rmax: float = 6.0) -> list[dict]:
    """Trous cylindriques (faces cylindriques concaves) de rayon ≤ rmax, axe dans l'orientation."""
    from build123d import GeomType

    out = []
    for f in solid.faces():
        if f.geom_type != GeomType.CYLINDER:
            continue
        r = f.radius
        if r > rmax:
            continue
        c = f.center()
        ax = f.axis_of_rotation if hasattr(f, "axis_of_rotation") else None
        if ax is None:
            continue
        d = np.array([ax.direction.X, ax.direction.Y, ax.direction.Z])
        p = np.array([ax.position.X, ax.position.Y, ax.position.Z])
        # concave (trou) : la normale pointe vers l'axe
        nrm = f.normal_at(c)
        to_axis = p + d * np.dot(np.array([c.X, c.Y, c.Z]) - p, d) - np.array([c.X, c.Y, c.Z])
        if np.dot([nrm.X, nrm.Y, nrm.Z], to_axis) <= 0:
            continue
        dz = abs((R @ d)[2])
        out.append({"diameter_mm": round(2 * r, 2), "center": [c.X, c.Y, c.Z],
                    "axis_print": "vertical" if dz > 0.9 else (
                        "horizontal" if dz < 0.1 else "incliné"),
                    "angle_to_z_deg": round(math.degrees(math.acos(min(1, dz))), 1)})
    # un trou = souvent deux demi-cylindres : regrouper par centre et diamètre
    merged: dict[tuple, dict] = {}
    for h in out:
        key = (h["diameter_mm"], h["axis_print"], *[round(v, 0) for v in h["center"]])
        merged.setdefault(key, h)
    return list(merged.values())


# ---------------------------------------------------------------- assemblage

def pair_clearances(solids: list, codes: list[str], near_mm: float = 1.0) -> list[dict]:
    """Interférences (volume commun) et jeux faibles entre pièces dont les boîtes se touchent."""
    out = []
    boxes = [s.bounding_box() for s in solids]
    for i in range(len(solids)):
        for j in range(i + 1, len(solids)):
            a, b = boxes[i], boxes[j]
            if (a.min.X > b.max.X + near_mm or b.min.X > a.max.X + near_mm or
                    a.min.Y > b.max.Y + near_mm or b.min.Y > a.max.Y + near_mm or
                    a.min.Z > b.max.Z + near_mm or b.min.Z > a.max.Z + near_mm):
                continue
            inter = solids[i].intersect(solids[j])
            vol = sum(s.volume for s in inter.solids()) if inter is not None else 0.0
            dist = 0.0 if vol > 1e-6 else solids[i].distance_to(solids[j])
            if vol > 1e-3 or dist < near_mm:
                out.append({"a": codes[i], "b": codes[j], "interference_mm3": round(vol, 3),
                            "gap_mm": round(dist, 3)})
    return out


def pack_plates(parts: list[dict], bed: tuple[float, float, float], margin: float = 5.0):
    """Rangement en étagères des empreintes au sol (plus grande d'abord), plateau par plateau."""
    # une pièce posée en diagonale occupe le plateau à elle seule
    diag = [p for p in parts if p.get("bed_fit") == "diagonal"]
    parts = [p for p in parts if p.get("bed_fit") != "diagonal"]
    items = sorted(parts, key=lambda p: -p["footprint"][0] * p["footprint"][1])
    plates: list[list[dict]] = []
    W, H = bed[0], bed[1]
    for it in items:
        w, h = sorted(it["footprint"], reverse=True)
        placed = False
        for pl in plates:
            for shelf in pl["shelves"]:
                if shelf["h"] >= h and shelf["x"] + w <= W:
                    shelf["x"] += w + margin
                    pl["codes"].append(it["code"])
                    placed = True
                    break
            if not placed and pl["y"] + h <= H:
                pl["shelves"].append({"y": pl["y"], "h": h, "x": w + margin})
                pl["y"] += h + margin
                pl["codes"].append(it["code"])
                placed = True
            if placed:
                break
        if not placed:
            plates.append({"shelves": [{"y": 0, "h": h, "x": w + margin}], "y": h + margin,
                           "codes": [it["code"]]})
    return [p["codes"] for p in plates] + diagonal_plates(diag, min(W, H), margin)


def diagonal_plates(diag: list[dict], side: float, margin: float = 5.0) -> list[list[str]]:
    """Pièces longues en travers du plateau, côte à côte en parallèle.

    Une bande L × l tournée de 45° et décalée de o de la diagonale tient si
    L + l + 2|o| ≤ côté·√2 ; on range des pièces identiques tous les l + marge."""
    groups: dict[tuple, list[str]] = {}
    for p in diag:
        lo, hi = sorted(p["footprint"])
        groups.setdefault((round(hi), round(lo)), []).append(p["code"])
    out = []
    for (L, w), codes in groups.items():
        room = side * math.sqrt(2) - L - w
        k = max(1, int(room // (w + margin)) + 1)
        out += [codes[i:i + k] for i in range(0, len(codes), k)]
    return out


# ---------------------------------------------------------------- programme

def main() -> None:
    import trimesh
    import yaml
    from build123d import import_step

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--step", required=True, type=Path)
    ap.add_argument("--codes", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--bed", nargs=3, type=float, default=[256, 256, 256])
    ap.add_argument("--line", type=float, default=0.45, help="largeur d'extrusion (mm)")
    ap.add_argument("--density", type=float, default=1.27, help="g/cm³ (PETG 1,27)")
    ap.add_argument("--orient", action="append", default=[], help="CODE=-y ou CODE=x,y,z (normale de la face posée)")
    ap.add_argument("--moving", action="append", default=[],
                    help="CODE,CODE : paire articulée (jeu attendu, pas un contact)")
    args = ap.parse_args()

    cy = yaml.safe_load(args.codes.read_text(encoding="utf-8"))
    code_of = {i: pc["code"] for pc in cy["pieces"] for i in pc["solids"]}
    name_of = {pc["code"]: pc.get("name", "") for pc in cy["pieces"]}
    forced = dict(s.split("=") for s in args.orient)
    solids = import_step(str(args.step)).solids()
    codes = [code_of.get(i, f"#{i}") for i in range(len(solids))]
    bed = tuple(args.bed)

    parts = []
    for i, s in enumerate(solids):
        code = codes[i]
        v, f = s.tessellate(0.05, 0.2)
        mesh = trimesh.Trimesh(np.array([(p.X, p.Y, p.Z) for p in v]), np.array(f),
                               process=True)
        mesh.merge_vertices()
        best = choose_orientation(mesh, bed, forced.get(code))
        m = best["mesh"]
        R = rot_to_down(as_dir(best["dir"]))
        th = wall_thickness(m)
        bridge = [b for b in bridges(m, best["overhang_mask"]) if b["span_mm"] > BRIDGE_MM]
        ext = best["extent_mm"]
        parts.append({
            "code": code, "name": name_of.get(code, ""), "volume_cm3": round(s.volume / 1000, 2),
            "mass_g_solid": round(s.volume / 1000 * args.density, 1),
            "watertight": bool(mesh.is_watertight), "bodies": int(mesh.body_count),
            "valid": bool(s.is_valid),
            "orientation": best["dir"], "forced": code in forced,
            "extent_mm": [round(e, 1) for e in ext], "fits_bed": best["fits_bed"],
            "bed_fit": best["bed_fit"],
            "footprint": [round(ext[0], 1), round(ext[1], 1)],
            "support_mm2": round(best["support_mm2"], 1),
            "bed_contact_mm2": round(best["bed_contact_mm2"], 1),
            "bridges_over_5mm": bridge[:8],
            "walls": wall_findings(th, args.line),
            "holes": holes(s, R),
            "bed_chamfer": bed_chamfer(m),
            "thin": thin_features(m),
        })
        print(f"{code:8s} {best['dir']:3s} support {best['support_mm2']:8.0f} mm² "
              f"ponts>5 {len(bridge):2d} paroi p5 {parts[-1]['walls'].get('p5_mm')}")

    moving = {tuple(sorted(p.split(","))) for p in args.moving}
    pairs = pair_clearances(solids, codes)
    for p in pairs:
        p["articulated"] = tuple(sorted((p["a"], p["b"]))) in moving
    plates = pack_plates(parts, bed)
    args.out.mkdir(parents=True, exist_ok=True)
    res = {"step": str(args.step), "bed_mm": bed, "line_mm": args.line, "parts": parts,
           "pairs": pairs, "plates": plates,
           "rules": {"overhang_deg": OVERHANG_DEG, "bridge_mm": BRIDGE_MM}}
    (args.out / "check.json").write_text(json.dumps(res, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print("plateaux :", plates)
    print("paires proches :", len(pairs), "dont interférences :",
          sum(1 for p in pairs if p["interference_mm3"] > 1e-3))


if __name__ == "__main__":
    main()
