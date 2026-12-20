"""Blender 5.3 headless rendering of the selected simulation geometry, in studio colors."""

import json
import math
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector

src, output, width, samples = sys.argv[sys.argv.index("--") + 1 :]
doc = json.loads(Path(src).read_text())
phase = doc["phase"]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(samples)
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.render.resolution_x = int(width)
scene.render.resolution_y = round(int(width) * 0.78)
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.file_format = "WEBP" if output.endswith(".webp") else "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.quality = 96
scene.render.filepath = output
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.world = bpy.data.worlds.new("Purple studio")
scene.world.color = (0.20, 0.16, 0.37)
SCALE = 10


def material(name, color, metal=0, rough=0.35, glow=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = rough
    if glow:
        shader.inputs["Emission Color"].default_value = (*color, 1)
        shader.inputs["Emission Strength"].default_value = glow
    return mat


palette = {
    "ink": material("Violet alloy", (0.047, 0.028, 0.127), 0.66, 0.23),
    "base": material("Pearl shell", (0.68, 0.59, 0.88), 0.28, 0.27),
    "edge": material("Silver", (0.51, 0.42, 0.70), 0.84, 0.23),
    "arm": material("Graphite", (0.11, 0.076, 0.195), 0.62, 0.24),
    "black": material("Pad", (0.015, 0.009, 0.037), 0.18, 0.4),
    "light": material("Indicator", (0.33, 0.88, 0.95), 0.2, 0.17, 1.9),
    "violet": material("Tray", (0.21, 0.025, 0.68), 0.25, 0.26),
    "pearl": material("Liner", (0.49, 0.29, 0.84), 0.07, 0.36),
    "deck": material("Board", (0.66, 0.51, 0.90), 0.05, 0.37),
    "wing": material("Fold", (0.98, 0.22, 0.048), 0.14, 0.29, 0.35),
    "index": material("Index", (0.71, 0.64, 1), 0.02, 0.4),
    "shelf": material("Baseplate", (0.043, 0.014, 0.124), 0.52, 0.26),
    "rim": material("Violet rim", (0.37, 0.072, 0.99), 0.17, 0.21, 1.3),
    "grid": material("Grid", (0.23, 0.09, 0.51), 0.4, 0.28, 0.25),
    "carton": material("Lilac carton", (0.44, 0.24, 0.90), 0.14, 0.34),
    "label": material("Label", (0.87, 0.76, 0.94), 0.06, 0.29),
    "foil": material("Foil", (0.19, 0.036, 0.54), 0.56, 0.29),
}


def form(name, geo, loc, mat_key, rot=None, bevel=0):
    ob = bpy.data.objects.new(name, geo)
    scene.collection.objects.link(ob)
    ob.location = Vector(loc) * SCALE
    if rot is not None:
        ob.rotation_euler = Matrix(rot).to_euler()
    ob.data.materials.append(palette[mat_key])
    if bevel:
        mod = ob.modifiers.new("Rounded edges", "BEVEL")
        mod.width = bevel * SCALE
        mod.segments = 4
        mod.harden_normals = True
        ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return ob


def primitive(name, typ, size):
    geo = bpy.data.meshes.new(name)
    bm = bmesh.new()
    if typ == "CYLINDER":
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=80,
            radius1=size[0] * SCALE,
            radius2=size[0] * SCALE,
            depth=2 * size[1] * SCALE,
        )
        for face in bm.faces:
            face.smooth = len(face.verts) == 4
    elif typ == "BOX":
        bmesh.ops.create_cube(
            bm, size=2, matrix=Matrix.Diagonal((*[i * SCALE for i in size], 1))
        )
    else:
        raise ValueError(typ)
    bm.to_mesh(geo)
    bm.free()
    return geo


def cube(name, loc, size, mat_key, bevel=0):
    return form(
        name, primitive(name, "BOX", [x / 2 for x in size]), loc, mat_key, bevel=bevel
    )


def style(item):
    n, base, mesh = item["name"], item["material"], item["mesh"]
    if item["root"] == "tray":
        if "_tab" in n:
            return "wing"
        return {"blue": "violet", "liner": "pearl", "kraft": "deck", "ivory": "index"}[
            base
        ]
    if item["root"].startswith("box"):
        return {
            "copper": "carton",
            "ivory": "label",
            "gold": "foil",
            "rust": "violet",
            "amber": "pearl",
            "azure": "wing",
            "leaf": "ink",
        }.get(base, "index")
    if mesh:
        return {
            "base": "base",
            "base_mount": "ink",
            "driver": "edge",
            "coupler": "arm",
            "spring_link": "ink",
            "follower": "base",
            "pad": "arm",
            "silicone_pad": "black",
        }[mesh]
    if "_ring" in n or "_lens" in n:
        return "light" if "_ring1" in n or "_lens" in n else "edge"
    if "_wrist" in n or "_collar" in n:
        return "base"
    return "ink"


