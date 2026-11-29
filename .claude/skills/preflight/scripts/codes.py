"""Préflight : nom et code de chaque sous-modèle, pièce imprimée et corps CAO (kb/nomenclature.md).

Un code se lit, se tape et ne change pas : l'utilisateur écrit « PSV3-P03.2:col » dans la revue et
l'agent sait de quoi il parle. Les codes vivent dans `work/<slug>/codes.yaml`. Une nouvelle version
de la CAO garde les codes des pièces retrouvées. Les pièces nouvelles prennent le numéro suivant,
et les codes des pièces disparues sont retirés, jamais réutilisés.

Sous-commandes :

  inventory <source.step> --labels labels.json --out inventory.json
      Un enregistrement par solide : index, libellé (volume → nom, comme sim.yaml), volume,
      centre, boîte. Avec build123d. Pour une source Fusion, préférer l'inventaire du MCP Fusion
      (chemin d'occurrence = sous-modèle, nom du corps).
  assign --inventory inventory.json [--units units.json] --model PSV3 --name "Porte-sac v3"
         [--previous codes.yaml] [--front -y] --out codes.yaml
      Attribue ou retrouve les codes. `units.json` (print_units) regroupe les solides en pièces
      imprimées ; sans lui, un solide = une pièce.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import yaml

AXES = {"x": 0, "y": 1, "z": 2}


def model_code(slug: str) -> str:
    """« porte-sac-v3 » → « PSV3 » : initiales des mots, chiffres gardés, 2 à 6 caractères."""
    words = [w for w in re.split(r"[^A-Za-z0-9]+", slug) if w]
    code = ""
    for w in words:
        code += w if w[0].isdigit() or re.fullmatch(r"v\d+", w, re.I) else w[0]
    code = re.sub(r"[^A-Za-z0-9]", "", code).upper()[:6]
    return code if len(code) >= 2 else (slug.upper() + "XX")[:2]


def position_words(c, centre, half, front="-y", tol=0.15):
    """Mots de position lisibles (avant/arrière, gauche/droite, haut/bas) d'un centre de pièce.

    `front` : direction de l'avant du modèle (ex. « -y »). Un écart de moins de `tol` × demi-
    dimension compte comme centré et ne donne pas de mot."""
    sign = -1 if front.startswith("-") else 1
    fa = AXES[front[-1]]
    side = [a for a in (0, 1) if a != fa][0] if fa != 2 else 0
    words = []
    d = (np.asarray(c, float) - np.asarray(centre, float)) / np.maximum(np.asarray(half, float), 1e-9)
    if abs(d[2]) > tol:
        words.append("haut" if d[2] > 0 else "bas")
    if abs(d[fa]) > tol:
        words.append("avant" if d[fa] * sign > 0 else "arrière")
    if abs(d[side]) > tol:
        words.append("droite" if d[side] > 0 else "gauche")
    return words


def _relative_words(items, key_label, front):
    """Mots de position de chaque élément par rapport aux autres du même type (les 4 bras entre
    eux, les 6 axes d'une pièce entre eux). Un élément seul de son type n'a pas de mot."""
    words = {}
    kinds = {}
    for k, it in enumerate(items):
        kinds.setdefault(it[key_label], []).append(k)
    for ks in kinds.values():
        if len(ks) < 2:
            continue
        cs = np.array([items[k]["centroid_mm"] for k in ks], float)
        centre = (cs.min(axis=0) + cs.max(axis=0)) / 2
        half = (cs.max(axis=0) - cs.min(axis=0)) / 2
        half = np.where(half < 1.0, np.inf, half)  # écart < 1 mm sur un axe : pas de mot pour cet axe
        fa = AXES[front[-1]]
        for k in ks:
            w = position_words(items[k]["centroid_mm"], centre, half, front, tol=0.1)
            d = (items[k]["centroid_mm"][fa] - centre[fa]) / half[fa]
            if np.isfinite(half[fa]) and abs(d) <= 0.1:
                w.insert(1 if w[:1] in (["haut"], ["bas"]) else 0, "milieu")
            words[k] = w
    return words


def _signature(rec):
    return (rec["label"], round(rec["volume_cm3"], 2))


def _match(prev_items, rec, used, tol_mm=5.0):
    """Code d'une pièce de la version précédente : même chemin Fusion, sinon même libellé et
    volume au plus près du centre (la pose peut avoir changé : on prend le plus proche)."""
    if rec.get("path"):
        for it in prev_items:
            if it.get("path") == rec["path"] and it["code"] not in used:
                return it["code"]
    cands = [it for it in prev_items if it["code"] not in used
             and (it.get("label"), round(it.get("volume_cm3", -1), 2)) == _signature(rec)]
    if not cands:
        # pièce retouchée (volume changé) : même libellé, centre proche, sans ambiguïté
        same = [it for it in prev_items if it["code"] not in used and it.get("label") == rec["label"]]
        near = sorted(same, key=lambda it: np.linalg.norm(np.subtract(it["centroid_mm"], rec["centroid_mm"])))
        if not near:
            return None
        d0 = np.linalg.norm(np.subtract(near[0]["centroid_mm"], rec["centroid_mm"]))
        d1 = np.linalg.norm(np.subtract(near[1]["centroid_mm"], rec["centroid_mm"])) if len(near) > 1 else np.inf
        if len(near) == 1:
            return near[0]["code"] if d0 <= tol_mm * 20 else None   # seule de son type
        return near[0]["code"] if d0 <= tol_mm * 4 and d1 > 2 * d0 + tol_mm else None
    best = min(cands, key=lambda it: np.linalg.norm(np.subtract(it["centroid_mm"], rec["centroid_mm"])))
    if len(cands) > 1 and np.linalg.norm(np.subtract(best["centroid_mm"], rec["centroid_mm"])) > tol_mm * 20:
        return None  # plusieurs candidats tous loin : ambigu, nouveau code
    return best["code"]


def assign(inventory, units=None, model=None, name=None, previous=None, front="-y"):
    """Construit codes.yaml (dict) : modèle, sous-modèles, pièces imprimées, corps CAO."""
    solids = inventory["solids"]
    prev = previous or {}
    model = model or prev.get("model", {}).get("code") or model_code(inventory.get("slug", "modele"))
    retired = set(prev.get("retired", []))
    lo = np.min([s["bbox_mm"][0] for s in solids], axis=0)
    hi = np.max([s["bbox_mm"][1] for s in solids], axis=0)
    centre, half = (lo + hi) / 2, (hi - lo) / 2

    groups = [u["idx"] for u in units["units"]] if units else [[s["index"]] for s in solids]
    by_index = {s["index"]: s for s in solids}
    prev_pieces = prev.get("pieces", [])
    used, pieces = set(retired), []
    nums = [int(re.search(r"-P(\d+)$", p["code"]).group(1)) for p in prev_pieces] + \
           [int(re.search(r"-P(\d+)$", c).group(1)) for c in retired if re.search(r"-P(\d+)$", c)]
    nxt = max(nums, default=0) + 1

    for g in groups:
        members = [by_index[i] for i in g]
        vol = sum(m["volume_cm3"] for m in members)
        cen = np.average([m["centroid_mm"] for m in members], axis=0, weights=[m["volume_cm3"] for m in members])
        main = max(members, key=lambda m: m["volume_cm3"])
        rec = {"label": "+".join(sorted({m["label"] for m in members})), "volume_cm3": round(vol, 2),
               "centroid_mm": np.round(cen, 1).tolist(), "path": main.get("path")}
        code = _match(prev_pieces, rec, used)
        if code is None:
            code = f"{model}-P{nxt:02d}"
            nxt += 1
        used.add(code)
        kinds = sorted({m["label"] for m in members}, key=lambda k: -sum(x["volume_cm3"] for x in members if x["label"] == k))
        pos = position_words(cen, centre, half, front)
        piece_name = (kinds[0] if len(kinds) == 1 else f"{kinds[0]} avec {', '.join(kinds[1:])}")
        piece_name = piece_name[0].upper() + piece_name[1:]
        rec["kind"] = piece_name
        prev_piece = next((p for p in prev_pieces if p["code"] == code), {})
        bodies, prev_bodies = [], prev_piece.get("bodies", [])
        bused = set()
        bnums = [int(b["code"].rsplit(".", 1)[1]) for b in prev_bodies]
        bnxt = max(bnums, default=0) + 1
        for m in sorted(members, key=lambda m: (-m["volume_cm3"], m["index"])):
            brec = {"label": m["label"], "volume_cm3": round(m["volume_cm3"], 2), "centroid_mm": m["centroid_mm"],
                    "path": m.get("path")}
            bcode = _match(prev_bodies, brec, bused)
            if bcode is None:
                bcode = f"{code}.{bnxt}"
                bnxt += 1
            bused.add(bcode)
            bodies.append({"code": bcode, "name": m["label"], "solid_index": m["index"], **brec})
        bw = _relative_words(bodies, "name", front)
        for k, b in enumerate(bodies):
            if bw.get(k):
                b["name"] = f"{b['name']} ({' '.join(bw[k])})"
        pieces.append({"code": code, "name": prev_piece.get("name") if prev_piece.get("name_locked") else piece_name,
                       "_global_pos": pos,
                       "name_locked": bool(prev_piece.get("name_locked")),
                       **rec, "solids": sorted(g), "bodies": bodies})

    # nom des pièces : position parmi les pièces du même type, sinon position dans le modèle
    pw = _relative_words(pieces, "kind", front)
    for k, p in enumerate(pieces):
        words = pw.get(k) if k in pw else p["_global_pos"]
        if not p["name_locked"] and words:
            p["name"] = f"{p['name']} ({' '.join(words)})"
        del p["_global_pos"]

    # sous-modèles : premier niveau du chemin Fusion de la pièce, sinon aucun
    subs, prev_subs = {}, {s["name"]: s["code"] for s in prev.get("submodels", [])}
    snxt = max([int(c.rsplit("S", 1)[1]) for c in prev_subs.values()], default=0) + 1
    for p in pieces:
        root = (p.get("path") or "").split("/")[0] or None
        if root is None:
            continue
        if root not in subs:
            code = prev_subs.get(root) or f"{model}-S{snxt}"
            if code == f"{model}-S{snxt}":
                snxt += 1
            subs[root] = {"code": code, "name": root, "pieces": []}
        subs[root]["pieces"].append(p["code"])
        p["submodel"] = subs[root]["code"]

    # sous-modèles définis à la main (manual: true) : gardés, réduits aux pièces encore présentes
    present = {p["code"] for p in pieces}
    for sm in prev.get("submodels", []):
        if sm.get("manual"):
            keep = [c for c in sm.get("pieces", []) if c in present]
            subs[sm["code"]] = {**sm, "pieces": keep}
            for p in pieces:
                if p["code"] in keep:
                    p["submodel"] = sm["code"]

    gone = [p["code"] for p in prev_pieces if p["code"] not in present]
    res = {"model": {"code": model, "name": name or prev.get("model", {}).get("name") or inventory.get("slug")},
            "front": front, "submodels": list(subs.values()), "pieces": pieces,
            "retired": sorted(retired | set(gone)),
            "how_to_reference": f"{model}-P03 = pièce imprimée, {model}-P03.2 = corps dans la pièce, "
                                f"{model}-P03.2:col = zone nommée, {model}-S1 = sous-modèle, "
                                f"{model}-T01 = éprouvette d'essai"}
    # clés tenues à la main (éprouvettes, correspondance avec la revue…) : conservées telles quelles
    for k, v in prev.items():
        res.setdefault(k, v)
    return res


def inventory_from_step(path, labels):
    from build123d import import_step

    sol = import_step(str(path)).solids()
    out = []
    for i, s in enumerate(sol):
        b = s.bounding_box()
        c = s.center()
        out.append({"index": i, "label": labels.get(f"{s.volume / 1000:.2f}", f"solide{i}"),
                    "volume_cm3": round(s.volume / 1000, 3), "centroid_mm": [round(c.X, 2), round(c.Y, 2), round(c.Z, 2)],
                    "bbox_mm": [[round(b.min.X, 2), round(b.min.Y, 2), round(b.min.Z, 2)],
                                [round(b.max.X, 2), round(b.max.Y, 2), round(b.max.Z, 2)]]})
    return {"source": str(path), "solids": out}


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="codes.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("inventory")
    a.add_argument("step")
    a.add_argument("--labels")
    a.add_argument("--slug")
    a.add_argument("--out", required=True)
    b = sub.add_parser("assign")
    b.add_argument("--inventory", required=True)
    b.add_argument("--units")
    b.add_argument("--model")
    b.add_argument("--name")
    b.add_argument("--previous")
    b.add_argument("--front", default="-y")
    b.add_argument("--out", required=True)
    b.add_argument("--force", action="store_true",
                   help="écrire même si plus de la moitié des codes précédents seraient retirés")
    args = ap.parse_args(argv)
    if args.cmd == "inventory":
        labels = json.loads(Path(args.labels).read_text(encoding="utf-8")) if args.labels else {}
        inv = inventory_from_step(args.step, labels)
        inv["slug"] = args.slug or Path(args.step).stem
        Path(args.out).write_text(json.dumps(inv, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"{len(inv['solids'])} solides → {args.out}")
        return 0
    inv = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
    units = json.loads(Path(args.units).read_text(encoding="utf-8")) if args.units else None
    prev = yaml.safe_load(Path(args.previous).read_text(encoding="utf-8")) if args.previous and Path(args.previous).exists() else None
    res = assign(inv, units, args.model, args.name, prev, args.front)
    if prev and not args.force:
        before = {p["code"] for p in prev.get("pieces", [])}
        lost = before - {p["code"] for p in res["pieces"]}
        if before and len(lost) * 2 > len(before):
            # Presque toujours un inventaire sans étiquettes (--labels oublié) : les pièces ne se
            # reconnaissent plus et tout serait renuméroté, codes d'origine retirés pour toujours.
            print(f"refusé : {len(lost)} codes sur {len(before)} seraient retirés "
                  f"({', '.join(sorted(lost))}). Vérifie l'inventaire (--labels) ; --force pour "
                  "écrire quand même.", file=sys.stderr)
            return 2
    Path(args.out).write_text(yaml.safe_dump(res, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    for p in res["pieces"]:
        print(p["code"], p["name"], "·", ", ".join(f"{b['code']} {b['name']}" for b in p["bodies"]))
    if res["retired"]:
        print("codes retirés :", ", ".join(res["retired"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
