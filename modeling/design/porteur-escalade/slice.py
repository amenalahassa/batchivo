"""Tranchage Bambu Studio du porteur pliable d'escalade (/preflight slice), sans ouvrir l'interface.

Découpage validé par l'utilisateur (2026-11-30) :
- 14 pièces séparées, un exemplaire chacune, version baïonnette (`exports/`) ;
- plateaux : ceux de check/check.json ne tiennent pas (voir PLATES) ; 4 plateaux, le minimum ;
- orientation de check/check.json (faces à plat, extérieur dessous : sens des couches supposé par
  la FEA ; modules debout ; maillons à plat ; plateau du sac tête en bas) ;
- compensation du pied d'éléphant 0,15 mm (correction 5 du check), bordure extérieure (PETG,
  faces de 19,9 cm : plate.petg.long-walls) ;
- deux réglages comparés : standard (2 parois, 15 %) et renforcé (4 parois, 5 couches dessus et
  dessous, 25 %).

Profils : « Bambu Lab A1 0.4 nozzle », « 0.20mm Standard @BBL A1 - Calib », « Bambu PETG Basic
@BBL A1 - Calibrated », aplatis par bambu_profiles.py (la CLI applique mal les héritages).

Usage : python slice.py
Sorties : slice/<réglage>/plate_NN.gcode.3mf, plates.json, roles.json, variants.json.
"""

import json
import math
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
W = ROOT / "preflight" / "work" / "porteur-escalade"
# version 2 (PORTEUR_PIVOT=pin) : goupilles imprimées → exports_pin/, slice_pin/
PIN = os.environ.get("PORTEUR_PIVOT") == "pin"
EX = HERE / ("exports_pin" if PIN else "exports")
OUT = HERE / ("slice_pin" if PIN else "slice")
CHECK = W / ("check_pin" if PIN else "check") / "check.json"
FILE = {"PE-P18": "goupille_face", "PE-P19": "goupille_genou"}    # une STL par type de goupille
BAMBU = Path(r"C:\Program Files\Bambu Studio\bambu-studio.exe")
APP = Path(os.environ["APPDATA"]) / "BambuStudio"
USER = next((APP / "user").glob("[0-9]*"))
SYSTEM = APP / "system" / "BBL"

sys.path.insert(0, str(ROOT / ".claude" / "skills" / "preflight" / "scripts"))
import bambu_profiles as bp  # noqa: E402

COMMON = {
    "curr_bed_type": "Textured PEI Plate",       # PETG : la plaque par défaut refuse (erreur -61)
    "elefant_foot_compensation": "0.15",         # check, correction 5
    "brim_type": "outer_only",                   # plate.petg.long-walls (faces de 199 mm)
    "enable_support": "1",
    "support_type": "tree(auto)",
    # une seule couleur : pas de tour de purge (sinon « G-code conflicts » quand une pièce occupe
    # son emplacement par défaut)
    "enable_prime_tower": "0",
}
VARIANTS = {
    "standard": {"wall_loops": "2", "sparse_infill_density": "15%"},
    "renforce": {"wall_loops": "4", "top_shell_layers": "5", "bottom_shell_layers": "5",
                 "sparse_infill_density": "25%"},
}
# rôle pour le contrôle des plateaux : « fit » = ajustement à valider, « load » = porte
ROLE = {"Goupille de face": "fit", "Goupille de genou": "fit", "Face": "load", "Maillon avant": "fit", "Maillon arrière": "fit",
        "Plateau du sac": "fit", "Module téléphone": "fit", "Module écouteurs": "fit",
        "Module gourde": "load"}
