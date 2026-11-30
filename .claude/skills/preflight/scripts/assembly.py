"""/preflight simulate — test d'agencement : chaque pièce peut-elle être mise en place, puis enlevée ?

Un produit imprimé en plusieurs pièces se monte à la main, dans un ordre. Ce test rejoue ce
montage sur les maillages des pièces, sans physique :

1. Directions libres. Pour chaque pièce posée dans l'assemblage, on la pousse tout droit selon
   ±X, ±Y et ±Z, contre toutes les autres. Une pièce qui ne peut sortir dans aucune direction et
   qui n'a pas de geste déclaré est **piégée** : on ne pourra ni la poser ni l'enlever.
2. Gestes déclarés. Pour chaque étape de `sequence` (assembly.yaml), le geste de retrait (une
   suite de translations et de rotations, depuis la position montée) est rejoué pas à pas :
   - contre les pièces posées **avant** elle : c'est le montage (le geste à l'envers) ;
   - si la pièce est `removable`, contre le produit monté tel qu'il est au moment de l'enlever :
     on démonte dans l'ordre inverse, donc les pièces amovibles posées après elle (le contenu
     d'une poche, par exemple) sont déjà sorties ; les pièces fixes restent toutes.
   Le premier contact arrête le geste et donne la pièce touchée, le pas et la position.
3. Pour une pièce `removable`, le geste ne doit pas demander de retourner le produit
   (`no_flip: true`, par défaut) : une rotation de plus de `flip_deg` (90°) est signalée.

La quincaillerie non imprimée (têtes de vis, écrous) se déclare dans `hardware` : des cylindres
ou des boîtes fixes, toujours présents. Une pièce souple qui passe en pliant (clip, languette) se
déclare par `flex: [codes]` dans son étape : ses contacts avec ces pièces sont comptés à part
(« passe en pliant : flexion à vérifier »), pas comme un blocage. Avec `flex_max_mm` (un cran de
0,3 mm, par exemple), seul un contact de moins de cette profondeur compte comme une flexion. Un
crochet qui heurte vraiment la même pièce reste un blocage. La profondeur se mesure avec des points
semés sur les deux surfaces, par leur distance signée dans l'autre pièce (`penetration_mm`) : la
profondeur de FCL surestime (0,5 mm pour 0,2), et une seconde érosion déforme les arêtes
chanfreinées.

`--video <dossier>` filme chaque étape amovible (montage, pause, retrait) avec MuJoCo : la pièce
qui bouge en orange, les pièces déjà posées en gris (voir `assembly_video.py`).

Un contact se juge sur la pièce mobile érodée de `erode_mm` (0,1 mm par défaut) : deux faces
posées l'une sur l'autre (jeu nul) ne comptent pas comme une collision, une vraie interpénétration
si.

Entrée : assembly.yaml
```
parts_dir: exports            # un STL par pièce, nommé par son code (PE-P01.stl), ou
step: porteur-escalade.step   # + codes: codes.yaml (solides du STEP → codes)
erode_mm: 0.1
step_mm: 0.5
step_deg: 1.0
free_travel_mm: 40
hardware:
  - {name: tête de vis, cylinder: {d: 5.5, h: 3, center: [81.2, 81.2, 23.8], axis: [0, 0, 1]}}
sequence:
  - {name: bâti, parts: [PE-P01, PE-P02, ...]}           # posé, vissé : pas de geste
  - name: plateau du sac
    parts: [PE-P11]
    removable: true
    gesture: "glisser de 12 mm vers la gauche, puis soulever"   # pour l'opérateur
    path: [{translate: [-12.2, 0, 0]}, {translate: [0, 0, 30]}]
  - name: module gourde
    parts: [PE-P14]
    removable: true
    path: [{rotate: {axis: [1, 0, 0], point: [0, 90, 150], deg: -20}}, {translate: [0, 40, 0]}]
```
Sortie : <out>/assembly.json et <out>/assembly.md (constats en clair, kb/review-writing.md).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import trimesh
import yaml

AXES = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0),
        "+Z": (0, 0, 1), "-Z": (0, 0, -1)}


# --- Maillages ------------------------------------------------------------------------------------
def load_parts(cfg: dict, base: Path) -> dict[str, trimesh.Trimesh]:
    if cfg.get("parts_dir"):
        # un dossier, ou une liste (pièces imprimées + objets portés, exportés à part)
        dirs = cfg["parts_dir"] if isinstance(cfg["parts_dir"], list) else [cfg["parts_dir"]]
        return {p.stem: trimesh.load_mesh(p) for d in dirs
                for p in sorted((base / d).resolve().glob("*.stl"))}
    from build123d import export_stl, import_step  # import tardif : seulement pour un STEP

    codes = yaml.safe_load((base / cfg["codes"]).read_text(encoding="utf-8"))
    by_solid = {i: pc["code"] for pc in codes["pieces"] for i in pc["solids"]}
    out = {}
    tmp = base / ".assembly_tmp"
    tmp.mkdir(exist_ok=True)
    for i, s in enumerate(import_step(str(base / cfg["step"])).solids()):
        f = tmp / f"{i}.stl"
        export_stl(s, str(f), tolerance=0.05)
        out[by_solid.get(i, f"solide-{i}")] = trimesh.load_mesh(f)
    return out


def hardware_meshes(cfg: dict) -> dict[str, trimesh.Trimesh]:
    out = {}
    for k, h in enumerate(cfg.get("hardware", [])):
        if "cylinder" in h:
            c = h["cylinder"]
            m = trimesh.creation.cylinder(radius=c["d"] / 2, height=c["h"], sections=32)
            ax = np.asarray(c.get("axis", [0, 0, 1]), float)
            m.apply_transform(trimesh.geometry.align_vectors([0, 0, 1], ax))
            m.apply_translation(c["center"])
        else:
            b = h["box"]
            m = trimesh.creation.box(extents=b["size"])
            m.apply_translation(b["center"])
        out[f"HW{k + 1:02d} {h.get('name', 'quincaillerie')}"] = m
    return out


def erode(mesh: trimesh.Trimesh, d: float) -> trimesh.Trimesh:
    """Recule chaque sommet de d le long de sa normale : la pièce mobile maigrit de d."""
    m = mesh.copy()
    m.vertices = m.vertices - d * m.vertex_normals
    return m


# --- Gestes ---------------------------------------------------------------------------------------
def _rot(axis, point, deg):
    return trimesh.transformations.rotation_matrix(math.radians(deg), np.asarray(axis, float),
                                                   np.asarray(point, float))


def path_poses(path: list[dict], step_mm: float, step_deg: float):
    """Poses successives (matrices 4×4) le long d'un geste, depuis la position montée."""
    T = np.eye(4)
    poses = [(T.copy(), "départ")]
    for k, mv in enumerate(path):
        if "translate" in mv:
            v = np.asarray(mv["translate"], float)
            n = max(1, math.ceil(np.linalg.norm(v) / step_mm))
            for i in range(1, n + 1):
                D = np.eye(4)
                D[:3, 3] = v * i / n
                poses.append((D @ T, f"mouvement {k + 1} ({i}/{n})"))
            D = np.eye(4)
            D[:3, 3] = v
            T = D @ T
        elif "rotate" in mv:
            r = mv["rotate"]
            # le point de rotation suit la pièce : il est donné en position montée
            pt = (T @ np.r_[np.asarray(r["point"], float), 1])[:3]
            n = max(1, math.ceil(abs(r["deg"]) / step_deg))
            for i in range(1, n + 1):
                poses.append((_rot(r["axis"], pt, r["deg"] * i / n) @ T, f"mouvement {k + 1} ({i}/{n})"))
            T = _rot(r["axis"], pt, r["deg"]) @ T
        else:
            raise SystemExit(f"assembly : mouvement inconnu {mv}")
    return poses


