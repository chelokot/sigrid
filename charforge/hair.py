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
    halves, layers = [], []
    for sign in (-1, 1):
        rails = head.eye + guides * [sign, 1, 1]
        rails[:, :, 0] += drift
        rails = sdf.push_out(head.field, rails.reshape(-1, 3), head.spec["lift"]).reshape(rails.shape)
        columns = [rails[0]]
        for i, (a, b, rise) in enumerate(zip(rails, rails[1:], ridges)):
            normal = _unit((a + b) / 2 - head.centre)
            centre = a + (b - a) * 0.55
            columns.append(centre + normal * (volume * rise * 0.45)[:, None])
            columns.append(b)
            if i < 4:
                wave = np.sin(along * np.pi * 2 + i * 1.4) * sign
                p = centre + (b - a) * (0.17 * wave[:, None]) + normal * (volume * rise * 0.34)[:, None]
                width = np.linalg.norm(b - a, axis=1) * np.interp(along, [0, .13, .52, .78, 1], [.17, .75, .72, .52, .04])
                depth = rise * volume * (1.04 + .22 * wave)
                layers.append(ribbon(p, width, depth, head.centre))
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
    return [cap, *layers]


def ribbon(points, width, depth, centre):
    profile = catmull_rom(np.column_stack((points, width, depth)), 2 * len(points) - 1)
    points = profile[:, :3]
    tangent = _unit(np.gradient(points, axis=0))
    side = _unit(np.cross(tangent, points - centre))
    normal = np.cross(side, tangent)
    stations = [(p, s, n, ring(8, w, w, d, d * .8, 1.8)) for p, s, n, (w, d) in zip(points, side, normal, profile[:, 3:])]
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
    path = catmull_rom(head.eye + spec["path"], 16)
    t = np.linspace(0, 1, len(path))
    radii = spec["radius"] * np.interp(t, [0, .15, .41, .65, .84, 1], [.48, 1, .95, .62, .32, .012])
    path = sdf.push_out(head.field, path, radii * 0.4)
    blade = curve_loft("hair_lock", "hair", path, radii, 8, [key], up=(0, -1, 0), squash=.53)
    wisp = path + np.sin(t * np.pi)[:, None] * np.array(spec["offset"])
    fine = curve_loft("hair_wisp", "silk", wisp, radii * .17, 5, [key], up=(0, -1, 0), squash=.7)
    return [blade, fine], path[4:]


def clasp(point, axis, normal, radius, length, bone):
    parts = []
    for mat, heights, widths in (
        ("tie", [-1, -.8, 0, .8, 1], [.87, 1, .95, 1, .87]),
        ("bronze", [-.88, -.76, -.57], [1, 1.08, 1]),
        ("bronze", [.53, .68, .84], [1, 1.08, 1]),
    ):
        band = point + np.array(heights)[:, None] * axis * length
        parts.append(curve_loft("hair_tie", mat, band, radius * np.array(widths), 10, [bone], up=normal))
    return parts


def temple(head, guide):
    path = catmull_rom(head.eye + np.asarray(guide) * .001, 43)
    path = sdf.push_out(head.field, path, .011)
    t = np.linspace(0, 1, len(path))
    tangent = _unit(np.gradient(path, axis=0))
    side = _unit(np.cross(tangent, path - head.centre))
    normal = np.cross(side, tangent)
    radius = np.interp(t, [0, .15, .55, .8, 1], [.001, .008, .009, .006, .002])
    parts = []
    for angle in np.arange(3) * 2 * np.pi / 3:
        phase = angle + t * 5.25 * np.pi
        offset = np.sin(phase)[:, None] * side + .54 * np.sin(2 * phase)[:, None] * normal
        strand = path + offset * (.63 * radius[:, None])
        parts.append(curve_loft("hair_temple", "weave", strand, radius * .62, 6, ["head"]))
    index = int(len(t) * .7)
    parts.extend(clasp(path[index], tangent[index], normal[index], .0095, .007, "head"))
    return parts


