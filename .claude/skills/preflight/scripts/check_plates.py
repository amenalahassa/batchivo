"""Contrôle des plateaux tranchés (/preflight slice → check des plateaux).

Lit des `.gcode.3mf` de Bambu Studio (pièces placées + G-code) et mesure, pour chaque pièce posée :
- hauteur / base au plateau, et finesse de la base dans le sens du plateau mobile (Y sur l'A1)
  → `plate.bedslinger.tall` ;
- bordure réellement imprimée autour d'une pièce à risque → `plate.brim.height-area` ;
- longs bords droits au plateau en PETG → `plate.petg.long-walls` ;
- fentes de la première couche plus étroites que le débordement → `plate.first-layer.gap`.

Par plateau : temps, matière, pertes lues dans le G-code (purge, bordure, supports, tour de
purge), remplissage du plateau. Pour l'ensemble : ordre d'impression (éprouvettes, premier
exemplaire de chaque pièce à valider, puis série → `plate.first-article`), matière exposée avant
validation, plateaux qu'on peut fusionner.

Les seuils sont une politique d'atelier (`plate_policy` d'atelier.yaml), pas des valeurs sourcées.

Usage :
  check_plates.py PLATE.gcode.3mf [...] --out DIR [--roles roles.json] [--atelier atelier.yaml]
roles.json : {"<nom d'objet>": {"kind": "...", "role": "fit|load|none", "lot": "..."}}
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

DEFAULT_POLICY = {
    "provenance": "policy",
    "slender_ratio": 3.0,       # hauteur / √(surface au plateau)
    "slender_y_ratio": 4.0,     # hauteur / largeur de la base le long de Y (plateau mobile)
    "long_wall_mm": 150.0,      # longueur de base au-delà de laquelle les coins PETG se soulèvent
    "fuse_gap_mm": 0.5,         # fente de première couche qui peut se refermer
    "brim_search_mm": 12.0,
    "part_gap_mm": 6.0,
    "edge_mm": 1.0,
    "top_min_mm": 0.5,          # slice.top.thickness (Simplify3D : dessus plein ≥ 0,5 mm)
    "calibrated_marks": ["calib"],   # un profil de filament étalonné porte ce mot (atelier)             # marge au bord du plateau pour le rangement en diagonale         # écart entre pièces côte à côte (comme MARGIN du tranchage)     # rayon de recherche d'une bordure autour d'une pièce
    "bed_axis_moving": "y",
    "bed_mm": [256, 256],
}
WASTE = {"Custom": "purge", "Brim": "bordure", "Skirt": "jupe", "Support": "supports",
         "Support interface": "supports", "Support transition": "supports",
         "Prime tower": "tour de purge", "Flush": "purge"}


# ------------------------------------------------------------------------------- lecture du 3MF
def _tag(e) -> str:
    return e.tag.rsplit("}", 1)[-1]


def parse_transform(s: str | None) -> np.ndarray:
    """Transformation 3MF « m00 m01 m02 m10 … m32 » (vecteur ligne) → matrice 4 × 4 (colonne)."""
    T = np.eye(4)
    if not s:
        return T
    v = [float(x) for x in s.split()]
    M = np.array(v).reshape(4, 3)
    T[:3, :3] = M[:3].T
    T[:3, 3] = M[3]
    return T


def _meshes_of(root) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    out = {}
    for obj in root.iter():
        if _tag(obj) != "object":
            continue
        mesh = next((c for c in obj if _tag(c) == "mesh"), None)
        if mesh is None:
            continue
        vs = next(c for c in mesh if _tag(c) == "vertices")
        ts = next(c for c in mesh if _tag(c) == "triangles")
        V = np.array([[float(v.get("x")), float(v.get("y")), float(v.get("z"))] for v in vs])
        F = np.array([[int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))] for t in ts])
        out[obj.get("id")] = (V, F)
    return out


def read_3mf(path: Path) -> dict:
    """Objets placés (sommets en coordonnées du plateau), noms, G-code, métadonnées du plateau."""
    z = zipfile.ZipFile(path)
    names = z.namelist()
    root = ET.fromstring(z.read("3D/3dmodel.model"))
    ext = {n: ET.fromstring(z.read(n)) for n in names if n.startswith("3D/Objects/") and n.endswith(".model")}
    local = _meshes_of(root)
    objects = {o.get("id"): o for o in root.iter() if _tag(o) == "object"}
    names_by_id = {}
    if "Metadata/model_settings.config" in names:
        ms = ET.fromstring(z.read("Metadata/model_settings.config"))
        for o in ms.iter():
            if _tag(o) == "object":
                for md in o:
                    if md.get("key") == "name":
                        names_by_id[o.get("id")] = md.get("value")
    out = []
    build = next((e for e in root if _tag(e) == "build"), None)
    for item in (build if build is not None else []):
        oid = item.get("objectid")
        Ti = parse_transform(item.get("transform"))
        parts = []
        obj = objects.get(oid)
        comps = [] if obj is None else [c for e in obj if _tag(e) == "components" for c in e]
        if comps:
            for c in comps:
                p = c.get("{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path") or c.get("path")
                src = _meshes_of(ext[p.lstrip("/")]) if p else local
                V, F = src[c.get("objectid")]
                parts.append((V, F, parse_transform(c.get("transform"))))
        elif oid in local:
            V, F = local[oid]
            parts.append((V, F, np.eye(4)))
        Vs, Fs, off = [], [], 0
        for V, F, Tc in parts:
            T = Ti @ Tc
            Vh = np.c_[V, np.ones(len(V))] @ T.T
            Vs.append(Vh[:, :3])
            Fs.append(F + off)
            off += len(V)
        if Vs:
            out.append({"id": oid, "name": names_by_id.get(oid, f"objet {oid}"),
                        "V": np.vstack(Vs), "F": np.vstack(Fs)})
    gcode = next((z.read(n).decode("utf-8", "replace") for n in names
                  if re.fullmatch(r"Metadata/plate_\d+\.gcode", n)), "")
    pj = next((json.loads(z.read(n)) for n in names if re.fullmatch(r"Metadata/plate_\d+\.json", n)), {})
    info = z.read("Metadata/slice_info.config").decode("utf-8", "replace") if \
        "Metadata/slice_info.config" in names else ""
    try:
        cfg = json.loads(z.read("Metadata/project_settings.config")) if             "Metadata/project_settings.config" in names else {}
    except json.JSONDecodeError:
        cfg = {}
    return {"objects": out, "gcode": gcode, "plate": pj, "slice_info": info, "settings": cfg}


def _first(v):
    return v[0] if isinstance(v, list) and v else v


def settings_checks(cfg: dict, policy: dict) -> tuple[list[dict], dict]:
    """Réglages du tranchage lus dans le 3MF : épaisseur du dessus (slice.top.thickness),
    ralentissement des couches courtes (slice.min-layer-time), profil de filament étalonné
    (print.calibration)."""
    flags, info = [], {}
    if not cfg:
        return flags, info
    try:
        lh = float(_first(cfg.get("layer_height", 0)) or 0)
        top = max(int(_first(cfg.get("top_shell_layers", 0)) or 0) * lh,
                  float(_first(cfg.get("top_shell_thickness", 0)) or 0))
    except (TypeError, ValueError):
        top = None
    info["top_mm"] = round(top, 2) if top is not None else None
    if top is not None and top < policy["top_min_mm"]:
        flags.append({"rule": "slice.top.thickness", "severity": "attention", "object": "plateau",
                      "measured": f"dessus de {top:.2f} mm", "fix": f"au moins {policy['top_min_mm']} mm "
                      "(plus de couches du dessus, ou plus de remplissage)"})
    cool = str(_first(cfg.get("slow_down_for_layer_cooling", "1")))
    lt = _first(cfg.get("slow_down_layer_time", ""))
    info["min_layer_time_s"] = lt
    if cool in ("0", "false") or str(lt) in ("0", ""):
        flags.append({"rule": "slice.min-layer-time", "severity": "attention", "object": "plateau",
                      "measured": f"ralentissement {'désactivé' if cool in ('0', 'false') else 'à 0 s'}",
                      "fix": "activer le ralentissement des couches courtes, ou imprimer plusieurs exemplaires"})
    fil = str(_first(cfg.get("filament_settings_id", "")))
    info.update({"filament": fil, "flow_ratio": _first(cfg.get("filament_flow_ratio")),
                 "pressure_advance": _first(cfg.get("pressure_advance")) if
                 str(_first(cfg.get("enable_pressure_advance", "0"))) == "1" else None})
    marks = policy.get("calibrated_marks") or []
    if marks and not any(k.lower() in fil.lower() for k in marks):
        flags.append({"rule": "print.calibration", "severity": "attention", "object": "plateau",
                      "measured": f"filament « {fil} » sans marque d'étalonnage",
                      "fix": "étalonner (débit, température, rétraction) ou choisir le profil étalonné"})
    return flags, info


# ------------------------------------------------------------------------------------- G-code
def gcode_usage(g: str) -> dict:
    """Longueur de filament (mm) par type de trajet et masse (g), en extrusion relative (M83)."""
    dia = float((re.search(r"filament_diameter: ([\d.]+)", g) or [None, 1.75])[1])
    dens = float((re.search(r"filament_density: ([\d.]+)", g) or [None, 1.27])[1])
    feat, by = "Custom", {}
    rel = False
    for line in g.splitlines():
        if line.startswith("; FEATURE: "):
            feat = line[11:].strip()
            continue
        if line.startswith("M83"):
            rel = True
        elif line.startswith("M82"):
            rel = False
        if line[:3] in ("G0 ", "G1 ", "G2 ", "G3 ") and " E" in line:
            m = re.search(r" E(-?[\d.]+)", line.split(";")[0])
            if m and rel:
                by[feat] = by.get(feat, 0.0) + float(m.group(1))
    g_per_mm = math.pi * (dia / 2) ** 2 * dens / 1000
    grams = {k: round(v * g_per_mm, 2) for k, v in by.items()}
    waste = {}
    for k, v in grams.items():
        if k in WASTE:
            waste[WASTE[k]] = round(waste.get(WASTE[k], 0) + v, 2)
    return {"by_feature_g": grams, "waste_g": waste, "total_g": round(sum(grams.values()), 2)}


def first_layer_moves(g: str, feature: str) -> np.ndarray:
    """Points XY des trajets d'un type sur la première couche."""
    pts, feat, layer, x, y = [], None, 0, None, None
    for line in g.splitlines():
        if line.startswith("; CHANGE_LAYER"):
            layer += 1
            if layer > 1:
                break
        elif line.startswith("; FEATURE: "):
            feat = line[11:].strip()
        elif line[:3] in ("G0 ", "G1 "):
            mx, my = re.search(r" X(-?[\d.]+)", line), re.search(r" Y(-?[\d.]+)", line)
            x = float(mx.group(1)) if mx else x
            y = float(my.group(1)) if my else y
            if feat == feature and " E" in line and x is not None and y is not None:
                pts.append((x, y))
    return np.array(pts).reshape(-1, 2)


