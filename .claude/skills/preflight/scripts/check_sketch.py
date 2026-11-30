"""Contrôle automatique d'un croquis de concept multi-vues (étape /preflight sketch).

Le script de croquis doit définir, au niveau module :
  VIEWS = {
    "face":   {"axes": ("X", "Z"), "parts": {nom: Sketch}, "objects": {nom: Sketch}},
    "dessus": {"axes": ("X", "Y"), ...},
    "cote":   {"axes": ("Y", "Z"), ...},
  }
  FOLDED = {...même forme, état replié...} ou None
  SERVES = {"R1": ["nom_piece", ...], ...}     # quelle pièce sert chaque exigence
  HANDLE = "nom_piece" ou None                 # pièce par laquelle on porte l'objet
  FRAME = {"mass_kg": 0.8, "cg": (x, y)}       # masse et CdG (vue de dessus) du produit lui-même ;
                                               # K6 l'ajoute aux objets. Absent : K6 signale qu'il
                                               # ne compte que les objets (K6_frame_ignored)
  OPEN_ITEMS = ["cote ou choix encore ouvert", ...]
Dans chaque vue, le x et le y du Sketch correspondent aux axes monde donnés par "axes".
Les noms d'objets reprennent ceux de cases.yaml (suffixe _1, _2... pour les objets en plusieurs exemplaires).

Les vues verticales (axes (?, "Z")) sont des COUPES au plan médian des objets : une paroi qui entoure
un objet apparaît à côté de lui, pas devant. Une interférence n'est comptée que si le recouvrement
existe dans toutes les vues où les deux éléments figurent.

Usage :
  python check_sketch.py <case_id> <script.py> [--png out.png]          (banc : cases.yaml à côté)
  python check_sketch.py --reqs <sketch_reqs.yaml> <script.py> [--png out.png]   (projet Préflight)
Un sketch_reqs.yaml a la forme d'un cas : bed_mm, objects, requirements, implicit.
"""
import json
import math
import runpy
import sys
from pathlib import Path

import yaml
from build123d import Sketch

HERE = Path(__file__).parent
_cases = HERE / "cases.yaml"
CASES = yaml.safe_load(_cases.read_text(encoding="utf-8")) if _cases.exists() else {"bed_mm": 256, "cases": {}}
CONTACT_MM2 = 1.0     # recouvrement toléré (contact)
WALL_GAP = 3.0        # une paroi « retient » si elle est à moins de 3 mm du flanc de l'objet
VIEW_TOL = 1.0        # cohérence des vues, mm


def bb(s):
    b = s.bounding_box()
    return b.min.X, b.min.Y, b.max.X, b.max.Y


def overlap_area(a, b):
    ba, bb_ = bb(a), bb(b)
    if ba[2] <= bb_[0] or bb_[2] <= ba[0] or ba[3] <= bb_[1] or bb_[3] <= ba[1]:
        return 0.0
    try:
        inter = a & b
        return sum(f.area for f in inter.faces()) if inter is not None else 0.0
    except Exception:
        return math.nan


def base_name(n):
    head, _, tail = n.rpartition("_")
    return head if tail.isdigit() and head else n


def strip_top(parts, x0, x1, y0, y1):
    """Haut de la paroi dans la bande [x0, x1] × [y0, y1] (hauteur de l'objet).
    Une paroi doit partir de la moitié basse de l'objet : une barre au-dessus ne retient rien."""
    from build123d import BuildSketch, Rectangle, Locations, Align
    best = None
    for p in parts.values():
        px0, py0, px1, py1 = bb(p)
        if px1 < x0 or px0 > x1 or py1 <= y0 or py0 >= y1:
            continue
        with BuildSketch() as s:
            with Locations((x0, y0)):
                Rectangle(x1 - x0, y1 - y0, align=(Align.MIN, Align.MIN))
        try:
            inter = p & s.sketch
            fs = list(inter.faces()) if inter is not None else []
        except Exception:
            fs = []
        for f in fs:
            fb = f.bounding_box()
            if f.area > 0.5 and fb.min.Y <= y0 + 0.5 * (y1 - y0):
                top = fb.max.Y
                best = top if best is None else max(best, top)
    return best


