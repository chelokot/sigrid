import numpy as np

from . import sdf, texture
from .lowpoly import Part, ring, loft, curve_loft


LOBE = (0.35, 0.8, 1.0, 0.95, 0.75, 0.35)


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


def _direction(theta, elevation):
    return np.array([np.sin(theta) * np.cos(elevation), -np.cos(theta) * np.cos(elevation), np.sin(elevation)])


def _slerp(a, b, t):
    omega = np.arccos(np.clip(a @ b, -1, 1))
    return (np.sin((1 - t) * omega) * a + np.sin(t * omega) * b) / np.sin(omega)


class Head:
    def __init__(self, field, eyes, spec):
        self.field = field
        self.eye = (eyes[0] + eyes[1]) / 2
        self.centre = self.eye + spec["centre"]
        self.spec = spec

    def hit(self, direction, lift=0.0):
        return sdf.march(self.field, self.centre, np.asarray(direction, float)[None], lift, 0.25)[0]

    def elevation_at(self, theta, z):
        low, high = -1.2, 1.5
        for _ in range(14):
            middle = (low + high) / 2
            low, high = (middle, high) if self.hit(_direction(theta, middle))[2] < z else (low, middle)
        return (low + high) / 2

    def direction_at(self, theta, z):
        return _direction(theta, self.elevation_at(theta, z))

    def hairline(self, theta):
        table = np.array(self.spec["hairline"])
        return self.eye[2] + np.interp(np.degrees(abs((theta + np.pi) % (2 * np.pi) - np.pi)), table[:, 0], table[:, 1])


def _path(start, apex, end, t):
    return _slerp(start, apex, t * 2) if t < 0.5 else _slerp(apex, end, t * 2 - 1)


def _clump(head, start, apex, end, width, thickness, volume, rows=11):
    points = []
    for k in range(rows):
        t = k / (rows - 1)
        points.append(head.hit(_path(start, apex, end, t), head.spec["lift"] + volume * np.sin(np.pi * min(t * 1.6, 1.0)) ** 0.7))
    points = np.array(points)
    stations = []
    for k, p in enumerate(points):
        t = k / (rows - 1)
        tangent = points[min(k + 1, rows - 1)] - points[max(k - 1, 0)]
        tangent /= np.linalg.norm(tangent)
        radial = p - head.centre
        radial /= np.linalg.norm(radial)
        side = np.cross(tangent, radial)
        side /= np.linalg.norm(side)
        normal = np.cross(side, tangent)
        w = width * (0.35 + 0.65 * np.clip(t / 0.25, 0, 1) ** 0.6) * (1 - 0.5 * np.clip((t - 0.25) / 0.75, 0, 1))
        h = thickness * np.sin(np.pi / 2 * np.clip(t / 0.18, 0, 1)) * (1 - 0.3 * t) + 0.0005
        stations.append((p - normal * h * 0.4, side, normal, ring(6, w / 2, w / 2, h / 2, h / 2, 2.0, 1.2)))
    return loft("hair_clump", "hair", stations, ["head"])


def clumps(head):
    spec = head.spec
    gather_theta = np.radians(spec["gather"][0])
    gather = head.direction_at(gather_theta, head.eye[2] + spec["gather"][1])
    parts = []
    rng = np.random.default_rng(spec["seed"])
    for theta in np.radians(np.linspace(*spec["fan"], spec["clumps"])):
        start = head.direction_at(theta, head.hairline(theta) + 0.006)
        front = max(np.cos(theta), 0.0)
        turn = (gather_theta - theta + np.pi) % (2 * np.pi) - np.pi
        sweep = np.sign(theta - np.radians(spec["part"])) * np.radians(spec["sweep"]) * front
        apex = _direction(theta + turn * 0.5 + sweep, np.radians(35 + 45 * front))
        width, thickness, volume = rng.uniform(0.8, 1.2, 3)
        parts.append(_clump(head, start, apex, gather, spec["clump_width"] * width, spec["clump_thickness"] * thickness,
                            spec["volume"] * (0.3 + 0.7 * front) * volume))
    return parts, head.hit(gather, spec["lift"])


