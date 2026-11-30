"""Configurations de simulation du support à chaussures (/preflight simulate, sim.py).

Meuble posé au sol, dos au mur, non fixé (`standing`, `wall`). Les lattes, barques et paniers
sont des corps à part (`detach`) ; chaque barque coulisse dans son cadre (`sliders`, course de
tray_travel jusqu'à la butée ergot/talon). Plan validé par l'utilisateur le 2026-11-30 :
bottes posées, tirer la barque, basculement, botte qui tombe.

Sorties : sim_bottes.yaml (bottes posées, tirer, basculer) et sim_chute.yaml (botte qui tombe).
Usage : python make_sim.py
"""

import json
from pathlib import Path

import numpy as np
import trimesh
import yaml

HERE = Path(__file__).resolve().parent
EX = HERE.parent / "exports"
W = HERE.parents[3] / "preflight" / "work" / "support-chaussures"
P = yaml.safe_load((W / "params.yaml").read_text(encoding="utf-8"))
PIECES = json.loads((EX / "pieces.json").read_text(encoding="utf-8"))
SAFETY_F = yaml.safe_load((HERE.parents[3] / "preflight" / "atelier.yaml").read_text(encoding="utf-8"))[
    "safety_policy"]["factor_by_duration"]
CHECK_PLATES = json.loads((W / "slice" / "check_plates.json").read_text(encoding="utf-8"))

CODE = {i: pc["code"] for pc in yaml.safe_load((W / "codes.yaml").read_text(encoding="utf-8"))["pieces"]
        for i in pc["solids"]}
LB = 0.45359237              # kg par livre
LBF = 4.4482216              # N par livre-force
ASTM = "ASTM F2057-23 (CPSC, Clothing Storage Units)"


def bounds(i):
    return trimesh.load(EX / f"{i:03d}.stl").bounds


def mass_factor():
    """Grammes tranchés des pièces (sans bordure ni purge) / (volume × densité)."""
    rack = [p for p in CHECK_PLATES["plates"] if not p["file"].startswith("eprouv")]
    g = sum(p["grams"] for p in rack) - sum(sum(p["waste_g"].values()) for p in rack)
    v = sum(p["volume_cm3"] for p in PIECES)
    return round(g / (v * 1.27), 3), round(g, 1)


