"""Tranche le porte-sac v3 (pièces exportées de Fusion) avec Bambu Studio en ligne de commande.

1. Aplatit les profils système A1 0.4 / 0.20mm Standard / filament (chaîne `inherits`).
2. Oriente chaque pièce : parmi les 6 poses à plat sur une face d'axe, celle qui minimise la
   surface en porte-à-faux > 45° (dfam.overhang.default), puis la hauteur.
3. Construit les plaques (quantités de l'assemblage), tranche sans supports puis avec supports,
   et écrit slice/slice.json (temps, masse, supports, avertissements par plaque).
Usage : python slice_v3.py [PLA|PETG]
"""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import trimesh

MAT = sys.argv[1] if len(sys.argv) > 1 else "PLA"
ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "preflight" / "work" / "porte-sac-v3"
SRC = WORK / "source"
OUT = WORK / "slice"
BS = Path(r"C:\Program Files\Bambu Studio")
PROF = BS / "resources" / "profiles" / "BBL"
OUT.mkdir(exist_ok=True)


def flatten(kind, name):
    data = json.loads((PROF / kind / f"{name}.json").read_text(encoding="utf-8"))
    parent = data.get("inherits")
    merged = flatten(kind, parent) if parent else {}
    merged.update(data)
    merged.pop("inherits", None)
    return merged


