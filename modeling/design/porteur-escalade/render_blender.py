"""Rendus Blender (Cycles) du porteur, version 2 (/preflight render) : la vraie géométrie.

blender -b -P render_blender.py -- [vue ...]
Lit renders/mesh/<pose>/<groupe>__<nom>.stl (render_prep.py), écrit renders/vente/<vue>.png.
Couleurs : style retenu M_prises (cadre anthracite, bras et goupilles orange, modules gris),
objets portés = volumes de substitution du croquis (sac, gourde, téléphone,
écouteurs), à leur vraie place.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
MESH = HERE / "renders" / "mesh"
OUT = HERE / "renders" / "vente"

COLORS = {  # (couleur, rugosité)
    "cadre": ("#3b3f45", 0.38), "bras": ("#f07a1a", 0.35), "modules": ("#5b6068", 0.38),
    "sangle": ("#d8cfb8", 0.9), "obj_bag": ("#e9e1cf", 0.85), "obj_bottle": ("#4f9ad6", 0.25),
    "obj_phone": ("#1c1c1e", 0.2), "obj_earbuds": ("#f4f4f2", 0.3),
}
OBJ = ("obj_bag", "obj_bottle", "obj_phone", "obj_earbuds")

# vue : pose, groupes affichés, sans (noms exclus), caméra (m), cible (m), focale (mm)
VIEWS = {
    "01_principal": ("ouvert", ("cadre", "bras", "modules"), (),
                     (0.52, -0.66, 0.40), (0.0, 0.0, 0.085), 50),
    "02_usage": ("ouvert", ("cadre", "bras", "modules") + OBJ, (),
                 (0.55, -0.70, 0.48), (0.0, 0.01, 0.11), 50),
    "03_plie_modules": ("plie", ("cadre", "bras", "modules"), (),
                        (0.50, -0.55, 0.36), (0.0, 0.0, 0.08), 50),
    "04_plie_sans_modules": ("plie", ("cadre", "bras"), (),
                             (0.48, -0.50, 0.34), (0.0, 0.0, 0.08), 50),
    "05_goupille_genou": ("ouvert", ("cadre", "bras"), ("plateau",),
                          (-0.02, 0.07, 0.21), (0.081, -0.012, 0.015), 85),
    "06_arriere": ("ouvert", ("cadre", "bras", "modules") + OBJ, (),
                   (-0.55, 0.72, 0.45), (0.0, 0.02, 0.11), 50),
}


ZOOM = 0.72          # rapproche la caméra de la cible (le produit remplit le cadre)


def srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1]


def material(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    col, rough = COLORS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(col)
    b.inputs["Roughness"].default_value = rough
    if name == "obj_bottle":
        b.inputs["Metallic"].default_value = 0.6
    return m


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = True
                sc.cycles.device = "GPU"
                break
        except TypeError:
            continue
    sc.cycles.samples = 160
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 2000, 1500
    sc.view_settings.view_transform = "Standard"   # couleurs fidèles au filament (AgX les délave)
    sc.view_settings.look = "Medium Contrast"
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = srgb("#eceae6")
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.45
    sc.world = world
    # fond studio : sol + mur raccordés par un arrondi
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    floor = bpy.context.object
    mat = bpy.data.materials.new("fond")
    mat.use_nodes = True
    bs = mat.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = srgb("#f2f0ec")
    bs.inputs["Roughness"].default_value = 0.9
    floor.data.materials.append(mat)
    for name, loc, rot, size, energy in (
            ("cle", (0.9, -1.0, 1.3), None, 1.4, 55),
            ("remplissage", (-1.2, -0.6, 0.7), None, 1.8, 18),
            ("contre", (-0.3, 1.2, 1.1), None, 1.0, 30)):
        bpy.ops.object.light_add(type="AREA", location=loc)
        lt = bpy.context.object
        lt.data.size = size
        lt.data.energy = energy
        lt.visible_camera = False
        d = Vector((0, 0, 0.1)) - lt.location
        lt.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add()
    sc.camera = bpy.context.object


def load(pose, groups, exclude):
    for o in [o for o in bpy.data.objects if o.get("piece")]:
        bpy.data.objects.remove(o, do_unlink=True)
    for f in sorted((MESH / pose).glob("*.stl")):
        g, n = f.stem.split("__", 1)
        if g not in groups or n in exclude:
            continue
        bpy.ops.wm.stl_import(filepath=str(f))
        o = bpy.context.object
        o["piece"] = True
        o.scale = (0.001, 0.001, 0.001)
        o.data.materials.append(material(g))
        bpy.ops.object.shade_auto_smooth(angle=math.radians(35))


def shoot(name, cam, target, lens):
    c = bpy.context.scene.camera
    cam = Vector(target) + (Vector(cam) - Vector(target)) * ZOOM
    c.location = cam
    c.rotation_euler = (Vector(target) - Vector(cam)).to_track_quat("-Z", "Y").to_euler()
    c.data.lens = lens
    c.data.dof.use_dof = lens > 60
    c.data.dof.focus_distance = (Vector(target) - Vector(cam)).length
    c.data.dof.aperture_fstop = 11
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print("rendu", name, flush=True)


def main():
    want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else list(VIEWS)
    setup()
    for v in want:
        pose, groups, exclude, cam, target, lens = VIEWS[v]
        load(pose, groups, exclude)
        shoot(v, cam, target, lens)


main()