def base_cfg():
    labels = {f"{p['volume_cm3']:.2f}": p["kind"] for p in PIECES}
    mf, grams = mass_factor()
    ymax = max(bounds(p["i"])[1][1] for p in PIECES if p["kind"] == "montant")
    frame = {"solid": 0}                                     # montant avant gauche : corps du cadre
    trays = [p for p in PIECES if p["kind"] == "barque"]
    d = P["design"]
    tray_l, tray_w = P["tray"]
    water_l = (tray_l - 2 * P["tray_wall"]) * (tray_w - 2 * P["tray_wall"]) * \
        (P["tray_h"] - d["tray_bottom"]) / 1e6               # litres jusqu'au bord
    tray_g = next(p["volume_cm3"] for p in trays) * 1.27 * mf
    att = []
    for t in trays:
        lo, hi = bounds(t["i"])
        att.append({"name": f"eau {t['name']}", "body": {"solid": t["i"]},
                    "point_mm": [round((lo[0] + hi[0]) / 2, 1), round((lo[1] + hi[1]) / 2, 1),
                                 round(lo[2] + d["tray_bottom"] + (P["tray_h"] - d["tray_bottom"]) / 2, 1)],
                    "mass_kg": {"value": round(water_l, 3), "provenance": "measured",
                                "source": "calcul : intérieur de la barque jusqu'au bord, eau 1 kg/L"}})
    return {
        "name": "support-chaussures", "variant": "v2.2",
        "check": {"review_id": "d34238bb-34e5-44fd-bc1d-7117181455e8", "validated": True,
                  "validated_on": "2026-11-30", "by": "utilisateur (« tout est valide »)"},
        "source": "../exports/support-chaussures.step", "source_version": "commit 7cec219 (fente 1 mm)",
        "out": "out", "labels": labels,
        "fuse_distance_mm": {"value": 0.25, "provenance": "policy",
                             "source": "jeu de montage 0,2 mm (fit.slide.clearance) : goujons et tuiles posés = cadre"},
        "self_collision": True,
        "pivot_gap_max_mm": {"value": 1.0, "provenance": "policy", "source": "jeu maximal d'une liaison"},
        "density_g_cm3": {"value": 1.27, "provenance": "observed", "source": "profil filament PETG Bambu"},
        "mass_factor": {"value": mf, "provenance": "measured",
                        "source": f"{grams} g tranchés (28 plateaux, hors bordure et purge) / volume × densité"},
        "friction": {"value": 0.3, "provenance": "assumed",
                     "source": "PLA statique 0,12–0,38 (Tribology in Industry 2024) ; PETG et semelle [À PRÉCISER]"},
        "coacd_threshold": 0.04, "coacd_bodies": {"montant": {"threshold": 0.02, "max_hulls": 160}},
        "timestep_s": 0.0005,
        "detach": ["latte", "barque", "panier"],   # posées, jamais fusionnées
        "standing": True,
        "wall": {"point_mm": [0, round(float(ymax) + 0.5, 1), 0], "normal": [0, -1, 0]},
        "tilt_body": frame, "grip": {"body": frame, "point_mm": [0, 150, 200]},
        "sliders": [{"name": f"n{t['level']}_" + t["name"].replace(" ", "_"), "body": {"solid": t["i"]}, "parent": frame,
                     "axis": [0, -1, 0], "range_mm": [0, P["tray_travel"]], "damping": 0.5,
                     # frottement de glissement = μ × poids de la barque pleine (μ supposé, ci-dessus)
                     "frictionloss_n": round(0.3 * (tray_g / 1000 + water_l) * 9.81, 2)}
                    for t in trays],
        "attached_masses": att,
        # paniers accrochés aux queues d'aronde : soudés au cadre (enveloppes trop grossières pour
        # un jeu de 0,2 mm)
        # lattes posées entre leurs plots : soudées au cadre, la force de la soudure = charge de la latte
        "welds": [{"name": f"{CODE[p['i']]} {p['name']} n{p['level']}", "a": {"solid": p["i"]}, "b": frame}
                  for p in PIECES
                  if p["kind"] in ("panier", "latte")],
        "video": {"fps": 30, "width": 1280, "height": 720, "azimuth": 220, "elevation": -18,
                  "distance_factor": 2.2},
    }


def boots(levels=(1, 2), bays=("gauche", "droite"), lift_mm=2.0, only_one=False):
    """Une paire de bottes par baie : deux pavés côte à côte sur les lattes (params boot, boot_mass_kg)."""
    bw, bl, bh = P["boot"]
    out = []
    for lv in levels:
        for bay in bays:
            sl = [p for p in PIECES if p["kind"] == "latte" and p["level"] == lv and bay in p["name"]]
            b = np.array([bounds(p["i"]) for p in sl])
            x0, x1 = b[:, 0, 0].min(), b[:, 1, 0].max()
            y0, y1 = b[:, 0, 1].min(), b[:, 1, 1].max()
            ztop = b[:, 1, 2].max()
            xc, yc = (x0 + x1) / 2, (y0 + y1) / 2
            for k, dx in enumerate((-(bw / 2 + 5), bw / 2 + 5)):
                out.append({"name": f"botte n{lv} {bay} {k + 1}", "shape": "box", "size_mm": [bw, bl, bh],
                            "pos_mm": [round(xc + dx, 1), round(yc, 1), round(ztop + bh / 2 + lift_mm, 1)],
                            "friction": {"value": 0.5, "provenance": "assumed", "source": "semelle sur PETG [À PRÉCISER]"},
                            "mass_kg": {"value": P["boot_mass_kg"], "provenance": "assumed",
                                        "source": "params boot_mass_kg : 7,5 kg par plateau / 4 bottes (fiche d'intention, estimée)"}})
            if only_one:
                return out
    return out


def lip_point(tray_i):
    lo, hi = bounds(tray_i)
    return [round((lo[0] + hi[0]) / 2, 1), round(lo[1] - P["design"]["lip"]["d"] / 2, 1), round(hi[2] - 5, 1)]


PETG = {"E_mpa": {"value": 2116.8, "provenance": "observed",
                  "source": "PolyLite PETG TDS V5.4, module d'Young XY (ISO 527) ; kb/materials.yaml"},
        "nu": {"value": 0.35, "provenance": "assumed", "source": "polymère amorphe, valeur usuelle [À PRÉCISER]"},
        "strength_z_mpa": {"value": 42.8, "provenance": "observed",
                           "source": "PolyLite PETG TDS V5.4, traction Z (prudent : la flexion d'une pièce à plat "
                                     "charge le plan des couches, 50,8 MPa XY)"},
        "mesh_mm": 1.5}