presets = {
    "machine": flatten("machine", "Bambu Lab A1 0.4 nozzle"),
    "process": flatten("process", "0.20mm Standard @BBL A1"),
    "filament": flatten("filament", f"Bambu {MAT} Basic @BBL A1"),
}
for k, d in presets.items():
    d["from"] = "system" if k != "process" else "system"
    (OUT / f"{k}.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
proc_sup = dict(presets["process"], enable_support="1", support_type="tree(auto)")
(OUT / "process_support.json").write_text(json.dumps(proc_sup, indent=1), encoding="utf-8")


def orient(m):
    best = None
    rots = [np.eye(4)] + [trimesh.transformations.rotation_matrix(a, ax)
                          for ax in ([1, 0, 0], [0, 1, 0]) for a in (np.pi / 2, np.pi, -np.pi / 2)]
    for R in rots:
        mm = m.copy()
        mm.apply_transform(R)
        mm.apply_translation(-mm.bounds[0])
        n, c = mm.face_normals, mm.triangles_center
        ov = mm.area_faces[(n[:, 2] < -np.cos(np.radians(45))) & (c[:, 2] > 0.2)].sum()
        bed = mm.area_faces[(n[:, 2] < -0.99) & (c[:, 2] < 0.05)].sum()
        key = (round(ov, 0), -round(bed, 0), mm.extents[2])
        if best is None or key < best[0]:
            best = (key, mm, ov, bed)
    return best[1], best[2], best[3]


parts = json.loads((SRC / "parts.json").read_text(encoding="utf-8"))
qty = {}
for p in parts:  # deux corps « Side Connector » de même nom : on additionne
    qty[p["file"]] = qty.get(p["file"], 0) + p["count"]
plates = {
    "0_essai_articulation": ["joint_pair"],
    "1_articulations": ["Axe_Bot_Axe_Bot.stl", "Axe_Top_Axe_Top.stl"],
    "2_cadre": ["Width_Axe_connector_Corps1.stl", "Width_Axe_connector_Corps6.stl",
                "Side_Connector_Corps1.stl", "Bone_Corps1.stl", "Top_Support_Corps1.stl",
                "Bottom_Support_Corps1.stl", "Support_Holder_Corps1.stl", "Bag_support_Corps3.stl"],
    "3_modules": ["Addons_Corps10.stl", "Addons_Corps3.stl"],
}
# l'optimiseur pose l'axe sur sa tête (0,11 cm²) : on garde la pose de l'assemblage
KEEP = {"Axe_Bot_Axe_Bot.stl": np.eye(4),
        "Axe_Top_Axe_Top.stl": np.eye(4)}  # côté alésage Ø11,55 au plateau (1,7 mm de paroi), pas la lèvre de 0,1 mm
orient_report = {}
qty["joint_pair"] = 1
for f in {f for fs in plates.values() for f in fs} - {"joint_pair"}:
    m0 = trimesh.load(SRC / "stl" / f, force="mesh")
    if f in KEEP:  # pose de conception : base de l'axe / bague à plat, pas l'optimum de surface
        m0.apply_transform(KEEP[f])
        m0.apply_translation(-m0.bounds[0])
        n, c = m0.face_normals, m0.triangles_center
        ov = m0.area_faces[(n[:, 2] < -np.cos(np.radians(45))) & (c[:, 2] > 0.2)].sum()
        m, bed = m0, m0.area_faces[(n[:, 2] < -0.99) & (m0.triangles_center[:, 2] < 0.05)].sum()
    else:
        m, ov, bed = orient(m0)
    m.export(OUT / f"o_{f}")
    orient_report[f] = {"qty": qty[f], "size": m.extents.round(1).tolist(),
                        "overhang_cm2": round(ov / 100, 2), "bed_cm2": round(bed / 100, 2)}


def read_3mf(path):
    z = zipfile.ZipFile(path)
    head = [l for l in z.read("Metadata/plate_1.gcode").decode(errors="replace").splitlines()[:20]
            if l.startswith("; ")]
    info = z.read("Metadata/slice_info.config").decode()
    return head, info


results = {"material": MAT, "orientation": orient_report, "plates": {}}
for plate, files in plates.items():
    models = []
    for f in files:
        src = OUT / "units" / "joint_pair.stl" if f == "joint_pair" else OUT / f"o_{f}"
        models += [str(src)] * qty[f]
    for variant, proc in (("sans_supports", "process.json"), ("supports", "process_support.json")):
        out3mf = OUT / f"{plate}_{variant}_{MAT}.gcode.3mf"
        cmd = [str(BS / "bambu-studio.exe"), "--arrange", "1", "--load-settings",
               f"{OUT / 'machine.json'};{OUT / proc}", "--load-filaments", str(OUT / "filament.json"),
               "--slice", "0", "--export-3mf", str(out3mf)] + models
        r = subprocess.run(cmd, cwd=OUT, capture_output=True, text=True, timeout=1800)
        res = json.loads((OUT / "result.json").read_text(encoding="utf-8"))
        entry = {"return_code": res.get("return_code"), "error": res.get("error_string")}
        if out3mf.exists() and res.get("return_code") == 0:
            head, info = read_3mf(out3mf)
            sps = res["sliced_plates"]
            ft = {}
            for sp in sps:
                for k, v in sp["feature_type_times"].items():
                    ft[k] = ft.get(k, 0) + round(v)
            entry.update({
                "n_plates": len(sps),
                "time_min": round(sum(sp["total_predication"] for sp in sps) / 60, 1),
                "filament_g": round(sum(float(x.split('"')[0])
                                        for x in info.split('key="weight" value="')[1:]), 1),
                "header_plate1": head,
                "support_used": 'key="support_used" value="true"' in info,
                "warnings": [sp.get("warning_message") for sp in sps],
                "slice_warnings": sorted({l.strip() for l in info.splitlines() if "<warning" in l
                                          and "timelapse" not in l}),
                "feature_times_s": ft,
                "n_objects": sum(len(sp["objects"]) for sp in sps),
            })
        results["plates"][f"{plate}/{variant}"] = entry
        print(plate, variant, json.dumps({k: entry.get(k) for k in
                                          ("return_code", "error", "n_plates", "n_objects", "time_min", "filament_g", "support_used", "slice_warnings")},
                                         ensure_ascii=False))
(OUT / f"slice_{MAT}.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(orient_report, indent=1))