def check(case_id, script, png=None, case=None):
    case = case or CASES["cases"][case_id]
    bed = case.get("bed_mm", CASES.get("bed_mm", 256))
    ns = runpy.run_path(str(script), run_name="__bench__")
    views = ns["VIEWS"]
    serves = ns.get("SERVES", {})
    folded = ns.get("FOLDED")
    handle = ns.get("HANDLE")
    frame = ns.get("FRAME")
    open_items = ns.get("OPEN_ITEMS", [])
    r = {"case": case_id, "script": str(script)}

    all_parts = set().union(*[set(v["parts"]) for v in views.values()])
    all_objs = set().union(*[set(v.get("objects", {})) for v in views.values()])

    # K1 couverture des exigences explicites
    cov = {}
    for rid, req in case["requirements"].items():
        names = [n for n in serves.get(rid, []) if n in all_parts]
        ok = bool(names)
        if req.get("object"):
            ok = ok and any(base_name(o) == req["object"] for o in all_objs)
        if req.get("kind") == "fold":
            ok = ok and bool(folded)
        if req.get("kind") == "handle":
            ok = ok and bool(handle) and handle in all_parts
        cov[rid] = ok
    r["K1_coverage"] = cov
    # objets attendus (avec leur nombre)
    missing_obj = []
    for oname, o in case["objects"].items():
        n = sum(1 for x in all_objs if base_name(x) == oname)
        if n < o.get("count", 1):
            missing_obj.append(f"{oname} {n}/{o.get('count', 1)}")
    r["K1_missing_objects"] = missing_obj

    # K2 interférence : un recouvrement compte s'il existe dans TOUTES les vues où les deux figurent
    hits = {}
    for vname, v in views.items():
        objs = v.get("objects", {})
        for pn, p in v["parts"].items():
            for on, o in objs.items():
                a = overlap_area(p, o)
                hits.setdefault((pn, on), []).append(a > CONTACT_MM2)
        on_ = list(objs)
        for i in range(len(on_)):
            for j in range(i + 1, len(on_)):
                a = overlap_area(objs[on_[i]], objs[on_[j]])
                hits.setdefault((on_[i], on_[j]), []).append(a > CONTACT_MM2)
    r["K2_interference"] = sorted(f"{a}×{b}" for (a, b), hs in hits.items() if len(hs) >= 2 and all(hs))

    # K3 rétention : dans chaque vue verticale, paroi des deux côtés de chaque objet
    ret = {}
    retention_req = [i for i in case.get("implicit", {}).values() if i.get("kind") == "retention"]
    min_ratio = retention_req[0]["min_ratio"] if retention_req else None
    for vname, v in views.items():
        if v["axes"][1] != "Z":
            continue
        for on, o in v.get("objects", {}).items():
            x0, y0, x1, y1 = bb(o)
            h = y1 - y0
            left = strip_top(v["parts"], x0 - WALL_GAP, x0 - 0.01, y0, y1)
            right = strip_top(v["parts"], x1 + 0.01, x1 + WALL_GAP, y0, y1)
            tops = [t for t in (left, right)]
            ratio = 0.0 if None in tops else (min(tops) - y0) / h
            ret[f"{vname}:{on}"] = round(ratio, 2)
    r["K3_retention"] = ret
    r["K3_fail"] = sorted(k for k, x in ret.items() if min_ratio is not None and x < min_ratio)

    # K4 cohérence des vues : étendue de l'ensemble des pièces par axe monde
    ext = {}
    for vname, v in views.items():
        xs = [bb(p) for p in v["parts"].values()]
        if not xs:
            continue
        ax, ay = v["axes"]
        ext.setdefault(ax, []).append((vname, min(b[0] for b in xs), max(b[2] for b in xs)))
        ext.setdefault(ay, []).append((vname, min(b[1] for b in xs), max(b[3] for b in xs)))
    incons = []
    for ax, lst in ext.items():
        lens = [hi - lo for _, lo, hi in lst]
        if max(lens) - min(lens) > VIEW_TOL:
            incons.append(f"{ax}: " + ", ".join(f"{n}={hi-lo:.1f}" for n, lo, hi in lst))
    r["K4_view_inconsistency"] = incons

    # K5 plateau : chaque pièce, étendue max par axe monde
    part_ext = {}
    for v in views.values():
        ax, ay = v["axes"]
        for pn, p in v["parts"].items():
            b = bb(p)
            d = part_ext.setdefault(pn, {})
            d[ax] = max(d.get(ax, 0), b[2] - b[0])
            d[ay] = max(d.get(ay, 0), b[3] - b[1])
    # Une pièce est couchée sur sa plus petite dimension. Son empreinte (L × l) tient à plat si
    # L ≤ plateau, sinon en diagonale si (L + l)/√2 ≤ plateau (barre longue et fine : montant, latte).
    over, diag = [], []
    for pn, d in part_ext.items():
        dims = sorted(d.values())
        L, l = dims[-1], dims[-2] if len(dims) > 1 else 0.0
        if L <= bed:
            continue
        if (L + l) / math.sqrt(2) <= bed:
            diag.append(f"{pn} {L:.0f} × {l:.0f}")
        else:
            over.append(f"{pn} {L:.0f}")
    r["K5_over_bed"] = sorted(over)
    r["K5_diagonal"] = sorted(diag)

    # K6 équilibre : poignée à l'aplomb du centre de gravité des objets (vue de dessus)
    bal = [i for i in case.get("implicit", {}).values() if i.get("kind") == "balance"]
    top = next((v for v in views.values() if set(v["axes"]) == {"X", "Y"}), None)
    if bal and top is not None:
        if handle and handle in top["parts"]:
            m = sx = sy = 0.0
            for on, o in top.get("objects", {}).items():
                mass = case["objects"].get(base_name(on), {}).get("mass_kg", 0)
                c = o.center()
                m += mass; sx += mass * c.X; sy += mass * c.Y
            if frame and frame.get("mass_kg"):
                fm = frame["mass_kg"]
                m += fm; sx += fm * frame["cg"][0]; sy += fm * frame["cg"][1]
            r["K6_frame_ignored"] = not (frame and frame.get("mass_kg"))
            cg = (sx / m, sy / m) if m else (0, 0)
            hc = top["parts"][handle].center()
            allb = [bb(p) for p in top["parts"].values()]
            L = max(max(b[2] for b in allb) - min(b[0] for b in allb), max(b[3] for b in allb) - min(b[1] for b in allb))
            # la poignée est une barre : seul l'écart perpendiculaire à sa longueur compte
            hb = bb(top["parts"][handle])
            along_x = (hb[2] - hb[0]) >= (hb[3] - hb[1])
            off = abs(hc.Y - cg[1]) if along_x else abs(hc.X - cg[0])
            r["K6_balance_offset_ratio"] = round(off / L, 3)
            r["K6_fail"] = off / L > bal[0]["max_offset_ratio"]
        else:
            r["K6_balance_offset_ratio"] = None
            r["K6_fail"] = True

    r["K7_open_items"] = len(open_items)
    r["K8_folded_shown"] = bool(folded)

    fails = (sum(not x for x in cov.values()) + len(missing_obj) + len(r["K2_interference"]) + len(r["K3_fail"])
             + len(r["K4_view_inconsistency"]) + len(r["K5_over_bed"]) + int(bool(r.get("K6_fail"))))
    r["n_fail"] = fails
    if png:
        render(views, folded, png)
    return r