def cap(head, columns=64, rows=8):
    thetas = 2 * np.pi * np.arange(columns) / columns
    grid = np.zeros((rows, columns, 3))
    for i, theta in enumerate(thetas):
        start = head.elevation_at(theta, head.hairline(theta))
        for k, elevation in enumerate(np.linspace(start, np.radians(84), rows)):
            grid[k, i] = head.hit(_direction(theta, elevation), head.spec["lift"] * min(1.0, 0.5 + k / 2))
    verts = list(grid.reshape(-1, 3)) + [head.hit(np.array([0.0, 0.0, 1.0]), head.spec["lift"])]
    faces, uvs = [], []
    for k in range(rows - 1):
        for i in range(columns):
            j = (i + 1) % columns
            faces.append((k * columns + i, k * columns + j, (k + 1) * columns + j, (k + 1) * columns + i))
            uvs.append(((i / columns, k / rows), ((i + 1) / columns, k / rows), ((i + 1) / columns, (k + 1) / rows), (i / columns, (k + 1) / rows)))
    pole = len(verts) - 1
    for i in range(columns):
        j = (i + 1) % columns
        faces.append(((rows - 1) * columns + i, (rows - 1) * columns + j, pole))
        uvs.append(((i / columns, (rows - 1) / rows), ((i + 1) / columns, (rows - 1) / rows), ((i + 0.5) / columns, 1.0)))
    return Part("hair_cap", "hair_base", verts, faces, uvs, ["head"])


def _theta(direction):
    return np.arctan2(direction[0], -direction[1])


def _arc(start, via, end, t):
    normal = np.cross(via - start, end - start)
    normal /= np.linalg.norm(normal)
    centre = (normal @ start) * normal
    first, second = start - centre, np.cross(normal, start - centre)
    angle = lambda d: np.arctan2((d - centre) @ second, (d - centre) @ first) % (2 * np.pi)
    total = angle(end) if angle(via) < angle(end) else angle(end) - 2 * np.pi
    turn = np.multiply.outer(t, total)
    return centre + np.cos(turn)[..., None] * first + np.sin(turn)[..., None] * second


def _spin(direction, axis, angle):
    return direction * np.cos(angle) + np.cross(axis, direction) * np.sin(angle) + axis * (axis @ direction) * (1 - np.cos(angle))


def _sheet(head, name, strands, gather, spec):
    rows = spec["rows"]
    covered = lambda d: head.hit(d)[2] >= head.hairline(_theta(d))
    probe = np.linspace(0.0, 1.0, 64)
    jitter = np.random.default_rng(head.spec["seed"]).uniform(1 - spec["jitter"], 1 + spec["jitter"], len(strands))
    grid = np.zeros((rows, len(strands), 3))
    for i, (start, via, end, thickness) in enumerate(strands):
        begin = probe[next((k for k, d in enumerate(_arc(start, via, end, probe)) if covered(d)), -1)]
        along = np.linspace(0.0, 1.0, rows)
        for k, (t, direction) in enumerate(zip(along, _arc(start, via, end, begin + along * (1 - begin)))):
            direction = _spin(direction, gather, np.radians(spec["twist"]) * _smoothstep((t - 0.3) / 0.7))
            swell = np.sin(np.pi / 2 * min(t / spec["ramp"], 1.0)) * (1 - _smoothstep((t - spec["taper"]) / (1 - spec["taper"])))
            grid[k, i] = head.hit(direction, head.spec["lift"] + (thickness * jitter[i] - spec["groove"] * (i % 2)) * swell)
    columns = len(strands)
    faces, uvs = [], []
    for k in range(rows - 1):
        for i in range(columns - 1):
            faces.append((k * columns + i, k * columns + i + 1, (k + 1) * columns + i + 1, (k + 1) * columns + i))
            uvs.append(((i / 2, k / rows), ((i + 1) / 2, k / rows), ((i + 1) / 2, (k + 1) / rows), (i / 2, (k + 1) / rows)))
    return Part(name, "hair", grid.reshape(-1, 3), faces, uvs, ["head"])


