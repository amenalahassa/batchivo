"""Préflight — simulation physique d'un assemblage imprimé (MuJoCo + éléments finis scikit-fem).

Sous-commandes (toutes lisent un `sim.yaml`, voir <skill>/templates/sim.yaml) :

  build <sim.yaml>   STEP → corps rigides (solides en contact fusionnés), pivots détectés
                     (axe et alésage coaxiaux avec un jeu), masses, décomposition convexe (CoACD),
                     modèle MJCF. Écrit <out>/model.xml, <out>/bodies.json.
  run <sim.yaml>     Scénarios (plier, porter, balancer, lâcher) : forces dans chaque pivot et
                     à la prise, charges qui tombent, amplitude de pliage. Écrit <out>/results.json.
  render <sim.yaml>  Comme run, et enregistre chaque scénario en vidéo : <out>/videos/<scénario>.mp4
                     (1280×720, 30 i/s, la caméra suit la pièce tenue) et <scénario>.json
                     (résultats + repères : pics, lâcher, charge perdue, pliage max) pour la revue.
  fusion-script <sim.yaml>
                     Écrit <out>/fusion_sweep.py : balayage du paramètre de mouvement dans Fusion
                     (MCP), interférences entre corps à chaque pas = butées et collisions que les
                     corps rigides de MuJoCo ne voient pas. Relancé après exécution, il résume
                     <out>/fusion_sweep.json dans fusion_sweep_summary.json.
  fea <sim.yaml>    Pièces critiques (sim.yaml: fea[]) : contrainte de von Mises sous la force
                     maximale trouvée par `run`, comparée à la résistance Z (str.fea.isotropic)
                     avec facteur d'anisotropie (str.anisotropy.hook). Écrit <out>/fea.json.

run, render et fea refusent de tourner tant que sim.yaml → check.validated n'est pas vrai : on ne
simule qu'une conception dont la revue check a été tranchée par l'opérateur.

Indication, pas certification : corps rigides, contacts régularisés, FEA linéaire isotrope.
Lancer avec : uv run --python 3.12 --with mujoco --with coacd --with gmsh --with scikit-fem
              --with trimesh --with scipy --with pyyaml --with "build123d>=0.13,<0.14"
              --with "imageio[ffmpeg]" python sim.py …
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
import yaml


def load_cfg(path):
    p = Path(path).resolve()
    cfg = yaml.safe_load(p.read_text(encoding="utf-8"))
    cfg["_dir"] = p.parent
    cfg["_out"] = (p.parent / cfg.get("out", "out")).resolve()
    cfg["_out"].mkdir(parents=True, exist_ok=True)
    resolve_geometry(cfg)
    return cfg


def resolve_geometry(cfg):
    """Remplace "geometry:<objet>" (pos_mm d'une charge, point_mm d'une masse) par le centre de
    l'objet dans geometry.json, écrit par l'export de la CAO.

    Une position tapée à la main ne suit pas une révision (étage d'écouteurs remonté de 17 mm,
    masse restée en bas) ; une référence, si.
    """
    refs = [(p, "pos_mm") for p in cfg.get("payloads") or []]
    refs += [(m, "point_mm") for m in cfg.get("attached_masses") or []]
    if not any(isinstance(d.get(k), str) for d, k in refs):
        return
    gpath = cfg["_dir"] / cfg.get("geometry", "geometry.json")
    if not gpath.exists():
        raise SystemExit(f"{gpath.name} absent : relancer l'export de la CAO, ou écrire les positions")
    objs = json.loads(gpath.read_text(encoding="utf-8"))["objects"]
    for d, k in refs:
        v = d.get(k)
        if isinstance(v, str) and v.startswith("geometry:"):
            name = v.split(":", 1)[1]
            if name not in objs:
                raise SystemExit(f"{v} : objet inconnu de {gpath.name} ({', '.join(objs)})")
            d[k] = list(objs[name]["center_mm"])


def val(x):
    """Une valeur de sim.yaml est soit un nombre, soit {value, provenance, source}."""
    return x["value"] if isinstance(x, dict) else x


# ============================================================ build
def _bb_near(a, b, tol):
    """Boîtes englobantes à moins de `tol` mm (BoundBox.overlaps rate des boîtes qui se touchent)."""
    A, B = a.bounding_box(), b.bounding_box()
    return (A.min.X - tol <= B.max.X and B.min.X - tol <= A.max.X and A.min.Y - tol <= B.max.Y
            and B.min.Y - tol <= A.max.Y and A.min.Z - tol <= B.max.Z and B.min.Z - tol <= A.max.Z)


def _axes(solid):
    """Axes des faces de révolution (cylindre, cône) d'un solide : [(point, direction, rayon)]."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder

    out = []
    for f in solid.faces():
        s = BRepAdaptor_Surface(f.wrapped)
        t = s.GetType()
        if t == GeomAbs_Cylinder:
            ax, r = s.Cylinder().Axis(), s.Cylinder().Radius()
        elif t == GeomAbs_Cone:
            ax, r = s.Cone().Axis(), s.Cone().RefRadius()
        else:
            continue
        p, d = ax.Location(), ax.Direction()
        out.append((np.array([p.X(), p.Y(), p.Z()]), np.array([d.X(), d.Y(), d.Z()]), r))
    return out


def _coaxial(a, b, tol_mm=0.05):
    for pa, da, _ in a:
        for pb, db, _ in b:
            if abs(abs(da @ db) - 1) > 1e-4:
                continue
            w = pb - pa
            if np.linalg.norm(w - (w @ da) * da) < tol_mm:
                return pa, da
    return None


def unlabeled_volumes(labels, volumes_cm3):
    """Volumes (cm³, 2 décimales) qu'aucune étiquette de sim.yaml ne nomme."""
    return sorted({f"{v:.2f}" for v in volumes_cm3} - set(labels))


def pivot_span(lo, hi):
    """Étendue (le long de l'axe) des deux points d'ancrage d'une liaison pivot.

    Pièces emboîtées (axe à travers une chape) : le recouvrement des deux pièces. Pièces empilées
    (deux maillons l'un sur l'autre, jeu axial au genou) : pas de recouvrement, ou à peine (l'ergot
    d'un clip qui dépasse de 0,5 mm), l'axe traverse les
    deux, donc on prend toute leur épaisseur. Deux ancrages trop proches font une rotule, qui laisse
    le mécanisme se tordre hors de son plan.
    """
    t0, t1 = max(lo), min(hi)
    if t1 - t0 < 2.0:  # moins de 2 mm de recouvrement (ergot d'un clip qui dépasse) : empilés
        t0, t1 = min(lo), max(hi)
    return t0, t1


