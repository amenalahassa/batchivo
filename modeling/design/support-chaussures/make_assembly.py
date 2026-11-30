"""Écrit sim/assembly.yaml (test d'agencement) depuis exports/pieces.json et codes.yaml."""
import importlib.util
import json
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("m", HERE / "support-chaussures.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
W = m.ROOT / "preflight" / "work" / "support-chaussures"
codes = yaml.safe_load((W / "codes.yaml").read_text(encoding="utf-8"))
code_of = {pc["solids"][0]: pc["code"] for pc in codes["pieces"]}
meta = json.loads((HERE / "exports" / "pieces.json").read_text(encoding="utf-8"))


def pick(lv, kinds, name=None):
    return [code_of[x["i"]] for x in meta if x["level"] == lv and x["kind"] in kinds
            and (name is None or name in x["name"])]


B = m.BOLT
hw = []
# vis du niveau 1 seulement : le test garde la visserie fixe, celle d'un niveau qu'on soulève
# partirait avec lui (assembly.py ne sait pas l'attacher à une pièce)
for lv in range(1):
    zb = lv * m.LH
    for xa in m.XF:
        for ye, sg in ((m.t, 1), (m.D - m.t, -1)):
            # tête dans la poche de la traverse, contre la paroi d'about (option 3 de la revue)
            hw.append({"name": "vis M3x20 traverse", "cylinder": {"d": B["head_d"], "h": B["head_h"],
                       "center": [xa, ye + sg * (m.PW + B["head_h"] / 2), zb + m.z_bolt_c], "axis": [0, 1, 0]}})
    for j in range(2):
        for xe, sgn, i in ((m.XF[j] + m.t / 2, 1, j), (m.XF[j + 1] - m.t / 2, -1, j + 1)):
            yy = next(y for d, y in m.entretoise_bolts(i) if d == sgn)
            hw.append({"name": "vis M3x20 entretoise", "cylinder": {"d": B["head_d"], "h": B["head_h"],
                       "center": [xe + sgn * (6 + B["head_h"] / 2), yy, zb + m.z_bolt_e], "axis": [1, 0, 0]}})

frame = ["montant", "montant haut", "traverse extérieure", "traverse milieu", "entretoise"]
flex_lv = {lv: pick(lv, ["traverse extérieure", "traverse milieu"]) for lv in range(1, m.NL + 1)}
seq = []
for lv in range(1, m.NL + 1):
    st = {"name": f"cadre du niveau {lv} (vissé à plat, puis posé)", "parts": pick(lv, frame)}
    if lv > 1:
        st |= {"removable": True, "gesture": "soulever le niveau (après avoir écarté les 2 clips)",
               "path": [{"translate": [0, 0, 40]}], "flex": pick(lv - 1, ["montant"], "avant")}
    seq.append(st)
    for code in pick(lv, ["tuile de côté"]) + pick(lv, ["tuile avant/arrière"]):
        seq.append({"name": f"tuile {code} (niveau {lv})", "parts": [code], "removable": True,
                    "gesture": "poser par le dessus (côtés d'abord, puis avant et arrière sur leurs coins)", "path": [{"translate": [0, 0, 60]}]})
    for code in pick(lv, ["barque"]):
        seq.append({"name": f"barque {code} (niveau {lv})", "parts": [code], "removable": True,
                    "gesture": "tirer vers soi ; à la butée, appuyer sur la languette, finir de tirer",
                    "path": [{"translate": [0, -270, 0]}], "flex": flex_lv[lv]})
    for code in pick(lv, ["latte"]):
        seq.append({"name": f"latte {code} (niveau {lv})", "parts": [code], "removable": True,
                    "gesture": "soulever", "path": [{"translate": [0, 0, 30]}]})
    if lv < m.NL:
        for code in pick(lv, ["goujon"]):
            seq.append({"name": f"goujon {code}", "parts": [code], "removable": True,
                        "gesture": "enfoncer dans le montant", "path": [{"translate": [0, 0, 40]}]})
    if lv == 1:
        for code in pick(1, ["panier"]):
            out = -1 if "gauche" in next(x["name"] for x in meta if code_of[x["i"]] == code) else 1
            seq.append({"name": f"panier {code}", "parts": [code], "removable": True,
                        "gesture": "soulever de 3 cm puis écarter", "path": [{"translate": [0, 0, 30]},
                                                                          {"translate": [out * 60, 0, 0]}]})

cfg = {"step": "../exports/support-chaussures.step", "codes": "../../../../preflight/work/support-chaussures/codes.yaml",
       "erode_mm": 0.1, "step_mm": 1.0, "step_deg": 1.0, "free_travel_mm": 40, "hardware": hw,
       "sequence": seq}
(HERE / "sim" / "assembly.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
print(len(seq), "étapes,", len(hw), "têtes de vis")