# ------------------------------------------------------------------------------------ mesures
def base_section(V, F, eps: float = 0.1):
    """Polygones de la section à `eps` au-dessus du bas de la pièce (shapely)."""
    import trimesh

    m = trimesh.Trimesh(V, F, process=True)
    z0 = m.bounds[0, 2]
    sec = m.section(plane_origin=[0, 0, z0 + eps], plane_normal=[0, 0, 1])
    if sec is None:
        return None
    planar, T = sec.to_2D()
    polys = planar.polygons_full
    from shapely.affinity import affine_transform
    from shapely.ops import unary_union

    poly = unary_union(polys)
    a = T  # repère 2D → 3D
    return affine_transform(poly, [a[0, 0], a[0, 1], a[1, 0], a[1, 1], a[0, 3], a[1, 3]])


def narrow_gaps(poly, gap: float, min_area: float = 0.2) -> list[dict]:
    """Fentes plus étroites que `gap` : ce que la fermeture (dilatation puis érosion de gap/2)
    ajoute à l'intérieur de l'enveloppe de la pièce."""
    if poly is None or poly.is_empty:
        return []
    closed = poly.buffer(gap / 2, join_style=2).buffer(-gap / 2, join_style=2)
    added = closed.difference(poly)
    geoms = getattr(added, "geoms", [added])
    out = []
    for g in geoms:
        if g.area >= min_area:
            c = g.centroid
            out.append({"area_mm2": round(g.area, 2), "at_xy": [round(c.x, 1), round(c.y, 1)],
                        "length_mm": round(g.length / 2, 1)})
    return sorted(out, key=lambda d: -d["area_mm2"])


