"""Croquis Préflight (VIEWS / JOINTS / HANDLE) -> scène 3D pour /preflight animate (skill anatomy).

Chaque pièce est reconstruite comme l'enveloppe visuelle des vues : intersection de l'extrusion de sa vue de
dessus (selon Z), de face (selon Y) et de côté (selon X). Le mode 3D d'anatomy n'accepte que des pièces
convexes : chaque enveloppe est découpée en boîtes alignées sur les axes (grille sur les sommets des vues,
cellules fusionnées). Un anneau ou un disque vu de dessus est gardé rond (`round`).

Usage : python sketch_to_scene.py <sketch.py> <sketch_reqs.yaml> <scene.json> [--step <hull.step>]
"""
import itertools
import json
import math
import runpy
import sys
from pathlib import Path

import yaml
from build123d import GeomType, Vector

AX = {"X": 0, "Y": 1, "Z": 2}


def view_for(views, axes):
    return next((v for v in views.values() if set(v["axes"]) == set(axes)), None)


def to_world(v, x, y):
    """(x, y) d'une vue -> dict {indice d'axe monde: valeur}."""
    return {AX[v["axes"][0]]: x, AX[v["axes"][1]]: y}


def inside(shape, x, y):
    try:
        return any(f.is_inside(Vector(x, y, 0)) for f in shape.faces())
    except Exception:
        return False


def breakpoints(shape):
    xs, ys = set(), set()
    for vtx in shape.vertices():
        xs.add(round(vtx.X, 3)); ys.add(round(vtx.Y, 3))
    b = shape.bounding_box()
    xs |= {round(b.min.X, 3), round(b.max.X, 3)}; ys |= {round(b.min.Y, 3), round(b.max.Y, 3)}
    return xs, ys


def round_from_top(shape):
    """Disque ou anneau vu de dessus -> (cx, cy, r_out, r_in) sinon None."""
    fs = list(shape.faces())
    if len(fs) != 1:
        return None
    f = fs[0]
    oe = f.outer_wire().edges()
    if len(oe) != 1 or oe[0].geom_type != GeomType.CIRCLE:
        return None
    c = oe[0].arc_center
    r_in = 0.0
    iw = f.inner_wires()
    if len(iw) == 1 and len(iw[0].edges()) == 1 and iw[0].edges()[0].geom_type == GeomType.CIRCLE:
        r_in = iw[0].edges()[0].radius
    elif iw:
        return None
    return c.X, c.Y, oe[0].radius, r_in


def part_boxes(name, views):
    """Découpe l'enveloppe visuelle d'une pièce en boîtes [x0,y0,z0,x1,y1,z1]."""
    present = [(v, v["parts"][name]) for v in views.values() if name in v["parts"]]
    cuts = [set(), set(), set()]
    for v, s in present:
        xs, ys = breakpoints(s)
        cuts[AX[v["axes"][0]]] |= xs
        cuts[AX[v["axes"][1]]] |= ys
    # un axe vu dans aucune vue de la pièce : on prend l'étendue d'ensemble des vues qui le montrent
    for i in range(3):
        if len(cuts[i]) < 2:
            return []
    grid = [sorted(c) for c in cuts]
    if math.prod(len(g) for g in grid) > 60_000:
        return []
    filled = {}
    for i, j, k in itertools.product(*(range(len(g) - 1) for g in grid)):
        c = [(grid[0][i] + grid[0][i + 1]) / 2, (grid[1][j] + grid[1][j + 1]) / 2, (grid[2][k] + grid[2][k + 1]) / 2]
        ok = all(inside(s, c[AX[v["axes"][0]]], c[AX[v["axes"][1]]]) for v, s in present)
        if ok:
            filled[(i, j, k)] = True
    # fusion gloutonne x, puis y, puis z
    boxes, used = [], set()
    for (i, j, k) in sorted(filled):
        if (i, j, k) in used:
            continue
        i1 = i
        while (i1 + 1, j, k) in filled and (i1 + 1, j, k) not in used:
            i1 += 1
        j1 = j
        while all((a, j1 + 1, k) in filled and (a, j1 + 1, k) not in used for a in range(i, i1 + 1)):
            j1 += 1
        k1 = k
        while all((a, b, k1 + 1) in filled and (a, b, k1 + 1) not in used for a in range(i, i1 + 1) for b in range(j, j1 + 1)):
            k1 += 1
        for a, b, cc in itertools.product(range(i, i1 + 1), range(j, j1 + 1), range(k, k1 + 1)):
            used.add((a, b, cc))
        boxes.append([grid[0][i], grid[1][j], grid[2][k], grid[0][i1 + 1], grid[1][j1 + 1], grid[2][k1 + 1]])
    return boxes


