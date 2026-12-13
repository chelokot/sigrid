import numpy as np

from . import sdf
from .lowpoly import Part


def surface(obj):
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    tris = [(p.vertices[0], p.vertices[k], p.vertices[k + 1]) for p in obj.data.polygons for k in range(1, len(p.vertices) - 1)]
    return co.reshape(-1, 3), np.array(tris)


def _subdivide(verts, tris, marked):
    edges = np.sort(np.stack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], 1), axis=2)
    keys, slot = np.unique(edges.reshape(-1, 2), axis=0, return_inverse=True)
    slot = slot.reshape(-1, 3)
    split = np.zeros(len(keys), bool)
    split[slot[marked].ravel()] = True
    while True:
        promote = split[slot].sum(1) == 2
        if not promote.any():
            break
        split[slot[promote].ravel()] = True
    middle = np.full(len(keys), -1)
    middle[split] = len(verts) + np.arange(split.sum())
    verts = np.concatenate([verts, verts[keys[split]].mean(1)])
    count = split[slot].sum(1)
    a, b, c = tris.T
    ab, bc, ca = middle[slot].T
    full = count == 3
    faces = [tris[count == 0]] + [np.stack(f, 1)[full] for f in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))]
    for edge, (p, q, r, m) in enumerate(((a, b, c, ab), (b, c, a, bc), (c, a, b, ca))):
        half = (count == 1) & split[slot[:, edge]]
        faces += [np.stack((p, m, r), 1)[half], np.stack((m, q, r), 1)[half]]
    return verts, np.concatenate(faces)


def _refine(verts, tris, region):
    while True:
        inside = region(verts)
        tris = tris[inside[tris].max(1) > -REACH]
        longest = np.linalg.norm(verts[tris] - verts[np.roll(tris, 1, axis=1)], axis=2).max(1)
        near_edge = np.abs(inside[tris]).min(1) < 0.6 * longest
        marked = longest > np.where(near_edge, EDGE, PANEL)
        if not marked.any():
            return verts, tris
        verts, tris = _subdivide(verts, tris, marked)


def clip(verts, tris, inside):
    points, values, index, faces = [], [], {}, []

    def vertex(i):
        if i not in index:
            index[i] = len(points)
            points.append(verts[i])
            values.append(inside[i])
        return index[i]

    def cut(i, j):
        key = (min(i, j), max(i, j))
        if key not in index:
            t = inside[i] / (inside[i] - inside[j])
            index[key] = len(points)
            points.append(verts[i] + t * (verts[j] - verts[i]))
            values.append(0.0)
        return index[key]

    for tri in tris:
        kept = inside[tri] >= 0
        if not kept.any():
            continue
        ring = []
        for k in range(3):
            i, j = tri[k], tri[(k + 1) % 3]
            if inside[i] >= 0:
                ring.append(vertex(i))
            if (inside[i] >= 0) != (inside[j] >= 0):
                ring.append(cut(i, j))
        faces += [(ring[0], ring[k], ring[k + 1]) for k in range(1, len(ring) - 1)]
    return np.array(points), np.array(values), np.array(faces)


def _around(points, faces, seed):
    label = np.arange(len(points))

    def root(i):
        while label[i] != i:
            label[i] = label[label[i]]
            i = label[i]
        return i

    for a, b, c in faces:
        for x, y in ((a, b), (b, c)):
            rx, ry = root(x), root(y)
            label[rx] = ry
    roots = np.array([root(i) for i in range(len(points))])
    keep = roots == roots[np.argmin(np.linalg.norm(points - seed, axis=1))]
    faces = faces[keep[faces[:, 0]]]
    remap = np.cumsum(keep) - 1
    return keep, remap[faces]


def _normals(points, faces):
    normals = np.zeros_like(points)
    a, b, c = (points[faces[:, k]] for k in range(3))
    area = np.cross(b - a, c - a)
    for k in range(3):
        np.add.at(normals, faces[:, k], area)
    return normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)


def _links(count, faces):
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    keys, uses = np.unique(edges, axis=0, return_counts=True)
    rim = keys[uses == 1]
    on_border = np.zeros(count, bool)
    on_border[rim.ravel()] = True
    return np.concatenate([keys, keys[:, ::-1]]), np.concatenate([rim, rim[:, ::-1]]), on_border


def _mean(points, pairs):
    total = np.zeros_like(points)
    np.add.at(total, pairs[:, 0], points[pairs[:, 1]])
    return total / np.maximum(np.bincount(pairs[:, 0], minlength=len(points)), 1)[:, None]


def shell(field, skin, region, seed, lift, relax, name, material, bones):
    verts, tris = _refine(*skin, region)
    points, values, faces = clip(verts, tris, region(verts))
    keep, faces = _around(points, faces, seed)
    points, values = points[keep], values[keep]
    points = points + _normals(points, faces) * lift
    pairs, rim, on_border = _links(len(points), faces)
    for _ in range(relax):
        step = _mean(points, pairs) - points
        normals = _normals(points, faces)
        along = _mean(points, rim) - points
        across = (step * normals).sum(1, keepdims=True) * normals
        step[on_border] = (across + along)[on_border]
        points = sdf.push_out(field, points + 0.5 * step, lift, iterations=1)
    points = sdf.push_out(field, points, lift)
    flow = np.stack([points[:, 0] / SPAN + 0.5, np.minimum(values / TRIM, 0.5)], 1)
    return Part(name, material, points, [tuple(f) for f in faces], [tuple(flow[f]) for f in faces], bones)


TRIM = 0.055
REACH = 0.03
EDGE = 0.012
PANEL = 0.019
SPAN = 0.4