def object_metrics(V, F, poly, axis: str = "y") -> dict:
    h = float(V[:, 2].max() - V[:, 2].min())
    contact = float(poly.area) if poly is not None else 0.0
    if poly is not None and not poly.is_empty:
        from shapely.geometry import box as sbox  # noqa: F401

        mrr = poly.minimum_rotated_rectangle
        xs, ys = mrr.exterior.coords.xy
        e = sorted({round(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])), 2) for i in range(4)})
        long_side, short_side = max(e), min(e)
        b = poly.bounds
        along = (b[3] - b[1]) if axis == "y" else (b[2] - b[0])
    else:
        long_side = short_side = along = 0.0
    from shapely.geometry import MultiPoint

    fr = MultiPoint([tuple(q) for q in np.unique(np.round(V[:, :2], 2), axis=0)]).minimum_rotated_rectangle
    fx, fy = fr.exterior.coords.xy
    fe = [math.dist((fx[i], fy[i]), (fx[i + 1], fy[i + 1])) for i in range(4)]
    return {"height_mm": round(h, 1), "contact_mm2": round(contact, 1),
            "footprint_long_mm": round(max(fe), 1), "footprint_short_mm": round(min(fe), 1),
            "base_long_mm": round(long_side, 1), "base_short_mm": round(short_side, 1),
            "base_along_moving_axis_mm": round(along, 1),
            "slender": round(h / math.sqrt(contact), 2) if contact > 0 else None,
            "slender_moving_axis": round(h / along, 2) if along > 0 else None}