AXES = {"x": 0, "y": 1, "z": 2}
BED = 256.0
EDGE = 5.0      # bordure de 5 mm : elle doit tenir sur le plateau
GAP = 11.0      # deux bordures de 5 mm + 1 mm : les pièces se détachent sans couper
# Entre pièces hautes à supports arborescents, place des branches : à 11 mm, la CLI refuse les
# modules côte à côte (« G-code conflicts ») ; à 20 mm, ça passe.
PLATE_GAP = {3: 20.0}
STEP = 2.0
# Les 3 plateaux de check.json ne tiennent pas, bordures comprises : une face (199 × 165) et le
# plateau du sac (175 × 150) remplissent chacun un plateau, et le module gourde (104 × 95) ne
# tient à côté d'aucun des deux. Minimum : 4 plateaux.
PLATES = [
    ["PE-P01", "PE-P03", "PE-P05", "PE-P07", "PE-P09"],     # face avant + maillons avant
    ["PE-P02", "PE-P04", "PE-P06", "PE-P08", "PE-P10"],     # face arrière + maillons arrière
    ["PE-P14", "PE-P16", "PE-P17"],                         # les trois modules
    ["PE-P11"],                                             # plateau du sac
]
if PIN:   # 8 goupilles de face et 4 de genou réparties dans les plateaux qui ont de la place
    PLATES = [PLATES[0] + ["PE-P18"] * 4, PLATES[1] + ["PE-P18"] * 4, PLATES[2],
              PLATES[3] + ["PE-P19"] * 4]
PLATE_OVER = {}   # réglages propres à un plateau : {numéro: {clé: valeur}}


def profiles():
    idx = bp.load_index([SYSTEM, USER])
    machine = bp.flatten(idx, "Bambu Lab A1 0.4 nozzle")
    process = bp.flatten(idx, "0.20mm Standard @BBL A1 - Calib")
    fil = bp.flatten(idx, "Bambu PETG Basic @BBL A1 - Calibrated")
    bp.check_machine(machine, "A1")             # G-code de démarrage de l'A1, pas le générique
    for d, kind in ((machine, "machine"), (process, "process"), (fil, "filament")):
        d["from"] = "system"
        d.pop("instantiation", None)
        d["type"] = kind
    pdir = OUT / "profiles"
    pdir.mkdir(parents=True, exist_ok=True)
    mp, fp = pdir / "machine.json", pdir / "filament.json"
    mp.write_text(json.dumps(machine, indent=1), encoding="utf-8")
    fp.write_text(json.dumps(fil, indent=1), encoding="utf-8")
    pp = {}
    for v, over in VARIANTS.items():
        d = {**process, **COMMON, **over, "name": f"{process['name']} - {v}"}
        pp[v] = pdir / f"process_{v}.json"
        pp[v].write_text(json.dumps(d, indent=1), encoding="utf-8")
    return mp, fp, pp


def bed_dir(code):
    """« -y » → (0, -1, 0) : la direction de la pièce qui va vers le plateau."""
    s = code.strip()
    v = np.zeros(3)
    v[AXES[s[-1]]] = -1.0 if s[0] == "-" else 1.0
    return v


def oriented(mesh, down):
    a = down / np.linalg.norm(down)
    b = np.array([0.0, 0.0, -1.0])
    v, c = np.cross(a, b), float(a @ b)
    if np.allclose(v, 0):
        R = np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    else:
        vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + vx + vx @ vx / (1 + c)
    m = mesh.copy()
    T = np.eye(4)
    T[:3, :3] = R
    m.apply_transform(T)
    if m.extents[1] > m.extents[0]:
        m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (0, 0, 1)))
    m.apply_translation(-m.bounds[0])
    return m


def footprint(m):
    """Ombre de la pièce sur le plateau (enveloppe convexe des sommets projetés)."""
    from shapely.geometry import MultiPoint
    return MultiPoint(m.vertices[:, :2]).convex_hull


def place(meshes, gap=GAP):
    """Placement glouton (bas-gauche, rotations par 15°) sur l'ombre réelle des pièces, la plus
    grande d'abord. L'arrangement de la CLI de Bambu Studio sépare en deux plateaux des pièces qui
    tiennent sur un seul : on place ici, puis --arrange 0. Renvoie les maillages placés, ou None."""
    from shapely import affinity
    from shapely.geometry import box

    bed = box(EDGE, EDGE, BED - EDGE, BED - EDGE)
    order = sorted(range(len(meshes)), key=lambda i: -footprint(meshes[i]).area)
    taken, out = [], [None] * len(meshes)
    for i in order:
        best = None
        for ang in range(0, 180, 15):
            fp = affinity.rotate(footprint(meshes[i]), ang, origin=(0, 0))
            x0, y0, x1, y1 = fp.bounds
            for y in np.arange(EDGE - y0, BED - EDGE - y1 + 1e-6, STEP):
                if best and y > best[0]:
                    break
                for x in np.arange(EDGE - x0, BED - EDGE - x1 + 1e-6, STEP):
                    g = affinity.translate(fp, x, y)
                    if bed.contains(g) and all(g.distance(t) >= gap for t in taken):
                        if best is None or (y, x) < best[:2]:
                            best = (y, x, ang, g)
                        break
        if best is None:
            return None
        y, x, ang, g = best
        taken.append(g)
        m = meshes[i].copy()
        m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(ang), (0, 0, 1)))
        m.apply_translation([x, y, 0])
        out[i] = m
    return out


