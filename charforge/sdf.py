import numpy as np


def _norm(v):
    return np.sqrt((v * v).sum(-1))


class Node:
    def eval(self, p):
        raise NotImplementedError


class Ellipsoid(Node):
    def __init__(self, center, radii, basis=np.eye(3)):
        self.center = np.asarray(center, float)
        self.radii = np.asarray(radii, float)
        self.basis = np.asarray(basis, float)

    def eval(self, p):
        local = (p - self.center) @ self.basis
        k0 = _norm(local / self.radii)
        k1 = _norm(local / (self.radii * self.radii))
        return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


class Carve(Node):
    def __init__(self, base, cutter, k=0.0):
        self.base = base
        self.cutter = cutter
        self.k = k

    def eval(self, p):
        return -smin(-self.base.eval(p), self.cutter.eval(p), self.k)


class Union(Node):
    def __init__(self, children, k=0.0):
        self.children = children
        self.k = k

    def eval(self, p):
        d = self.children[0].eval(p)
        for child in self.children[1:]:
            d = smin(d, child.eval(p), self.k)
        return d


def march(node, origins, directions, level=0.0, max_distance=0.4, steps=800):
    directions = np.asarray(directions, float)
    origins = np.broadcast_to(np.asarray(origins, float), directions.shape)
    t = np.linspace(0.0, max_distance, steps)
    samples = origins[:, None, :] + directions[:, None, :] * t[None, :, None]
    d = evaluate(node, samples.reshape(-1, 3)).reshape(len(directions), steps)
    return origins + directions * t[np.argmax(d > level, axis=1)][:, None]


def push_out(field, points, clearance, iterations=12):
    points = np.array(points, float)
    for _ in range(iterations):
        gap = clearance - evaluate(field, points)
        normal = gradient(field, points)
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
        points += normal * np.clip(gap, 0, None)[:, None]
    return points


def evaluate(node, points, chunk=200000):
    out = np.empty(len(points), np.float32)
    for start in range(0, len(points), chunk):
        out[start:start + chunk] = node.eval(points[start:start + chunk])
    return out


def gradient(node, points, eps=5e-4):
    grad = np.empty_like(points)
    for axis in range(3):
        step = np.zeros(3)
        step[axis] = eps
        grad[:, axis] = (evaluate(node, points + step) - evaluate(node, points - step)) / (2 * eps)
    return grad
