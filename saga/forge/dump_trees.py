import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

out, source, only = sys.argv[sys.argv.index("--") + 1:][:3]
WIDTH, HEIGHT = 512, 640
COUNT = 3
name, variant = only.split(":")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(source, name, f"{name}.gltf"))
scene = bpy.context.scene
tree = next(o for o in scene.objects if o.type == "MESH" and f"_{variant}_" in o.name)
for o in list(scene.objects):
    if o is not tree:
        bpy.data.objects.remove(o)
tree.location = (0, 0, 0)
co = np.empty(len(tree.data.vertices) * 3)
tree.data.vertices.foreach_get("co", co)
co = (np.array(tree.matrix_world.to_3x3()) @ co.reshape(-1, 3).T).T
trunk = co[(co[:, 2] < co[:, 2].min() + 1.0)]
centre = np.median(trunk, 0)
tall = co[:, 2].max()
reach = np.percentile(np.linalg.norm(co[:, :2] - centre[:2], axis=1), 99.8)
print("TREE", name, variant, "tall", round(tall, 2), "reach", round(reach, 2), "centre", centre.round(2))

for material in tree.data.materials:
    nodes, links = material.node_tree.nodes, material.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    base = bsdf.inputs["Base Color"].links[0].from_socket
    output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    needle = "twig" in material.name
    over = nodes.new("ShaderNodeAmbientOcclusion")
    over.samples, over.inputs["Distance"].default_value = 8, 0.45
    over.inputs["Normal"].default_value = (0, 0, 1)
    up = nodes.new("ShaderNodeCombineXYZ")
    up.inputs[2].default_value = 1
    links.new(up.outputs[0], over.inputs["Normal"])
    deep = nodes.new("ShaderNodeAmbientOcclusion")
    deep.samples, deep.inputs["Distance"].default_value = 8, 0.8
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.0
    where = nodes.new("ShaderNodeNewGeometry")
    links.new(where.outputs["Position"], noise.inputs["Vector"])
    add = nodes.new("ShaderNodeMath")
    add.operation = "MULTIPLY_ADD"
    links.new(noise.outputs["Fac"], add.inputs[0])
    add.inputs[1].default_value = 0.55
    links.new(over.outputs["AO"], add.inputs[2])
    ramp = nodes.new("ShaderNodeMapRange")
    ramp.interpolation_type = "SMOOTHSTEP"
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = (0.66, 0.92) if needle else (0.95, 1.2)
    links.new(add.outputs[0], ramp.inputs["Value"])
    shade = nodes.new("ShaderNodeMixRGB")
    shade.blend_type = "MULTIPLY"
    shade.inputs[0].default_value = 0.85
    links.new(base, shade.inputs[1])
    links.new(deep.outputs["AO"], shade.inputs[2])
    mix = nodes.new("ShaderNodeMixRGB")
    links.new(ramp.outputs[0], mix.inputs[0])
    links.new(shade.outputs[0], mix.inputs[1])
    mix.inputs[2].default_value = (0.78, 0.82, 0.88, 1)
    emit = nodes.new("ShaderNodeEmission")
    links.new(mix.outputs[0], emit.inputs[0])
    links.new(emit.outputs[0], output.inputs["Surface"])
    material["emit"], material["colour"] = emit.name, mix.name

scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for device in prefs.devices:
    device.use = device.type == "OPTIX"
scene.cycles.device = "GPU"
scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 0
scene.render.film_transparent = True
scene.render.use_persistent_data = True
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x, scene.render.resolution_y = WIDTH, HEIGHT
scene.render.image_settings.color_mode = "RGBA"
spans = np.zeros(len(tree.data.polygons), np.int32)
tree.data.polygons.foreach_get("material_index", spans)
starts = np.zeros(len(spans), np.int32)
tree.data.polygons.foreach_get("loop_start", starts)
corners = np.zeros(len(tree.data.loops), np.int32)
tree.data.loops.foreach_get("vertex_index", corners)
twig = next(i for i, m in enumerate(tree.data.materials) if "twig" in m.name)
needles = co[corners[starts[spans == twig]]][::7]
wood = co[corners[starts[spans != twig]]]
found = []
for level in np.arange(co[:, 2].min() + 1.0, tall - 1.6, 0.30):
    near = wood[np.abs(wood[:, 2] - level) < 0.25]
    axis = near[np.linalg.norm(near[:, :2] - centre[:2], axis=1) < 0.45][:, :2]
    if len(axis) < 5:
        continue
    axis = np.median(axis, 0)
    part = needles[np.abs(needles[:, 2] - level) < 0.28]
    d = part[:, :2] - axis
    r = np.linalg.norm(d, axis=1)
    turn = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    far = (r > 0.35) & (r < 2.6)
    for at in range(-180, 180, 12):
        gap = np.abs((turn - at + 180) % 360 - 180)
        inside = far & (gap < 26)
        if inside.sum() > 50:
            crowd = (far & (gap > 26) & (gap < 42)).sum() / inside.sum()
            found.append((inside.sum() / (1 + 2.5 * crowd), level, at, axis, np.percentile(r[inside], 97)))
found.sort(key=lambda f: -f[0])
chosen = []
for f in found:
    if all(abs(f[1] - c[1]) > 0.5 or abs((f[2] - c[2] + 180) % 360 - 180) > 50 for c in chosen):
        chosen.append(f)
    if len(chosen) == COUNT:
        break
camera = bpy.data.cameras.new("c")
camera.type = "ORTHO"
eye = bpy.data.objects.new("c", camera)
scene.collection.objects.link(eye)
scene.camera = eye
for number, (score, level, at, axis, lengthy) in enumerate(chosen):
    span = lengthy * 1.06
    camera.ortho_scale = span
    camera.clip_start, camera.clip_end = 5 - 0.42, 5 + 0.34
    a = math.radians(at)
    along, side = Vector((math.cos(a), math.sin(a), 0)), Vector((math.sin(a), -math.cos(a), 0))
    middle = Vector((axis[0], axis[1], level)) + along * span / 2
    print("BOUGH", name, variant, number, round(float(level), 2), at, round(float(lengthy), 2), int(score))
    for tag, up in (("top", 1), ("low", -1)):
        frame = Matrix((side * up, along, Vector((0, 0, up)))).transposed().to_4x4()
        frame.translation = middle + Vector((0, 0, 5 * up))
        eye.matrix_world = frame
        for m in tree.data.materials:
            nodes, links = m.node_tree.nodes, m.node_tree.links
            snow = nodes[m["colour"]].inputs[0]
            if up > 0:
                links.new(next(n for n in nodes if n.type == "MAP_RANGE").outputs[0], snow)
            else:
                links.remove(snow.links[0])
                snow.default_value = 0.08
        scene.render.filepath = f"{out}/{name}_{variant}_{number}_{tag}.png"
        bpy.ops.render.render(write_still=True)