def _dedup_pivots(pivots):
    """Une liaison = une paire de corps + une droite d'axe. Les solides coaxiaux d'un même nœud
    (bague, axe, bras) donnent plusieurs pivots identiques : on n'en garde qu'un, sinon la force se
    partage entre des contraintes redondantes et le pic par liaison est sous-estimé."""
    seen, uniq = set(), []
    # le plus long recouvrement d'abord : c'est lui qui reprend le moment (axe dans sa bague, pas le bout d'un os)
    for pv in sorted(pivots, key=lambda q: -np.linalg.norm(np.subtract(q["p1"], q["p0"]))):
        a = np.array(pv["axis"], float)
        a /= np.linalg.norm(a)
        p0 = np.array(pv["p0"], float)
        foot = p0 - (p0 @ a) * a  # point de la droite le plus proche de l'origine
        key = (min(pv["body_a"], pv["body_b"]), max(pv["body_a"], pv["body_b"]),
               tuple(np.round(foot, 0)), tuple(np.round(np.abs(a), 2)))
        if key not in seen:
            seen.add(key)
            uniq.append(pv)
    return uniq


def cmd_mjcf(cfg):
    """Réécrit model.xml depuis bodies.json (après avoir réglé prise, charges, maintiens)."""
    path = cfg["_out"] / "bodies.json"
    info = json.loads(path.read_text(encoding="utf-8"))
    info["pivots"] = _dedup_pivots(info.get("pivots_raw", info["pivots"]))
    path.write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
    write_mjcf(cfg, info["bodies"], info["pivots"])
    print(json.dumps([(k, p["a"], p["b"], p["body_a"], p["body_b"]) for k, p in enumerate(info["pivots"])],
                     ensure_ascii=False))
    return 0