cache = {}
for item in doc["records"]:
    name = item["name"]
    shape = item["mesh"]
    key = style(item)
    if shape:
        if shape not in cache:
            points, faces = doc["shapes"][shape]
            geo = bpy.data.meshes.new(name)
            geo.from_pydata([Vector(p) * SCALE for p in points], [], faces)
            geo.update()
            cache[shape] = geo
        geo = cache[shape].copy()
        bevel = 0
    else:
        geo = primitive(name, item["kind"], item["size"])
        bevel = min(0.0016, min(v for v in item["size"] if v > 0) * 0.35)
        if item["root"].startswith("box"):
            bevel = min(bevel, 0.0005)
    form(name, geo, item["pos"], key, item["rot"], bevel)

# A separate display base illustrates the tray footprint. It is not collision geometry.
cube("Display", (0, 0, -0.009), (0.558, 0.352, 0.013), "shelf", 0.0055)
cube("Light strip", (0, 0, -0.016), (0.554, 0.348, 0.0028), "rim", 0.001)
cube("Base", (0, 0, -0.023), (0.545, 0.339, 0.012), "ink", 0.005)
for dim in (0, 1):
    extent = (0.27, 0.17)[dim]
    other = (0.171, 0.271)[dim]
    for index in range(-int(extent / 0.02), int(extent / 0.02) + 1):
        pos, size = [0, 0, -0.00242], [0, 0, 0.00011]
        pos[dim] = index * 0.02
        size[dim], size[1 - dim] = 0.00023, other * 2
        cube("Grid", pos, size, "grid")
    for side in (-1, 1):
        pos[dim] = side * extent
        size[dim] = 0.00077
        cube("Rim", pos, size, "rim")
        for n in range(-int(other / 0.005) + 2, int(other / 0.005) - 1):
            pos[dim] = side * (extent - 0.005)
            pos[1 - dim] = n * 0.005
            size[dim] = 0.006 if n % 5 == 0 else 0.0023
            size[1 - dim] = 0.00047
            cube("Scale", pos, size, "index" if n % 5 == 0 else "grid")


def light(loc, power, size, rgb):
    src = bpy.data.lights.new("Softbox", "AREA")
    src.energy = power
    src.shape = "DISK"
    src.size = size
    src.color = rgb
    ob = bpy.data.objects.new("Softbox", src)
    scene.collection.objects.link(ob)
    ob.location = Vector(loc)
    ob.rotation_euler = (
        (Vector((0, 0, 1)) - ob.location).to_track_quat("-Z", "Y").to_euler()
    )


light((-3, -4, 7), 740, 5.5, (1, 0.92, 1))
light((4, -1, 4), 380, 3, (0.55, 0.65, 1))
light((1, 5, 5), 1060, 3, (0.61, 0.25, 1))
light((-5, 2, 3), 320, 2, (0.45, 0.75, 1))
light((0, -5, 0.7), 95, 3, (0.65, 0.36, 1))
# Fit the camera to the depicted subset at the requested image ratio.
cam = bpy.data.cameras.new("Axonometric view")
cam.type = "ORTHO"
view = bpy.data.objects.new("Camera", cam)
scene.collection.objects.link(view)
scene.camera = view
axis = Vector((0.67, -1.17, 0.83)).normalized()
rotation = (-axis).to_track_quat("-Z", "Y")
view.rotation_euler = rotation.to_euler()
bpy.context.view_layer.update()
points = [
    rotation.inverted() @ (obj.matrix_world @ vert.co)
    for obj in scene.objects
    if obj.type == "MESH"
    for vert in obj.data.vertices
]
lo, hi = (Vector([op(p[j] for p in points) for j in range(3)]) for op in (min, max))
view.location = rotation @ ((lo + hi) * 0.5) + 18 * axis
cam.ortho_scale = max(hi.x - lo.x, (hi.y - lo.y) / 0.78) * 1.055
print("Viewport bounds", lo, hi, cam.ortho_scale)
bpy.ops.render.render(write_still=True)