def has_brim_near(brim_pts: np.ndarray, poly, radius: float) -> bool:
    if poly is None or len(brim_pts) == 0:
        return False
    from shapely.geometry import MultiPoint

    zone = poly.buffer(radius)
    pts = MultiPoint([tuple(p) for p in brim_pts])
    return zone.intersects(pts)


# ------------------------------------------------------------------------------------- plateau
def check_plate(path: Path, policy: dict, roles: dict, material: str = "PETG") -> dict:
    d = read_3mf(path)
    g = d["gcode"]
    use = gcode_usage(g) if g else {"by_feature_g": {}, "waste_g": {}, "total_g": 0}
    brim = first_layer_moves(g, "Brim") if g else np.zeros((0, 2))
    pred = [float(v) for v in re.findall(r'key="prediction" value="([^"]+)"', d["slice_info"])]
    objs, flags = [], []
    bed = policy["bed_mm"]
    foot = 0.0
    for o in d["objects"]:
        poly = base_section(o["V"], o["F"])
        met = object_metrics(o["V"], o["F"], poly, policy["bed_axis_moving"])
        foot += poly.convex_hull.area if poly is not None else 0
        name = Path(o["name"]).stem
        role = roles.get(name, {})
        f = []
        tall = (met["slender"] or 0) > policy["slender_ratio"] or \
            (met["slender_moving_axis"] or 0) > policy["slender_y_ratio"]
        brim_ok = has_brim_near(brim, poly, policy["brim_search_mm"])
        if tall:
            f.append({"rule": "plate.bedslinger.tall", "severity": "attention" if brim_ok else "échec",
                      "measured": f"hauteur / base {met['slender']}, / base en Y {met['slender_moving_axis']}",
                      "fix": "bordure 5–10 mm" if not brim_ok else "bordure présente"})
        if material.upper().startswith("PETG") and met["base_long_mm"] > policy["long_wall_mm"] and not brim_ok:
            f.append({"rule": "plate.petg.long-walls", "severity": "attention",
                      "measured": f"base de {met['base_long_mm']} mm sans bordure",
                      "fix": "bordure ou oreilles aux coins"})
        gaps = narrow_gaps(poly, policy["fuse_gap_mm"])
        if gaps:
            f.append({"rule": "plate.first-layer.gap", "severity": "attention",
                      "measured": f"{len(gaps)} fente(s) < {policy['fuse_gap_mm']} mm au plateau",
                      "where": gaps[:5],
                      "fix": "élargir la fente au plateau, ou chanfrein, ou la décoller du plateau"})
        b = poly.bounds if poly is not None else (0, 0, 0, 0)
        objs.append({"name": name, **role, **met, "brim": brim_ok,
                     "bbox_xy": [round(x, 1) for x in b], "flags": f})
        flags += [{**x, "object": name} for x in f]
    sflags, sinfo = settings_checks(d.get("settings") or {}, policy)
    flags += sflags
    waste = sum(use["waste_g"].values())
    diag = diagonal_room(objs, _usable(policy), policy.get("part_gap_mm", 6.0))
    return {"diagonal": diag, "settings": sinfo,"file": path.name, "time_h": round(sum(pred) / 3600, 2), "grams": use["total_g"],
            "waste_g": use["waste_g"], "waste_pct": round(100 * waste / use["total_g"], 1) if use["total_g"] else 0,
            "fill_pct": round(100 * foot / (bed[0] * bed[1]), 1), "objects": objs, "flags": flags,
            "by_feature_g": use["by_feature_g"]}


