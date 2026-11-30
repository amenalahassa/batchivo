"""Tranchage Bambu Studio du support à chaussures (/preflight slice), sans ouvrir l'interface.

- Profils : imprimante « Bambu Lab A1 0.4 nozzle », process de l'utilisateur
  « 0.20mm Standard @BBL A1 - Calib », filament « Bambu PETG Basic @BBL A1 - Calibrated ».
  La CLI applique mal les profils hérités : ils sont aplatis (héritages résolus) dans
  slice/profiles/.
- Variantes de process, par type de plateau (params.yaml → slice) :
  structure (montants, traverses, entretoises, goujons), latte, barque, défaut (tuiles, panier).
- Pièces orientées par leur face posée (pieces.json → bed_dir, imposée par le plan), groupées en
  plateaux comme check/check.json ; les pièces longues sont posées en diagonale et placées ici
  (sans arrangement automatique, qui ne tourne pas les pièces).

Usage : python slice.py [rack|eprouvettes|all] [--only N]
Sorties : slice/<lot>/plate_NN.stl, plate_NN.gcode.3mf, slice/<lot>/plates.json.
"""

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
W = ROOT / "preflight" / "work" / "support-chaussures"
EX = HERE / "exports"
OUT = HERE / "slice"
BAMBU = Path(r"C:\Program Files\Bambu Studio\bambu-studio.exe")
APP = Path(os.environ["APPDATA"]) / "BambuStudio"
USER = next((APP / "user").glob("[0-9]*"))
SYSTEM = APP / "system" / "BBL"
BED = 256.0
MARGIN = 6.0                                   # écart entre pièces sur un plateau

P = yaml.safe_load((W / "params.yaml").read_text(encoding="utf-8"))
SL = P["slice"]

# --- profils aplatis ------------------------------------------------------------------------------
_index = {}


def index():
    if not _index:
        for root in (SYSTEM, USER):
            for f in root.rglob("*.json"):
                try:
                    d = json.loads(f.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                if isinstance(d, dict) and "name" in d:
                    _index[d["name"]] = d
    return _index


def flatten(name):
    d = dict(index()[name])
    parent = d.pop("inherits", None)
    base = flatten(parent) if parent else {}
    base.update(d)
    return base


def profiles():
    pdir = OUT / "profiles"
    pdir.mkdir(parents=True, exist_ok=True)
    machine = flatten("Bambu Lab A1 0.4 nozzle")
    process = flatten("0.20mm Standard @BBL A1 - Calib")
    fil = flatten("Bambu PETG Basic @BBL A1 - Calibrated")
    for d, kind in ((machine, "machine"), (process, "process"), (fil, "filament")):
        d["from"] = "system"
        d.pop("instantiation", None)
        d["type"] = kind
    # PETG : plaque PEI texturée (la plaque par défaut refuse le PETG : erreur -61 de la CLI)
    process["curr_bed_type"] = "Textured PEI Plate"
    efc = SL.get("elefant_foot_compensation")
    if isinstance(efc, (int, float)):
        process["elefant_foot_compensation"] = str(efc)
    variants = {
        "defaut": {},
        # structure : peau seule (remplissage ignoré), traverse 20 × 20 : 4 parois + 5 couches →
        # I = 5 363 mm⁴ (40 % du plein) → marge 3,5 × 0,40 = 1,4 (permanent, ×4)
        "structure": {"wall_loops": "4", "top_shell_layers": "5", "bottom_shell_layers": "5",
                      "sparse_infill_density": "25%"},
        "latte": {k: str(v) for k, v in SL["latte"].items()},
        # barque : 4 parois + 5 couches de fond (plan, solution d'étanchéité)
        "barque": {"wall_loops": "4", "bottom_shell_layers": "5", "top_shell_layers": "5"},
    }
    paths = {}
    mp = pdir / "machine.json"
    mp.write_text(json.dumps(machine, indent=1), encoding="utf-8")
    fp = pdir / "filament.json"
    fp.write_text(json.dumps(fil, indent=1), encoding="utf-8")
    for v, over in variants.items():
        d = dict(process)
        d.update(over)
        d["name"] = f"{process['name']} - {v}"
        pp = pdir / f"process_{v}.json"
        pp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        paths[v] = pp
    return mp, fp, paths, process


# --- orientation et placement --------------------------------------------------------------------
def rot_to_down(d):
    a = np.asarray(d, float)
    a = a / np.linalg.norm(a)
    b = np.array([0.0, 0.0, -1.0])
    v = np.cross(a, b)
    c = float(a @ b)
    if np.allclose(v, 0):
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * (1 / (1 + c))


def oriented(mesh, bed_dir):
    m = mesh.copy()
    T = np.eye(4)
    T[:3, :3] = rot_to_down(bed_dir)
    m.apply_transform(T)
    # grand côté le long de X
    ext = m.extents
    if ext[1] > ext[0]:
        m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (0, 0, 1)))
    m.apply_translation(-m.bounds[0])
    return m