def total_rotation_deg(path: list[dict]) -> float:
    return sum(abs(mv["rotate"]["deg"]) for mv in path if "rotate" in mv)


# --- Collisions -----------------------------------------------------------------------------------
def manager(meshes: dict[str, trimesh.Trimesh], names) -> trimesh.collision.CollisionManager | None:
    names = list(names)
    if not names:
        return None
    m = trimesh.collision.CollisionManager()
    for n in names:
        m.add_object(n, meshes[n])
    return m


_SAMPLES: dict = {}


def _samples(mesh: trimesh.Trimesh, n: int) -> np.ndarray:
    # semés une fois par pièce (le geste rejoue la même pièce à chaque pas) ; la clé inclut la forme :
    # un id() peut être réutilisé par une autre pièce une fois la première libérée
    key = (id(mesh), len(mesh.vertices), tuple(np.round(mesh.bounds, 4).ravel()), n)
    if key not in _SAMPLES:
        pts, _ = trimesh.sample.sample_surface_even(mesh, n, seed=0)
        _SAMPLES[key] = np.vstack([pts, mesh.vertices])
    return _SAMPLES[key]


def penetration_mm(moving: trimesh.Trimesh, T: np.ndarray, other: trimesh.Trimesh,
                   n: int = 4000) -> float:
    """Profondeur (mm) dont `moving`, placée par T, entre dans `other` : le plus grand
    enfoncement d'un point de l'une dans l'autre, dans les deux sens."""
    a = trimesh.transform_points(_samples(moving, n), T)
    lo, hi = a.min(axis=0) - 1, a.max(axis=0) + 1
    b = _samples(other, n * 4)
    b = b[np.all((b >= lo) & (b <= hi), axis=1)]
    moved = moving.copy()
    moved.apply_transform(T)
    return float(max(0.0, _depth_into(other, a), _depth_into(moved, b)))