def sweep(head, spec):
    gather = head.direction_at(np.radians(head.spec["gather"][0]), head.eye[2] + head.spec["gather"][1])
    knot = np.array([0.0, 0.0, 1.0]) - gather[2] * gather
    knot /= np.linalg.norm(knot)
    sideways = np.cross(gather, knot)

    def ring(around):
        end = gather + spec["root"] * (np.cos(around) * knot + np.sin(around) * sideways)
        return end / np.linalg.norm(end)

    part = np.radians(spec["part"])
    front = head.direction_at(part, head.hairline(part) - spec["front"])
    axis = (gather - front) / np.linalg.norm(gather - front)
    up = np.array([0.0, 0.0, 1.0]) - axis[2] * axis
    up /= np.linalg.norm(up)
    side = np.cross(axis, up)
    top = [(front, np.cos(phi) * up + np.sin(phi) * side, ring(phi * np.radians(spec["wrap"]) / np.radians(spec["spread"])),
            spec["thickness"] * (spec["sides"] + (1 - spec["sides"]) * np.cos(phi) ** 2))
           for phi in np.radians(np.linspace(-spec["spread"], spec["spread"], spec["columns"]))]
    parts = [_sheet(head, "hair_top", top, gather, spec)]
    for sign in (1, -1):
        strands = []
        for theta in np.radians(np.linspace(*spec["temple"], spec["temple_columns"])):
            start = head.direction_at(sign * theta, head.hairline(theta))
            middle = (theta + np.radians(head.spec["gather"][0])) / 2
            via = head.direction_at(sign * middle, head.eye[2] + spec["arch"])
            strands.append((start, via, ring(sign * np.radians(spec["wrap"])), spec["thickness"] * spec["sides"]))
        parts.append(_sheet(head, "hair_side", strands[::sign], gather, spec))
    return parts, head.hit(gather, head.spec["lift"])


def lock(head, spec, side):
    control = [head.eye + np.array(p) * [side, 1, 1] for p in spec["path"]]
    lifted = sdf.push_out(head.field, catmull_rom(control, 10), head.spec["lift"] + 0.003)
    radii = np.linspace(spec["radius"], 0.0015, len(lifted))
    return [curve_loft("hair_lock", "hair", lifted, radii, 6, ["head"], up=(0.0, -1.0, 0.0), squash=0.35)], lifted[spec["hang"]:]


def _lobe(centre, tangent, normal, length, radius, tilt, squash):
    side = np.cross(tangent, normal)
    side /= np.linalg.norm(side)
    axis = tangent * np.cos(tilt) + side * np.sin(tilt)
    t = np.linspace(-1.0, 1.0, len(LOBE))
    return curve_loft("hair_lobe", "hair", [centre + axis * length * x for x in t], radius * np.array(LOBE), 7, ["head"], up=normal, squash=squash)


def _along(path, s):
    lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
    cumulative = np.concatenate([[0], np.cumsum(lengths)])
    k = np.clip(np.searchsorted(cumulative, s, side="right") - 1, 0, len(lengths) - 1)
    tangent = (path[k + 1] - path[k]) / lengths[k][..., None]
    return path[k] + tangent * (s - cumulative[k])[..., None], tangent, cumulative[-1]


def _ties(point, tangent, radius, count, width=0.005):
    return [curve_loft("hair_tie", "tie", [point + tangent * (1.3 * width * i - width / 2), point + tangent * (1.3 * width * i + width / 2)], [radius] * 2, 8, ["head"])
            for i in range(count)]


def _tip(point, tangent, radius):
    return curve_loft("hair_tip", "hair", [point + tangent * d for d in (0.0, 0.014, 0.03, 0.05)],
                      [radius * 0.8, radius * 1.15, radius * 0.75, 0.0015], 6, ["head"])