def wire_pts(w):
    """Points du fil arête par arête (garde les coins vifs), dans l'ordre du fil."""
    from build123d import GeomType
    pts = []
    for e in w.order_edges() if hasattr(w, "order_edges") else w.edges():
        n = 2 if e.geom_type == GeomType.LINE else 24
        pts += [(p.X, p.Y) for p in e.positions([i / n for i in range(n + 1)])]
    return pts


def render(views, folded, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as MPoly

    panels = list(views.items()) + ([("replié:" + k, v) for k, v in folded.items()] if folded else [])
    fig, axs = plt.subplots(1, len(panels), figsize=(6 * len(panels), 6))
    axs = [axs] if len(panels) == 1 else axs
    for ax, (name, v) in zip(axs, panels):
        for kind, style in (("parts", dict(fc="#9bb7d4", ec="k", lw=0.8)), ("objects", dict(fc="none", ec="#d0453a", lw=1, ls="--"))):
            for n, s in v.get(kind, {}).items():
                for f in s.faces():
                    ax.add_patch(MPoly(wire_pts(f.outer_wire()), closed=True, **style))
                    for w in f.inner_wires():
                        ax.add_patch(MPoly(wire_pts(w), closed=True, fc="white", ec="k", lw=0.5))
                c = s.center()
                ax.text(c.X, c.Y, n, fontsize=7, ha="center", color="#333" if kind == "parts" else "#d0453a")
        ax.set_title(f"{name} {v['axes']}")
        ax.set_aspect("equal"); ax.autoscale_view(); ax.grid(alpha=0.2)
    fig.tight_layout(); fig.savefig(png, dpi=110); plt.close(fig)


if __name__ == "__main__":
    args = sys.argv[1:]
    png = args[args.index("--png") + 1] if "--png" in args else None
    if args[0] == "--reqs":
        case = yaml.safe_load(Path(args[1]).read_text(encoding="utf-8"))
        res = check(Path(args[1]).stem, args[2], png, case=case)
    else:
        res = check(args[0], args[1], png)
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))