def _depth_into(mesh: trimesh.Trimesh, pts: np.ndarray) -> float:
    """Plus grand enfoncement de `pts` dans `mesh`. Maillage étanche : intérieur par rayons
    (`contains`), puis distance à la surface ; sinon distance signée, dont le signe se trompe près
    des arêtes vives (0,8 mm trouvés au bord d'un rebord chanfreiné qui ne touchait pas)."""
    if not len(pts):
        return 0.0
    if mesh.is_watertight:
        inside = pts[mesh.contains(pts)]
        if not len(inside):
            return 0.0
        _, dist, _ = trimesh.proximity.closest_point(mesh, inside)
        return float(dist.max())
    return float(trimesh.proximity.signed_distance(mesh, pts).max())


def sweep(moving: trimesh.Trimesh, obstacles, poses, flex=(), flexed=None, flex_max=None,
          flex_meshes=None):
    """Premier contact le long des poses : None si le geste passe, sinon (pose, pièces touchées).
    Les contacts avec une pièce de `flex` ne bloquent pas : ils s'ajoutent à `flexed`. Avec
    `flex_max` (mm), un contact flex plus profond que `flex_max` est un blocage."""
    if obstacles is None:
        return None
    for T, label in poses[1:]:
        hit, names = obstacles.in_collision_single(moving, transform=T, return_names=True)
        if not hit:
            continue
        hard = sorted(n for n in names if n not in flex)
        if flex_max is not None and flex_meshes:
            too_deep = {n for n in names if n in flex
                        and penetration_mm(moving, T, flex_meshes[n]) > flex_max}
            hard = sorted(set(hard) | too_deep)
        if flexed is not None:
            flexed.update(n for n in names if n in flex)
        if hard:
            return {"at": label, "touches": hard,
                    "offset_mm": [round(float(x), 2) for x in T[:3, 3]]}
    return None


def free_directions(moving, obstacles, travel, step):
    out = {}
    for name, v in AXES.items():
        poses = path_poses([{"translate": [travel * c for c in v]}], step, 1.0)
        res = sweep(moving, obstacles, poses)
        out[name] = None if res is None else res["touches"]
    return out


# --- Rapport --------------------------------------------------------------------------------------
def run(cfg: dict, base: Path) -> dict:
    meshes = load_parts(cfg, base)
    hw = hardware_meshes(cfg)
    meshes.update(hw)
    er, st, sd = cfg.get("erode_mm", 0.1), cfg.get("step_mm", 0.5), cfg.get("step_deg", 1.0)
    travel = cfg.get("free_travel_mm", 40)
    flip = cfg.get("flip_deg", 90)
    seq = cfg["sequence"]
    known = {c for s in seq for c in s["parts"]}
    missing = known - set(meshes)
    if missing:
        raise SystemExit(f"assembly : pièces absentes des maillages : {sorted(missing)}")
    everything = [c for c in meshes if c in known] + list(hw)
    steps, placed = [], list(hw)
    for s in seq:
        group = s["parts"]
        moving = erode(trimesh.util.concatenate([meshes[c] for c in group]), er)
        others = [c for c in everything if c not in group]
        # au retrait : tout ce qui est posé avant, plus ce qui est posé après sans être amovible
        later = {c for t in seq[seq.index(s) + 1:] if t.get("removable") for c in t["parts"]}
        at_removal = [c for c in others if c not in later]
        rec = {"name": s["name"], "parts": group, "removable": bool(s.get("removable")),
               "gesture": s.get("gesture"), "path": s.get("path")}
        obst = manager(meshes, others)
        hit, names = obst.in_collision_single(moving, return_names=True) if obst else (False, set())
        rec["clash_at_rest"] = sorted(names) if hit else []
        rec["free_directions"] = free_directions(moving, obst, travel, st)
        rec["trapped"] = all(v is not None for v in rec["free_directions"].values())
        if s.get("path"):
            poses = path_poses(s["path"], st, sd)
            flex, flexed = tuple(s.get("flex", ())), set()
            fmax = s.get("flex_max_mm")
            fm = {n: meshes[n] for n in flex}
            rec["insert"] = sweep(moving, manager(meshes, placed), poses, flex, flexed, fmax, fm)
            if rec["removable"]:
                rec["remove"] = sweep(moving, manager(meshes, at_removal), poses, flex, flexed, fmax, fm)
            if fmax:
                rec["flex_max_mm"] = fmax
            rec["flexed"] = sorted(flexed)
            rot = total_rotation_deg(s["path"])
            rec["flip"] = rec["removable"] and s.get("no_flip", True) and rot > flip
            rec["rotation_deg"] = rot
        steps.append(rec)
        placed += group
    return {"steps": steps, "erode_mm": er, "step_mm": st, "step_deg": sd,
            "free_travel_mm": travel}