def braid(path, radius, lobes, side):
    path = np.asarray(path, float)
    total = _along(path, 0.0)[2]
    parts = []
    for i, s in enumerate(np.linspace(radius[0], total - radius[1] * 2, lobes)):
        centre, tangent, _ = _along(path, s)
        r = radius[0] + (radius[1] - radius[0]) * s / total
        normal = np.cross(tangent, [side, 0, 0])
        normal /= np.linalg.norm(normal)
        sign = 1 if i % 2 == 0 else -1
        parts.append(_lobe(centre + np.cross(tangent, normal) * r * 0.28 * sign, tangent, normal, r * 1.6, r, np.radians(28 * sign), 0.75))
    end, tangent, _ = _along(path, total)
    return parts + _ties(end, tangent, radius[1] * 1.1, 2) + [_tip(end + tangent * 0.011, tangent, radius[1] * 1.2)]


def tail(path, radius, segments, tip):
    path = np.asarray(path, float)
    total = _along(path, 0.0)[2] - tip
    parts = []
    bounds = np.linspace(0.0, total, segments + 1)
    for j in range(segments):
        s = np.linspace(bounds[j], bounds[j + 1], 7)
        points, tangents, _ = _along(path, s)
        r = radius[0] + (radius[1] - radius[0]) * s / total
        t = np.linspace(0, 1, 7)
        parts.append(curve_loft("tail_bulb", "hair", points, r * (0.45 + 0.55 * np.sin(np.pi * t) ** 0.5), 8, ["head"], up=(0.0, 0.0, 1.0)))
        parts += _ties(points[0], tangents[0], r[0] * 0.66, 2, 0.008)
    end, tangent, _ = _along(path, total)
    return parts + _ties(end, tangent, radius[1] * 0.66, 2, 0.008) + [_tip(end, tangent, radius[1] * 0.7)]


