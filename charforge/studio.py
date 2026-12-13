import os
import sys
from math import cos, radians, sin

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from charforge import render


def aim(obj, location, height):
    obj.location = location
    obj.rotation_euler = (Vector((0, 0, height)) - obj.location).to_track_quat("-Z", "Y").to_euler()


def light(name, location, power, diameter, color):
    source = bpy.data.lights.new(name, "AREA")
    source.energy = power
    source.shape = "DISK"
    source.size = diameter
    source.color = color
    obj = bpy.data.objects.new(name, source)
    bpy.context.scene.collection.objects.link(obj)
    aim(obj, location, 1)


def studio(path, outfit="Bikini"):
    scene = bpy.context.scene
    arm = bpy.data.objects["Armature"]
    body, hair = bpy.data.objects["Body"], bpy.data.objects["Hair"]
    clothes = {"Bikini": {"Top"}, "Dressed": {"Mantle", "Belt", "Skirt", "Boots", "Bracers"},
               "Classic": {"ClassicMantle", "ClassicBelt", "ClassicSkirt", "Boots", "Bracers"}}
    shown = {"Body", "Eye_L", "Eye_R", "Hair", "Bottom"} | clothes[outfit]
    bpy.ops.object.select_all(action="DESELECT")
    arm.hide_set(True)
    for obj in list(scene.objects):
        if obj.type == "MESH":
            hidden = obj.name not in shown
            obj.hide_set(hidden)
            obj.hide_render = hidden
    for target in (arm, body.data.shape_keys, hair.data.shape_keys):
        target.animation_data.nla_tracks["Sway"].mute = False
    strip = arm.animation_data.nla_tracks["Sway"].strips[0]
    scene.frame_start = int(strip.frame_start)
    scene.frame_end = int(strip.frame_end) - 1
    scene.frame_set(scene.frame_start + 6)
    scene.world = bpy.data.worlds.new("Skylight")
    scene.world.color = (0.32, 0.35, 0.41)
    render.add_backdrop((0.46, 0.52, 0.65), radius=42)
    body.active_material.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.05
    light("Softbox", (-2.4, -3.1, 4.7), 510, 3.2, (1.0, 0.91, 0.83))
    light("Fill", (2.9, -1.6, 2.8), 240, 2.7, (0.83, 0.91, 1.0))
    light("Edge", (1.4, 2.1, 3.5), 450, 2.2, (1.0, 0.81, 0.59))
    light("Back", (-2.6, 2.5, 2.6), 320, 3, (0.93, 0.95, 1.0))
    for name, yaw in (("Back", 180), ("Rear quarter", 134), ("Profile", 90), ("Front", 0), ("Front quarter", 40)):
        camera = render.free_camera()
        camera.name = name + " camera"
        camera.data.type = "ORTHO"
        camera.data.ortho_scale = 2.13
        angle = radians(yaw)
        aim(camera, (4 * sin(angle), -4 * cos(angle), 1.28), 0.94)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 1086
    scene.render.resolution_y = 1448
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -1.05
    scene.render.filepath = "//" + os.path.splitext(os.path.basename(path))[0] + ".png"
    for material in bpy.data.materials:
        if material.use_nodes:
            for node in material.node_tree.nodes:
                if node.type == "TEX_IMAGE":
                    material.node_tree.nodes.active = node
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.overlay.show_overlays = False
            view.region_3d.view_perspective = "CAMERA"
            view.region_3d.view_camera_zoom = 12
            view.shading.type = "SOLID"
            view.shading.color_type = "TEXTURE"
            view.shading.show_specular_highlight = False
    bpy.context.view_layer.objects.active = body
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path))


if __name__ == "__main__":
    studio(*sys.argv[sys.argv.index("--") + 1:])