def layout(meshes):
    """Place les pièces d'un plateau. Pièces longues : en diagonale, côte à côte ; sinon en
    rangées. Renvoie un maillage unique centré sur le plateau, ou None si ça ne tient pas."""
    long_ = any(m.extents[0] > BED - 2 * MARGIN for m in meshes)
    placed = []
    if long_:
        n = len(meshes)
        widths = [m.extents[1] for m in meshes]
        off = -(sum(widths) + MARGIN * (n - 1)) / 2
        for m, w in zip(meshes, widths):
            mm = m.copy()
            mm.apply_translation([-mm.extents[0] / 2, off - mm.bounds[0][1], 0])
            off += w + MARGIN
            mm.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 4, (0, 0, 1)))
            placed.append(mm)
    else:
        x = y = row_h = 0.0
        for m in sorted(meshes, key=lambda m: -m.extents[1]):
            mm = m.copy()
            if x + mm.extents[0] > BED - 2 * MARGIN:
                x, y, row_h = 0.0, y + row_h + MARGIN, 0.0
            mm.apply_translation([x - mm.bounds[0][0], y - mm.bounds[0][1], 0])
            x += mm.extents[0] + MARGIN
            row_h = max(row_h, mm.extents[1])
            placed.append(mm)
    allm = trimesh.util.concatenate(placed)
    lo, hi = allm.bounds
    allm.apply_translation([BED / 2 - (lo[0] + hi[0]) / 2, BED / 2 - (lo[1] + hi[1]) / 2, -lo[2]])
    lo, hi = allm.bounds
    if lo[0] < 0 or lo[1] < 0 or hi[0] > BED or hi[1] > BED or hi[2] > BED:
        return None
    return allm


# --- lots ----------------------------------------------------------------------------------------
def rack_plates():
    codes = yaml.safe_load((W / "codes.yaml").read_text(encoding="utf-8"))
    idx = {pc["code"]: pc["solids"][0] for pc in codes["pieces"]}
    meta = json.loads((EX / "pieces.json").read_text(encoding="utf-8"))
    check = json.loads((W / "check" / "check.json").read_text(encoding="utf-8"))
    plates = []
    for k, grp in enumerate(check["plates"]):
        codes_ = grp if isinstance(grp, list) else grp.get("codes", grp.get("parts"))
        items = [meta[idx[c]] for c in codes_]
        kinds = {x["kind"] for x in items}
        if kinds == {"latte"}:
            var = "latte"
        elif "barque" in kinds:
            var = "barque"
        elif kinds & {"montant", "montant haut", "traverse extérieure", "traverse milieu", "entretoise", "goujon"}:
            var = "structure"
        else:
            var = "defaut"
        meshes = [oriented(trimesh.load(EX / f"{x['i']:03d}.stl"), x["bed_dir"]) for x in items]
        plates.append({"n": k + 1, "codes": codes_, "kinds": sorted(kinds), "variant": var,
                       "meshes": meshes})
    return plates


def eprouvette_plates():
    ed = EX / "eprouvettes"
    meta = json.loads((ed / "eprouvettes.json").read_text(encoding="utf-8"))
    meshes = [oriented(trimesh.load(ed / f"{x['name']}.stl"), x["bed_dir"]) for x in meta]
    return [{"n": 1, "codes": [x["name"] for x in meta], "kinds": ["éprouvettes"],
             "variant": "structure", "meshes": meshes}]


def read_3mf_stats(path):
    """Temps et matière lus dans le 3MF tranché (Metadata/slice_info.config)."""
    import re
    import zipfile

    out = {}
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "Metadata/slice_info.config" in names:
            s = z.read("Metadata/slice_info.config").decode("utf-8", "replace")
            for key in ("prediction", "weight"):   # somme sur les plateaux du 3MF
                vals = [float(v) for v in re.findall(rf'key="{key}" value="([^"]+)"', s)]
                if vals:
                    out[key] = sum(vals)
            out["n_plates"] = len(re.findall(r"<plate>", s))
            m = re.search(r'used_g="([^"]+)"', s)
            if m:
                out["used_g"] = float(m.group(1))
            m = re.search(r'support_used="([^"]+)"', s)
            if m:
                out["support_used"] = m.group(1)
    return out