def _smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _rings(head, spec, axis):
    u = np.cross(axis, [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    directions, radii = [], []
    angle, row = np.radians(spec["bun_clear"]), 0
    while angle < np.radians(spec["reach"]):
        grow = _smoothstep((angle - np.radians(spec["bun_clear"])) / np.radians(spec["grow"]))
        radius = spec["radius"][0] + (spec["radius"][1] - spec["radius"][0]) * grow
        reach = np.linalg.norm(head.hit(np.cos(angle) * axis + np.sin(angle) * u) - head.centre)
        count = int(round(2 * np.pi * np.sin(angle) * reach / (2 * radius * spec["spacing"])))
        turn = 2 * np.pi * (np.arange(count) + 0.5 * (row % 2)) / count
        directions.extend(np.cos(angle) * axis + np.sin(angle) * (np.outer(np.cos(turn), u) + np.outer(np.sin(turn), v)))
        radii.extend([radius] * count)
        angle += 2 * radius * spec["length"] * spec["overlap"] / reach
        row += 1
    return np.array(directions), np.array(radii)


def _petals(head, spec):
    radius = spec["petals"]["radius"]
    reach = np.linalg.norm(head.hit(_direction(0.0, 0.0)) - head.centre)
    limit = np.radians(spec["petals"]["span"])
    thetas = np.linspace(-limit, limit, int(round(2 * limit * reach / (2 * radius * spec["spacing"]))))
    return np.array([head.direction_at(t, head.hairline(t) + radius * spec["length"] * spec["petals"]["stretch"]) for t in thetas])


def scales(head, spec, bun_direction):
    lift = head.spec["lift"]
    directions, radius = _rings(head, spec, bun_direction)
    surface = sdf.march(head.field, head.centre, directions, lift, 0.25)
    theta = np.arctan2(directions[:, 0], -directions[:, 1])
    petals = _petals(head, spec)
    edge = sdf.march(head.field, head.centre, petals, lift, 0.25)
    clear = np.linalg.norm(surface[:, None] - edge[None], axis=2).min(1) > (radius + spec["petals"]["radius"]) * spec["petals"]["clear"]
    keep = clear & (np.minimum(surface[:, 2] - np.array([head.hairline(t) for t in theta]), surface[:, 2] - head.eye[2] - spec["floor"]) > radius * spec["edge"])
    directions, surface = np.vstack([directions[keep], petals]), np.vstack([surface[keep], edge])
    stretch = np.concatenate([np.ones(keep.sum()), np.full(len(petals), spec["petals"]["stretch"])])
    radius = np.concatenate([radius[keep], np.full(len(petals), spec["petals"]["radius"])])
    normals = sdf.gradient(head.field, surface)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    rng = np.random.default_rng(head.spec["seed"])
    target = bun_direction - directions
    flow = target - (target * normals).sum(1, keepdims=True) * normals
    flow /= np.linalg.norm(flow, axis=1, keepdims=True)
    turn = np.radians(rng.uniform(-spec["jitter"], spec["jitter"], len(flow)))[:, None]
    flow = flow * np.cos(turn) + np.cross(normals, flow) * np.sin(turn)
    x = np.linspace(-1.0, 1.0, len(spec["profile"]))
    spine = surface[:, None] + flow[:, None] * (radius * stretch * spec["length"])[:, None, None] * x[None, :, None]
    rays = spine - head.centre
    rays /= np.linalg.norm(rays, axis=2, keepdims=True)
    spine = sdf.march(head.field, head.centre, rays.reshape(-1, 3), lift, 0.25).reshape(spine.shape)
    spine += rays * (radius * spec["sink"])[:, None, None]
    return [curve_loft("hair_lobe", "hair", points, r * np.array(spec["profile"]), 7, ["head"], up=n, squash=spec["squash"])
            for points, r, n in zip(spine, radius, normals)]


def bun(head, spec):
    base = head.hit(_direction(np.radians(spec["theta"]), np.radians(spec["elevation"])), head.spec["lift"])
    axis = (base - head.centre) / np.linalg.norm(base - head.centre) + np.array([0.0, 0.0, spec["rise"]])
    axis /= np.linalg.norm(axis)
    u = np.cross(axis, [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    radius = spec["radius"]
    centre = base + axis * radius * spec["sink"]
    parts = []
    width = radius * np.sin(np.pi / spec["lobes"]) * 1.45
    for phi in 2 * np.pi * np.arange(spec["lobes"]) / spec["lobes"]:
        out = np.cos(phi) * u + np.sin(phi) * v
        alphas = np.radians(np.linspace(150, 0, 7))
        points = [centre + radius * (spec["flat"] * np.cos(a) * axis + np.sin(a) * out) for a in alphas]
        parts.append(curve_loft("bun_lobe", "hair", points, width * np.array([0.55, 0.95, 1.0, 1.0, 0.92, 0.76, 0.5]), 6, ["head"], up=out, squash=0.9))
    band = centre - axis * radius * spec["band"][0]
    neck = curve_loft("bun_neck", "hair", [base - axis * radius * 0.3, band], [radius * spec["band"][1] * 0.95] * 2, 8, ["head"])
    return parts + [neck] + _ties(band, axis, radius * spec["band"][1], 1, spec["band"][2])


def temple(head, spec, side):
    start = head.hit(_direction(np.radians(spec["theta"] * side), np.radians(spec["elevation"])), head.spec["lift"] + spec["radius"][0])
    control = [start] + [start + np.array(p) * [side, 1, 1] for p in spec["path"]]
    path = sdf.push_out(head.field, catmull_rom(control, 16), spec["radius"][0] + 0.002)
    return braid(path, spec["radius"], spec["lobes"], side), path


def braid_path(head, body_field, root, spec, side):
    control = [root] + [head.eye + np.array(p) * [side, 1, 1] for p in spec["anchors"]]
    rested = []
    ys = np.linspace(-0.35, 0.25, 1200)
    for x, z in spec["drape"]:
        points = np.stack([np.full_like(ys, x * side), ys, np.full_like(ys, head.eye[2] + z)], -1)
        hits = np.nonzero(sdf.evaluate(body_field, points) < spec["radius"][1] + spec["clearance"])[0]
        rested.append(points[hits[0]])
    path = catmull_rom(control + rested, spec["samples"])
    level = spec["radius"][1] + spec["clearance"]
    along = np.linspace(0.0, len(control) + len(rested) - 1, len(path))
    weight = np.clip(along - (len(control) - 1.5), 0, 1)
    drops = np.linspace(0.0, spec["settle"], 60)
    samples = path[:, None] - drops[None, :, None] * [0.0, 0.0, 1.0]
    touching = sdf.evaluate(body_field, samples.reshape(-1, 3)).reshape(len(path), len(drops)) < level
    drop = np.where(touching.any(1), drops[np.argmax(touching, 1)], spec["settle"])
    return sdf.push_out(body_field, path - (drop * weight)[:, None] * [0.0, 0.0, 1.0], level)


def _strand(chains, key, strand, bones):
    parts, path = strand
    for part in parts:
        part.bones = [key]
    chains[key] = (path, bones)
    return parts


def shell(head, sculpt):
    offset = sculpt["verts"] - head.centre
    along = ((np.degrees(np.arctan2(offset[:, 1], offset[:, 2])) + 135) % 360 - 45) / 225
    part = Part("hair_shell", "hair", sculpt["verts"], sculpt["faces"], np.stack([offset[:, 0] / 0.06, along], 1)[sculpt["faces"]], ["head"])
    part.flows = [tuple(map(tuple, corners)) for corners in (sculpt["flow"] / [np.pi / 2, 1])[sculpt["faces"]]]
    return [part], sculpt["root"]


def hairstyle(head, sculpt):
    spec = head.spec
    parts, root = shell(head, sculpt) if "mesh" in spec else sweep(head, spec["sweep"]) if "sweep" in spec else clumps(head)
    parts.append(cap(head))
    if "bun" in spec:
        bun_direction = _direction(np.radians(spec["bun"]["theta"]), np.radians(spec["bun"]["elevation"]))
        parts += scales(head, spec["scales"], bun_direction) + bun(head, spec["bun"])
    chains = {}
    side_name = {1: "_l", -1: "_r"}
    for side in spec["lock"]["sides"]:
        parts += _strand(chains, "braid_lock" + side_name[side], lock(head, spec["lock"], side), spec["lock"]["bones"])
    if "temple" in spec:
        for side in (1, -1):
            parts += _strand(chains, "braid_temple" + side_name[side], temple(head, spec["temple"], side), spec["temple"]["bones"])
    tail_spec = spec["braid"]
    path = braid_path(head, head.field, root, tail_spec, tail_spec["side"])
    plait = braid(path, tail_spec["radius"], tail_spec["lobes"], tail_spec["side"]) if "lobes" in tail_spec else tail(path, tail_spec["radius"], tail_spec["segments"], tail_spec["tip"])
    parts += _strand(chains, "braid", (plait, path), tail_spec["bones"])
    return parts, chains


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


def paint(material, flow, look):
    u, v = flow[:, 0], flow[:, 1]
    root, mid, tip, tie, lash = (texture.srgb(look[k]) for k in ("root", "mid", "tip", "tie", "lash"))
    along = np.clip(v, 0, 1)[:, None]
    color = mid + (root - mid) * np.clip(1 - along / 0.18, 0, 1) + (tip - mid) * np.clip((along - 0.55) / 0.45, 0, 1)
    ridge = np.abs(((u + 0.5) % 1.0) - 0.5)
    shine = np.where(material == "hair", 0.16 * np.exp(-(ridge / 0.07) ** 2), 0.0)
    fibre = 0.95 + 0.07 * np.sin(u * 2 * np.pi * 5 + v * 3) + 0.03 * np.sin(u * 2 * np.pi * 29 + v * 4) + 0.02 * np.sin(u * 2 * np.pi * 53 - v * 7)
    color = color * (fibre + shine)[:, None]
    color = np.where((material == "lash")[:, None], lash, color)
    return np.where((material == "tie")[:, None], tie, color)