SAFETY = "preflight/atelier.yaml safety_policy.factor_by_duration"


def weld_name(p):
    return f"{CODE[p['i']]} {p['name']} n{p['level']}"


def fea_jobs(scenarios, duration, factor):
    """Latte (pièce identique partout : la plus chargée) et traverse du milieu (somme des demi-lattes
    qui y appuient, par niveau). Appuis = surfaces de pose réelles (slat_bearing, bouts de traverse)."""
    bear = P["slat_bearing"]
    slats = [p for p in PIECES if p["kind"] == "latte"]
    s = next(p for p in slats if p["level"] == 1 and p["name"] == "latte 2 baie gauche")
    (x0, y0, z0), (x1, y1, z1) = bounds(s["i"])
    xc = (x0 + x1) / 2
    lf = {"value": factor, "provenance": "policy", "source": f"{SAFETY}.{duration}"}
    jobs = [dict(PETG, name=f"latte ({duration})", volume_cm3=s["volume_cm3"],
                 near_mm=[round(float(xc), 1), round(float((y0 + y1) / 2), 1), round(float((z0 + z1) / 2), 1)],
                 fixed_box_mm=[[[x0 - 1, y0 - 1, z0 - 0.5], [x0 + bear, y1 + 1, z0 + 0.5]],
                               [[x1 - bear, y0 - 1, z0 - 0.5], [x1 + 1, y1 + 1, z0 + 0.5]]],
                 # un talon (≈ 4 cm) au milieu de la portée : le cas le plus défavorable en flexion
                 load_box_mm=[[xc - 20, y0 - 1, z1 - 0.5], [xc + 20, y1 + 1, z1 + 0.5]],
                 direction=[0, 0, -1], force_from_weld=[weld_name(p) for p in slats], combine="max",
                 from_scenarios=scenarios, load_factor=lf)]
    for lv in (1, 2):
        t = next(p for p in PIECES if p["kind"] == "traverse milieu" and p["level"] == lv)
        (a0, b0, c0), (a1, b1, c1) = bounds(t["i"])
        jobs.append(dict(PETG, name=f"traverse milieu n{lv} ({duration})", volume_cm3=t["volume_cm3"],
                         near_mm=[round(float((a0 + a1) / 2), 1), round(float((b0 + b1) / 2), 1),
                                  round(float((c0 + c1) / 2), 1)],
                         # vissée aux montants avant et arrière : faces de bout encastrées
                         fixed_box_mm=[[[a0 - 1, b0 - 0.5, c0 - 1], [a1 + 1, b0 + 0.5, c1 + 1]],
                                       [[a0 - 1, b1 - 0.5, c0 - 1], [a1 + 1, b1 + 0.5, c1 + 1]]],
                         load_box_mm=[[a0 - 1, b0 + 8, c1 - 0.5], [a1 + 1, b1 - 8, c1 + 0.5]],
                         direction=[0, 0, -1],
                         force_from_weld=[weld_name(p) for p in slats if p["level"] == lv],
                         share={"value": 0.5, "provenance": "measured",
                                "source": "latte sur deux appuis, charge au milieu : chaque bout en porte la moitié"},
                         from_scenarios=scenarios, load_factor=lf))
    return jobs


def dump(cfg, name):
    """YAML sans types numpy (float64 → float)."""
    clean = json.loads(json.dumps(cfg, default=float))
    (HERE / name).write_text(yaml.safe_dump(clean, allow_unicode=True, sort_keys=False), encoding="utf-8")