def cmd_build(cfg):
    import coacd
    import trimesh
    from build123d import export_stl, import_step

    out = cfg["_out"]
    (out / "meshes").mkdir(exist_ok=True)
    src = (cfg["_dir"] / cfg["source"]).resolve()
    sol = import_step(src).solids()
    labels = cfg.get("labels", {})  # volume cm³ arrondi → nom lisible
    lab = [labels.get(f"{s.volume / 1000:.2f}", f"solide{i}") for i, s in enumerate(sol)]
    unlabeled = unlabeled_volumes(labels, [s.volume / 1000 for s in sol])
    if unlabeled and not cfg.get("allow_unlabeled"):
        # étiquettes par volume : une révision qui change une pièce la rend anonyme, et les règles
        # qui la nomment (detach, labels de la vidéo) ne s'appliquent plus sans prévenir
        raise SystemExit(f"volumes sans étiquette (révision ?) : {unlabeled} ; mettre `labels` à jour "
                         f"(ou allow_unlabeled: true)")
    ignore = set(cfg.get("ignore", []))  # indices de solides laissés hors simulation (pièce non montée)
    fuse_d = val(cfg.get("fuse_distance_mm", 0.01))
    pivot_max = val(cfg.get("pivot_gap_max_mm", 1.0))
    detach = set(cfg.get("detach", []))  # libellés à ne fusionner avec rien (pièce posée)
    attach = {tuple(sorted(p)) for p in cfg.get("attach_only", [])}  # paires autorisées pour eux

    parent = list(range(len(sol)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    near = []
    for i, j in itertools.combinations(range(len(sol)), 2):
        if i in ignore or j in ignore:
            continue
        if not _bb_near(sol[i], sol[j], pivot_max):
            continue
        d = sol[i].distance_to(sol[j])
        if d < fuse_d:
            if (lab[i] in detach or lab[j] in detach) and tuple(sorted((i, j))) not in attach:
                continue
            parent[find(i)] = find(j)
        elif d <= pivot_max:
            near.append((i, j, d))

    groups = {}
    for i in range(len(sol)):
        if i not in ignore:
            groups.setdefault(find(i), []).append(i)
    order = sorted(groups.values(), key=lambda g: -sum(sol[i].volume for i in g))
    body_of = {i: b for b, g in enumerate(order) for i in g}

    axes = {}
    pivots = []
    for i, j, d in near:
        bi, bj = body_of[i], body_of[j]
        if bi == bj:
            continue
        axes.setdefault(i, _axes(sol[i]))
        axes.setdefault(j, _axes(sol[j]))
        hit = _coaxial(axes[i], axes[j])
        if hit is None:
            continue
        p, dvec = hit
        # deux points d'ancrage aux extrémités du recouvrement le long de l'axe → liaison pivot
        lo, hi = [], []
        for k in (i, j):
            bb = sol[k].bounding_box()
            corners = np.array([[x, y, z] for x in (bb.min.X, bb.max.X) for y in (bb.min.Y, bb.max.Y)
                                for z in (bb.min.Z, bb.max.Z)])
            t = (corners - p) @ dvec
            lo.append(t.min())
            hi.append(t.max())
        t0, t1 = pivot_span(lo, hi)
        if t1 - t0 < 2.0:
            print(f"ATTENTION : pivot {lab[i]}–{lab[j]} ancré sur {t1 - t0:.2f} mm seulement : "
                  f"il se comporte comme une rotule ; vérifier dans la vidéo qu'il reste dans son plan")
        pivots.append({"a": lab[i], "b": lab[j], "body_a": bi, "body_b": bj, "gap_mm": round(d, 3),
                       "p0": (p + t0 * dvec).round(3).tolist(), "p1": (p + t1 * dvec).round(3).tolist(),
                       "axis": dvec.round(4).tolist()})
    pivots_raw = pivots
    pivots = _dedup_pivots(pivots)

    rho = val(cfg["density_g_cm3"]) * val(cfg.get("mass_factor", 1.0))  # g/cm³
    bodies = []
    for b, g in enumerate(order):
        shape = sol[g[0]]
        for k in g[1:]:
            shape = shape.fuse(sol[k])
        stl = out / "meshes" / f"body{b:02d}.stl"
        export_stl(shape, str(stl), tolerance=0.02, angular_tolerance=0.2)
        m = trimesh.load(stl, force="mesh")
        vol_cm3 = shape.volume / 1000
        com = np.array([shape.center().X, shape.center().Y, shape.center().Z])
        mesh = coacd.Mesh(m.vertices, m.faces)
        b_thr, b_max = coacd_settings(cfg, [lab[k] for k in g])
        parts = coacd.run_coacd(mesh, threshold=b_thr, max_convex_hull=b_max)
        hulls = []
        for h, (v, f) in enumerate(parts):
            hp = out / "meshes" / f"body{b:02d}_h{h:02d}.stl"
            trimesh.Trimesh(v, f).export(hp)
            hulls.append(hp.name)
        # inertie à partir du maillage fermé, à la masse visée
        mm = m.copy()
        if not mm.is_watertight:
            mm = mm.convex_hull
        mm.density = 1.0  # moment_inertia en mm⁵ par unité de densité, autour du centre de masse
        I = mm.moment_inertia / max(mm.volume, 1e-9) * (vol_cm3 * rho / 1000) * 1e-6  # kg·m²
        names = sorted({lab[k] for k in g})
        bodies.append({"id": b, "solids": g, "members": [lab[k] for k in g], "names": names,
                       "mass_g": round(vol_cm3 * rho, 2), "com_mm": com.round(2).tolist(),
                       "inertia_kgm2": np.asarray(I).round(12).tolist(), "hulls": hulls,
                       "bbox_mm": [[round(shape.bounding_box().min.X, 2), round(shape.bounding_box().min.Y, 2),
                                    round(shape.bounding_box().min.Z, 2)],
                                   [round(shape.bounding_box().max.X, 2), round(shape.bounding_box().max.Y, 2),
                                    round(shape.bounding_box().max.Z, 2)]],
                       "stl": stl.name})
    (out / "bodies.json").write_text(json.dumps({"bodies": bodies, "pivots": pivots, "pivots_raw": pivots_raw}, indent=1,
                                                ensure_ascii=False), encoding="utf-8")
    write_mjcf(cfg, bodies, pivots)
    print(json.dumps({"bodies": [(b["id"], b["mass_g"], b["names"]) for b in bodies],
                      "pivots": [(p["a"], p["b"], p["body_a"], p["body_b"], p["gap_mm"]) for p in pivots]},
                     ensure_ascii=False))
    return 0


def _bid(ref, bodies):
    """Corps visé : indice de corps, ou {solid: n} = le corps qui contient le solide CAO n (stable entre variantes)."""
    if isinstance(ref, dict) and "solid" in ref:
        return next(b["id"] for b in bodies if ref["solid"] in b.get("solids", []))
    return int(ref)


# une couleur par corps imprimé, pour suivre les pièces dans les vidéos
PALETTE = [".72 .72 .75 1", ".35 .55 .85 1", ".9 .55 .25 1", ".45 .75 .45 1", ".8 .4 .55 1",
           ".6 .5 .85 1", ".85 .75 .3 1", ".35 .75 .75 1", ".75 .45 .35 1", ".5 .6 .4 1"]


def _check_gate(cfg):
    """Pas de simulation tant que la revue `check` n'est pas validée par l'opérateur.

    sim.yaml : check: {review_id, validated: true, validated_on, by}. L'agent ne coche `validated`
    qu'après avoir lu dans Batchivo (get_preflight_review_feedback) que l'opérateur a tranché les
    constats bloquants et hauts, ou que l'opérateur le lui a dit."""
    chk = cfg.get("check") or {}
    if chk.get("validated") is not True:
        raise SystemExit("simulate : l'étape check n'est pas validée (sim.yaml → check.validated). "
                         "Faire valider la revue check dans Batchivo avant de lancer run, render, fea ou fusion-script.")


def _with_masses(b, extras):
    """Masse (kg), centre (m) et inertie (kg·m², au centre) d'un corps auquel on ajoute des masses ponctuelles."""
    mb = b["mass_g"] / 1000
    cb = np.array(b["com_mm"]) / 1000
    pts = [(val(e["mass_kg"]), np.array(e["point_mm"]) / 1000) for e in extras]
    M = mb + sum(m for m, _ in pts)
    c = (mb * cb + sum(m * p for m, p in pts)) / M
    E = np.eye(3)

    def shift(m, r):
        return m * (r @ r * E - np.outer(r, r))

    I = np.array(b["inertia_kgm2"], float) + shift(mb, cb - c)
    for m, p in pts:
        I = I + shift(m, p - c)
    return M, c, I


def _payload_xml(p):
    s = [v / 1000 for v in p["size_mm"]]
    pos = " ".join(f"{v / 1000:.5f}" for v in p["pos_mm"])
    if p["shape"] == "cylinder":
        geom = f'<geom type="cylinder" size="{s[0] / 2:.5f} {s[1] / 2:.5f}" mass="{val(p["mass_kg"])}" ' \
               f'rgba=".3 .5 .9 .6" friction="{val(p.get("friction", 0.3))}"/>'
    else:
        geom = f'<geom type="box" size="{s[0] / 2:.5f} {s[1] / 2:.5f} {s[2] / 2:.5f}" ' \
               f'mass="{val(p["mass_kg"])}" rgba=".9 .6 .2 .6" friction="{val(p.get("friction", 0.3))}"/>'
    # inertiafromgeom="false" : la masse du geom est ignorée, il faut une inertie explicite
    m = val(p["mass_kg"])
    if p["shape"] == "cylinder":
        r, h = s[0] / 2, s[1]
        diag = (m * (3 * r * r + h * h) / 12, m * (3 * r * r + h * h) / 12, m * r * r / 2)
    else:
        a, b, c = s[:3]
        diag = (m * (b * b + c * c) / 12, m * (a * a + c * c) / 12, m * (a * a + b * b) / 12)
    inertial = f'<inertial pos="0 0 0" mass="{m}" diaginertia="{" ".join(f"{v:.4e}" for v in diag)}"/>'
    return f'<body name="pl_{p["name"]}" pos="{pos}"><freejoint/>{inertial}{geom}</body>'


def pivot_constraint_attrs(cfg):
    """Raideur des deux ancrages d'un pivot (contraintes `connect`), réglée par `pivot_stiffness`.

    - "soft" (défaut) : solref 0,002. Pour lire des forces : les bras forment des boucles fermées
      (contraintes redondantes) ; raidis, ils se tirent les uns contre les autres et les forces
      lues deviennent fausses (700 N au lieu de ~50 sur le porteur).
    - "stiff" : pour un mécanisme libre dont on veut le mouvement (`plier`). Ancrages à 4–8 mm :
      avec la souplesse par défaut, 0,5 mm d'écart incline un maillon de plusieurs degrés et le
      mécanisme s'affaisse hors de son plan. solref ≥ 2,5 pas de temps (stabilité).
    """
    if cfg.get("pivot_stiffness", "soft") != "stiff":
        return 'solref="0.002 1"'
    dt = val(cfg.get("timestep_s", 2e-4))
    tc = max(val(cfg.get("pivot_solref_s", 0.0005)), 2.5 * dt)
    return f'solref="{tc:g} 1" solimp="0.99 0.999 0.0001"'


def excluded_pairs(cfg, frame, pivots):
    """Paires de corps du cadre dont on ignore les contacts."""
    if not cfg.get("self_collision"):
        return list(itertools.combinations(sorted(frame), 2))
    linked = {tuple(sorted((p["body_a"], p["body_b"]))) for p in pivots}
    return sorted(pr for pr in linked if pr[0] in frame and pr[1] in frame)


def world_bbox_mm(m, d, skip_prefixes=("pl_", "hand", "hold")):
    """Boîte englobante (mm) des maillages du cadre dans la pose courante : l'encombrement."""
    import mujoco

    pts = []
    for g in range(m.ngeom):
        if m.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH:
            continue
        body = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[g]) or ""
        if body.startswith(skip_prefixes):
            continue
        mid = m.geom_dataid[g]
        v = m.mesh_vert[m.mesh_vertadr[mid]:m.mesh_vertadr[mid] + m.mesh_vertnum[mid]]
        pts.append(v @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g])
    if not pts:
        return None
    allp = np.vstack(pts) * 1000
    lo, hi = allp.min(axis=0), allp.max(axis=0)
    return {"size": (hi - lo).round(1).tolist(), "min": lo.round(1).tolist(), "max": hi.round(1).tolist()}