def _usable(policy: dict) -> list[float]:
    return [b - 2 * policy.get("edge_mm", 1.0) for b in policy["bed_mm"]]


def diagonal_room(objs: list[dict], bed, gap: float) -> dict | None:
    """Pièces plus longues que le plateau, rangées en bandes parallèles à la diagonale
    (pack_diagonal) : le plateau tient-il, et une pièce de plus de la même taille ?"""
    import pack_diagonal as pd

    lo = [o.get("footprint_long_mm", o["base_long_mm"]) for o in objs]
    sh = [o.get("footprint_short_mm", o["base_short_mm"]) for o in objs]
    if not objs or max(lo) <= min(bed):
        return None
    side = min(bed)
    parts = [{"id": str(k), "L": L, "W": W} for k, (L, W) in enumerate(zip(lo, sh))]
    try:
        pl = pd.pack(parts, side, gap)
    except ValueError:
        return {"fits": False, "one_more_fits": False}
    k = max(range(len(parts)), key=lambda i: lo[i])
    more = pd.fits_all(pl, [dict(parts[k], id="+")], side, gap) is not None if len(pl) == 1 else False
    return {"fits": len(pl) == 1, "one_more_fits": more}


def repack_estimate(plates: list[dict], bed, gap: float) -> list[dict]:
    """Par réglage (variante) : nombre de plateaux actuel et nombre minimal trouvé en rangeant
    en diagonale les pièces longues et en versant les plateaux « droits » dans les coins."""
    import pack_diagonal as pd

    side, out = min(bed), []
    for v in sorted({p.get("variant") or "" for p in plates}):
        same = [p for p in plates if (p.get("variant") or "") == v      # éprouvettes : à part
                and not any(o.get("lot") == "eprouvettes" for o in p["objects"])]
        diag = [p for p in same if p.get("diagonal")]
        if not diag:
            continue

        def parts(ps):
            return [{"id": f"{p['file']}:{k}", "L": o.get("footprint_long_mm", o["base_long_mm"]),
                     "W": o.get("footprint_short_mm", o["base_short_mm"])}
                    for p in ps for k, o in enumerate(p["objects"])]
        try:
            packed = pd.pack(parts(diag), side, gap)
        except ValueError:
            continue
        kept = 0
        for p in sorted([p for p in same if p not in diag], key=lambda p: len(p["objects"])):
            t = pd.fits_all(packed, parts([p]), side, gap)
            if t is None:
                kept += 1
            else:
                packed = t
        out.append({"variant": v, "plates_now": len(same), "plates_min": len(packed) + kept})
    return out


