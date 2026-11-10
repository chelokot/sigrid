from itertools import product

import bpy
import numpy as np

from bl_ext.user_default.mpfb.services.locationservice import LocationService

from . import sdf, texture
from .mesher import GridField, _vertices, vertex_normals
from .texture import srgb, _over, _stroke

MASK_DIR = LocationService.get_mpfb_data("textures")
MASKS = ("lips", "eyelids", "aureolae", "crotch", "fingernails", "toenails")


def _mask(name, size):
    image = bpy.data.images.load(f"{MASK_DIR}/mpfb_{name}.jpg")
    image.scale(size, size)
    pixels = np.empty(size * size * 4, np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(size, size, 4)[..., 0]


def _edges(obj):
    edges = np.empty(len(obj.data.edges) * 2, int)
    obj.data.edges.foreach_get("vertices", edges)
    return edges.reshape(-1, 2)


def _smooth(values, edges, iterations):
    n = len(values)
    degree = np.bincount(edges.ravel(), minlength=n).astype(float)
    for _ in range(iterations):
        acc = np.bincount(edges[:, 0], weights=values[edges[:, 1]], minlength=n)
        acc += np.bincount(edges[:, 1], weights=values[edges[:, 0]], minlength=n)
        values = 0.5 * values + 0.5 * acc / degree
    return values


def relief(body, field):
    co = _vertices(body)
    normals = vertex_normals(body)
    edges = _edges(body)
    n = len(co)
    degree = np.bincount(edges.ravel(), minlength=n).astype(float)[:, None]
    acc = np.zeros_like(co)
    np.add.at(acc, edges[:, 0], co[edges[:, 1]])
    np.add.at(acc, edges[:, 1], co[edges[:, 0]])
    length = np.linalg.norm(co[edges[:, 0]] - co[edges[:, 1]], axis=1)
    mean_length = np.bincount(edges.ravel(), weights=np.repeat(length, 2), minlength=n) / degree[:, 0]
    concavity = _smooth(((acc / degree - co) * normals).sum(1) / mean_length, edges, 2)
    occlusion = np.zeros(n)
    for step in (0.01, 0.02, 0.04, 0.07):
        occlusion += np.clip(step - sdf.evaluate(field, co + normals * step), 0, None) / step
    return concavity, _smooth(occlusion / 4, edges, 3)


def lid_margins(body, centres):
    co = _vertices(body)
    normals = vertex_normals(body)
    edges = _edges(body)
    margins = []
    for centre in centres:
        offset = co - centre
        distance = np.linalg.norm(offset, axis=1)
        facing = (offset * normals).sum(1) / distance
        front = (distance < 0.03) & (offset[:, 1] < 0)
        outer, inner = front & (facing > 0), front & (facing <= 0)
        crossing = (outer[edges[:, 0]] & inner[edges[:, 1]]) | (outer[edges[:, 1]] & inner[edges[:, 0]])
        pairs = edges[crossing]
        margins.append(co[np.unique(np.where(outer[pairs[:, 0]], pairs[:, 0], pairs[:, 1]))])
    return margins


def _hash(cells, seed):
    x = cells.astype(np.uint64) * np.array([73856093, 19349663, 83492791], np.uint64)
    h = x[:, 0] ^ x[:, 1] ^ x[:, 2] ^ np.uint64(seed * 2654435761)
    out = []
    for k in range(5):
        h = (h ^ (h >> np.uint64(13))) * np.uint64(1274126177) + np.uint64(k * 40503)
        out.append((h >> np.uint64(40)).astype(np.float64) / float(1 << 24))
    return np.stack(out, 1)


def _spots(pos, cell, radius, density, seed):
    base = np.floor(pos / cell).astype(np.int64)
    best = np.full(len(pos), np.inf)
    for offset in product((-1, 0, 1), repeat=3):
        cells = base + offset
        h = _hash(cells + (1 << 20), seed)
        centre = (cells + h[:, :3]) * cell
        scaled = np.linalg.norm(pos - centre, axis=1) / (radius * (0.5 + h[:, 3]))
        best = np.minimum(best, np.where(h[:, 4] < density, scaled, np.inf))
    return np.clip(1.5 - best, 0, 1)


def _gauss(pos, centre, sigma):
    return np.exp(-np.sum((pos - centre) ** 2, axis=1) / (2 * sigma ** 2))


def _crotch(co):
    midline = co[(np.abs(co[:, 0]) < 0.003) & (co[:, 2] > 0.6) & (co[:, 2] < 1.0)]
    return midline, midline[np.argmin(midline[:, 2])]


def anus(co, shape):
    midline, low = _crotch(co)
    behind = midline[(midline[:, 1] > low[1] + shape["anus"]["back"]) & (midline[:, 2] < low[2] + 0.06)]
    return behind[np.argmin(behind[:, 1])]


def vulva_window(co, shape):
    low = _crotch(co)[1]
    front = np.clip((low[2] + shape["front"] - co[:, 2]) / 0.008, 0, 1)
    under = np.clip((low[1] + shape["under"] - co[:, 1]) / 0.01, 0, 1)
    inside = (np.abs(co[:, 0]) < 0.02) & (co[:, 2] < low[2] + shape["front"] + 0.01) & (co[:, 2] > low[2] - 0.02)
    ramp = np.where(co[:, 1] < low[1], front, under) * inside
    return ramp * ramp * (3 - 2 * ramp)


def vulva(body, shape):
    co = _vertices(body)
    x = np.abs(co[:, 0])
    offset = shape["labia"] * np.exp(-((x - shape["labia_x"]) / shape["width"]) ** 2) - shape["cleft"] * np.exp(-(x / shape["width"]) ** 2)
    pucker = shape["anus"]["depth"] * np.exp(-(np.linalg.norm(co - anus(co, shape), axis=1) / shape["anus"]["radius"]) ** 2)
    body.data.vertices.foreach_set("co", (co + vertex_normals(body) * (offset * vulva_window(co, shape) - pucker)[:, None]).ravel())
    body.data.update()


def upper_lids(body, centres, count=14):
    lids = []
    for centre, margin in zip(centres, lid_margins(body, centres)):
        upper = margin[margin[:, 2] > centre[2] - 0.003]
        lids.append(_curve(upper, upper[:, 0] * np.sign(centre[0]), count))
    return lids


def _curve(points, axis_values, count):
    order = np.argsort(axis_values)
    xs, ys, zs = points[order].T
    samples = np.linspace(axis_values.min(), axis_values.max(), count)
    fit = [np.polyval(np.polyfit(axis_values[order], v, 2), samples) for v in (xs, ys, zs)]
    return np.stack(fit, 1)


def paint(body, frames, eyes, look, size):
    concavity, occlusion = relief(body, GridField(body))
    window = vulva_window(_vertices(body), look["vulva"])
    pix, pos, nrm, _, attributes = texture.texels(body, size, np.stack([concavity, occlusion, window], 1))
    masks = {name: _mask(name, size)[pix[:, 1], pix[:, 0]] for name in MASKS}
    c = {k: srgb(v) for k, v in look["colors"].items()}
    lateral = np.where(pos[:, :1] >= 0, pos, pos * [-1, 1, 1])
    color = np.repeat(c["skin"][None], len(pos), 0)
    variation = 0.5 + 0.25 * np.sin(pos @ [23.0, 7.0, 31.0]) + 0.25 * np.sin(pos @ [-11.0, 29.0, 17.0])
    color *= (0.97 + 0.06 * variation)[:, None]
    for bone, t, sigma, amount in look["flush"]:
        color = _over(color, c["flush"], amount * _gauss(lateral, frames.frame(bone).point(t), sigma))
    shade = np.clip(look["cavity"] * attributes[:, 0], 0, 0.3) + np.clip(look["occlusion"] * attributes[:, 1], 0, 0.3)
    color = color * (1 - shade[:, None]) + color * c["shadow"] * shade[:, None]
    color *= (1 + np.clip(-look["cavity"] * attributes[:, 0], 0, 0.06))[:, None]
    (left, radius), (right, _) = eyes
    bridge = (left + right) / 2 + [0, -0.012, -0.018]
    face = np.exp(-(((pos - bridge) / [0.034, 0.03, 0.022]) ** 2).sum(1) / 2) * (nrm[:, 1] < -0.1)
    shoulders = np.clip((pos[:, 2] - 1.2) / 0.15, 0, 1) * (pos[:, 2] < 1.5) * np.clip(np.abs(pos[:, 0]) / 0.12, 0, 1)
    freckles = _spots(pos, 0.0038, 0.00075, 0.5, 7) * face * 0.7 + _spots(pos, 0.009, 0.0011, 0.22, 11) * shoulders * 0.35
    color = _over(color, c["freckle"], np.clip(freckles, 0, 1))
    blush = look["blush"]
    for centre in (left, right):
        cheek = centre + np.array(blush["offset"]) * [np.sign(centre[0]), 1, 1]
        color = _over(color, c["blush"], blush["amount"] * _gauss(pos, cheek, blush["sigma"]))
    color = _over(color, c["blush"], 0.25 * _gauss(pos, bridge + [0, -0.02, -0.012], 0.008))
    for centre in (left, right):
        side = np.sign(centre[0])
        color = _over(color, c["contour"], 0.16 * _gauss(pos, centre + [side * 0.034, 0.012, -0.05], 0.011))
        color = _over(color, c["contour"], 0.12 * _gauss(pos, centre + [-side * 0.019, -0.012, -0.022], 0.005))
        color = color * (1 + 0.06 * _gauss(pos, centre + [side * 0.022, -0.012, -0.022], 0.008))[:, None]
    color = color * (1 + 0.06 * _gauss(pos, bridge + [0, -0.012, 0.004], 0.006))[:, None]
    color = _over(color, c["areola"], np.clip(masks["aureolae"] * 1.4, 0, 1))
    areola = pos[masks["aureolae"] > 0.5]
    for side in (1, -1):
        half = areola[areola[:, 0] * side > 0]
        tip = half[np.argmin(half[:, 1])]
        color = _over(color, c["nipple"], 0.8 * np.clip(1.6 - np.linalg.norm(pos - tip, axis=1) / 0.0035, 0, 1))
    color = _over(color, c["crotch"], np.clip(masks["crotch"], 0, 1) * 0.18)
    genitals = np.clip(attributes[:, 2], 0, 1)
    color = _over(color, c["genitals"], genitals * np.exp(-(pos[:, 0] / 0.011) ** 2))
    color = _over(color, c["cleft"], genitals * np.clip(1.3 - np.abs(pos[:, 0]) / 0.0014, 0, 1))
    color = _over(color, c["genitals"], 0.8 * np.exp(-(np.linalg.norm(pos - anus(_vertices(body), look["vulva"]), axis=1) / (1.6 * look["vulva"]["anus"]["radius"])) ** 2))
    color = _over(color, c["nails"], np.clip(masks["fingernails"] + masks["toenails"], 0, 1))
    lips = np.clip(masks["lips"] * 1.3, 0, 1)
    color = _over(color, c["lips"], lips)
    lip = pos[masks["lips"] > 0.5]
    bins = np.round(lip[:, 0] / 0.0015)
    seam = np.array([lip[bins == b][np.argmax(lip[bins == b][:, 1])] for b in np.unique(bins) if (bins == b).sum() > 3])
    seam = _curve(seam, seam[:, 0], 24)
    mouth = (np.abs(pos[:, 0]) < 0.04) & (np.abs(pos[:, 2] - seam[:, 2].mean()) < 0.02)
    line = texture._coverage(_stroke(pos[mouth], seam, np.full(len(seam), 0.0009)), 0.0006)
    color[mouth] = _over(color[mouth], c["lip_line"], line * 0.85)
    color = _over(color, c["eyeshadow"], np.clip(masks["eyelids"], 0, 1) * 0.45)
    centres = [e[0] for e in eyes]
    for centre, margin, lid in zip(centres, lid_margins(body, centres), upper_lids(body, centres)):
        side = np.sign(centre[0])
        near = (np.abs(pos[:, 0] - centre[0]) < 0.04) & (np.abs(pos[:, 2] - centre[2]) < 0.035) & (pos[:, 1] < centre[1] + 0.01)
        lash = np.vstack([lid, lid[-1] + [side * 0.0075, 0.003, 0.0035]])
        width = np.r_[np.linspace(0.001, 0.003, len(lid)), 0.0004]
        color[near] = _over(color[near], c["lash"], texture._coverage(_stroke(pos[near], lash, width), 0.0005))
        lower = margin[margin[:, 2] <= centre[2] - 0.003]
        low = _curve(lower, lower[:, 0] * side, 10)
        color[near] = _over(color[near], c["lash"], 0.35 * texture._coverage(_stroke(pos[near], low, np.full(10, 0.0006)), 0.0006))
        brow = np.array([centre + [side * dx, 0.0, dz] for dx, dz in look["brow"]["path"]])
        front = near & (nrm[:, 1] < -0.2) & (pos[:, 1] < centre[1])
        cover = texture._coverage(_stroke(pos[front][:, [0, 2]], brow[:, [0, 2]], look["brow"]["width"]), 0.0015)
        color[front] = _over(color[front], c["brow"], 0.92 * cover)
    return pix, np.clip(color, 0, 1)


def bake(body, frames, eyes, look, size, path):
    pix, color = paint(body, frames, eyes, look, size)
    image = np.zeros((size, size, 3))
    filled = np.zeros((size, size), bool)
    image[pix[:, 1], pix[:, 0]] = color
    filled[pix[:, 1], pix[:, 0]] = True
    image = texture.dilate(image, filled, 16)
    img = bpy.data.images.new(body.name + "Skin", size, size)
    img.pixels.foreach_set(np.concatenate([image, np.ones((size, size, 1))], -1).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    img.pack()
    return img