def write_mjcf(cfg, bodies, pivots):
    out = cfg["_out"]
    mu = val(cfg.get("friction", 0.3))
    frame = set(range(len(bodies))) - {_bid(r, bodies) for r in cfg.get("loose_bodies", [])}
    assets, world, excl, eqs = [], [], [], []
    extras = cfg.get("attached_masses", [])  # charge portée par un corps : [{name, body, point_mm, mass_kg}]
    for b in bodies:
        for h in b["hulls"]:
            assets.append(f'<mesh name="{h[:-4]}" file="meshes/{h}" scale=".001 .001 .001"/>')
        M, c, I = _with_masses(b, [e for e in extras if _bid(e["body"], bodies) == b["id"]])
        com = " ".join(f"{v:.5f}" for v in c)
        full = " ".join(f"{v:.4e}" for v in (max(I[0, 0], 1e-10), max(I[1, 1], 1e-10), max(I[2, 2], 1e-10),
                                             I[0, 1], I[0, 2], I[1, 2]))
        rgba = PALETTE[b["id"] % len(PALETTE)]
        geoms = "".join(f'<geom type="mesh" mesh="{h[:-4]}" mass="0" friction="{mu}" '
                        f'rgba="{rgba}"/>' for h in b["hulls"])
        world.append(f'<body name="b{b["id"]}"><freejoint/>'
                     f'<inertial pos="{com}" mass="{M:.5f}" fullinertia="{full}"/>'
                     f'{geoms}</body>')
    for p in cfg.get("payloads", []):
        world.append(_payload_xml(p))
    # le mécanisme ne se cogne pas lui-même (enveloppes convexes trop grossières pour un jeu de 0,3 mm),
    # sauf `self_collision` (pliage) : seules les paires reliées par un pivot s'ignorent, les autres
    # se touchent, et le pliage s'arrête quand les pièces se rencontrent au lieu de se traverser
    for a, b in excluded_pairs(cfg, frame, pivots):
        excl.append(f'<exclude body1="b{a}" body2="b{b}"/>')
    for k, pv in enumerate(pivots):
        for n, pt in (("0", pv["p0"]), ("1", pv["p1"])):
            anchor = " ".join(f"{v / 1000:.5f}" for v in pt)
            eqs.append(f'<connect name="pv{k}_{n}" body1="b{pv["body_a"]}" body2="b{pv["body_b"]}" '
                       f'anchor="{anchor}" {pivot_constraint_attrs(cfg)}/>')
    g = cfg.get("grip") or {"body": 0, "point_mm": bodies[0]["com_mm"]}
    gp = " ".join(f"{v / 1000:.5f}" for v in g["point_mm"])
    world.append(f'<body name="hand" mocap="true" pos="{gp}"><geom type="sphere" size=".008" '
                 f'contype="0" conaffinity="0" rgba="1 0 0 .5"/></body>')
    eqs.append(f'<weld name="grip" body1="hand" body2="b{_bid(g["body"], bodies)}" solref="0.002 1"/>')
    for k, h in enumerate(cfg.get("holds", [])):
        hp = " ".join(f"{v / 1000:.5f}" for v in h["point_mm"])
        world.append(f'<body name="hold{k}" mocap="true" pos="{hp}"/>')
        eqs.append(f'<weld name="hold{k}" body1="hold{k}" body2="b{_bid(h["body"], bodies)}" active="false" solref="0.002 1"/>')
    dt = val(cfg.get("timestep_s", 2e-4))
    xml = f"""<mujoco model="{cfg.get('name', 'piece')}">
  <compiler meshdir="." inertiafromgeom="false" boundmass="1e-5" boundinertia="1e-10"/>
  <option timestep="{dt}" integrator="implicitfast" cone="elliptic" gravity="0 0 -9.81"/>
  <size memory="200M"/>
  <visual><global offwidth="1280" offheight="720"/><quality shadowsize="2048"/>
    <headlight ambient=".45 .45 .45" diffuse=".55 .55 .55" specular=".1 .1 .1"/></visual>
  <default><geom condim="4" solref="0.004 1" solimp="0.95 0.99 0.0005"/></default>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1=".86 .9 .95" rgb2=".58 .63 .72" width="256" height="256"/>
    <texture name="grid" type="2d" builtin="checker" rgb1=".85 .85 .85" rgb2=".74 .74 .74" width="256" height="256"/>
    <material name="grid" texture="grid" texrepeat="40 40" reflectance=".05"/>
    {''.join(assets)}</asset>
  <worldbody>
    <light pos="0.3 -0.4 1.5" dir="-0.2 0.3 -1" directional="true" diffuse=".6 .6 .6" castshadow="true"/>
    <geom name="floor" type="plane" size="2 2 .01" material="grid" pos="0 0 {val(cfg.get('floor_z_mm', -1000)) / 1000}" friction="{mu}"/>
    {''.join(world)}
  </worldbody>
  <contact>{''.join(excl)}</contact>
  <equality>{''.join(eqs)}</equality>
</mujoco>"""
    (out / "model.xml").write_text(xml, encoding="utf-8")


