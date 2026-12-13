import numpy as np


def ring(n, lateral_out, lateral_in, front, back, round_front=2.0, round_back=2.0, bumps=(), offset=0.0):
    theta = 2 * np.pi * np.arange(n) / n + offset
    s, c = np.sin(theta), np.cos(theta)
    lat = np.where(s >= 0, lateral_out, lateral_in)
    dep = np.where(c >= 0, front, back)
    exp = np.where(c >= 0, round_front, round_back)
    points = np.stack([np.sign(s) * np.abs(s) ** (2 / exp) * lat, np.sign(c) * np.abs(c) ** (2 / exp) * dep], -1)
    scale = np.ones(n)
    for angle, width, amount in bumps:
        delta = (np.degrees(theta) - angle + 180) % 360 - 180
        scale += amount * np.exp(-(delta / width) ** 2)
    return points * scale[:, None]


class Part:
    def __init__(self, name, material, verts, faces, uvs, bones):
        self.name = name
        self.material = material
        self.verts = np.asarray(verts, float)
        self.faces = [tuple(f) for f in faces]
        self.uvs = [tuple(map(tuple, uv)) for uv in uvs]
        self.flows = self.uvs
        self.bones = bones


def loft(name, material, stations, bones, cap_start=True, cap_end=True):
    n = len(stations[0][3])
    verts = []
    for centre, lateral, front, points in stations:
        centre, lateral, front = (np.asarray(v, float) for v in (centre, lateral, front))
        verts.extend(centre + points[:, :1] * lateral + points[:, 1:] * front)
    centres = np.array([s[0] for s in stations], float)
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(centres, axis=0), axis=1))])
    v = length / max(length[-1], 1e-9)
    faces, uvs = [], []
    for k in range(len(stations) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, (k + 1) * n + i, (k + 1) * n + j, k * n + j))
            uvs.append(((i / n, v[k]), (i / n, v[k + 1]), ((i + 1) / n, v[k + 1]), ((i + 1) / n, v[k])))
    for cap, k, sign in ((cap_start, 0, -1), (cap_end, len(stations) - 1, 1)):
        if not cap:
            continue
        centre = len(verts)
        verts.append(np.mean(verts[k * n:(k + 1) * n], axis=0))
        for i in range(n):
            j = (i + 1) % n
            tri = (k * n + i, k * n + j, centre) if sign < 0 else (k * n + j, k * n + i, centre)
            ring_uv = lambda m: (1.5 + 0.5 * np.cos(2 * np.pi * m / n), 0.5 + 0.5 * np.sin(2 * np.pi * m / n) + 2 * (sign > 0))
            centre_uv = (1.5, 0.5 + 2 * (sign > 0))
            faces.append(tri)
            uvs.append((ring_uv(i), ring_uv(i + 1), centre_uv) if sign < 0 else (ring_uv(i + 1), ring_uv(i), centre_uv))
    part = Part(name, material, verts, faces, uvs, bones)
    if signed_volume(part) < 0:
        part.faces = [tuple(reversed(f)) for f in part.faces]
        part.uvs[:] = [tuple(reversed(uv)) for uv in part.uvs]
    return part


def signed_volume(part):
    total = 0.0
    for f in part.faces:
        a = part.verts[f[0]]
        for i in range(1, len(f) - 1):
            total += a @ np.cross(part.verts[f[i]], part.verts[f[i + 1]])
    return total / 6.0


def curve_loft(name, material, points, radii, n, bones, up=(0.0, 0.0, 1.0), squash=1.0):
    points = np.asarray(points, float)
    stations = []
    for k, (p, r) in enumerate(zip(points, radii)):
        tangent = points[min(k + 1, len(points) - 1)] - points[max(k - 1, 0)]
        tangent /= np.linalg.norm(tangent)
        side = np.cross(tangent, up)
        if np.linalg.norm(side) < 1e-6:
            side = np.cross(tangent, [0.0, -1.0, 0.0])
        side /= np.linalg.norm(side)
        normal = np.cross(side, tangent)
        stations.append((p, side, normal, ring(n, r, r, r * squash, r * squash)))
    return loft(name, material, stations, bones)


def grid_part(name, material, grid, bones, closed=True, inside=None):
    rows, n = grid.shape[:2]
    columns = n if closed else n - 1
    faces, uvs = [], []
    for k in range(rows - 1):
        for i in range(columns):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
            uvs.append(((i / columns, k / (rows - 1)), ((i + 1) / columns, k / (rows - 1)), ((i + 1) / columns, (k + 1) / (rows - 1)), (i / columns, (k + 1) / (rows - 1))))
    part = Part(name, material, grid.reshape(-1, 3), faces, uvs, bones)
    return outward(part, part.verts.mean(0) if inside is None else inside)


def outward(part, centre):
    total = 0.0
    for f in part.faces:
        a, b, c = part.verts[f[0]], part.verts[f[1]], part.verts[f[2]]
        total += np.cross(b - a, c - a) @ (a - centre)
    if total < 0:
        part.faces = [tuple(reversed(f)) for f in part.faces]
        part.uvs = [tuple(reversed(uv)) for uv in part.uvs]
    return part


def extrude(name, material, outline, origin, u, v, depth, bones):
    outline = np.asarray(outline, float)
    w = np.cross(u, v)
    n = len(outline)
    verts = [origin + a * u + b * v + w * depth / 2 for a, b in outline] + [origin + a * u + b * v - w * depth / 2 for a, b in outline]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    flat = [tuple((0.5 + a * 3, 0.5 + b * 3) for a, b in outline)]
    uvs = flat + [flat[0][::-1]]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, i + n, j + n, j))
        uvs.append(((i / n, 0), ((i + 1) / n, 0), ((i + 1) / n, 0.05), (i / n, 0.05)))
    return outward(Part(name, material, verts, faces, uvs, bones), np.mean(verts, 0))


def convex_hull(points):
    pts = sorted(map(tuple, points))

    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out

    lower, upper = half(pts), half(list(reversed(pts)))
    return np.array(lower[:-1] + upper[:-1])


def tighten(points, centre, amount):
    hull = convex_hull(points - centre)
    out = []
    for p in points - centre:
        direction = p / np.linalg.norm(p)
        reach = max(t for t in (_hit(a, b, direction) for a, b in zip(hull, np.roll(hull, -1, 0))) if t is not None)
        out.append(p + amount * (direction * reach - p))
    return np.array(out) + centre


def _hit(a, b, direction):
    edge = b - a
    m = np.array([[direction[0], -edge[0]], [direction[1], -edge[1]]])
    if abs(np.linalg.det(m)) < 1e-12:
        return None
    t, u = np.linalg.solve(m, a)
    return t if t > 0 and -1e-9 <= u <= 1 + 1e-9 else None