def stats(path):
    out = {}
    with zipfile.ZipFile(path) as z:
        s = z.read("Metadata/slice_info.config").decode("utf-8", "replace")
    for key in ("prediction", "weight"):
        vals = [float(v) for v in re.findall(rf'key="{key}" value="([^"]+)"', s)]
        out[key] = sum(vals)
    out["n_plates"] = len(re.findall(r"<plate>", s))
    m = re.search(r'support_used="([^"]+)"', s)
    out["support_used"] = m.group(1) if m else None
    return out


def main():
    check = json.loads(CHECK.read_text(encoding="utf-8"))
    parts = {}
    for p in check["parts"]:
        parts.setdefault(p["code"], p)
    kinds = {p["code"]: p["name"].split(" (")[0] for p in check["parts"]}
    mp, fp, pp = profiles()
    summary = {}
    for v in VARIANTS:
        d = OUT / v
        d.mkdir(parents=True, exist_ok=True)
        roles, variants, res = {}, {}, []
        for n, codes in enumerate(PLATES, 1):
            sub = d / f"plate_{n:02d}"
            sub.mkdir(exist_ok=True)
            for f in sub.glob("*.stl"):
                f.unlink()
            files = []
            ms = [oriented(trimesh.load_mesh(EX / f"{FILE.get(c, c)}.stl"),
                           bed_dir(parts[c]["orientation"])) for c in codes]
            placed = place(ms, PLATE_GAP.get(n, GAP))
            if placed is None:
                raise SystemExit(f"plateau {n} : les pièces ne tiennent pas sur un plateau")
            seen = {}
            for c, m in zip(codes, placed):
                seen[c] = seen.get(c, 0) + 1
                nm = c if codes.count(c) == 1 else f"{c}_{seen[c]}"    # un objet par exemplaire
                m.export(sub / f"{nm}.stl")
                files.append(f"plate_{n:02d}/{nm}.stl")
                roles[nm] = {"kind": kinds[c], "role": ROLE[kinds[c]], "lot": "porteur"}
            out3 = d / f"plate_{n:02d}.gcode.3mf"
            out3.unlink(missing_ok=True)
            (d / "result.json").unlink(missing_ok=True)
            proc = pp[v]
            if n in PLATE_OVER:
                dd = {**json.loads(proc.read_text(encoding="utf-8")), **PLATE_OVER[n]}
                proc = sub / "process.json"
                proc.write_text(json.dumps(dd, indent=1), encoding="utf-8")
            cmd = [str(BAMBU), "--arrange", "0", "--orient", "0",
                   "--load-settings", f"{mp};{proc}", "--load-filaments", str(fp),
                   "--slice", "0", "--export-3mf", out3.name] + files
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, errors="replace",
                               timeout=1800)
            rj = d / "result.json"
            err = json.loads(rj.read_text(encoding="utf-8")).get("error_string") if rj.exists() else None
            st = stats(out3) if out3.exists() else {}
            variants[out3.name] = v
            res.append({"n": n, "codes": codes, "variant": v, "returncode": r.returncode,
                        "error": err or None, **st})
            print(f"{v:9s} plateau {n} {len(codes)} pièces  {st.get('prediction', 0) / 3600:5.2f} h  "
                  f"{st.get('weight', 0):6.1f} g  {st.get('n_plates', 0)} plateau(x)  "
                  f"supports {st.get('support_used')}  rc={r.returncode} {err or ''}", flush=True)
        (d / "roles.json").write_text(json.dumps(roles, ensure_ascii=False, indent=1), encoding="utf-8")
        (d / "variants.json").write_text(json.dumps(variants, ensure_ascii=False, indent=1), encoding="utf-8")
        (d / "plates.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        summary[v] = {"h": sum(x.get("prediction", 0) for x in res) / 3600,
                      "g": sum(x.get("weight", 0) for x in res)}
        print(f"{v} : {summary[v]['h']:.1f} h, {summary[v]['g']:.0f} g")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