# ============================================================ run
def _eq_forces(m, d):
    """Force (N) transmise par chaque contrainte d'égalité, en norme, indexée par son nom."""
    import mujoco

    f = {}
    for r in range(d.nefc):
        if d.efc_type[r] != mujoco.mjtConstraint.mjCNSTR_EQUALITY:
            continue
        name = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_EQUALITY, d.efc_id[r])
        f.setdefault(name, []).append(d.efc_force[r])
    return {k: float(np.linalg.norm(v[:3])) for k, v in f.items()}


def _payload_state(m, d, cfg, start, ref):
    """Déplacement de chaque charge par rapport au corps tenu (`ref` = (id, position de départ)) :
    en chute, tout tombe ensemble, seul compte ce qui sort du porteur."""
    import mujoco

    res = {}
    rid, r0 = ref
    moved = d.xipos[rid] * 1000 - r0
    for p in [q for q in cfg.get("payloads", []) if q["name"] in start]:
        bid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, f"pl_{p['name']}")
        pos = d.xpos[bid] * 1000
        res[p["name"]] = {"drift_mm": round(float(np.linalg.norm(pos - start[p["name"]] - moved)), 1),
                          "z_mm": round(float(pos[2]), 1)}
    return res


def cmd_render(cfg):
    """Rejoue chaque scénario et l'enregistre en vidéo (mp4) avec sa chronologie d'événements."""
    return cmd_run(cfg, video=True)


def _frame_writer(path, fps):
    import imageio.v2 as imageio

    return imageio.get_writer(str(path), fps=fps, codec="libx264", quality=7, macro_block_size=8)


def _events(peak_named, grip_peak, released_t, lost_t, fold_t):
    """Repères de la vidéo : pics, lâcher, charge perdue, pliage maximal."""
    ev = []
    if grip_peak[0] > 0:
        ev.append({"t": grip_peak[1], "kind": "peak", "label": "pic à la prise", "pivot": None,
                   "value_n": round(grip_peak[0], 2)})
    for label, (val_n, t) in peak_named[:3]:
        ev.append({"t": t, "kind": "peak", "label": f"pic {label}", "pivot": label.split(" ")[0],
                   "value_n": val_n})
    if released_t is not None:
        ev.append({"t": released_t, "kind": "release", "label": "la main lâche", "pivot": None,
                   "value_n": None})
    for pl, t in lost_t.items():
        ev.append({"t": t, "kind": "lost", "label": f"{pl} sort du porteur", "pivot": None,
                   "value_n": None})
    if fold_t is not None:
        ev.append({"t": fold_t[0], "kind": "fold", "label": f"écart avant-arrière max ({fold_t[1]} mm)",
                   "pivot": None, "value_n": None})
    return sorted(ev, key=lambda e: e["t"])


def _utf8_stdout():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # console Windows cp1252 : « ↔ » des noms de pivots


def push_scale(tt, push):
    """Part de la poussée appliquée à tt (s après la mise en place) : 0 avant `start_s`, puis
    montée linéaire sur `ramp_s`. Le geste d'une main se décompose : plier les genoux d'abord
    (poussée sans délai), refermer ensuite (poussée retardée et progressive) ; tout d'un coup, la
    poussée sur la face fait flamber un genou du mauvais côté."""
    start, ramp = val(push.get("start_s", 0.0)), val(push.get("ramp_s", 0.0))
    if tt < start:
        return 0.0
    return 1.0 if ramp <= 0 else min(1.0, (tt - start) / ramp)


