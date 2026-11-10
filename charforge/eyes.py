import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from . import texture
from .mesher import _vertices
from .texture import srgb, _over


def eyeballs(helpers, radius_scale):
    balls = []
    for helper in helpers:
        co = _vertices(helper)
        centre = co.mean(0)
        radius = np.linalg.norm(co - centre, axis=1).mean() * radius_scale
        name, old = helper.name, helper.data
        bpy.data.objects.remove(helper)
        bpy.data.meshes.remove(old)
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bm.loops.layers.uv.new("UVMap")
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=radius, calc_uvs=True,
                                  matrix=Matrix.Translation(centre) @ Matrix.Rotation(np.radians(90), 4, "X"))
        bm.to_mesh(mesh)
        bm.free()
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.vertex_groups.new(name="head").add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
        balls.append((obj, centre, radius))
    return balls


def paint(pos, centre, look):
    c = {k: srgb(v) for k, v in look["colors"].items()}
    d = pos - centre
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    tilt = np.radians(look["gaze_up"])
    gaze = np.array([0.0, -np.cos(tilt), np.sin(tilt)])
    angle = np.degrees(np.arccos(np.clip(d @ gaze, -1, 1)))
    phi = np.arctan2(d[:, 2], d[:, 0] * np.sign(centre[0]))
    iris_angle, pupil_angle = look["iris_angle"], look["pupil_angle"]
    color = _over(np.repeat(c["sclera"][None], len(pos), 0), c["sclera_edge"], np.clip((angle - 55) / 40, 0, 1))
    t = np.clip((angle - pupil_angle) / (iris_angle - pupil_angle), 0, 1)
    iris = c["iris_inner"][None] * (1 - t[:, None]) + c["iris_outer"][None] * t[:, None]
    iris = _over(iris, c["iris_ring"], np.clip(1 - np.abs(t - 0.22) / 0.12, 0, 1) * 0.8)
    iris *= (0.85 + 0.15 * np.sin(phi * 23 + np.sin(phi * 7) * 2))[:, None]
    inside = np.clip((iris_angle - angle) / 1.2, 0, 1)[:, None]
    color = color * (1 - inside) + iris * inside
    color = _over(color, c["limbus"], np.clip(1 - np.abs(angle - iris_angle + 1.2) / 2.2, 0, 1))
    color = _over(color, c["pupil"], np.clip((pupil_angle - angle) / 1.0, 0, 1))
    color *= (1 - look["lid_shadow"] * np.clip((d[:, 2] - 0.15) / 0.35, 0, 1))[:, None]
    for spot_angle, spot_phi, spot_radius, strength in look["catchlights"]:
        a, p = np.radians(spot_angle), np.radians(spot_phi)
        spot = np.array([np.sin(a) * np.cos(p), -np.cos(a), np.sin(a) * np.sin(p)])
        spot[0] *= np.sign(centre[0])
        gap = np.degrees(np.arccos(np.clip(d @ spot, -1, 1)))
        color = _over(color, np.ones(3), strength * np.clip((spot_radius - gap) / 0.8, 0, 1))
    return color


def bake(balls, look, size, path):
    image = np.zeros((size, size, 3))
    filled = np.zeros((size, size), bool)
    obj, centre, _ = balls[0]
    pix, pos, _, _ = texture.texels(obj, size)
    image[pix[:, 1], pix[:, 0]] = paint(pos, centre, look)
    filled[pix[:, 1], pix[:, 0]] = True
    image = texture.dilate(image, filled, 8)
    img = bpy.data.images.new("Eyes", size, size)
    img.pixels.foreach_set(np.concatenate([image, np.ones((size, size, 1))], -1).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    img.pack()
    return img