# ------------------------------------------------------------------------------------ ensemble
def plan(plates: list[dict]) -> dict:
    """Deux enchaînements : tout d'un coup, ou éprouvettes → premier exemplaire → série.
    Matière exposée = ce qui part avant que les ajustements soient validés."""
    def kinds(p):
        return {o.get("kind") for o in p["objects"] if o.get("role") in ("fit", "load")}

    tests = [p for p in plates if any(o.get("lot") == "eprouvettes" for o in p["objects"])]
    rest = [p for p in plates if p not in tests]
    first, seen = [], set()
    for p in sorted(rest, key=lambda p: p["grams"]):
        k = kinds(p) - seen
        if k:
            first.append(p)
            seen |= k
    serie = [p for p in rest if p not in first]
    g = lambda ps: round(sum(p["grams"] for p in ps), 1)  # noqa: E731
    h = lambda ps: round(sum(p["time_h"] for p in ps), 1)  # noqa: E731
    at_risk_all = g([p for p in rest if kinds(p)])
    return {
        "tout_d_un_coup": {"plates": len(rest), "time_h": h(rest), "grams": g(rest),
                           "grams_before_validation": at_risk_all},
        "par_etapes": {
            "phases": [
                {"name": "éprouvettes", "plates": [p["file"] for p in tests], "time_h": h(tests), "grams": g(tests)},
                {"name": "premier exemplaire", "plates": [p["file"] for p in first], "time_h": h(first),
                 "grams": g(first)},
                {"name": "série", "plates": [p["file"] for p in serie], "time_h": h(serie), "grams": g(serie)},
            ],
            "grams_before_validation": g(tests),
        },
        "merge": merge_candidates(rest),
    }


def merge_candidates(plates: list[dict], max_fill: float = 70.0) -> list[dict]:
    """Paires de plateaux de mêmes réglages dont les pièces tiendraient ensemble (remplissage
    cumulé ≤ max_fill %, aucune pièce posée en diagonale)."""
    out = []
    ok = [p for p in plates if all(o["base_long_mm"] <= 256 for o in p["objects"])]
    for i, a in enumerate(ok):
        for b in ok[i + 1:]:
            if a.get("variant") == b.get("variant") and a["fill_pct"] + b["fill_pct"] <= max_fill:
                purge = a["waste_g"].get("purge", 0)
                out.append({"plates": [a["file"], b["file"]], "fill_pct": round(a["fill_pct"] + b["fill_pct"], 1),
                            "saves_g": purge})
    return sorted(out, key=lambda x: x["fill_pct"])


