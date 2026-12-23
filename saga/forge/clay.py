import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from saga.forge import face, figure

out, base = sys.argv[sys.argv.index("--") + 1:][:2]
angles = [float(a) for a in (sys.argv[sys.argv.index("--") + 3:] or (0, 38, 88))]
bpy.ops.wm.read_factory_settings(use_empty=True)
body, points, rest, eyes = figure.create(base, 2)
keep = body.points[:, 2] > 1.30
used, quads = np.unique(body.tris[keep[body.tris].all(1)], return_inverse=True)
quads = quads.reshape(-1, 3)
points, rest = points[used] / figure.STATURE - figure.OFFSET, rest[used]


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def build(name, p, faces, rgb, rough, sss=0.0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(p.tolist(), [], faces.tolist())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    layer = mesh.color_attributes.new("c", "FLOAT_COLOR", "POINT")
    layer.data.foreach_set("color", np.column_stack([rgb, np.ones(len(rgb))]).astype(np.float32).ravel())
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeVertexColor")
    node.layer_name = "c"
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    mat.node_tree.links.new(node.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Subsurface Weight"].default_value = sss
    bsdf.inputs["Subsurface Scale"].default_value = 0.004
    mesh.materials.append(mat)


q = (points - face.EYE) * 1000
x = np.abs(q[:, 0])
rgb = np.tile(np.array([0.66, 0.40, 0.29]), (len(q), 1))
paint = lambda mask, colour: rgb.__iadd__(np.clip(mask, 0, 1)[:, None] * (np.array(colour) - rgb))
paint(0.35 * np.exp(-(((x - 45) / 15) ** 2 + ((q[:, 2] + 32) / 12) ** 2)) * (q[:, 1] < 30), (0.75, 0.25, 0.18))
paint(face.lips()[used], (0.50, 0.12, 0.10))
hairline = smooth(-2, 4, q[:, 2] - np.interp(x, [0, 22, 45, 58, 68, 76], [62, 63, 56, 42, 16, -10])) * (q[:, 1] < 60)
back = smooth(52, 60, q[:, 1]) * smooth(-92, -76, q[:, 2]) * (x < 74) * (q[:, 1] > 52)
paint(np.maximum(hairline, back), (0.30, 0.07, 0.02))
brow = np.interp(x, [13, 22, 36, 48, 60], np.interp([13, 22, 36, 48, 60], *face.likeness()["marks"][22:27, ::2].T))
half = np.interp(x, [11, 15, 30, 48, 60], [0, 3.2, 3.0, 1.9, 0.3])
paint(0.85 * np.exp(-((q[:, 2] - brow) / np.maximum(half, 0.1)) ** 4) * (q[:, 1] < 25), (0.16, 0.05, 0.02))
centre, radius = face.eyeball()
ring = np.linalg.norm(q * [1, 1, 1] - centre * np.where(q[:, :1] > 0, 1, -1) ** np.array([1, 0, 0]), axis=1) - radius
paint(0.9 * smooth(1.5, 0.7, ring) * np.where(q[:, 2] > 0, 1, 0.45) * (q[:, 1] < 0), (0.05, 0.02, 0.015))
paint(0.35 * smooth(5.0, 2.5, ring) * (q[:, 2] > 1) * (q[:, 1] < 0), (0.36, 0.14, 0.09))
build("skin", points, quads, rgb, 0.42, 0.12)
lat, lon = np.meshgrid(np.linspace(0, np.pi, 90), np.linspace(0, 2 * np.pi, 97), indexing="ij")
ball = np.stack([np.sin(lat) * np.cos(lon), -np.cos(lat), np.sin(lat) * np.sin(lon)], -1).reshape(-1, 3)
i = (np.arange(89)[:, None] * 97 + np.arange(96)[None]).ravel()
faces = np.stack([i, i + 1, i + 98, i + 97], 1)
polar = np.degrees(lat.ravel())
white = np.tile(np.array([0.78, 0.74, 0.71]), (len(ball), 1))
white[polar < 29.5] = (0.03, 0.05, 0.05)
white[polar < 27.5] = (0.10, 0.27, 0.24)
white[polar < 11] = 0.004
for s in (1, -1):
    build("eye", (ball * radius + centre * [s, 1, 1]) / 1000 + face.EYE, faces, white, 0.08)

scene = bpy.context.scene
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.52, 0.6, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
target = Vector(face.EYE.tolist())
for pos, energy, size in (((-0.5, -1.6, 0.55), 40, 0.7), ((1.5, 0.8, 0.6), 40, 0.6)):
    light = bpy.data.lights.new("l", "AREA")
    light.energy, light.size = energy, size
    o = bpy.data.objects.new("l", light)
    scene.collection.objects.link(o)
    o.location = target + Vector(pos)
    o.rotation_euler = (target - o.location).to_track_quat("-Z", "Y").to_euler()
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for device in prefs.devices:
    device.use = device.type == "OPTIX"
scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
scene.cycles.samples = 48
scene.cycles.use_denoising = True
scene.view_settings.view_transform = "Filmic"
scene.view_settings.look = "Medium High Contrast"
scene.render.threads_mode = "FIXED"
scene.render.threads = 4
scene.render.resolution_x, scene.render.resolution_y = 560, 700
cam.data.lens = 85
for angle in angles:
    a = np.radians(angle)
    aim = target + Vector((0, 0.01, -0.032))
    cam.location = aim + Vector((np.sin(a) * 0.72, -np.cos(a) * 0.72, 0.0))
    cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"{out}_{angle:03.0f}.png"
    bpy.ops.render.render(write_still=True)
