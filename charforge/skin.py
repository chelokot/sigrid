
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


def freckles(points):
    x, y, z = points.T
    cheek = np.exp(-((np.abs(x) - 0.041) / 0.021) ** 2 - ((z + 0.023) / 0.009) ** 2)
    bridge = np.exp(-(x / 0.024) ** 2 - ((z + 0.023) / 0.007) ** 2)
    mask = (cheek + bridge * 0.68) * np.clip((0.002 - y) / 0.008, 0, 1)
    dots = np.zeros_like(x)
    cluster = mask > 0.05
    plane = np.column_stack((x[cluster], z[cluster]))
    rng = np.random.default_rng(42)
    for spot in rng.uniform([-0.062, -0.039], [0.062, -0.007], (240, 2)):
        delta = (plane - spot) / rng.uniform(0.00055, 0.00155)
        dots[cluster] += rng.uniform(0.11, 0.31) * np.exp(-np.sum(delta ** 2, axis=1))
    return np.minimum(mask * dots, 0.33)


def paint(body, frames, eyes, look, face, size):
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
    x, depth, height = (lateral - frames.bones["pelvis"][0]).T
    posterior = (depth > 0.10) & (height > -0.24) & (height < 0.15) & (x < 0.28)
    u, v = x[posterior], height[posterior]
    lower = -0.142 + 3.8 * (u - 0.084) ** 2
    crease = np.exp(-((v - lower) / 0.025) ** 2 - (u / 0.117) ** 4)
    arch = np.exp(-((u - 0.127) / 0.084) ** 2 - ((v + 0.044) / 0.079) ** 2)
    weight = np.clip((depth[posterior] - 0.10) / 0.044, 0, 1)
    color[posterior] *= (1 + weight * (0.105 * arch - 0.25 * crease))[:, None]
    (left, radius), (right, _) = eyes
    bridge = (left + right) / 2 + [0, -0.012, -0.018]
    for centre in (left, right):
        side = np.sign(centre[0])
        color = _over(color, c["contour"], 0.12 * _gauss(pos, centre + [-side * 0.019, -0.012, -0.022], 0.005))
    color = color * (1 + 0.06 * _gauss(pos, bridge + [0, -0.012, 0.004], 0.006))[:, None]
    color = _over(color, c["areola"], look["areola"]["opacity"] * np.clip(masks["aureolae"] * look["areola"]["gain"] - look["areola"]["offset"], 0, 1))
    areola = pos[masks["aureolae"] > 0.5]
    for side in (1, -1):
        half = areola[areola[:, 0] * side > 0]
        tip = half[np.argmin(half[:, 1])]
        color = _over(color, c["nipple"], 0.8 * np.clip(1.6 - np.linalg.norm(pos - tip, axis=1) / look["areola"]["tip"], 0, 1))
    color = _over(color, c["crotch"], np.clip(masks["crotch"], 0, 1) * 0.18)
    genitals = np.clip(attributes[:, 2], 0, 1)
    color = _over(color, c["genitals"], genitals * np.exp(-(pos[:, 0] / 0.011) ** 2))
    color = _over(color, c["cleft"], genitals * np.clip(1.3 - np.abs(pos[:, 0]) / 0.0014, 0, 1))
    color = _over(color, c["genitals"], 0.8 * np.exp(-(np.linalg.norm(pos - anus(_vertices(body), look["vulva"]), axis=1) / (1.6 * look["vulva"]["anus"]["radius"])) ** 2))
    color = _over(color, c["nails"], np.clip(masks["fingernails"] + masks["toenails"], 0, 1))
    layer = face[pix[:, 1] * len(face) // size, pix[:, 0] * len(face) // size].astype(float)
    solid = layer[:, 3] > 0.5
    tone = np.median(color[solid], 0) * (layer[:, :3] / np.median(layer[solid, :3], 0)) ** look["contrast"]
    painted = layer[:, 3] > 0
    sockets = (lateral[painted] - left - [0, -0.015, 0.01]) / [0.038, 0.038, 0.028]
    centre = (pos[painted] - bridge - [0, -0.021, -0.023]) / [0.034, 0.035, 0.068]
    detail = np.minimum(np.linalg.norm(sockets, axis=1), np.linalg.norm(centre, axis=1))
    layer[painted, 3] *= np.clip(2 * (detail - 0.8), 0, 1)
    color = color * (1 - layer[:, 3:]) + tone * layer[:, 3:]
    blush = look["blush"]
    face_area = (pos[:, 2] > left[2] - 0.11) & (pos[:, 1] < left[1] + 0.05)
    cheek = _gauss(lateral[face_area], left + blush["offset"], blush["sigma"])
    tip = _gauss(pos[face_area], bridge + [0, -0.039, -0.025], 0.008)
    cheekbone = (lateral[face_area] - left - [0.013, -0.002, -0.044]) / [0.026, 0.030, 0.023]
    light = np.exp(-np.sum(cheekbone ** 2, axis=1))
    color[face_area] = _over(color[face_area], c["blush"], blush["amount"] * cheek + 0.22 * tip)
    color[face_area] *= (1 + 0.135 * light + 0.052 * tip ** 3)[:, None]
    color[face_area] = _over(color[face_area], c["freckle"], freckles(pos[face_area] - (left + right) / 2))
    lip = lateral[(masks["lips"] > 0.5) & face_area]
    half_width = np.percentile(lip[:, 0], 99)
    mouth = (np.abs(pos[:, 0]) < half_width + 0.006) & (np.abs(pos[:, 2] - np.median(lip[:, 2])) < 0.02) & (pos[:, 1] < left[1])
    x, y, z = lateral[mouth].T
    sections = np.array_split(lip[lip[:, 0].argsort()], 20)
    stations = [np.median(q[:, 0]) for q in sections]
    seam = np.array([np.median(q[q[:, 1] >= np.percentile(q[:, 1], 85), 2]) for q in sections])
    seam = np.convolve(np.pad(seam, 1, mode="edge"), [0.25, 0.5, 0.25], "valid")
    height = z - np.interp(x, stations, seam)
    depth = y - np.interp(x, stations, [np.percentile(q[:, 1], 5) for q in sections])
    lips = np.clip(masks["lips"][mouth] * 1.15, 0, 1)
    fade = np.clip((half_width + 0.002 - x) / 0.007, 0, 1)
    fold = np.exp(-(height / 0.0025) ** 2) * np.clip(depth / 0.005, 0, 1)
    gloss = np.exp(-((height + 0.005) / 0.0023) ** 2 - (x / 0.011) ** 2)
    color[mouth] = _over(color[mouth], c["lips"], 0.76 * lips * fade)
    color[mouth] *= (1 + lips * (0.17 * gloss - 0.068 * np.tanh(height / 0.002)))[:, None]
    color[mouth] = _over(color[mouth], c["lip_line"], 0.68 * fold * fade)
    color = _over(color, c["eyeshadow"], np.clip(masks["eyelids"], 0, 1) * 0.24)
    centres = [e[0] for e in eyes]
    for centre, margin, lid in zip(centres, lid_margins(body, centres), upper_lids(body, centres)):
        side = np.sign(centre[0])
        near = (np.abs(pos[:, 0] - centre[0]) < 0.04) & (np.abs(pos[:, 2] - centre[2]) < 0.035) & (pos[:, 1] < centre[1] + 0.01)
        lash = np.vstack([lid, lid[-1] + [side * 0.007, 0.003, 0.0036]])
        width = np.r_[np.linspace(0.0007, 0.0045, len(lid)), 0.0001]
        plane = pos[near][:, [0, 2]]
        fold = _stroke(plane, lash[:, [0, 2]], width)
        arc = np.sin(np.linspace(0, np.pi, len(lid)))
        arch = lid[:, [0, 2]].copy()
        arch[:, 1] += 0.0038 + 0.0026 * arc
        crease = _stroke(plane, arch, 0.0015 * arc)
        light = _stroke(plane, arch - [0, 0.0026], 0.002 * arc)
        color[near] = _over(color[near], c["eyeshadow"], 0.48 * np.exp(-(np.maximum(crease, 0) / 0.004) ** 2))
        color[near] = _over(color[near], c["lip_line"], 0.44 * texture._coverage(crease, 0.0022))
        color[near] *= (1 + 0.24 * texture._coverage(light, 0.003))[:, None]
        color[near] = _over(color[near], c["lash"], 0.37 * np.exp(-(np.maximum(fold, 0) / 0.0026) ** 2))
        color[near] = _over(color[near], c["lash"], texture._coverage(fold, 0.0012))
        lower = margin[(margin[:, 2] <= centre[2] - 0.002) & (margin[:, 2] > centre[2] - 0.01)]
        low = _curve(lower, lower[:, 0] * side, 10)
        lower_rim = _stroke(plane, low[:, [0, 2]], np.linspace(0.0001, 0.0016, len(low)))
        color[near] = _over(color[near], c["lip_line"], 0.48 * texture._coverage(lower_rim, 0.002))
        front = near & (nrm[:, 1] < -0.15)
        x, _, z = (pos[front] - centre).T
        x *= side
        path, arch = np.array(look["brow"]["path"]).T
        delta = z - np.interp(x, path, arch)
        half = np.interp(x, path, look["brow"]["width"]) / 2
        roots = np.clip((x - path[0] - delta * 0.45) / 0.011, 0, 1)
        strand = (x - delta * (1.55 + 45 * x)) * 2720
        grain = np.sin(strand + np.sin(strand * 0.34)) + 0.46 * np.sin(strand * 1.69 + side)
        ends = np.maximum(path[0] - x + delta * 0.45, x - path[-1])
        distance = np.maximum(ends, np.abs(delta) - half - grain * (0.00033 - 0.00023 * roots))
        cover = texture._coverage(distance, 0.0018)
        surround = np.exp(-(np.maximum(0, distance) / 0.0035) ** 2)
        color[front] = _over(color[front], c["contour"], 0.23 * surround)
        crown = np.clip((delta / half + 0.14) * 0.94, 0, 1)
        opacity = (0.98 - 0.32 * crown) * (0.43 + 0.57 * roots) + grain * (0.13 - 0.085 * roots)
        color[front] = _over(color[front], c["brow"], cover * np.clip(opacity, 0, 1))
    return pix, np.clip(color, 0, 1)


def bake(body, frames, eyes, look, face, size, path):
    pix, color = paint(body, frames, eyes, look, face, size)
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