def cmd_run(cfg, video=False):
    import mujoco

    _check_gate(cfg)
    _utf8_stdout()
    out = cfg["_out"]
    m = mujoco.MjModel.from_xml_path(str(out / "model.xml"))
    info = json.loads((out / "bodies.json").read_text(encoding="utf-8"))
    pivots, bodies = info["pivots"], info["bodies"]
    lost_mm = val(cfg.get("payload_lost_mm", 30))
    # contrôle : en `porter`, la force à la prise doit valoir le poids total (hors pièces ignorées)
    mass = float(m.body_mass[1:].sum())
    results_check = {"total_mass_kg": round(mass, 4), "weight_n": round(mass * 9.81, 2)}
    # contrôle : une charge qui démarre coincée dans les enveloppes convexes précharge tout le cadre
    d0 = mujoco.MjData(m)
    mujoco.mj_forward(m, d0)
    jam = []
    for c in d0.contact[:d0.ncon]:
        n1 = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[c.geom1])
        n2 = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, m.geom_bodyid[c.geom2])
        if c.dist < -0.05e-3:
            jam.append((n1, n2, round(c.dist * 1000, 2)))
    results_check["initial_penetration_mm"] = sorted(set(jam))[:10]
    if jam:
        print("ATTENTION : charges en interpénétration au départ (précharge fausse). Vérifier sur le "
              "maillage exact : si la charge n'y touche pas, ce sont les enveloppes convexes (poche) ; "
              "affiner ce corps avec `coacd_bodies`. Sinon réduire ou déplacer la charge :",
              sorted(set(jam))[:10])
    print("masse totale", json.dumps(results_check, ensure_ascii=False))
    results = {"check": results_check, "scenarios": {}, "pivots": [(k, p["a"], p["b"], p["body_a"], p["body_b"])
                                           for k, p in enumerate(pivots)]}
    sc_cfg = cfg["scenarios"]
    for name in sc_cfg:
        sc = sc_cfg[name]
        d = mujoco.MjData(m)
        payloads = cfg.get("payloads", [])
        if sc.get("without_payloads"):  # on plie à vide : les charges sont posées loin du porteur
            for k, p in enumerate(payloads):
                jid = m.body_jntadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, f"pl_{p['name']}")]
                d.qpos[m.jnt_qposadr[jid]:m.jnt_qposadr[jid] + 3] = [5 + k, 5, 0]
            payloads = []
        mujoco.mj_forward(m, d)
        start = {p["name"]: np.array(p["pos_mm"], float) for p in payloads}
        gb = _bid((cfg.get("grip") or {"body": 0})["body"], bodies) + 1
        ref = (gb, d.xipos[gb] * 1000)
        hand0 = d.mocap_pos[0].copy()
        settle = val(sc.get("settle_s", 0.5))
        dur = val(sc.get("duration_s", 2.0))
        peak, peak_t = {}, {}
        n = int((settle + dur) / m.opt.timestep)
        released, fold_track = False, []
        released_t, lost_t, fold_times = None, {}, []
        writer = renderer = None
        if video:
            vdir = out / "videos"
            vdir.mkdir(exist_ok=True)
            vcfg = cfg.get("video", {})
            fps = int(vcfg.get("fps", 30))
            renderer = mujoco.Renderer(m, height=int(vcfg.get("height", 720)), width=int(vcfg.get("width", 1280)))
            cam = mujoco.MjvCamera()
            span = np.ptp(np.array([b["bbox_mm"] for b in bodies]).reshape(-1, 3), axis=0).max() / 1000
            cam.distance = float(vcfg.get("distance_factor", 2.6)) * span
            cam.azimuth, cam.elevation = float(vcfg.get("azimuth", 135)), float(vcfg.get("elevation", -22))
            writer = _frame_writer(vdir / f"{name}.mp4", fps)
            frame_every = max(1, int(round(1 / (fps * m.opt.timestep))))
        # distance avant-arrière suivie dans tous les scénarios : un cadre qui se referme en marchant
        meas = sc.get("measure") or cfg.get("fold_measure")
        for i in range(n):
            t = i * m.opt.timestep
            tt = t - settle
            if name.startswith("balancer") and tt > 0:
                A, f = val(sc["amplitude_mm"]) / 1000, val(sc["frequency_hz"])
                d.mocap_pos[0] = hand0 + np.array(sc.get("axis", [0, 1, 0])) * A * math.sin(2 * math.pi * f * tt)
            if name.startswith("lacher") and tt > 0 and not released:
                d.eq_active[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_EQUALITY, "grip")] = 0
                released = True
            if name.startswith("plier"):
                for k in range(len(cfg.get("holds", []))):
                    d.eq_active[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_EQUALITY, f"hold{k}")] = 1
                d.eq_active[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_EQUALITY, "grip")] = 0
                d.xfrc_applied[:] = 0
                if tt > 0:
                    for push in sc["push"]:
                        d.xfrc_applied[_bid(push["body"], bodies) + 1, :3] = (
                            np.array(push["dir"]) * val(push["force_n"]) * push_scale(tt, push))
            mujoco.mj_step(m, d)
            if released and released_t is None:
                released_t = round(t, 3)
            if writer is not None and i % frame_every == 0:
                cam.lookat[:] = d.xipos[gb]  # la caméra suit la pièce tenue (utile pour la chute)
                renderer.update_scene(d, camera=cam)
                writer.append_data(renderer.render())
                if start and tt > 0:
                    for pl, st in _payload_state(m, d, cfg, start, ref).items():
                        if st["drift_mm"] > lost_mm and pl not in lost_t:
                            lost_t[pl] = round(t, 3)
            if not np.all(np.isfinite(d.qpos)):
                results["scenarios"][name] = {"error": f"instabilité numérique à t = {t:.3f} s"}
                break
            if tt <= 0 and not name.startswith("lacher"):
                continue
            for k, v in _eq_forces(m, d).items():
                if v > peak.get(k, 0):
                    peak[k], peak_t[k] = v, round(t, 4)
            if meas and i % 50 == 0:
                fold_times.append(round(t, 3))
                fold_track.append(round(float(np.linalg.norm(
                    (d.xipos[_bid(meas[0], bodies) + 1] - d.xipos[_bid(meas[1], bodies) + 1]) * 1000)), 2))
        else:
            pv = {}
            for k, p in enumerate(pivots):
                f = peak.get(f"pv{k}_0", 0) + peak.get(f"pv{k}_1", 0)
                pv[f"pv{k} {p['a']}↔{p['b']} (b{p['body_a']}–b{p['body_b']})"] = round(f, 2)
            top = sorted(pv.items(), key=lambda kv: -kv[1])
            entry = {"grip_peak_n": round(peak.get("grip", 0), 2), "pivot_peak_n": dict(top),
                     "payloads": _payload_state(m, d, cfg, start, ref)}
            for pl, st in entry["payloads"].items():
                st["lost"] = st["drift_mm"] > lost_mm
            if name.startswith("plier"):
                entry["bbox_end_mm"] = world_bbox_mm(m, d)  # encombrement replié (rangement)
            if fold_track:
                entry["fold_distance_mm"] = {"start": fold_track[0], "end": fold_track[-1],
                                             "change": round(fold_track[-1] - fold_track[0], 2),
                                             "max_change": round(max(abs(v - fold_track[0]) for v in fold_track), 2)}
            results["scenarios"][name] = entry
            if writer is not None:
                named = []
                for k, p in enumerate(pivots):
                    f = peak.get(f"pv{k}_0", 0) + peak.get(f"pv{k}_1", 0)
                    tk = max(peak_t.get(f"pv{k}_0", 0), peak_t.get(f"pv{k}_1", 0))
                    named.append((f"pv{k} {p['a']}↔{p['b']}", (round(f, 2), tk)))
                named.sort(key=lambda kv: -kv[1][0])
                fold_t = None
                if fold_track:
                    j = max(range(len(fold_track)), key=lambda q: abs(fold_track[q] - fold_track[0]))
                    fold_t = (fold_times[j], round(abs(fold_track[j] - fold_track[0]), 2))
                timeline = {"scenario": name, "variant": cfg.get("variant", cfg.get("name")),
                            "duration_s": round(settle + dur, 3), "fps": fps,
                            "camera": {"azimuth": cam.azimuth, "elevation": cam.elevation,
                                       "follows": f"b{gb - 1}"},
                            "results": entry,
                            "events": _events(named, (peak.get("grip", 0), peak_t.get("grip", 0)),
                                              released_t, lost_t, fold_t)}
                (out / "videos" / f"{name}.json").write_text(
                    json.dumps(timeline, indent=1, ensure_ascii=False), encoding="utf-8")
        if writer is not None:
            writer.close()
            renderer.close()
        print(name, json.dumps({k: v for k, v in results["scenarios"][name].items() if k != "pivot_peak_n"},
                               ensure_ascii=False),
              "pivot max", list(results["scenarios"][name].get("pivot_peak_n", {}).items())[:3])
    (out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


# ============================================================ fea
def coacd_settings(cfg, members):
    """Seuil et nombre d'enveloppes CoACD d'un corps : réglage global, affiné par `coacd_bodies`.

    Une poche (gobelet de gourde) mal découpée se remplit d'enveloppes convexes qui pénètrent la
    charge posée dedans ; on affine alors ce corps seul, plutôt que tous (build plus long).
    Le réglage le plus fin parmi les membres du corps l'emporte.
    """
    thr = val(cfg.get("coacd_threshold", 0.04))
    mx = int(val(cfg.get("coacd_max_hulls", 24)))
    for name, o in (cfg.get("coacd_bodies") or {}).items():
        if name in members:
            thr = min(thr, val(o.get("threshold", thr)))
            mx = max(mx, int(val(o.get("max_hulls", mx))))
    return thr, mx


def fea_solid(sol, job):
    """Le solide d'un job FEA : volume (cm³, à 0,02 près) et, s'il y en a plusieurs, centre
    (`near_mm`, à 10 mm). Message clair si une révision a changé le volume."""
    for x in sol:
        c = np.array([x.center().X, x.center().Y, x.center().Z])
        if abs(x.volume / 1000 - job["volume_cm3"]) < 0.02 and (
                not job.get("near_mm") or np.linalg.norm(c - job["near_mm"]) < 10):
            return x
    vols = sorted({round(x.volume / 1000, 2) for x in sol})
    raise SystemExit(f"FEA {job['name']} : aucun solide de {job['volume_cm3']} cm³"
                     f"{' près de ' + str(job['near_mm']) if job.get('near_mm') else ''} "
                     f"(révision ?) ; volumes du STEP : {vols}")


def cmd_fea(cfg):
    import gmsh
    import skfem
    from build123d import Box, Location, export_step, import_step
    from skfem.models.elasticity import lame_parameters, linear_elasticity

    _check_gate(cfg)
    out = cfg["_out"]
    sol = import_step((cfg["_dir"] / cfg["source"]).resolve()).solids()
    res = json.loads((out / "results.json").read_text(encoding="utf-8")) if (out / "results.json").exists() else {}
    report = []
    for job in cfg.get("fea", []):
        s = fea_solid(sol, job)
        if job.get("crop_box_mm"):  # ne mailler que la zone utile (un crochet dans un grand module)
            lo, hi = np.array(job["crop_box_mm"][0], float), np.array(job["crop_box_mm"][1], float)
            s = s & Box(*(hi - lo)).moved(Location(tuple((lo + hi) / 2)))
            s = max(s.solids(), key=lambda q: q.volume) if hasattr(s, "solids") and s.solids() else s
        stp = out / f"fea_{job['name']}.step"
        export_step(s, str(stp))
        gmsh.initialize()
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.occ.importShapes(str(stp))
        gmsh.model.occ.synchronize()
        h = val(job.get("mesh_mm", 0.6))
        gmsh.option.setNumber("Mesh.MeshSizeMax", h)
        gmsh.option.setNumber("Mesh.MeshSizeMin", h / 3)
        gmsh.model.mesh.generate(3)
        _, coords, _ = gmsh.model.mesh.getNodes()
        X = coords.reshape(-1, 3)
        et, _, en = gmsh.model.mesh.getElements(3)
        tets = en[list(et).index(4)].reshape(-1, 4).astype(int) - 1
        gmsh.finalize()
        used = np.unique(tets)
        remap = -np.ones(len(X), int)
        remap[used] = np.arange(len(used))
        mesh = skfem.MeshTet(X[used].T, remap[tets].T)
        E, nu = val(job["E_mpa"]), val(job.get("nu", 0.35))
        ib = skfem.Basis(mesh, skfem.ElementVector(skfem.ElementTetP1()))
        K = linear_elasticity(*lame_parameters(E, nu)).assemble(ib)

        def sel(box):
            lo, hi = np.array(box[0]), np.array(box[1])
            return np.all((mesh.p.T >= lo) & (mesh.p.T <= hi), axis=1)

        fixed_nodes = np.where(sel(job["fixed_box_mm"]))[0]
        load_nodes = np.where(sel(job["load_box_mm"]))[0]
        if not len(fixed_nodes) or not len(load_nodes):
            raise SystemExit(f"{job['name']} : zone encastrée ({len(fixed_nodes)} nœuds) ou chargée "
                             f"({len(load_nodes)} nœuds) vide, revoir les boîtes")
        # force : valeur fixée, ou pic d'un pivot trouvé par `run` (pire scénario) × coefficient
        if "force_from_pivot" in job:
            key = job["force_from_pivot"]
            best = 0
            only = job.get("from_scenarios")  # ex. [porter, balancer_avant] : écarter l'impact, trop dépendant du contact
            for scn, sc in res.get("scenarios", {}).items():
                if only and scn not in only:
                    continue
                for k, v in sc.get("pivot_peak_n", {}).items():
                    if k.startswith(key + " ") and v > best:
                        best = v
            F = best / 2  # deux ancrages par pivot ; chaque bout porte la moitié
            src_f = f"pic de {key} ({', '.join(only) if only else 'tous scénarios'}) / 2 ancrages = {F:.2f} N"
        else:
            F, src_f = val(job["force_n"]), "sim.yaml"
        F *= val(job.get("load_factor", 1.0))
        f = np.zeros(ib.N)
        dirv = np.array(job["direction"], float)
        dirv /= np.linalg.norm(dirv)
        for c in range(3):
            f[ib.nodal_dofs[c, load_nodes]] = F * dirv[c] / max(len(load_nodes), 1)
        D = ib.nodal_dofs[:, fixed_nodes].flatten()
        u = skfem.solve(*skfem.condense(K, f, D=D))
        # contrainte de von Mises par élément (P1 → déformation constante par tétraèdre)
        lam, mu = lame_parameters(E, nu)
        P = mesh.p
        T = mesh.t
        U = u[ib.nodal_dofs]
        xs = P[:, T].transpose(2, 1, 0)  # (élément, nœud, xyz)
        A = np.concatenate([np.ones((T.shape[1], 4, 1)), xs], axis=2)
        G = np.linalg.inv(A)[:, 1:, :]  # gradients des fonctions de forme (élément, xyz, nœud)
        Ue = U[:, T].transpose(2, 0, 1)  # (élément, composante, nœud)
        grad = Ue @ G.transpose(0, 2, 1)
        eps = 0.5 * (grad + grad.transpose(0, 2, 1))
        tr = np.trace(eps, axis1=1, axis2=2)
        sig = lam * tr[:, None, None] * np.eye(3) + 2 * mu * eps
        dev = sig - (np.trace(sig, axis1=1, axis2=2) / 3)[:, None, None] * np.eye(3)
        vm = np.sqrt(1.5 * np.sum(dev * dev, axis=(1, 2)))
        cent = P[:, T].mean(axis=1).T
        top = np.argsort(vm)[-max(1, len(vm) // 200):]  # 0,5 % des éléments : on écarte la singularité
        s_max = float(np.median(vm[top]))
        strength = val(job["strength_z_mpa"]) * val(job.get("anisotropy_factor", 1.0))
        report.append({"name": job["name"], "elements": int(T.shape[1]), "force_n": round(F, 2),
                       "force_source": src_f, "nodes_fixed_loaded": [int(len(fixed_nodes)), int(len(load_nodes))], "load_factor": val(job.get("load_factor", 1.0)),
                       "von_mises_mpa_p995": round(s_max, 2), "where_mm": cent[top].mean(axis=0).round(1).tolist(),
                       "allowable_mpa": round(strength, 2), "margin": round(strength / max(s_max, 1e-9), 2),
                       "max_disp_mm": round(float(np.abs(U).max()), 4),
                       "warning": "FEA linéaire isotrope sur solide plein : surestime la pièce imprimée "
                                  "(str.fea.isotropic). Essai destructif obligatoire."})
        print(json.dumps(report[-1], ensure_ascii=False))
    (out / "fea.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


# ============================================================ fusion
def fusion_sweep_script(cfg):
    """Texte du script Fusion de balayage cinématique (fusion_sweep_template.py rempli).

    sim.yaml : fusion: {parameter, unit, values, min_interference_mm3}. Le script est passé tel
    quel au MCP Fusion (featureType script) ; il remet le paramètre à sa valeur d'origine."""
    f = cfg.get("fusion") or {}
    if not f.get("parameter") or not f.get("values"):
        raise SystemExit("sim.yaml → fusion.parameter et fusion.values sont requis")
    tpl = (Path(__file__).parent / "fusion_sweep_template.py").read_text(encoding="utf-8")
    out = (cfg["_out"] / "fusion_sweep.json").resolve()
    return (tpl.replace("@@PARAM@@", str(f["parameter"]))
            .replace("@@VALUES@@", json.dumps([float(v) for v in f["values"]]))
            .replace("@@UNIT@@", str(f.get("unit", "deg")))
            .replace("@@OUT@@", str(out))
            .replace("@@MIN_MM3@@", repr(float(val(f.get("min_interference_mm3", 1.0))))))


def summarize_sweep(data, use_value=None):
    """Lecture du balayage : interférences de la pose d'usage, et pour chaque paire, la première
    valeur du paramètre où elle apparaît (= butée ou collision sur la course)."""
    steps = data["steps"]
    base = set()
    if use_value is not None:
        for st in steps:
            if st["value"] == use_value:
                base = {(h["a"], h["b"]) for h in st["interferences"]}
    first = {}
    for st in steps:
        for h in st["interferences"]:
            key = (h["a"], h["b"])
            if key in base:
                continue
            if key not in first or h["volume_mm3"] > first[key]["max_volume_mm3"]:
                prev = first.get(key, {})
                first[key] = {"a": h["a"], "b": h["b"], "first_value": prev.get("first_value", st["value"]),
                              "max_volume_mm3": h["volume_mm3"]}
    clear = [st["value"] for st in steps if not [h for h in st["interferences"]
                                                  if (h["a"], h["b"]) not in base]]
    return {"parameter": data["parameter"], "in_use_pose": sorted(base),
            "collisions": sorted(first.values(), key=lambda c: c["first_value"]),
            "free_values": clear}


def cmd_fusion_script(cfg):
    _check_gate(cfg)
    _utf8_stdout()
    path = cfg["_out"] / "fusion_sweep.py"
    path.write_text(fusion_sweep_script(cfg), encoding="utf-8")
    print(f"script Fusion écrit : {path} (à passer au MCP Fusion, featureType script)")
    res = cfg["_out"] / "fusion_sweep.json"
    if res.exists():
        summary = summarize_sweep(json.loads(res.read_text(encoding="utf-8")),
                                  (cfg.get("fusion") or {}).get("use_value"))
        (cfg["_out"] / "fusion_sweep_summary.json").write_text(
            json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sim.py")
    ap.add_argument("cmd", choices=["build", "mjcf", "run", "render", "fea", "fusion-script"])
    ap.add_argument("config")
    a = ap.parse_args(argv)
    _utf8_stdout()
    cfg = load_cfg(a.config)
    return {"build": cmd_build, "mjcf": cmd_mjcf, "run": cmd_run, "render": cmd_render,
            "fea": cmd_fea, "fusion-script": cmd_fusion_script}[a.cmd](cfg)


if __name__ == "__main__":
    sys.exit(main())