def eprouvettes():
    """Les éprouvettes (eprouvettes.py) sur un plateau, réglage renforcé : même face posée et
    mêmes réglages que les pièces dont elles sont découpées."""
    ed = EX / "eprouvettes"
    meta = json.loads((ed / "eprouvettes.json").read_text(encoding="utf-8"))
    mp, fp, pp = profiles()
    d = OUT / "eprouvettes"
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*.stl"):
        f.unlink()
    ms = [oriented(trimesh.load_mesh(ed / f"{x['name']}.stl"), bed_dir(x["orientation"])) for x in meta]
    placed = place(ms)
    if placed is None:
        raise SystemExit("éprouvettes : ne tiennent pas sur un plateau")
    files = []
    for x, m in zip(meta, placed):
        m.export(d / f"{x['name']}.stl")
        files.append(f"{x['name']}.stl")
    out3 = d / "eprouvettes.gcode.3mf"
    out3.unlink(missing_ok=True)
    (d / "result.json").unlink(missing_ok=True)
    cmd = [str(BAMBU), "--arrange", "0", "--orient", "0", "--load-settings",
           f"{mp};{pp['renforce']}", "--load-filaments", str(fp), "--slice", "0",
           "--export-3mf", out3.name] + files
    subprocess.run(cmd, cwd=d, capture_output=True, timeout=1800)
    err = json.loads((d / "result.json").read_text(encoding="utf-8")).get("error_string")
    st = stats(out3) if out3.exists() else {}
    roles = {x["name"]: {"kind": "éprouvette", "role": "fit", "lot": "eprouvettes"} for x in meta}
    (d / "roles.json").write_text(json.dumps(roles, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "variants.json").write_text(json.dumps({out3.name: "renforce"}), encoding="utf-8")
    print(f"éprouvettes : {st.get('prediction', 0) / 3600:.2f} h, {st.get('weight', 0):.1f} g, "
          f"{st.get('n_plates', 0)} plateau(x) — {err}")


def modules():
    """Chaque module seul sur son plateau, réglage renforcé et mêmes réglages que le plateau
    des modules : temps et poids d'un module vendu à part (prix pièce centrale + modules)."""
    check = json.loads(CHECK.read_text(encoding="utf-8"))
    parts = {p["code"]: p for p in check["parts"]}
    mp, fp, pp = profiles()
    n_mod = next(n for n, codes in enumerate(PLATES, 1) if "PE-P14" in codes)
    proc = pp["renforce"]
    if n_mod in PLATE_OVER:
        dd = {**json.loads(proc.read_text(encoding="utf-8")), **PLATE_OVER[n_mod]}
        proc = OUT / "modules_process.json"
        proc.write_text(json.dumps(dd, indent=1), encoding="utf-8")
    res = {}
    for c in ("PE-P16", "PE-P17", "PE-P14"):
        d = OUT / "modules" / c
        d.mkdir(parents=True, exist_ok=True)
        m = oriented(trimesh.load_mesh(EX / f"{FILE.get(c, c)}.stl"), bed_dir(parts[c]["orientation"]))
        (placed,) = place([m])
        placed.export(d / f"{c}.stl")
        out3 = d / f"{c}.gcode.3mf"
        out3.unlink(missing_ok=True)
        (d / "result.json").unlink(missing_ok=True)
        cmd = [str(BAMBU), "--arrange", "0", "--orient", "0", "--load-settings", f"{mp};{proc}",
               "--load-filaments", str(fp), "--slice", "0", "--export-3mf", out3.name, f"{c}.stl"]
        subprocess.run(cmd, cwd=d, capture_output=True, timeout=1800)
        err = json.loads((d / "result.json").read_text(encoding="utf-8")).get("error_string")
        st = stats(out3) if out3.exists() else {}
        res[c] = {"name": parts[c]["name"], "h": st.get("prediction", 0) / 3600,
                  "g": st.get("weight", 0), "error": err}
        print(f"{c} {parts[c]['name']:40s} {res[c]['h']:5.2f} h {res[c]['g']:6.1f} g  {err}", flush=True)
    (OUT / "modules" / "summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1),
                                                  encoding="utf-8")


if __name__ == "__main__":
    mode = sys.argv[1:]
    sys.exit(eprouvettes() if mode == ["eprouvettes"] else modules() if mode == ["modules"]
             else main())
