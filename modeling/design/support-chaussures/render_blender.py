"""Rendus de vente du support à chaussures (/preflight render) : vraie géométrie exportée
(exports/*.stl, commit 7cec219), PETG noir et gris, éclairage studio, Blender Cycles.

Usage : blender -b -P render_blender.py -- [--samples 128] [--only principale,face,...]
Sortie : renders/vente/<vue>.png et renders/vente/cotes.json (points des cotes en pixels, que
annotate_dims.py dessine sur la vue « cotes »).

Couleurs choisies par l'utilisateur le 2026-11-30 : cadre noir, lattes et traverses grises,
barques gris clair (aucune bobine de PETG en stock : teintes génériques, origine `render`).
"""

import json
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = Path(__file__).resolve().parent
EX = HERE / "exports"
OUT = HERE / "renders" / "vente"
OUT.mkdir(parents=True, exist_ok=True)
PIECES = json.loads((EX / "pieces.json").read_text(encoding="utf-8"))
TRAVEL_MM = 200  # params tray_travel : course de la barque jusqu'à sa butée

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SAMPLES = int(args[args.index("--samples") + 1]) if "--samples" in args else 128
ONLY = set(args[args.index("--only") + 1].split(",")) if "--only" in args else None

# teintes PETG en valeurs linéaires (Blender) : noir ≈ sRGB 0,11 ; gris ≈ sRGB 0,44 ;
# gris clair ≈ sRGB 0,77 ; brillance d'un PETG imprimé (satiné)
COLORS = {"noir": (0.012, 0.012, 0.013), "gris": (0.16, 0.165, 0.17), "clair": (0.55, 0.56, 0.57)}
KIND_COLOR = {"montant": "noir", "montant haut": "noir", "entretoise": "noir", "goujon": "noir",
              "panier": "noir", "traverse extérieure": "gris", "traverse milieu": "gris",
              "latte": "gris", "barque": "clair", "tuile avant/arrière": "clair",
              "tuile de côté": "clair"}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.render.engine = "CYCLES"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 2000, 1500
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    return sc


def material(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = 0.38
    b.inputs["Specular IOR Level"].default_value = 0.45
    return m


def load_parts(moved=None):
    mats = {k: material(f"PETG {k}", c) for k, c in COLORS.items()}
    objs = []
    for p in PIECES:
        bpy.ops.wm.stl_import(filepath=str(EX / f"{p['i']:03d}.stl"), global_scale=0.001)
        o = bpy.context.selected_objects[0]
        o.name = f"{p['i']:03d} {p['name']}"
        o.data.materials.clear()
        o.data.materials.append(mats[KIND_COLOR[p["kind"]]])
        # arêtes vives (pièces imprimées) : ombrage par face, pas de lissage
        if moved and p["i"] in moved:
            o.location = Vector(moved[p["i"]]) / 1000
        objs.append(o)
    return objs


def studio(sc, floor_rgb=(0.92, 0.91, 0.89)):
    w = bpy.data.worlds.new("studio")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.85, 0.86, 0.88, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.15
    sc.world = w
    # fond studio : sol et mur arrière raccordés par une courbe (pas d'horizon visible)
    bpy.ops.mesh.primitive_plane_add(size=1)
    fl = bpy.context.object
    fl.name = "fond"
    me = fl.data
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.clear()
    prof = [(-3.0 + 0.1 * k, 0.0) for k in range(46)]          # sol, de y = -3 à 1,5 m
    for k in range(1, 13):                                      # quart de cercle de 0,6 m
        a = k / 12 * math.pi / 2
        prof.append((1.5 + 0.6 * math.sin(a), 0.6 - 0.6 * math.cos(a)))
    prof += [(2.1, 0.6 + 0.2 * k) for k in range(1, 15)]        # mur jusqu'à 3,4 m
    rows = []
    for x in (-4.0, 4.0):
        rows.append([bm.verts.new((x, y, z)) for y, z in prof])
    for j in range(len(prof) - 1):
        bm.faces.new((rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]))
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    fm = material("fond", floor_rgb)
    fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
    me.materials.append(fm)

    def area(name, loc, energy, size, rot):
        bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot)
        lt = bpy.context.object
        lt.name = name
        lt.data.energy = energy
        lt.data.size = size
        return lt

    area("clé", (-1.4, -1.6, 1.6), 55, 1.6, (math.radians(55), 0, math.radians(-40)))
    area("remplissage", (1.8, -1.2, 0.9), 22, 2.0, (math.radians(65), 0, math.radians(55)))
    area("contre", (0.3, 1.4, 1.8), 40, 1.2, (math.radians(-40), 0, math.radians(170)))


def camera(sc, loc, target, lens=50, ortho=None):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.object
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho
    else:
        cam.data.lens = lens
    sc.camera = cam
    return cam


def shot(name, loc, target, lens=50, moved=None, ortho=None, dims=None):
    if ONLY and name not in ONLY:
        return
    sc = reset()
    load_parts(moved)
    studio(sc)
    if dims:
        # vue technique : fond transparent (le sol vu par la tranche ferait une bande grise),
        # posé sur blanc par annotate_dims.py
        bpy.data.objects["fond"].hide_render = True
        sc.render.film_transparent = True
    cam = camera(sc, loc, target, lens, ortho)
    sc.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    if dims:
        bpy.context.view_layer.update()
        W, H = sc.render.resolution_x, sc.render.resolution_y
        px = {}
        for k, pt in dims.items():
            v = world_to_camera_view(sc, cam, Vector(pt) / 1000)
            px[k] = [round(v.x * W, 1), round((1 - v.y) * H, 1)]
        (OUT / f"{name}.json").write_text(json.dumps(px, indent=1), encoding="utf-8")
    print(f"rendu : {sc.render.filepath}")


tray = next(p for p in PIECES if p["kind"] == "barque" and p["level"] == 1 and "gauche" in p["name"])
C = (0, 150, 190)  # centre du meuble (mm)

shot("principale", (-0.78, -1.08, 0.70), (0.0, 0.15, 0.17), lens=50)
shot("face", (0.0, -2.2, 0.32), (0.0, 0.15, 0.19), lens=80)
shot("barque_tiree", (0.75, -1.15, 0.75), (-0.13, 0.05, 0.12), lens=45,
     moved={tray["i"]: (0, -TRAVEL_MM, 0)})
shot("detail_panier", (1.05, -0.75, 0.62), (0.28, 0.15, 0.15), lens=42)
# vue cotée : face, orthographique ; points des cotes hors-tout (mm, repère du modèle)
shot("cotes", (0.0, -3.0, 0.192), (0.0, 0.15, 0.192), ortho=1.35,
     dims={"l_g": (-430.2, 0, 0), "l_d": (430.2, 0, 0), "h_b": (430.2, 0, 0),
           "h_h": (430.2, 0, 384), "c_g": (-312, 0, 0), "c_d": (312, 0, 0)})