def run(lot, plates, only=None):
    mp, fp, pp, process = profiles()
    d = OUT / lot
    d.mkdir(parents=True, exist_ok=True)
    res = []
    for pl in plates:
        if only and pl["n"] not in only:
            continue
        long_ = any(m.extents[0] > BED for m in pl["meshes"])   # ne tient qu'en diagonale
        if not long_:
            # pièces courtes : Bambu Studio les range (et ouvre un 2e plateau s'il le faut)
            files = []
            for k, m in enumerate(pl["meshes"]):
                f = d / f"plate_{pl['n']:02d}_{k:02d}.stl"
                m.export(f)
                files.append(str(f))
            out3 = d / f"plate_{pl['n']:02d}.gcode.3mf"
            cmd = [str(BAMBU), "--arrange", "1", "--orient", "0",
                   "--load-settings", f"{mp};{pp[pl['variant']]}", "--load-filaments", str(fp),
                   "--slice", "0", "--export-3mf", str(out3)] + files
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, errors="replace", timeout=1800)
            rj = d / "result.json"
            err = json.loads(rj.read_text(encoding="utf-8")).get("error_string") if rj.exists() else None
            st = read_3mf_stats(out3) if out3.exists() else {}
            res.append({**{k: v for k, v in pl.items() if k != "meshes"}, "returncode": r.returncode,
                        "file": out3.name if out3.exists() else None, "error": err or None, **st})
            print(f"plateau {pl['n']:2d} {pl['variant']:9s} {len(pl['codes']):2d} pièces  "
                  f"{st.get('prediction', 0) / 3600:5.2f} h  {st.get('weight', 0):6.1f} g  "
                  f"{st.get('n_plates', 0)} plateau(x) rc={r.returncode} {err or ''}", flush=True)
            continue
        mesh = layout(pl["meshes"])
        if mesh is None:
            print(f"plateau {pl['n']} : ne tient pas", file=sys.stderr)
            res.append({**{k: v for k, v in pl.items() if k != "meshes"}, "error": "hors plateau"})
            continue
        stl = d / f"plate_{pl['n']:02d}.stl"
        mesh.export(stl)
        out3 = d / f"plate_{pl['n']:02d}.gcode.3mf"
        cmd = [str(BAMBU), "--arrange", "0", "--orient", "0",
               "--load-settings", f"{mp};{pp[pl['variant']]}", "--load-filaments", str(fp),
               "--slice", "0", "--export-3mf", str(out3), str(stl)]
        r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, errors="replace", timeout=1800)
        rj = d / "result.json"
        err = json.loads(rj.read_text(encoding="utf-8")).get("error_string") if rj.exists() else None
        st = read_3mf_stats(out3) if out3.exists() else {}
        res.append({**{k: v for k, v in pl.items() if k != "meshes"}, "returncode": r.returncode,
                    "file": out3.name if out3.exists() else None, "error": err or None, **st})
        h = st.get("prediction", 0) / 3600
        print(f"plateau {pl['n']:2d} {pl['variant']:9s} {len(pl['codes']):2d} pièces  "
              f"{h:5.2f} h  {st.get('weight', 0):6.1f} g  rc={r.returncode} {err or ''}", flush=True)
    prev = {}
    pj = d / "plates.json"
    if pj.exists() and only:
        prev = {x["n"]: x for x in json.loads(pj.read_text(encoding="utf-8"))}
    for x in res:
        prev[x["n"]] = x
    allres = [prev[k] for k in sorted(prev)]
    pj.write_text(json.dumps({"process": process["name"], "plates": allres}["plates"],
                             ensure_ascii=False, indent=1), encoding="utf-8")
    tot_h = sum(x.get("prediction", 0) for x in allres) / 3600
    tot_g = sum(x.get("weight", 0) for x in allres)
    print(f"{lot} : {len(allres)} plateaux, {tot_h:.1f} h, {tot_g:.0f} g")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lot", choices=["rack", "eprouvettes", "all"])
    ap.add_argument("--only", type=int, nargs="*")
    a = ap.parse_args()
    if a.lot in ("eprouvettes", "all"):
        run("eprouvettes", eprouvette_plates(), a.only)
    if a.lot in ("rack", "all"):
        run("rack", rack_plates(), a.only)


if __name__ == "__main__":
    sys.exit(main())
