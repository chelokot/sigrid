import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import bpy
import numpy as np
from mathutils import Matrix, kdtree

from charforge.mesher import GridField
from saga.forge import face, figure

work = sys.argv[sys.argv.index("--") + 1]
source = os.path.join(work, "base", "realistic.npz")
bpy.ops.wm.read_factory_settings(use_empty=True)
coarse, coarse_points, _, _ = figure.create(source, 0)
rows = figure.bones(coarse)
mesh = bpy.data.meshes.new("Body")
mesh.from_pydata(coarse_points.tolist(), [], coarse.tris.tolist())
body = bpy.data.objects.new("Body", mesh)
bpy.context.scene.collection.objects.link(body)
armature = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
bpy.context.scene.collection.objects.link(armature)
bpy.context.view_layer.objects.active = armature
armature.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
for row in rows:
    bone = armature.data.edit_bones.new(row["name"])
    bone.head, bone.tail = (0, 0, 0), (0, row["length"], 0)
    bone.matrix = Matrix(row["matrix"])
    bone.use_deform = row["name"] != "Root" and row["jiggle"] is None
bpy.ops.object.mode_set(mode="OBJECT")
body.select_set(True)
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
names = [row["name"] for row in rows]
rough = np.zeros((len(coarse_points), len(names)))
groups = {g.index: names.index(g.name) for g in body.vertex_groups}
for v in mesh.vertices:
    for g in v.groups:
        rough[v.index, groups[g.group]] = g.weight
assert (rough.sum(1) > 0.01).all(), "bone heat failed"
base, points, rest, eyes = figure.create(source, 2)
tree = kdtree.KDTree(len(coarse_points))
for i, p in enumerate(coarse.points):
    tree.insert(p, i)
tree.balance()
weights = np.zeros((len(points), len(names)))
for i, p in enumerate(base.points):
    for _, j, distance in tree.find_n(p, 4):
        weights[i] += rough[j] / (distance + 1e-4)
weights /= weights.sum(1, keepdims=True)
weights = base.relax(weights, 4)
face_only = np.clip((base.points[:, 2] - 1.43) / 0.03, 0, 1)[:, None] * (base.points[:, 1] < 0.02)[:, None]
solid = np.zeros(len(names))
solid[names.index("head")] = 1
weights = weights * (1 - face_only) + solid * face_only
weights = figure.soften(points, names, weights, rows)
weights[weights < 0.004] = 0
weights /= weights.sum(1, keepdims=True)
shapes, margins = figure.expressions(base, points, rest)
body.modifiers.clear()
field = GridField(body)
fine = bpy.data.meshes.new("Fine")
fine.from_pydata(points.tolist(), [], base.tris.tolist())
fine.polygons.foreach_set("use_smooth", np.ones(len(fine.polygons), bool))
dense = bpy.data.objects.new("Fine", fine)
bpy.context.scene.collection.objects.link(dense)
for x, y, z, r in eyes:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r * 0.985, location=(x, y, z), segments=48, ring_count=32)
body.hide_render = True
layer = fine.color_attributes.new("ao", "FLOAT_COLOR", "POINT")
fine.color_attributes.active_color = layer
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for device in prefs.devices:
    device.use = device.type == "OPTIX"
scene.cycles.device = "GPU"
scene.cycles.samples = 128
scene.world = bpy.data.worlds.new("w")
scene.world.light_settings.distance = 0.06
bpy.ops.object.select_all(action="DESELECT")
dense.select_set(True)
bpy.context.view_layer.objects.active = dense
scene.render.bake.target = "VERTEX_COLORS"
bpy.ops.object.bake(type="AO")
shade = np.empty(len(points) * 4, np.float32)
fine.color_attributes["ao"].data.foreach_get("color", shade)
shade = base.relax(shade.reshape(-1, 4)[:, 0].astype(float), 2)
print("AO", np.percentile(shade, [1, 10, 50, 90]).round(2))
dominant = weights.argmax(1)
colliders = []
np.savez(os.path.join(work, "figure.npz"), points=points, weights=weights.astype(np.float32), tris=base.tris, uvs=base.uvs, names=np.array(names), field=field.values.astype(np.float32), field_origin=field.origin, field_voxel=field.voxel,
         eyes=eyes, lips=face.lips(), arm=base.arm, shade=shade.astype(np.float32), rest=base.points, inside=base.member([7]) & ~base.member([8]), margins=np.array(margins), **{"shape_" + k: v.astype(np.float32) for k, v in shapes.items()})
json.dump({"bones": rows, "colliders": colliders}, open(os.path.join(work, "rig.json"), "w"))
print("FIGURE", points.shape, points.min(0), points.max(0), "margins", [np.round(m[::6], 0).tolist() for m in margins[:1]], {k: float(np.abs(v).max().round(4)) for k, v in shapes.items()})
