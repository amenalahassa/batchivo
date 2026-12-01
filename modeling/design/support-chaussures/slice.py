"""Tranchage Bambu Studio du support à chaussures (/preflight slice), sans ouvrir l'interface.

- Profils : imprimante « Bambu Lab A1 0.4 nozzle », process de l'utilisateur
  « 0.20mm Standard @BBL A1 - Calib », filament « Bambu PETG Basic @BBL A1 - Calibrated ».
  La CLI applique mal les profils hérités : ils sont aplatis (héritages résolus) dans
  slice/profiles/.
- Variantes de process, par type de plateau (params.yaml → slice) :
  structure (montants, traverses, entretoises, goujons), latte, barque, défaut (tuiles, panier).
- Pièces orientées par leur face posée (pieces.json → bed_dir, imposée par le plan), groupées en
  plateaux comme check/check.json, puis re-rangées (repack) : les pièces plus longues que le
  plateau en bandes parallèles à la diagonale (skill : pack_diagonal.py), les plateaux « droits »
  de même réglage versés dans les coins s'ils y tiennent. Placement fait ici (arrange 0).

Usage : python slice.py [rack|eprouvettes|all] [--only N]
Sorties : slice/<lot>/plate_NN/<code>.stl (un objet par pièce), plate_NN.gcode.3mf, plates.json.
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

# --- profils aplatis (skill preflight : bambu_profiles.py) ---------------------------------------
sys.path.insert(0, str(ROOT / ".claude" / "skills" / "preflight" / "scripts"))
import bambu_profiles as bp  # noqa: E402
import pack_diagonal as pd  # noqa: E402

EDGE = 1.0                                     # marge au bord du plateau (rangement en diagonale)

_idx = {}


def flatten(name):
    if not _idx:
        _idx.update(bp.load_index([SYSTEM, USER]))
    return bp.flatten(_idx, name)


def profiles():
    pdir = OUT / "profiles"
    pdir.mkdir(parents=True, exist_ok=True)
    machine = flatten("Bambu Lab A1 0.4 nozzle")
    process = flatten("0.20mm Standard @BBL A1 - Calib")
    fil = flatten("Bambu PETG Basic @BBL A1 - Calibrated")
    bp.check_machine(machine, "A1")          # G-code de démarrage de l'A1, pas le générique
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
    # pièces longues en PETG (règle plate.petg.long-walls) : bordure extérieure, largeur du
    # profil. Les oreilles (brim_ears) ne sortent pas en ligne de commande, même sur des coins
    # à 90° ; mesuré sur le plateau 20 : bordure complète = 0,74 g pour 2 lattes (1,2 %).
    for v in ("defaut", "structure", "latte", "barque"):   # tuiles et paniers aussi (> 15 cm)
        variants[v]["brim_type"] = "outer_only"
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
    """Pièces longues (qui ne tiennent qu'en diagonale) : placées ici, côte à côte en diagonale,
    centrées sur le plateau. Renvoie la liste des maillages placés, ou None si ça ne tient pas."""
    n = len(meshes)
    widths = [m.extents[1] for m in meshes]
    off = -(sum(widths) + MARGIN * (n - 1)) / 2
    placed = []
    for m, w in zip(meshes, widths):
        mm = m.copy()
        mm.apply_translation([-mm.extents[0] / 2, off - mm.bounds[0][1], 0])
        off += w + MARGIN
        mm.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 4, (0, 0, 1)))
        placed.append(mm)
    lo = np.min([m.bounds[0] for m in placed], axis=0)
    hi = np.max([m.bounds[1] for m in placed], axis=0)
    t = [BED / 2 - (lo[0] + hi[0]) / 2, BED / 2 - (lo[1] + hi[1]) / 2, -lo[2]]
    for m in placed:
        m.apply_translation(t)
    lo = np.min([m.bounds[0] for m in placed], axis=0)
    hi = np.max([m.bounds[1] for m in placed], axis=0)
    if lo[0] < 0 or lo[1] < 0 or hi[0] > BED or hi[1] > BED or hi[2] > BED:
        return None
    return placed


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
        elif kinds == {"traverse milieu"}:
            # allégée (décision du 2026-12-01, étude rack_leger) : marge FEA 59 à 71 sur pièce
            # pleine, ≥ 6 même à 10 % de la rigidité ; −120 g, −2,4 h. À valider par
            # l'éprouvette 1 (rail, languette, logement de vis) tranchée avec les mêmes réglages.
            var = "defaut"
        elif kinds & {"montant", "montant haut", "traverse extérieure", "traverse milieu", "entretoise", "goujon"}:
            var = "structure"
        else:
            var = "defaut"
        meshes = [oriented(trimesh.load(EX / f"{x['i']:03d}.stl"), x["bed_dir"]) for x in items]
        plates.append({"n": k + 1, "codes": codes_, "kinds": sorted(kinds), "variant": var,
                       "meshes": meshes, "roles": {c: {"kind": x["kind"], "role": ROLE[x["kind"]], "lot": "rack"}
                                                   for c, x in zip(codes_, items)}})
    return plates


def repack(plates):
    """Moins de plateaux (pack_diagonal) : par variante, les pièces des plateaux en diagonale sont
    re-rangées en bandes parallèles à la diagonale (les courtes loin d'elle, dans les coins), puis
    on y verse en entier chaque plateau « droit » de la même variante qui y tient encore."""
    side = BED - 2 * EDGE
    out, done = [], set()
    for pl in plates:
        v = pl["variant"]
        if v in done:
            continue
        same = [p for p in plates if p["variant"] == v]
        diag = [p for p in same if any(m.extents[0] > BED for m in p["meshes"])]
        if not diag:
            out.append(pl)
            continue
        done.add(v)
        info = {}
        def parts(ps):
            res = []
            for p in ps:
                for c, m in zip(p["codes"], p["meshes"]):
                    info[c] = (m, p["roles"][c], p["kinds"])
                    res.append({"id": c, "L": float(m.extents[0]), "W": float(m.extents[1])})
            return res
        packed = pd.pack(parts(diag), side, MARGIN)
        rest = []
        for p in sorted([p for p in same if p not in diag], key=lambda p: len(p["codes"])):
            trial = pd.fits_all(packed, parts([p]), side, MARGIN)
            if trial is None:
                rest.append(p)
            else:
                packed = trial
        for p in same:
            if p in rest:
                out.append(p)
        for plate in packed:
            codes_ = [x["id"] for s_ in plate for x in s_["parts"]]
            poses = pd.place(plate, side, MARGIN, offset=EDGE)
            out.append({"codes": codes_, "variant": v, "meshes": [info[c][0] for c in codes_],
                        "kinds": sorted({k for c in codes_ for k in info[c][2]}),
                        "roles": {c: info[c][1] for c in codes_}, "poses": [poses[c] for c in codes_]})
    for k, p in enumerate(out):
        p["n"] = k + 1
    return out


def posed(meshes, poses):
    """Maillages couchés (long côté sur X) tournés et centrés sur leur pose (x, y, angle)."""
    res = []
    for m, (x, y, a) in zip(meshes, poses):
        mm = m.copy()
        c = (mm.bounds[0] + mm.bounds[1]) / 2
        mm.apply_translation([-c[0], -c[1], -mm.bounds[0][2]])
        mm.apply_transform(trimesh.transformations.rotation_matrix(math.radians(a), (0, 0, 1)))
        mm.apply_translation([x, y, 0])
        res.append(mm)
    return res


# rôle de chaque type de pièce pour le contrôle des plateaux : « fit » = un ajustement à valider
# (jeu, clip, languette, queue d'aronde), « load » = porte, « none » = ni l'un ni l'autre
ROLE = {"montant": "fit", "montant haut": "fit", "traverse extérieure": "fit", "traverse milieu": "fit",
        "barque": "fit", "goujon": "fit", "panier": "fit", "entretoise": "load", "latte": "load",
        "tuile avant/arrière": "none", "tuile de côté": "none"}


def eprouvette_plates():
    ed = EX / "eprouvettes"
    meta = json.loads((ed / "eprouvettes.json").read_text(encoding="utf-8"))
    meshes = [oriented(trimesh.load(ed / f"{x['name']}.stl"), x["bed_dir"]) for x in meta]
    # l'éprouvette 1 (bout de traverse du milieu) suit les réglages de la traverse du milieu du
    # rack (defaut depuis le 2026-12-01) : plateau à part, les autres restent en structure
    light = {"1_rail_languette"}
    plates = []
    for n, (names, var) in enumerate(
        ((lambda x: x["name"] not in light, "structure"), (lambda x: x["name"] in light, "defaut")), 1
    ):
        sel = [(x, mh) for x, mh in zip(meta, meshes) if names(x)]
        plates.append({"n": n, "codes": [x["name"] for x, _ in sel], "kinds": ["éprouvettes"],
                       "variant": var, "meshes": [mh for _, mh in sel],
                       "roles": {x["name"]: {"kind": "éprouvette", "role": "fit", "lot": "eprouvettes"}
                                 for x, _ in sel}})
    return plates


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
    roles, variants = {}, {}
    for f in ("roles.json", "variants.json"):
        if only and (d / f).exists():
            (roles if f == "roles.json" else variants).update(json.loads((d / f).read_text(encoding="utf-8")))
    for pl in plates:
        if only and pl["n"] not in only:
            continue
        long_ = "poses" in pl or any(m.extents[0] > BED for m in pl["meshes"])   # en diagonale
        if "poses" in pl:
            meshes = posed(pl["meshes"], pl["poses"])
            lo = np.min([m.bounds[0] for m in meshes], axis=0)
            hi = np.max([m.bounds[1] for m in meshes], axis=0)
            if lo[0] < 0 or lo[1] < 0 or hi[0] > BED or hi[1] > BED:
                meshes = None
        else:
            meshes = layout(pl["meshes"]) if long_ else pl["meshes"]
        base = {k: v for k, v in pl.items() if k not in ("meshes", "process_over", "roles", "poses")}
        roles.update(pl.get("roles", {}))
        variants[f"plate_{pl['n']:02d}.gcode.3mf"] = pl["variant"]
        if meshes is None:
            print(f"plateau {pl['n']} : ne tient pas", file=sys.stderr)
            res.append({**base, "error": "hors plateau"})
            continue
        # un objet par pièce, nommé par son code (le contrôle des plateaux et les notes s'y fient)
        sub = d / f"plate_{pl['n']:02d}"
        sub.mkdir(exist_ok=True)
        for f in sub.glob("*.stl"):
            f.unlink()
        files = []
        for code, m in zip(pl["codes"], meshes):
            m.export(sub / f"{code}.stl")
            files.append(f"plate_{pl['n']:02d}/{code}.stl")
        proc = pp[pl["variant"]]
        if pl.get("process_over"):
            dd = json.loads(proc.read_text(encoding="utf-8"))
            dd.update({k: str(v) for k, v in pl["process_over"].items()})
            proc = sub / "process.json"
            proc.write_text(json.dumps(dd, indent=1), encoding="utf-8")
        out3 = d / f"plate_{pl['n']:02d}.gcode.3mf"
        cmd = [str(BAMBU), "--arrange", "0" if long_ else "1", "--orient", "0",
               "--load-settings", f"{mp};{proc}", "--load-filaments", str(fp),
               "--slice", "0", "--export-3mf", out3.name] + files
        r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, errors="replace", timeout=1800)
        rj = d / "result.json"
        err = json.loads(rj.read_text(encoding="utf-8")).get("error_string") if rj.exists() else None
        st = read_3mf_stats(out3) if out3.exists() else {}
        res.append({**base, "process_over": pl.get("process_over") or {}, "returncode": r.returncode,
                    "file": out3.name if out3.exists() else None, "error": err or None, **st})
        print(f"plateau {pl['n']:2d} {pl['variant']:9s} {len(pl['codes']):2d} pièces  "
              f"{st.get('prediction', 0) / 3600:5.2f} h  {st.get('weight', 0):6.1f} g  "
              f"{st.get('n_plates', 0)} plateau(x) rc={r.returncode} {err or ''}", flush=True)
    (d / "roles.json").write_text(json.dumps(roles, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "variants.json").write_text(json.dumps(variants, ensure_ascii=False, indent=1), encoding="utf-8")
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
    # étude d'allègement : les plateaux dont tous les types sont listés passent à --light-variant,
    # sortie dans un lot à part (--out) ; sans --light, rien ne change
    ap.add_argument("--light", nargs="*", default=[], help="types de pièce allégés (ex. « traverse milieu »)")
    ap.add_argument("--light-variant", default="defaut")
    ap.add_argument("--out", default="rack", help="dossier de sortie du lot rack (slice/<out>)")
    a = ap.parse_args()
    if a.lot in ("eprouvettes", "all"):
        run("eprouvettes", eprouvette_plates(), a.only)
    if a.lot in ("rack", "all"):
        plates = repack(rack_plates())
        if a.light:
            for pl in plates:
                if set(pl["kinds"]) <= set(a.light):
                    pl["variant"] = a.light_variant
        run(a.out, plates, a.only)


if __name__ == "__main__":
    sys.exit(main())
