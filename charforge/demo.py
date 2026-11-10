import sys, os
sys.path.insert(0, os.getcwd())
import bpy, numpy as np, mathutils
from mathutils import Matrix, Vector
from charforge import render, motion
from charforge.characters import sigrid as char
args = sys.argv[sys.argv.index("--") + 1:]
out, preview = args[0], "preview" in args
scene = bpy.context.scene
arm = bpy.data.objects["Armature"]
for t in arm.animation_data.nla_tracks: t.mute = True
arm.animation_data.action = None
outfit = ("Body", "Hair", "Eye", "Top", "Bottom", "Belt", "Skirt", "Mantle", "Boots", "Bracers", "Axe")
for o in bpy.data.objects:
    if o.type == "MESH": o.hide_render = not o.name.startswith(outfit)
axe = bpy.data.objects["Axe"]
axe_rest = np.array([v.co for v in axe.data.vertices]) @ np.array(axe.matrix_world)[:3, :3].T + np.array(axe.matrix_world)[:3, 3]
body = motion.Body(arm)
S = motion.SIDES
pose = {
    "pelvis": ((0.025, 0.0, -0.012), (1.0, -4.0, -7.0)),
    "rotate": {"spine_01": (-2.0, 3.0, 2.0), "spine_02": (-3.0, 3.0, 3.0), "spine_03": (-1.0, 1.5, 2.0), "neck_01": (-2.0, -2.0, 3.0), "head": (-5.0, -5.0, 2.0)},
    "legs": {"l": motion.leg(body, "l", forward=-0.02, yaw=8, track=1.15), "r": motion.leg(body, "r", forward=0.09, roll=10, yaw=22, track=1.35)},
    "arms": {},
    "reach": {"r": (np.array([-0.16, -0.13, 1.33]), np.array([-0.45, -0.25, 0.8]), 0.0),
              "l": (np.array([0.215, 0.01, 1.01]), np.array([1.2, 0.5, 1.3]), 0.0)},
    "hands": {"r": 1.0, "l": 0.25},
}
motion.apply(arm, body, pose)
garments = [bpy.data.objects[n] for n in char.CLEARANCE["garments"]]
clearance = motion.Clearance(bpy.data.objects["Body"], garments, char.CLEARANCE["margin"])
for side in S: motion._correction(arm, clearance, side)
hand = arm.pose.bones["hand_r"]
hm = arm.matrix_world @ hand.matrix
grip = np.array(hm @ Vector((0.0, 0.085, 0.015)))
centre = axe_rest.mean(0)
u, s, vt = np.linalg.svd(axe_rest - centre, full_matrices=False)
along = vt[0] * np.sign(vt[0][2])
proj = (axe_rest - centre) @ along
bottom = centre + along * proj.min()
offset = (axe_rest - centre) - np.outer(proj, along)
reach = np.linalg.norm(offset, axis=1)
blade = motion._unit(offset[reach > np.percentile(reach, 95)].mean(0))
import bmesh
bm = bmesh.new(); bm.from_mesh(axe.data); bm.verts.ensure_lookup_table()
seen, islands = set(), []
for v in bm.verts:
    if v.index in seen: continue
    stack, island = [v], []
    seen.add(v.index)
    while stack:
        w = stack.pop(); island.append(w)
        for e in w.link_edges:
            o = e.other_vert(w)
            if o.index not in seen: seen.add(o.index); stack.append(o)
    islands.append(island)
straps = [v for island in islands if np.ptp(np.array([axe_rest[w.index] for w in island]), axis=0).max() < 0.075 for v in island]
bmesh.ops.delete(bm, geom=straps, context="VERTS")
bm.to_mesh(axe.data); bm.free()
source = np.stack([along, blade, np.cross(along, blade)], 1)
up = motion._unit([-0.1, 0.42, 1.0])
out_dir = motion._unit(np.array([-1.0, 0.25, 0.0]) - (np.array([-1.0, 0.25, 0.0]) @ up) * up)
target = np.stack([up, out_dir, np.cross(up, out_dir)], 1)
rotation = target @ source.T
start = bottom + along * 0.1
placement = Matrix.Translation(Vector(grip)) @ Matrix(rotation.tolist()).to_4x4() @ Matrix.Scale(1.45, 4) @ Matrix.Translation(Vector(-start))
for m in list(axe.modifiers): axe.modifiers.remove(m)
axe.parent = None
axe.matrix_world = placement @ axe.matrix_world
bpy.context.view_layer.update()
rng = np.random.default_rng(4)
def mat(name, color, rough=0.9):
    return render.flat_material(name, color, rough)
def add(op, loc, scale, rot, material, **kw):
    op(**kw); o = bpy.context.active_object
    o.location, o.scale, o.rotation_euler = loc, scale, rot
    o.data.materials.append(material)
    for p in o.data.polygons: p.use_smooth = False
    return o
ground, stone, pine, bark = mat("ground", (0.06, 0.075, 0.035)), mat("stone", (0.07, 0.068, 0.065)), mat("pine", (0.025, 0.05, 0.035)), mat("bark", (0.09, 0.055, 0.035))
def height(x, y):
    r = np.hypot(x, y)
    return np.clip((r - 5) / 14, 0, 1) ** 2 * (1.2 + np.sin(x * 0.21) * np.cos(y * 0.17) * 1.4 + np.sin(x * 0.07 + y * 0.11) * 2.2) + np.clip((r - 18) / 20, 0, 1) * 6
