import hashlib
import os

import bpy
import numpy as np

from .mesher import select

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")


def srgb(hex_color):
    h = hex_color.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def _raster(uv, triangles, size):
    pix, tri, bary = [], [], []
    for index, corners in enumerate(uv[triangles]):
        lo = np.floor(corners.min(0)).astype(int)
        hi = np.ceil(corners.max(0)).astype(int)
        xs, ys = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        p = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], -1)
        v0, v1 = corners[1] - corners[0], corners[2] - corners[0]
        den = v0[0] * v1[1] - v1[0] * v0[1]
        if abs(den) < 1e-12:
            continue
        d = p - corners[0]
        b1 = (d[:, 0] * v1[1] - v1[0] * d[:, 1]) / den
        b2 = (v0[0] * d[:, 1] - d[:, 0] * v0[1]) / den
        b0 = 1 - b1 - b2
        pad = 1.2 / np.sqrt(abs(den))
        inside = (b0 > -pad) & (b1 > -pad) & (b2 > -pad) & (p >= 0).all(1) & (p < size).all(1)
        pix.append(p[inside].astype(np.int32))
        tri.append(np.full(inside.sum(), index, np.int32))
        bary.append(np.stack([b0, b1, b2], -1)[inside].astype(np.float32))
    return np.concatenate(pix), np.concatenate(tri), np.concatenate(bary)


def texels(obj, size, attributes=None, loop_attributes=None):
    mesh = obj.data
    mesh.calc_loop_triangles()
    loops = np.empty(len(mesh.loop_triangles) * 3, int)
    mesh.loop_triangles.foreach_get("loops", loops)
    loops = loops.reshape(-1, 3)
    verts = np.empty(len(mesh.loop_triangles) * 3, int)
    mesh.loop_triangles.foreach_get("vertices", verts)
    verts = verts.reshape(-1, 3)
    polys = np.empty(len(mesh.loop_triangles), int)
    mesh.loop_triangles.foreach_get("polygon_index", polys)
    uv = np.empty(len(mesh.loops) * 2)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2) * size
    key = hashlib.sha1(uv.tobytes() + loops.tobytes()).hexdigest()[:16]
    cache = os.path.join(CACHE, f"raster_{key}_{size}.npz")
    if os.path.exists(cache):
        data = np.load(cache)
        pix, tri, bary = data["pix"], data["tri"], data["bary"]
    else:
        pix, tri, bary = _raster(uv, loops, size)
        os.makedirs(CACHE, exist_ok=True)
        np.savez(cache, pix=pix, tri=tri, bary=bary)
    co = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    corners = co[verts]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    values = co if attributes is None else np.hstack([co, attributes])
    sampled = np.einsum("nk,nkd->nd", bary, values[verts[tri]])
    out = pix, sampled[:, :3], normals[tri], polys[tri]
    if attributes is not None:
        out = (*out, sampled[:, 3:])
    if loop_attributes is not None:
        out = (*out, np.einsum("nk,nkd->nd", bary, loop_attributes[loops[tri]]))
    return out


def grade(img, spec):
    size = img.size[0]
    pixels = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(pixels)
    rgb = pixels.reshape(-1, 4)[:, :3]
    high, low = rgb.max(1), rgb.min(1)
    chroma = high - low
    safe = np.where(chroma > 1e-9, chroma, 1.0)
    r, g, b = rgb.T
    hue = np.where(high == r, ((g - b) / safe) % 6, np.where(high == g, (b - r) / safe + 2, (r - g) / safe + 4)) / 6
    hue = (np.where(chroma > 1e-9, hue, 0.0) + spec["hue"]) % 1.0
    value = np.clip(high * spec["value"], 0, 1)
    saturation = np.clip(np.where(high > 1e-9, chroma / np.maximum(high, 1e-9), 0.0) * spec["saturation"], 0, 1)
    sector = hue * 6
    f = sector - np.floor(sector)
    p, q, u = value * (1 - saturation), value * (1 - saturation * f), value * (1 - saturation * (1 - f))
    index = np.floor(sector).astype(int) % 6
    table = np.stack([np.stack(c, 1) for c in ((value, u, p), (q, value, p), (p, value, u), (p, q, value), (u, p, value), (value, p, q))])
    pixels.reshape(-1, 4)[:, :3] = table[index, np.arange(len(index))]
    img.pixels.foreach_set(pixels)
    img.save()
    img.pack()
    return img


def dilate(image, filled, steps):
    h, w, _ = image.shape
    for _ in range(steps):
        acc = np.zeros_like(image)
        cnt = np.zeros((h, w))
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            shifted = np.roll(np.roll(filled, dy, 0), dx, 1)
            acc += np.roll(np.roll(image * filled[..., None], dy, 0), dx, 1)
            cnt += shifted
        grow = (~filled) & (cnt > 0)
        image[grow] = acc[grow] / cnt[grow][:, None]
        filled = filled | grow
    return image


def _coverage(signed_distance, aa):
    return np.clip(0.5 - signed_distance / aa, 0.0, 1.0)


def _segment_distance(p, a, b):
    ab = b - a
    t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(p - (a + t[:, None] * ab), axis=1), t


def _stroke(p, points, widths):
    best = np.full(len(p), np.inf)
    for i in range(len(points) - 1):
        d, t = _segment_distance(p, points[i], points[i + 1])
        best = np.minimum(best, d - (widths[i] + (widths[i + 1] - widths[i]) * t) / 2)
    return best


def _over(color, layer, coverage):
    c = coverage[:, None]
    return color * (1 - c) + np.asarray(layer)[None] * c


def unwrap(obj):
    select([obj])
    obj.data.uv_layers.active = obj.data.uv_layers["UVMap"]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(island_margin=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")


def pack(objects, margin=0.004):
    select(objects)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(margin=margin, rotate=True, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


def bake_normals(obj, verts, faces, size, path, reach, strength):
    mesh = bpy.data.meshes.new("Detail")
    mesh.vertices.add(len(verts))
    mesh.vertices.foreach_set("co", verts.ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 3))
    mesh.polygons.foreach_set("loop_total", np.full(len(faces), 3))
    mesh.update()
    detail = bpy.data.objects.new("Detail", mesh)
    bpy.context.scene.collection.objects.link(detail)
    image = bpy.data.images.new(obj.name + "Normal", size, size)
    image.colorspace_settings.name = "Non-Color"
    image.generated_color = (0.5, 0.5, 1.0, 1.0)
    nodes = obj.data.materials[0].node_tree.nodes
    target = nodes.new("ShaderNodeTexImage")
    target.image = image
    nodes.active = target
    scene = bpy.context.scene
    engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    select([obj, detail])
    bpy.ops.object.bake(type="NORMAL", use_selected_to_active=True, cage_extrusion=reach, max_ray_distance=2 * reach, margin=16)
    scene.render.engine = engine
    bpy.data.objects.remove(detail)
    bpy.data.meshes.remove(mesh)
    nodes.remove(target)
    pixels = np.empty(size * size * 4, np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(size, size, 4)
    pix, _, _, _, sampled = texels(obj, size, strength[:, None])
    weight = np.zeros((size, size, 1))
    filled = np.zeros((size, size), bool)
    weight[pix[:, 1], pix[:, 0]] = sampled
    filled[pix[:, 1], pix[:, 0]] = True
    neutral = np.array([0.5, 0.5, 1.0])
    pixels[..., :3] = neutral + dilate(weight, filled, 16) * (pixels[..., :3] - neutral)
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    image.pack()
    return image