def main():
    tray1 = next(p for p in PIECES if p["kind"] == "barque" and p["level"] == 1 and "gauche" in p["name"])
    tray2 = next(p for p in PIECES if p["kind"] == "barque" and p["level"] == 2 and "gauche" in p["name"])
    pull = {"value": round(10 * LBF, 1), "provenance": "policy",
            "source": f"{ASTM} : force horizontale de 10 lbf au point de prise le plus haut"}
    speed = {"value": 300, "provenance": "policy",
             "source": "banc d'essai de tiroirs EN 15338 : jusqu'à 0,3 m/s (Hegewald & Peschke)"}
    hang = {"value": round(60 * LB * 9.81, 1), "provenance": "policy",
            "source": f"{ASTM} : 60 lb accrochés à l'avant de l'élément ouvert le plus défavorable"}
    top_post = max((p for p in PIECES if p["kind"] in ("montant haut",)), key=lambda p: bounds(p["i"])[1][2])
    ztop = float(bounds(top_post["i"])[1][2])

    cfg = base_cfg()
    cfg["payloads"] = boots()
    # bottes posées sur les lattes seulement (les enveloppes du cadre débordent des plots)
    cfg["exclude"] = [[f"pl_{b['name']}", {"solid": 0}] for b in cfg["payloads"]]
    cfg["payload_lost_mm"] = {"value": 30, "provenance": "policy", "source": "botte sortie de sa baie"}
    pull_tray = lambda tr: {"body": {"solid": tr["i"]}, "dir": [0, -1, 0], "force_n": pull,  # noqa: E731
                            "speed_mm_s": speed, "point_mm": lip_point(tr["i"]), "ramp_s": 0.1}
    cfg["scenarios"] = {
        "bottes_posees": {"settle_s": 0.6, "duration_s": 1.0},
        "tirer_barque_bas": {"settle_s": 0.6, "duration_s": 1.2, "push": [pull_tray(tray1)]},
        "tirer_barque_haut": {"settle_s": 0.6, "duration_s": 1.2, "push": [pull_tray(tray2)]},
        "basculer_tirer_haut": {"settle_s": 0.6, "duration_s": 1.5, "without_payloads": True,
                                "push": [{"body": {"solid": 0}, "dir": [0, -1, 0], "force_n": pull,
                                          "point_mm": [0, 0, round(ztop, 1)], "ramp_s": 0.3}]},
        "basculer_60lb_barque_haute": {"settle_s": 0.6, "duration_s": 2.0, "without_payloads": True,
                                       "push": [pull_tray(tray2),
                                                {"body": {"solid": tray2["i"]}, "dir": [0, 0, -1], "force_n": hang,
                                                 "point_mm": lip_point(tray2["i"]), "start_s": 0.9, "ramp_s": 0.3}]},
    }
    # tirer la barque fait partie de l'usage courant ; le basculement (meuble couché) non
    cfg["fea"] = fea_jobs(["bottes_posees", "tirer_barque_bas", "tirer_barque_haut"], "permanent",
                          SAFETY_F["permanent"])
    cfg["out"] = "out"
    dump(cfg, "sim_bottes.yaml")

    drop = base_cfg()
    h = {"value": 50, "provenance": "assumed", "source": "botte lâchée juste au-dessus des lattes [À PRÉCISER]"}
    drop["payloads"] = [dict(b, pos_mm=[b["pos_mm"][0], b["pos_mm"][1], round(b["pos_mm"][2] + h["value"], 1)],
                             drop_mm=h["value"])
                        # niveau haut : ouvert au-dessus (au niveau bas, la barque du dessus est à
                        # moins de 5 cm des bottes : on les glisse, on ne les lâche pas)
                        for b in boots(levels=(2,), bays=("gauche",))]
    drop["drop_height_mm"] = h
    drop["exclude"] = [[f"pl_{b['name']}", {"solid": 0}] for b in drop["payloads"]]
    drop["scenarios"] = {"botte_tombe": {"settle_s": 0.0, "duration_s": 0.6, "record_from_start": True}}
    # choc sur une latte : force par l'énergie (botte entière sur une latte, talon au milieu), pas
    # par le pic de contact du solveur (il dépend de sa raideur de contact)
    lat = fea_jobs(["botte_tombe"], "shock", SAFETY_F["shock"])[0]
    for k in ("force_from_weld", "combine", "from_scenarios"):
        lat.pop(k)
    lat["drop"] = {"mass_kg": {"value": P["boot_mass_kg"], "provenance": "assumed",
                               "source": "params boot_mass_kg (une botte entière sur une latte : borne haute)"},
                   "height_mm": h}
    drop["fea"] = [lat]
    drop["out"] = "out_chute"
    dump(drop, "sim_chute.yaml")
    print("sim_bottes.yaml, sim_chute.yaml ; facteur de masse", cfg["mass_factor"]["value"])


if __name__ == "__main__":
    main()
