import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Volume:
    def __init__(self, values, origin, voxel):
        self.values, self.origin, self.voxel = values, origin, voxel
        self.cache = {}

    def __call__(self, p):
        shape = np.shape(p)[:-1]
        return ndimage.map_coordinates(self.values, (np.reshape(p, (-1, 3)) / self.voxel - self.origin).T, order=1, mode="nearest").reshape(shape)

    def normal(self, p, h=0.004):
        return unit(np.stack([self(p + h * e) - self(p - h * e) for e in np.eye(3)], -1))

    def blurred(self, sigma, shift=0.0):
        if (sigma, shift) not in self.cache:
            self.cache[sigma, shift] = Volume(ndimage.gaussian_filter(self.values, sigma, truncate=2.5) + np.float32(shift), self.origin, self.voxel)
        return self.cache[sigma, shift]

    def lift(self, p, clearance, rounds=3):
        for _ in range(rounds):
            short = np.maximum(clearance - self(p), 0)
            p = p + self.normal(p) * short[..., None]
        return p

    def settle(self, p, distance, rounds=6):
        for _ in range(rounds):
            p = p + self.normal(p) * (distance - self(p))[..., None]
        return p

    def ray(self, origins, directions, level, reach, steps=160):
        t = np.linspace(0, reach, steps)
        inside = self(origins[..., None, :] + directions[..., None, :] * t[:, None]) < level
        first = np.argmin(inside, -1)
        return origins + directions * t[first][..., None]


def normals(points, tris):
    face = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
    out = np.zeros_like(points)
    for k in range(3):
        np.add.at(out, tris[:, k], face)
    return unit(out)


def adjacency(tris, count):
    from scipy.sparse import coo_matrix
    a = tris[:, [0, 1, 2, 1, 2, 0]].ravel()
    b = tris[:, [1, 2, 0, 0, 1, 2]].ravel()
    m = coo_matrix((np.ones(len(a)), (a, b)), (count, count)).tocsr()
    m.data[:] = 1
    degree = np.asarray(m.sum(1)).ravel()
    return m.multiply(1 / np.maximum(degree, 1)[:, None]).tocsr()


def clip(attributes, tris, signed):
    keep = signed > 0
    inside = keep[tris].sum(1)
    out, created = [tris[inside == 3]], {}
    blends = []
    base = len(signed)

    def cross(a, b):
        key = (min(a, b), max(a, b))
        if key not in created:
            t = signed[a] / (signed[a] - signed[b])
            created[key] = base + len(blends)
            blends.append((a, b, t))
        return created[key]
    extra = []
    for tri in tris[(inside == 1) | (inside == 2)]:
        k = keep[tri]
        shift = int(np.argmax(k)) if k.sum() == 1 else (int(np.argmin(k)) + 1) % 3
        a, b, c = (int(i) for i in np.roll(tri, -shift))
        if k.sum() == 1:
            extra.append((a, cross(a, b), cross(a, c)))
        else:
            p, q = cross(b, c), cross(a, c)
            extra += [(a, b, p), (a, p, q)]
    if extra:
        out.append(np.array(extra))
    tris = np.concatenate(out)
    if blends:
        a, b, t = (np.array(v) for v in zip(*blends))
        t = t[:, None]
        attributes = {k: np.concatenate([v, v[a] * (1 - t) + v[b] * t]) for k, v in attributes.items()}
    used, compact = np.unique(tris, return_inverse=True)
    return {k: v[used] for k, v in attributes.items()}, compact.reshape(-1, 3)


def boundary(tris):
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    keys = np.sort(edges, 1)
    _, index, counts = np.unique(keys, axis=0, return_index=True, return_counts=True)
    return edges[index[counts == 1]]


def top_weights(w, count=4):
    order = np.argsort(-w, 1)[:, :count]
    values = np.take_along_axis(w, order, 1)
    values /= np.maximum(values.sum(1, keepdims=True), 1e-9)
    return order.astype(np.uint8), values.astype(np.float32)


class Piece:
    def __init__(self, points, tris, uv, weights, edge, material):
        self.points, self.tris, self.uv, self.weights, self.edge, self.material = points, tris, uv, weights, edge, material

    def split_seam(self, period):
        u = self.uv[self.tris][:, :, 0]
        wrap = (u.max(1) - u.min(1) > period / 2)
        move = wrap[:, None] & (u < u.max(1, keepdims=True) - period / 2)
        source = self.tris[move]
        unique, inverse = np.unique(source, return_inverse=True)
        self.tris = self.tris.copy()
        self.tris[move] = len(self.points) + inverse
        self.points, self.weights = np.concatenate([self.points, self.points[unique]]), np.concatenate([self.weights, self.weights[unique]])
        self.uv, self.edge = np.concatenate([self.uv, self.uv[unique] + [period, 0]]), np.concatenate([self.edge, self.edge[unique]])
        return self


def weld_normals(points, tris):
    _, inverse = np.unique(np.round(points * 2e4).astype(np.int64), axis=0, return_inverse=True)
    inverse = inverse.ravel()
    welded = np.zeros((inverse.max() + 1, 3))
    face = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
    for k in range(3):
        np.add.at(welded, inverse[tris[:, k]], face)
    return unit(welded)[inverse]