def braid(head, spec):
    t = np.linspace(0, 1, 54)
    radii = np.linspace(*spec["radius"], len(t))
    path = catmull_rom(head.eye + spec["path"], len(t))
    path = sdf.push_out(head.field, path, (0.73 * radii + 0.002) * np.clip(t / 0.12, 0, 1))
    path[1:-1] = (path[:-2] + 2 * path[1:-1] + path[2:]) * 0.25
    tangent = _unit(np.gradient(path, axis=0))
    turn = np.pi * (0.02 + 0.55 * t)
    guide = np.stack((np.cos(turn), -np.sin(turn), 0.68 * np.sin(t * np.pi)), 1)
    side = _unit(np.cross(tangent, guide))
    normal = np.cross(side, tangent)
    phase = 2 * np.pi * spec["turns"] * (0.72 * t + 0.28 * t * t)
    gather = (1 - .8 * np.clip((t - .91) / .09, 0, 1)) * np.clip(t / .11, 0, 1)
    parts = []
    for i, angle in enumerate((phase, phase + 2 * np.pi / 3, phase - 2 * np.pi / 3)):
        offset = .57 * np.sin(angle)[:, None] * side + .295 * np.sin(2 * angle)[:, None] * normal
        strand = path + offset * (radii * gather)[:, None]
        width = radii * (.62 + .07 * np.cos(2 * angle))
        stations = [(p, s, n, ring(8, w, w, r * .53, r * .53, 1.8)) for p, s, n, w, r in zip(strand, side, normal, width, radii)]
        parts.append(loft("hair_weave", "weave", stations, ["braid"]))
        flare = np.sin(np.pi * t) * (1 + .26 * np.sin(angle + i))
        glide = np.sin(angle)[:, None] * side + np.sin(2 * angle)[:, None] * normal
        filament = strand + glide * (.54 * radii * flare)[:, None]
        parts.append(curve_loft("hair_loop", "silk", filament, radii * .079, 5, ["braid"], up=(1, 0, 0)))
    end = path[-1]
    axis = _unit(tangent[-1] + [0, 0, -1])
    parts.extend(clasp(end, axis, normal[-1], radii[-1] * 1.04, .014, "braid"))
    tip = end + np.array([(0, 0, 0), (-.004, -.012, -.022), (-.005, -.022, -.047), (.004, -.028, -.073), (.020, -.03, -.092)])
    for dx, dy, length, scale in ((0, 0, 1, 1), (.019, .002, .79, .53), (-.017, -.009, .88, .61), (.006, -.018, 1.09, .28)):
        plume = catmull_rom(end + length * (tip - end), 10)
        u = np.linspace(0, 1, len(plume))
        plume += np.sin(2.4 * u)[:, None] * [dx, dy, 0]
        width = scale * radii[-1] * np.interp(u, [0, .21, .46, .71, 1], [.56, 1, 1.15, .67, .015])
        parts.append(curve_loft("hair_tip", "hair", plume, width, 7, ["braid"], up=(0, -1, 0), squash=.72))
    return parts, np.concatenate((path, tip[1:]))


def hairstyle(head):
    spec = head.spec
    parts = sweep(head, spec["sweep"])
    parts.extend(temple(head, spec["temple_mm"]))
    for shape in spec["folds_mm"]:
        profile = np.asarray(shape, float) / 1000
        parts.append(ribbon(head.eye + profile[:, :3], profile[:, 3], profile[:, 4], head.centre))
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
    color *= (1 - (.20 + .19 * nape) * (material == "sweep") + .3 * (material == "silk"))[:, None]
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
    bronze = texture.srgb(look["bronze"]) * (.6 + .8 * np.cos(2 * np.pi * u + .9) ** 4)[:, None]
    color = np.where((material == "bronze")[:, None], bronze, color)
    return np.where((material == "tie")[:, None], tie, color)
