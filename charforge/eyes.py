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
    color = _over(np.repeat(c["sclera"][None], len(pos), 0), c["sclera_edge"], np.clip((angle - 32) / 42, 0, 1))
    t = np.clip((angle - pupil_angle) / (iris_angle - pupil_angle), 0, 1)
    iris = c["iris_inner"][None] * (1 - t[:, None]) + c["iris_outer"][None] * t[:, None]
    collar = 0.14 + 0.065 * np.sin(phi * 17 + 0.65 * np.sin(phi * 5))
    iris = _over(iris, c["iris_ring"], 0.72 * np.exp(-((t - collar) / 0.14) ** 2))
    fibre = np.sin(phi * 23 + 2 * np.sin(phi * 7) + t) + 0.65 * np.cos(phi * 51 - t * 3)
    fibre += 0.55 * np.sin(phi * 83 + 4 * np.sin(phi * 17) + t * 2)
    caustic = np.exp(-((t - 0.63) / 0.27) ** 2) * np.maximum(0, -np.sin(phi))
    iris *= ((0.8 + 0.14 * fibre) * (1 - 0.54 * np.sin(phi) + caustic * 0.43))[:, None]
    inside = np.clip((iris_angle - angle) / 1.5, 0, 1)[:, None]
    color = color * (1 - inside) + iris * inside
    color = _over(color, c["limbus"], np.clip(1.45 - np.abs(angle - iris_angle + 0.9) / 2.6, 0, 1))
    color = _over(color, c["pupil"], np.clip((pupil_angle - angle) / 1.6, 0, 1))
    color *= (1 - look["lid_shadow"] * np.clip((d[:, 2] - 0.03) / 0.33, 0, 1))[:, None]
    for spot_angle, spot_phi, spot_radius, strength in look["catchlights"]:
        a, p = np.radians(spot_angle), np.radians(spot_phi)
        spot = np.array([np.sin(a) * np.cos(p), -np.cos(a), np.sin(a) * np.sin(p)])
        spot[0] *= np.sign(centre[0])
        gap = np.degrees(np.arccos(np.clip(d @ spot, -1, 1)))
        glint = np.clip((spot_radius - gap) / 1.1, 0, 1)
        halo = 0.12 * np.exp(-(gap / (1.45 * spot_radius)) ** 2)
        color = _over(color, np.ones(3), strength * np.maximum(glint, halo))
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