bpy.ops.mesh.primitive_grid_add(x_subdivisions=70, y_subdivisions=70, size=90)
g = bpy.context.active_object
for v in g.data.vertices: v.co.z = height(v.co.x, v.co.y)
g.data.materials.append(ground)
for p in g.data.polygons: p.use_smooth = False
for ring, count in ((0, 1), (1, 7), (2, 14)):
    for i in range(count):
        a = i / count * 2 * np.pi + ring
        add(bpy.ops.mesh.primitive_cylinder_add, (np.cos(a) * ring * 0.95, np.sin(a) * ring * 0.95, -0.036), (0.52, 0.52, 0.04), (0, 0, rng.uniform(0, 3)), stone, vertices=int(rng.integers(6, 9)))
for i in range(90):
    a, r = rng.uniform(0, 2 * np.pi), rng.uniform(12, 38)
    x, y = np.cos(a) * r, np.sin(a) * r
    h, s = height(x, y), rng.uniform(0.9, 1.6)
    add(bpy.ops.mesh.primitive_cylinder_add, (x, y, h + 0.4 * s), (0.08 * s, 0.08 * s, 0.4 * s), (0, 0, 0), bark, vertices=5)
    for k in range(3):
        add(bpy.ops.mesh.primitive_cone_add, (x, y, h + (0.9 + k * 0.55) * s), ((0.75 - k * 0.18) * s,) * 2 + (0.55 * s,), (0, 0, rng.uniform(0, 3)), pine, vertices=7, depth=2)
for i in range(26):
    a, r = rng.uniform(0, 2 * np.pi), rng.uniform(3.2, 14)
    add(bpy.ops.mesh.primitive_ico_sphere_add, (np.cos(a) * r, np.sin(a) * r, 0.05), (rng.uniform(0.3, 0.9), rng.uniform(0.3, 0.9), rng.uniform(0.2, 0.5)), tuple(rng.uniform(0, 3, 3)), stone, subdivisions=1)
world = bpy.data.worlds.new("Sky"); world.use_nodes = True; scene.world = world
nt = world.node_tree; bg = nt.nodes["Background"]
sky = nt.nodes.new("ShaderNodeTexSky"); sky.sky_type = "NISHITA"; sky.sun_elevation = 0.2; sky.sun_rotation = 2.3; sky.air_density = 3.0; sky.dust_density = 4.0
nt.links.new(sky.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = 0.4
subject = bpy.data.collections.new("Subject")
for o in bpy.data.objects:
    if o.type == "MESH" and not o.hide_render and (o.name.startswith(outfit)): subject.objects.link(o)
def light(kind, loc, target, energy, color, size=1.0, only_subject=False):
    d = bpy.data.lights.new(kind, kind); d.energy = energy; d.color = color
    if kind == "AREA": d.size = size
    else: d.angle = 0.05
    o = bpy.data.objects.new(kind, d); scene.collection.objects.link(o); o.location = loc; o.visible_camera = False
    o.rotation_euler = mathutils.Vector(np.subtract(target, loc)).to_track_quat("-Z", "Y").to_euler()
    if only_subject: o.light_linking.receiver_collection = subject
light("AREA", (-2.4, -2.6, 2.9), (0, 0, 1.1), 520, (1.0, 0.82, 0.64), size=1.8, only_subject=True)
light("AREA", (2.2, 1.9, 2.2), (0, 0, 1.2), 1100, (0.55, 0.72, 1.0), size=0.9)
light("AREA", (-2.3, 2.1, 1.9), (0, 0, 1.1), 600, (0.62, 0.76, 1.0), size=0.9)
light("AREA", (1.8, -2.6, 0.7), (0, 0, 0.9), 90, (1.0, 0.85, 0.72), size=3.0, only_subject=True)
light("SUN", (-3, 6, 2), (0, 0, 0), 1.2, (1.0, 0.75, 0.5))
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"; prefs.get_devices()
for d in prefs.devices: d.use = d.type == "OPTIX"
scene.cycles.device = "GPU"
scene.cycles.samples = 48 if preview else 384
scene.cycles.use_denoising = True; scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.view_settings.view_transform = "AgX"; scene.view_settings.look = "AgX - Medium High Contrast"; scene.view_settings.exposure = 0.2
scene.render.resolution_x, scene.render.resolution_y = (400, 500) if preview else (1600, 2000)
world.mist_settings.start, world.mist_settings.depth = 5.0, 28.0
scene.view_layers[0].use_pass_mist = True
scene.use_nodes = True
ct = scene.node_tree; ct.nodes.clear()
rl = ct.nodes.new("CompositorNodeRLayers")
fog = ct.nodes.new("CompositorNodeMixRGB"); fog.inputs[2].default_value = (0.56, 0.61, 0.68, 1)
curve = ct.nodes.new("CompositorNodeMath"); curve.operation = "MULTIPLY"; curve.inputs[1].default_value = 0.3
ct.links.new(rl.outputs["Mist"], curve.inputs[0]); ct.links.new(curve.outputs[0], fog.inputs[0]); ct.links.new(rl.outputs["Image"], fog.inputs[1])
comp = ct.nodes.new("CompositorNodeComposite"); ct.links.new(fog.outputs[0], comp.inputs[0])
cam = render.free_camera()
focus = Vector((-0.04, 0.0, 1.0))
cam.location = (-1.3, -4.3, 0.6)
cam.rotation_euler = (focus - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 68
cam.data.shift_x = -0.06
cam.data.dof.use_dof = True; cam.data.dof.focus_distance = (focus - cam.location).length; cam.data.dof.aperture_fstop = 2.2
scene.camera = cam
scene.render.image_settings.file_format = "JPEG"; scene.render.image_settings.quality = 94
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