# ------------------------------------------------------------------------------------- sortie
def report(plates: list[dict], pl: dict, policy: dict) -> str:
    L = ["# Contrôle des plateaux", "",
         f"Seuils (politique d'atelier, {policy['provenance']}) : hauteur/base > {policy['slender_ratio']}, "
         f"hauteur/base en Y > {policy['slender_y_ratio']}, base PETG > {policy['long_wall_mm']} mm, "
         f"fente au plateau < {policy['fuse_gap_mm']} mm.", "",
         "## Plateaux", "",
         "| Fichier | Durée | Matière | Pertes | Remplissage | Alertes |", "|---|---|---|---|---|---|"]
    for p in plates:
        w = ", ".join(f"{k} {v} g" for k, v in p["waste_g"].items()) or "—"
        L.append(f"| {p['file']} | {p['time_h']} h | {p['grams']} g | {w} ({p['waste_pct']} %) | "
                 f"{p['fill_pct']} % | {len(p['flags'])} |")
    L += ["", "## Alertes par pièce", "", "| Plateau | Pièce | Règle | Gravité | Mesure | Correction |",
          "|---|---|---|---|---|---|"]
    for p in plates:
        for f in p["flags"]:
            L.append(f"| {p['file']} | {f['object']} | `{f['rule']}` | {f['severity']} | {f['measured']} | {f['fix']} |")
    tc, pe = pl["tout_d_un_coup"], pl["par_etapes"]
    L += ["", "## Enchaînement", "",
          "| Stratégie | Plateaux | Durée | Matière | Matière imprimée avant validation des ajustements |",
          "|---|---|---|---|---|",
          f"| Tout d'un coup | {tc['plates']} | {tc['time_h']} h | {tc['grams']} g | {tc['grams_before_validation']} g |"]
    for ph in pe["phases"]:
        L.append(f"| Par étapes — {ph['name']} | {len(ph['plates'])} | {ph['time_h']} h | {ph['grams']} g | |")
    L.append(f"| Par étapes (total exposé) | | | | {pe['grams_before_validation']} g |")
    diag = [p for p in plates if p.get("diagonal")]
    if diag:
        L += ["", "## Plateaux en diagonale", "",
              "Pièces plus longues que le plateau, en bandes parallèles à la diagonale : une bande à la "
              "distance b de la diagonale accepte une longueur S·√2 − 2b (les courtes vont dans les coins).",
              "", "| Plateau | Pièces | Tient | Une pièce de plus ? |", "|---|---|---|---|"]
        for p in diag:
            d = p["diagonal"]
            L.append(f"| {p['file']} | {len(p['objects'])} | {'oui' if d['fits'] else 'NON'} | "
                     f"{'oui' if d['one_more_fits'] else 'non (plein)'} |")
    if pl.get("repack"):
        L += ["", "## Nombre de plateaux par réglage", "", "| Réglage | Plateaux | Minimum trouvé |", "|---|---|---|"]
        for r in pl["repack"]:
            L.append(f"| {r['variant']} | {r['plates_now']} | {r['plates_min']} |")
    if pl["merge"]:
        L += ["", "## Plateaux à fusionner", "", "| Plateaux | Remplissage cumulé | Purge économisée |", "|---|---|---|"]
        for m in pl["merge"][:10]:
            L.append(f"| {' + '.join(m['plates'])} | {m['fill_pct']} % | {m['saves_g']} g |")
    return "\n".join(L) + "\n"


def load_policy(atelier: str | None) -> dict:
    pol = dict(DEFAULT_POLICY)
    if atelier:
        import yaml

        a = yaml.safe_load(Path(atelier).read_text(encoding="utf-8")) or {}
        pol.update(a.get("plate_policy") or {})
    return pol


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--roles", type=Path)
    ap.add_argument("--variants", type=Path, help="JSON {fichier: variante de réglages}")
    ap.add_argument("--atelier")
    ap.add_argument("--material", default="PETG")
    a = ap.parse_args(argv)
    pol = load_policy(a.atelier)
    roles = json.loads(a.roles.read_text(encoding="utf-8")) if a.roles else {}
    variants = json.loads(a.variants.read_text(encoding="utf-8")) if a.variants else {}
    plates = []
    for f in a.files:
        p = check_plate(f, pol, roles, a.material)
        p["variant"] = variants.get(f.name)
        plates.append(p)
        print(f"{f.name}: {p['time_h']} h, {p['grams']} g, pertes {p['waste_g']}, {len(p['flags'])} alerte(s)",
              flush=True)
    pl = plan(plates)
    pl["repack"] = repack_estimate(plates, _usable(pol), pol.get("part_gap_mm", 6.0))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "check_plates.json").write_text(json.dumps({"policy": pol, "plates": plates, "plan": pl},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
    (a.out / "check_plates.md").write_text(report(plates, pl, pol), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
