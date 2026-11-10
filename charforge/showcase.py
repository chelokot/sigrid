import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy
import numpy as np
from mathutils import Vector

from charforge import render

GARMENTS = ("Top", "Bottom", "Belt", "Skirt", "Mantle", "Boots", "Bracers", "Helmet", "Axe")
SHOTS = {"hero": ("pelvis", (0.0, 0.0, 0.0), (1.5, -2.9, 0.4), 1.02), "back": ("pelvis", (0.0, 0.0, 0.0), (-1.6, 2.9, 0.4), 1.02),
         "side": ("pelvis", (0.0, 0.0, -0.03), (3.2, -0.25, 0.15), 1.02), "face": ("head", (0.0, -0.04, 0.05), (0.32, -0.92, 0.06), 0.17)}
POSES = [("Walk", 8), ("Run", 6), ("Jump", 20), ("Squat", 38), ("Squat", 72), ("Split", 80), ("Kick", 22), ("Idle", 0)]


def light(name, location, target, energy, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size = energy, size
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = Vector(np.subtract(target, location)).to_track_quat("-Z", "Y").to_euler()


def aim(camera, location, target, half_height):
    camera.location = location
    direction = np.subtract(target, location)
    camera.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    camera.data.sensor_fit = "VERTICAL"
    camera.data.sensor_height = 24
    camera.data.lens = 12 * np.linalg.norm(direction) / half_height


def stage():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 64
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.2, 0.22, 0.27, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    scene.world = world
    light("Key", (-2.0, -2.8, 3.0), (0, 0, 1.1), 420, 2.2)
    light("Fill", (2.6, -2.0, 1.4), (0, 0, 1.0), 110, 3.0)
    light("Rim", (0.8, 2.8, 2.6), (0, 0, 1.3), 320, 1.6)
    render.add_floor((0.16, 0.17, 0.2))
    return render.free_camera()


def pose(armature, action, frame):
    armature.animation_data.action = bpy.data.actions[action]
    bpy.context.scene.frame_set(frame)


def dress(on):
    for obj in bpy.data.objects:
        if obj.name.startswith(GARMENTS):
            obj.hide_render = not on or obj.name.startswith("Helmet")


def main():
    out = sys.argv[sys.argv.index("--") + 1]
    os.makedirs(out, exist_ok=True)
    armature = bpy.data.objects["Armature"]
    camera = stage()
    scene = bpy.context.scene
    for dressed in (False, True):
        dress(dressed)
        pose(armature, "Idle", 0)
        for name, (bone, shift, offset, half) in SHOTS.items():
            scene.render.resolution_x, scene.render.resolution_y = (1100, 1400) if name != "face" else (1100, 1100)
            target = np.array(armature.pose.bones[bone].head) + shift
            aim(camera, target + offset, target, half)
            render.render(os.path.join(out, f"{'dressed' if dressed else 'nude'}_{name}.png"))
    dress(False)
    scene.render.resolution_x, scene.render.resolution_y = 640, 800
    for i, (action, frame) in enumerate(POSES):
        pose(armature, action, frame)
        centre = np.array(armature.pose.bones["pelvis"].head) + [0.0, 0.0, 0.1]
        aim(camera, centre + [2.6, -4.6, 0.35], centre, 1.3)
        render.render(os.path.join(out, f"pose_{i}_{action.lower()}.png"))


main()