def shell(figure, signed, thickness, material, axis, relax=10, clearance=None, rim=0.004, swell=None, radius=None):
    volume = figure["volume"]
    data = {"points": figure["points"], "weights": figure["weights"], "edge": signed[:, None]}
    near = (signed > -0.03)[figure["tris"]].any(1)
    data, tris = clip(data, figure["tris"][near], signed)
    p, w = data["points"], data["weights"]
    lift = thickness if swell is None else thickness + swell(p)
    p = p + normals(p, tris) * np.reshape(lift, (-1, 1))
    smoothing = adjacency(tris, len(p))
    ring = np.zeros(len(p), bool)
    ring[boundary(tris)] = True
    for _ in range(relax):
        moved = smoothing @ p
        p = np.where(ring[:, None], p, 0.4 * p + 0.6 * moved)
        p = volume.lift(p, (clearance or thickness * 0.7), 1)
    hem = boundary(tris)
    pull = adjacency(np.column_stack([hem, hem[:, 1]]), len(p))
    for _ in range(24):
        p = np.where(ring[:, None], volume.lift(0.5 * p + 0.5 * (pull @ p), clearance or thickness * 0.7, 1), p)
    head, tail = axis
    along = unit(tail - head)
    side = unit(np.cross(along, [0, 1, 0.001]))
    front = np.cross(along, side)
    local = p - head
    angle = np.arctan2(local @ side, local @ front)
    period = 2 * np.pi * (radius or np.median(np.linalg.norm(local - (local @ along)[:, None] * along, axis=1)))
    uv = np.stack([angle / (2 * np.pi) * period, local @ along], 1)
    n = normals(p, tris)
    edges = boundary(tris)
    count = len(p)
    ids, inverse = np.unique(edges, return_inverse=True)
    edges = inverse.reshape(-1, 2)
    curl = p[ids] - n[ids] * rim * 0.35
    inner = p[ids] - n[ids] * rim
    points = np.concatenate([p, p[ids], curl, inner])
    a, b = edges[:, 0], edges[:, 1]
    size = len(ids)
    strips = []
    for level in range(2):
        lo, hi = count + level * size, count + (level + 1) * size
        strips += [np.stack([lo + b, lo + a, hi + a], 1), np.stack([lo + b, hi + a, hi + b], 1)]
    rimmed = lambda v: np.concatenate([v, v[ids], v[ids], v[ids]])
    piece = Piece(points, np.concatenate([tris, *strips]), rimmed(uv), rimmed(w), rimmed(data["edge"][:, 0]), material)
    return piece.split_seam(period)


def tube(path, radii, segments, weights, material, twist=0.0, closed=False, squash=1.0, up=(0, 0, 1)):
    path = np.asarray(path, float)
    tangent = unit(np.gradient(path, axis=0)) if not closed else unit(np.roll(path, -1, 0) - np.roll(path, 1, 0))
    side = unit(np.cross(tangent, up))
    top = np.cross(side, tangent)
    angles = np.linspace(0, 2 * np.pi, segments + 1)
    radii = np.broadcast_to(np.asarray(radii, float), len(path))
    ring = lambda i: path[i] + radii[i] * (np.cos(angles)[:, None] * side[i] + squash * np.sin(angles)[:, None] * top[i])
    points = np.concatenate([ring(i) for i in range(len(path))])
    rows = len(path)
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    uv = np.stack([np.tile(angles / (2 * np.pi) * 2 * np.pi * radii.max(), rows), np.repeat(length, segments + 1)], 1)
    tris = grid_tris(rows, segments + 1)
    if closed:
        wrap = grid_tris(2, segments + 1)
        tris = np.concatenate([tris, np.where(wrap < segments + 1, wrap + (rows - 1) * (segments + 1), wrap - (segments + 1))])
    w = np.repeat(weights, segments + 1, 0) if np.ndim(weights) == 2 else np.tile(weights, (len(points), 1))
    return Piece(points, tris, uv, w, np.full(len(points), 1.0), material)


def grid_tris(rows, columns):
    i = (np.arange(rows - 1)[:, None] * columns + np.arange(columns - 1)[None]).ravel()
    return np.concatenate([np.stack([i, i + 1, i + columns], 1), np.stack([i + 1, i + columns + 1, i + columns], 1)])


def lathe(profile, centre, axis, weights, material, segments=40, stretch=(1.0, 1.0), up=(0, 0, 1)):
    axis = unit(axis)
    side = unit(np.cross(axis, up))
    top = np.cross(side, axis)
    angles = np.linspace(0, 2 * np.pi, segments + 1)
    points = np.concatenate([centre + axis * h + r * (np.cos(angles)[:, None] * side * stretch[0] + np.sin(angles)[:, None] * top * stretch[1]) for r, h in profile])
    uv = np.concatenate([r * np.stack([np.cos(angles), np.sin(angles)], 1) for r, h in profile])
    return Piece(points, grid_tris(len(profile), segments + 1), uv, np.tile(weights, (len(points), 1)), np.full(len(points), 1.0), material)


def outward(piece, centre):
    face = np.cross(piece.points[piece.tris[:, 1]] - piece.points[piece.tris[:, 0]], piece.points[piece.tris[:, 2]] - piece.points[piece.tris[:, 0]])
    if (face * (piece.points[piece.tris].mean(1) - centre)).sum() < 0:
        piece.tris = piece.tris[:, ::-1]
    return piece


def merge(pieces):
    base, tris = 0, []
    for piece in pieces:
        tris.append(piece.tris + base)
        base += len(piece.points)
    cat = lambda key: np.concatenate([getattr(p, key) for p in pieces])
    return cat("points"), np.concatenate(tris), cat("uv"), cat("weights"), cat("edge"), np.concatenate([np.full(len(p.points), p.material) for p in pieces])


def nearest_weights(figure, points):
    distance, index = figure["tree"].query(points, k=4)
    share = 1 / (distance + 1e-4)
    share /= share.sum(1, keepdims=True)
    return (figure["weights"][index] * share[..., None]).sum(1)


def tree(points):
    return cKDTree(points)
