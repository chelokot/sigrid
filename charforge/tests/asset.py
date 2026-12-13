import argparse
import logging
import os
import sys

import bpy
from mathutils.bvhtree import BVHTree


def mesh(name):
    return next(obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name.startswith(name))


def surface(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    points = [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]
    return BVHTree.FromPolygons(points, [p.vertices[:] for p in evaluated.data.polygons])


def load(script, description):
    parser = argparse.ArgumentParser(prog=f"blender -b --python-exit-code 1 -P charforge/tests/{os.path.basename(script)} --",
                                     description=description)
    parser.add_argument("glb", nargs="?", default="output/sigrid/sigrid.glb")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(args.glb), bone_heuristic="BLENDER", loglevel=logging.WARNING)
    arm = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    arm.animation_data_clear()
    for bone in arm.pose.bones:
        bone.matrix_basis.identity()
    body = mesh("Body")
    body.data.shape_keys.animation_data_clear()
    for key in body.data.shape_keys.key_blocks:
        key.value = 0
    bpy.context.view_layer.update()
    return arm, body