def extent(views, name, kind, axis):
    lo, hi = math.inf, -math.inf
    for v in views.values():
        s = v.get(kind, {}).get(name)
        if s is None or axis not in v["axes"]:
            continue
        b = s.bounding_box()
        if v["axes"][0] == axis:
            lo, hi = min(lo, b.min.X), max(hi, b.max.X)
        else:
            lo, hi = min(lo, b.min.Y), max(hi, b.max.Y)
    return (lo, hi) if lo < hi else None


def base_name(n):
    head, _, tail = n.rpartition("_")
    return head if tail.isdigit() and head else n


def convert(sketch, reqs_path, out, step=None):
    ns = runpy.run_path(str(sketch), run_name="__scene__")
    views = ns["VIEWS"]
    reqs = yaml.safe_load(Path(reqs_path).read_text(encoding="utf-8"))
    top = view_for(views, ("X", "Y"))
    scene = {"units": "mm", "up": "Z", "parts": [], "objects": [], "joints": ns.get("JOINTS", {}),
             "handle": ns.get("HANDLE"), "serves": ns.get("SERVES", {}), "open_items": ns.get("OPEN_ITEMS", []),
             "warnings": []}
    names = sorted(set().union(*[set(v["parts"]) for v in views.values()]))
    for n in names:
        zr = extent(views, n, "parts", "Z")
        rd = round_from_top(top["parts"][n]) if top and n in top["parts"] and zr else None
        if rd:
            part = {"name": n, "kind": "round", "center": rd[:2], "r": rd[2], "r_in": rd[3], "z": list(zr)}
            if rd[3] > 0:
                # anneau : chercher un fond dans la vue de face, à l'aplomb du centre
                fv = view_for(views, ("X", "Z"))
                s = fv["parts"].get(n) if fv else None
                if s is not None:
                    zs = sorted({round(vx.Y, 3) for vx in s.vertices()} | set(zr))
                    floors = [[a, b] for a, b in zip(zs, zs[1:]) if inside(s, rd[0], (a + b) / 2)]
                    if floors:
                        part["floors"] = floors
            scene["parts"].append(part)
            continue
        boxes = part_boxes(n, views)
        if not boxes:
            scene["warnings"].append(f"{n} : pièce absente d'une vue ou trop complexe, pas reconstruite")
        scene["parts"].append({"name": n, "kind": "boxes", "boxes": boxes})
    objs = sorted(set().union(*[set(v.get("objects", {})) for v in views.values()]))
    for n in objs:
        spec = reqs.get("objects", {}).get(base_name(n), {})
        ext = [extent(views, n, "objects", a) for a in "XYZ"]
        if None in ext:
            scene["warnings"].append(f"objet {n} : absent d'une vue, boîte englobante partielle")
            ext = [e or (0, 0) for e in ext]
        size = [e[1] - e[0] for e in ext]
        o = {"name": n, "mass_kg": spec.get("mass_kg"), "min": [e[0] for e in ext], "max": [e[1] for e in ext]}
        if spec.get("shape") == "cylinder":
            # l'axe est la dimension qui diffère des deux autres (Ø répété deux fois)
            d = spec.get("diameter")
            axis = min(range(3), key=lambda i: -abs(size[i] - d) if d else size[i])
            o.update(kind="cylinder", axis="XYZ"[axis], diameter=d)
        else:
            o.update(kind="box")
        scene["objects"].append(o)
    Path(out).write_text(json.dumps(scene, indent=1, ensure_ascii=False), encoding="utf-8")
    n_boxes = sum(len(p.get("boxes", [])) for p in scene["parts"])
    print(f"{len(scene['parts'])} pièces ({n_boxes} boîtes convexes), {len(scene['objects'])} objets, "
          f"{len(scene['joints'])} articulations, {len(scene['warnings'])} avertissements -> {out}")
    for w in scene["warnings"]:
        print("  !", w)
    if step:
        from build123d import Box, Compound, Location, export_step
        solids = []
        for p in scene["parts"]:
            for b in p.get("boxes", []):
                solids.append(Box(b[3] - b[0], b[4] - b[1], b[5] - b[2]).moved(
                    Location(((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2))))
        if solids:
            export_step(Compound(solids), step)
    return scene


if __name__ == "__main__":
    a = sys.argv[1:]
    convert(a[0], a[1], a[2], a[a.index("--step") + 1] if "--step" in a else None)
