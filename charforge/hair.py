import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import sdf, texture
from .lowpoly import Part, curve_loft, grid_part, loft, ring


def catmull_rom(points, samples):
    p = np.asarray(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    lengths = np.linalg.norm(np.diff(p[1:-1], axis=0), axis=1)
    cumulative = np.concatenate([[0], np.cumsum(lengths)])
    out = []
    for s in np.linspace(0, cumulative[-1], samples):
        i = min(np.searchsorted(cumulative, s, side="right") - 1, len(lengths) - 1)
        t = (s - cumulative[i]) / lengths[i]
        p0, p1, p2, p3 = p[i], p[i + 1], p[i + 2], p[i + 3]
        out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return np.array(out)


class Head:
    def __init__(self, field, eyes, spec):
        self.field = field
        self.eye = (eyes[0] + eyes[1]) / 2
        self.centre = self.eye + spec["centre"]
        self.spec = spec

    def hit(self, direction, lift):
        return sdf.march(self.field, self.centre, np.asarray(direction, float)[None], lift, 0.25)[0]


def _unit(vectors):
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def sweep(head, spec):
    guides = np.asarray(spec["guides_mm"], float) / 1000
    part = np.asarray(spec["part_mm"]) / 1000
    ridges = np.asarray(spec["ridges_mm"]) / 1000
    across = np.linspace(1, 0, len(guides))[:, None] ** 2
    along = np.linspace(0, 1, len(part))
    drift = part * (across + (1 - across) * np.clip((along - 0.7) / 0.3, 0, 1))
    volume = np.interp(along, [0, 0.16, 0.72, 1], [0.2, 1, 0.82, 0.25])
    halves = []
    for sign in (-1, 1):
        rails = head.eye + guides * [sign, 1, 1]
        rails[:, :, 0] += drift
        rails = sdf.push_out(head.field, rails.reshape(-1, 3), head.spec["lift"]).reshape(rails.shape)
        columns = [rails[0]]
        for a, b, rise in zip(rails, rails[1:], ridges):
            normal = _unit((a + b) / 2 - head.centre)
            columns.append(a + (b - a) * 0.6 + normal * (volume * rise)[:, None])
            columns.append(b)
        halves.append(np.stack(columns, 1))
    grid = np.concatenate((halves[0][:, :0:-1], halves[1]), 1)
    cap = grid_part("hair_sweep", "sweep", grid, ["head"], closed=False, inside=head.centre)
    indices = np.arange(len(cap.verts)).reshape(grid.shape[:2])
    edge = np.concatenate((indices[0, :-1], indices[:-1, -1], indices[-1, :0:-1], indices[:0:-1, 0]))
    inner = len(cap.verts) + np.arange(len(edge))
    cap.verts = np.vstack((cap.verts, head.centre + 0.55 * (cap.verts[edge] - head.centre)))
    cap.faces.extend(zip(edge, inner, np.roll(inner, -1), np.roll(edge, -1)))
    cap.uvs.extend([((0, 0), (0, -1), (1, -1), (1, 0))] * len(edge))
    cap.flows = np.asarray(cap.uvs) * [2 * len(ridges), 1]
    return cap


def fold(head, control):
    profile = np.asarray(control, float) / 1000
    points = head.eye + profile[:, :3]
    tangent = _unit(np.gradient(points, axis=0))
    side = _unit(np.cross(tangent, points - head.centre))
    normal = np.cross(side, tangent)
    stations = [(p, s, n, ring(7, w, w, d, d)) for p, s, n, (w, d) in zip(points, side, normal, profile[:, 3:])]
    return loft("hair_fold", "hair", stations, ["head"])


def facets(part):
    triangles, flows = [], []
    for i, (face, flow) in enumerate(zip(part.faces, part.flows)):
        if len(face) == 3:
            triangles.append(face)
            flows.append(flow)
        else:
            for start in (i % 2, i % 2 + 2):
                corners = (start, (start + 1) % 4, (start + 2) % 4)
                triangles.append(tuple(face[j] for j in corners))
                flows.append(tuple(flow[j] for j in corners))
    return Part(part.name, part.material, part.verts, triangles, flows, part.bones)


def lock(head, spec, key):
    path = catmull_rom(head.eye + spec["path"], 10)
    radii = spec["radius"] * np.interp(np.linspace(0, 1, len(path)), [0, 0.25, 0.58, 1], [0.55, 1, 0.82, 0.035])
    path = sdf.push_out(head.field, path, radii * 0.4)
    blade = curve_loft("hair_lock", "hair", path, radii, 7, [key], up=(0, -1, 0), squash=0.46)
    return [blade], path[3:]


def braid(head, spec):
    t = np.linspace(0, 1, 37)
    radii = np.linspace(*spec["radius"], len(t))
    path = catmull_rom(head.eye + spec["path"], len(t))
    path = sdf.push_out(head.field, path, (0.77 * radii + 0.002) * np.clip(t / 0.12, 0, 1))
    path[1:-1] = (path[:-2] + 2 * path[1:-1] + path[2:]) * 0.25
    tangent = _unit(np.gradient(path, axis=0))
    turn = np.pi * t * 0.43
    guide = np.stack((np.cos(turn), -np.sin(turn), 0.68 * np.sin(t * np.pi)), 1)
    side = _unit(np.cross(tangent, guide))
    normal = np.cross(side, tangent)
    phase = 2 * np.pi * spec["turns"] * (0.72 * t + 0.28 * t * t)
    gather = (1 - 0.67 * np.clip((t - 0.91) / 0.09, 0, 1)) * np.clip(t / 0.11, 0, 1)
    parts = []
    for angle in (phase, phase + 2 * np.pi / 3, phase - 2 * np.pi / 3):
        offset = 0.51 * np.sin(angle)[:, None] * side + 0.27 * np.sin(2 * angle)[:, None] * normal
        strand = path + offset * (radii * gather)[:, None]
        stations = [(p, s, n, ring(7, r * 0.63, r * 0.63, r * 0.5, r * 0.5)) for p, s, n, r in zip(strand, side, normal, radii)]
        parts.append(loft("hair_weave", "weave", stations, ["braid"]))
    end = path[-1]
    axis = _unit(tangent[-1] + [0, 0, -1])
    for shift in (-0.004, 0.003):
        band = end + np.array([shift - 0.004, shift, shift + 0.004])[:, None] * axis
        parts.append(curve_loft("hair_tie", "tie", band, radii[-1] * np.array([0.89, 0.97, 0.89]), 10, ["braid"], up=normal[-1]))
    tip = end + np.array([(0, 0, 0), (0.002, -0.011, -0.018), (0.007, -0.021, -0.04), (0.011, -0.026, -0.065), (0.017, -0.031, -0.093)])
    parts.append(curve_loft("hair_tip", "hair", tip, radii[-1] * np.array([0.72, 1.16, 1.28, 0.76, 0.06]), 9, ["braid"], up=normal[-1], squash=0.82))
    return parts, np.concatenate((path, tip[1:]))


def hairstyle(head):
    spec = head.spec
    parts = [sweep(head, spec["sweep"]), *(fold(head, shape) for shape in spec["folds_mm"])]
    chains = {}
    for index, strand in enumerate(spec["locks"]):
        key = f"braid_lock_{index}"
        blades, path = lock(head, strand, key)
        parts.extend(blades)
        chains[key] = (path, strand["bones"])
    plait, path = braid(head, spec["braid"])
    parts.extend(plait)
    chains["braid"] = (path, spec["braid"]["bones"])
    return [facets(part) for part in parts], chains


def lashes(lids, centres, spec):
    parts = []
    for lid, centre in zip(lids, centres):
        side = np.sign(centre[0])
        verts, faces, uvs = [], [], []
        for k in range(len(lid) - 1):
            f = (k + 0.5) / (len(lid) - 1)
            base = (lid[k] + lid[k + 1]) / 2
            outward = base - centre
            outward /= np.linalg.norm(outward)
            length = spec["length"][0] + (spec["length"][1] - spec["length"][0]) * f ** 1.4
            tip = base + (outward * 0.45 + np.array([side * 0.3 * f, -0.6, 0.38])) * length
            i = len(verts)
            verts += [lid[k] - outward * 0.0005, lid[k + 1] - outward * 0.0005, tip]
            faces.append((i, i + 1, i + 2))
            uvs.append(((f - 0.02, 0.0), (f + 0.02, 0.0), (f, 1.0)))
        parts.append(Part("lash", "lash", verts, faces, uvs, ["head"]))
    return parts


def visibility(obj):
    vertices = obj.data.vertices
    tree = BVHTree.FromPolygons([v.co for v in vertices], [p.vertices[:] for p in obj.data.polygons], all_triangles=True)
    sample = np.arange(32) + 0.5
    angle = np.pi * (3 - np.sqrt(5)) * sample
    r = np.sqrt(sample / len(sample))
    rays = [Vector(v) for v in np.stack((r * np.cos(angle), r * np.sin(angle), np.sqrt(1 - r * r)), axis=1)]
    up = Vector((0, 0, 1))
    light = np.ones(len(vertices))
    for v in vertices:
        rotation = up.rotation_difference(v.normal)
        origin = v.co + 0.0004 * v.normal
        distances = (tree.ray_cast(origin, rotation @ ray, 0.035)[3] for ray in rays)
        light[v.index] -= 0.75 * sum(1 - d / 0.035 for d in distances if d is not None) / len(rays)
    return light


def paint(material, position, normal, flow, look, layer, eye):
    u, v = flow[:, 0], flow[:, 1]
    root, mid, tip, tie, lash = (texture.srgb(look[k]) for k in ("root", "mid", "tip", "tie", "lash"))
    along = np.clip(v, 0, 1)[:, None]
    color = mid + (root - mid) * np.clip(1 - along / 0.18, 0, 1) + (tip - mid) * np.clip((along - 0.55) / 0.45, 0, 1)
    ridge = np.abs(((u + 0.5) % 1.0) - 0.5)
    shine = np.where(material == "sweep", 0.04 - 0.17 * np.exp(-(ridge / 0.115) ** 2), 0.16 * np.cos(4 * np.pi * u))
    fibre = 0.07 * np.sin(u * 2 * np.pi * 5 + v * 3) + 0.03 * np.sin(u * 2 * np.pi * 29 + v * 4) + 0.02 * np.sin(u * 2 * np.pi * 53 - v * 7) - 0.05
    color = color * (1 + look["grain"] * (fibre + shine))[:, None]
    nape = np.clip((eye[2] - position[:, 2] + 0.042) / 0.155, 0, 1)
    color *= (1 - 0.24 * nape * (material == "sweep"))[:, None]
    total, weight = np.zeros((len(position), 3)), np.zeros(len(position))
    for ratio, mask, camera in zip(layer["ratio"], layer["mask"], layer["camera"]):
        pixel = np.rint(position @ camera[:6].reshape(2, 3).T + camera[6:8]).astype(int)
        x, y = np.clip(pixel[:, 0], 0, mask.shape[1] - 1), np.clip(pixel[:, 1], 0, mask.shape[0] - 1)
        seen = np.clip(-(normal @ camera[8:]), 0, 1) ** 2 * mask[y, x]
        total += seen[:, None] * ratio[y, x]
        weight += seen
    cover = np.clip(weight / 0.3, 0, 1) * np.clip((position[:, 2] - eye[2] - look["reach"]) / 0.03, 0, 1)
    color = color * (1 + cover[:, None] * (np.clip(total / np.maximum(weight, 1e-6)[:, None], 0.3, 2.0) ** look["contrast"] - 1))
    color = np.where((material == "lash")[:, None], lash, color)
    return np.where((material == "tie")[:, None], tie, color)