def verdict(rec: dict) -> tuple[str, str]:
    """(gravité, phrase) d'une étape."""
    if rec.get("clash_at_rest"):
        return "bloquant", (f"en interférence une fois montée, avec {', '.join(rec['clash_at_rest'])} : "
                            "corriger la CAO avant de juger les gestes")
    if not rec.get("path"):
        if rec["trapped"] and rec["removable"]:
            return "bloquant", "la pièce ne sort dans aucune direction et n'a pas de geste déclaré"
        if rec["trapped"]:
            return "info", "posée et fixée (pas de geste) ; aucune direction libre, normal pour une pièce vissée"
        free = [k for k, v in rec["free_directions"].items() if v is None]
        return "info", f"pas de geste déclaré ; sort tout droit selon {', '.join(free)}"
    if rec.get("insert"):
        h = rec["insert"]
        return "bloquant", (f"ne se monte pas : au {h['at']}, elle touche {', '.join(h['touches'])} "
                            f"(décalage {h['offset_mm']} mm)")
    if rec.get("remove"):
        h = rec["remove"]
        return "bloquant", (f"se monte, mais ne s'enlève pas le produit monté : au {h['at']}, elle "
                            f"touche {', '.join(h['touches'])} (décalage {h['offset_mm']} mm)")
    if rec.get("flexed"):
        return "à vérifier", (f"passe en pliant contre {', '.join(rec['flexed'])} : la flexion de la "
                              "partie souple est à vérifier (calcul ou éprouvette)")
    if rec.get("flip"):
        return "haute", f"le geste tourne la pièce de {rec['rotation_deg']:.0f}° : il faut retourner le produit"
    return "ok", "se monte et s'enlève par le geste déclaré"


def write_md(res: dict, out: Path):
    lines = ["# Test d'agencement", "",
             f"Pièce mobile érodée de {res['erode_mm']} mm ; pas de {res['step_mm']} mm et "
             f"{res['step_deg']}° ; directions libres testées sur {res['free_travel_mm']} mm.", "",
             "| Étape | Pièces | Verdict | Détail | Sorties droites libres |", "|---|---|---|---|---|"]
    for r in res["steps"]:
        g, why = verdict(r)
        free = [k for k, v in r["free_directions"].items() if v is None] or ["aucune"]
        lines.append(f"| {r['name']} | {', '.join(r['parts'])} | {g} | {why} | {', '.join(free)} |")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("config", help="assembly.yaml")
    ap.add_argument("--out", default=None, help="dossier de sortie (défaut : celui du yaml)")
    ap.add_argument("--video", default=None, help="dossier des vidéos de montage (MuJoCo)")
    a = ap.parse_args(argv)
    cfg_path = Path(a.config).resolve()
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    res = run(cfg, cfg_path.parent)
    out = Path(a.out).resolve() if a.out else cfg_path.parent
    out.mkdir(parents=True, exist_ok=True)
    (out / "assembly.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(res, out / "assembly.md")
    if a.video:
        from assembly_video import render_videos

        for f in render_videos(cfg, cfg_path.parent, res, Path(a.video).resolve()):
            print("vidéo", f)
    worst = 0
    for r in res["steps"]:
        g, why = verdict(r)
        worst = max(worst, {"ok": 0, "info": 0, "à vérifier": 0, "haute": 1, "bloquant": 2}[g])
        print(f"{g:9s} {r['name']:24s} {why}")
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
