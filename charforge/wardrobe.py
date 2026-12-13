import numpy as np

from . import rig, sdf
from .lowpoly import extrude, grid_part
from .mesher import _vertices


class Pattern:
    def __init__(self, field, frames, low, high):
        self.pelvis = frames.frame("pelvis").head
        self.scale = np.linalg.norm(frames.frame("torso").tail - self.pelvis) / 0.5537
        self.levels = np.arange(low, high + 0.01, 0.01)
        x = np.arange(0, 0.278, 0.003)
        y = np.arange(-0.19, 0.19, 0.003)
        grid = np.stack(np.meshgrid(self.levels, x, y, indexing="ij"), -1)[..., [1, 2, 0]]
        samples = sdf.evaluate(field, (self.pelvis + grid * self.scale).reshape(-1, 3)).reshape(grid.shape[:3])
        limit = np.interp(self.levels, [0.12, 0.19, 0.3, 0.37, 0.44, 0.5], [0.27, 0.16, 0.16, 0.167, 0.158, 0.137])
        inside = (samples < 0.0015 * self.scale) & (x[None, :, None] < limit[:, None, None])
        first = np.where(inside, y, 1).min(-1)
        last = np.where(inside, y, -1).max(-1)
        normals = np.arange(96) * np.pi / 48
        side, depth = np.abs(np.sin(normals)), -np.cos(normals)
        boundary = np.where(depth > 0, last[..., None], first[..., None])
        support = x[None, :, None] * side + depth * boundary
        self.support = np.where(inside.any(-1)[..., None], support, -1).max(1)
        self.support[1:-1] = (self.support[:-2] + 2 * self.support[1:-1] + self.support[2:]) * 0.25
        self.normals = normals

    def __call__(self, theta, level, lift):
        theta, level, lift = np.broadcast_arrays(theta, level, lift)
        r = (level - self.levels[0]) / (self.levels[1] - self.levels[0])
        i = np.clip(np.floor(r).astype(int), 0, len(self.levels) - 2)
        support = self.support[i] + (r - i)[..., None] * (self.support[i + 1] - self.support[i])
        ray = np.cos(theta[..., None] - self.normals)
        radius = ((support + lift[..., None]) / np.maximum(ray, 0.001)).min(-1)
        return self.pelvis + self.scale * np.stack((radius * np.sin(theta), -radius * np.cos(theta), level), -1)

    def panel(self, material, theta, level, lift, closed=False):
        grid = self(theta, level, lift)
        return grid_part(material, material, grid, ["pelvis"], closed, [0, self.pelvis[1], grid[..., 2].mean()])


def _medallion(p, normal, radius, buckle=False):
    normal = np.asarray(normal) / np.linalg.norm(normal)
    side = np.cross([0, 0, 1], normal)
    side /= np.linalg.norm(side)
    up = np.cross(normal, side)
    parts = []
    corners = 8 if buckle else 16
    for count, size, offset, material in ((corners, 1.0, 0, "gold"), (corners, 0.86, 0.003, "belt"),
                                          (4, 0.76, 0.005, "gold"), (4, 0.52, 0.007, "tunic"),
                                          (4, 0.24, 0.009, "gold")):
        angle = (np.arange(count) + (0.5 if count == corners else 0)) * (2 * np.pi / count)
        outline = np.stack([np.cos(angle), np.sin(angle)], 1) * radius * size
        if buckle:
            outline[:, 0] *= 1.46
        elif count == 4 and material == "gold":
            outline[:, 0] *= 0.36
            if size > 0.5:
                parts.append(extrude("arms", material, outline[:, ::-1], p + normal * 0.0045, side, up, 0.004, ["pelvis"]))
        parts.append(extrude("boss", material, outline, p + normal * offset, side, up, 0.004, ["pelvis"]))
    return parts


def _stud(point, tangent, up, size):
    side = tangent / np.linalg.norm(tangent)
    normal = np.cross(side, up)
    normal /= np.linalg.norm(normal)
    outline = np.array([(1, 0), (0, 1.45), (-1, 0), (0, -1.45)]) * size
    return extrude("stud", "gold", outline, point + normal * 0.002, side, np.cross(normal, side), 0.004, ["pelvis"])


def belt(field, frames, spec):
    shell = Pattern(field, frames, 0.04, 0.19)
    theta = np.linspace(0, 2 * np.pi, spec["segments"], endpoint=False)[None, :]
    slope = -0.012 * np.sin(theta) - 0.015 * np.clip(np.cos(theta), 0, 1) ** 6
    z = np.linspace(*spec["levels"], 10)[:, None] + slope
    lift = spec["lift"]
    parts = [shell.panel("belt", theta, z, lift, True)]
    for row, sign in ((z[0], 1), (z[-1], -1)):
        facing = shell(theta, row, np.array([[0.01], [lift]]))
        parts.append(grid_part("welt", "belt", facing, ["pelvis"], True, shell.pelvis + [0, 0, 0.115]))
        parts.append(shell.panel("trim", theta, row + sign * np.array([[0.004], [0.007]]), lift + 0.0018, True))
    line = z.mean(0) + 0.018 * np.sin(theta)
    parts.append(shell.panel("strap", theta, line + np.linspace(-0.019, 0.019, 5)[:, None], lift + 0.004, True))
    for t in (0.6, -0.6, 1.36, -1.36, 2.45, -2.45):
        loop = t + np.linspace(-0.074, 0.074, 4)
        local = -0.012 * np.sin(loop) - 0.015 * np.clip(np.cos(loop), 0, 1) ** 6
        parts.append(shell.panel("belt", loop, local + np.linspace(*spec["levels"], 7)[:, None], lift + 0.006))
        parts.append(shell.panel("gold", loop, local + np.linspace(0.126, 0.133, 2)[:, None], lift + 0.0075))
        ends = shell(loop, local + 0.099, lift + 0.006)
        parts.append(_stud(ends.mean(0), ends[-1] - ends[0], [0, 0, 1], 0.0048))
    parts.extend(_medallion(shell(0, line[0, 0], lift + 0.009), (0, -1, 0.2), 0.038, True))
    return parts


def drape(obj, armature):
    names, weights = rig.read_weights(obj)
    bones = armature.data.bones
    half_width = bones["thigh_l"].head_local.x
    x, y, z = ((_vertices(obj) - bones["pelvis"].head_local) / half_width).T

    def ease(v):
        t = np.clip(v, 0, 1)
        return t * t * (3 - 2 * t)

    rear = ease(y / 1.15)
    left = ease(0.5 + x / (1.65 + 0.7 * rear))
    centre = ease(1 - np.abs(x))
    follow = ease((0.11 - z) / 1.35) * (1 - 0.72 * rear - 0.58 * centre * (1 - rear))
    hanging = ease((0.16 + 0.64 * rear - z) / 0.82)
    panel = hanging * ease((1.72 + 0.38 * rear - np.abs(x)) / 0.85)
    weights *= 1 - panel[:, None]
    weights[:, names.index("pelvis")] += panel * (1 - follow)
    weights[:, names.index("thigh_l")] += panel * follow * left
    weights[:, names.index("thigh_r")] += panel * follow * (1 - left)
    weights[weights < 1e-4] = 0
    rig.write_weights(obj, names, weights / weights.sum(1, keepdims=True))


def skirt(field, frames, spec):
    shell = Pattern(field, frames, -0.305, 0.14)
    parts = []
    for material, a, b, high, low, point, layer in spec["panels"]:
        n = max(6, int((b - a) / 5))
        u = np.linspace(0, 1, n + 1)[None, :]
        f = np.linspace(0, 1, spec["rows"])[:, None]
        hem = high + (low - high) * np.minimum(u / point, (1 - u) / (1 - point))
        z = spec["top"] + f * (hem - spec["top"])
        theta = np.radians(a + (b - a) * (u + 0.14 * f ** 2 * (point - u)))
        if material == "strap":
            theta -= 0.2 * f
        fold = np.sin(u * 5 * np.pi + f * 0.8) * 0.005 * f ** 2
        lift = spec["lift"] + (0.004 + 0.004 * f) * layer + 0.004 * f + fold
        base = shell(theta, z, lift)
        radial = base[..., :2] - shell.pelvis[:2]
        radii = np.linalg.norm(radial, axis=-1)
        drape = np.maximum.accumulate(radii, axis=0)
        blend = np.clip((-z - 0.014) / 0.12, 0, 1)
        radial *= (1 + blend * ((drape - radii) * 0.58 + 0.003 * f) / radii)[..., None]
        base[..., :2] = shell.pelvis[:2] + radial
        inside = [0, shell.pelvis[1], base[..., 2].mean()]
        parts.append(grid_part("panel", material, base[::-1], ["pelvis"], False, inside))
        binding = np.stack((base[-1], base[-1] * 0.68 + base[-2] * 0.32))
        binding[..., :2] += radial[-1] * 0.012
        parts.append(grid_part("binding", "trim", binding, ["pelvis"], False, inside))
        if layer:
            for edge in (base[:, :2], base[:, :-3:-1]):
                welt = edge[:, :1] + (edge - edge[:, :1]) * 0.22
                welt[..., :2] += (welt[..., :2] - shell.pelvis[:2]) * 0.009
                parts.append(grid_part("welt", "trim", welt, ["pelvis"], False, inside))
        if material == "strap":
            j = n // 2
            for i, size in ((6, 0.005), (-5, 0.005), (-3, 0.009)):
                parts.append(_stud(base[i, j], base[i, j + 1] - base[i, j - 1], base[i - 1, j] - base[i + 1, j], size))
    return parts


def mantle(field, frames, spec):
    shell = Pattern(field, frames, 0.07, 0.49)
    theta = np.linspace(0, 2 * np.pi, spec["segments"], endpoint=False)[None, :]
    neck = np.interp(np.degrees(np.arccos(np.cos(theta))), [0, 25, 45, 54, 74, 90, 106, 128, 146, 180],
                     [0.43, 0.46, 0.473, 0.456, 0.384, 0.355, 0.36, 0.419, 0.45, 0.423])
    lift = spec["lift"]
    z = np.linspace(spec["hem"], neck, 29).reshape(-1, spec["segments"])
    parts = [shell.panel("tunic", theta, z, lift, True),
             shell.panel("trim", theta, neck + np.array([[-0.008], [0]]), lift + 0.002, True)]
    for front, centre in ((True, 0), (False, np.pi)):
        t = np.linspace(0, 1, 32)[:, None]
        path = np.radians(56 - (100 if front else 90) * t)
        along = centre + path * (1 if front else -1)
        depth = lift + 0.006
        z = 0.12 + (0.328 if front else 0.309) * t
        parts.append(shell.panel("strap", along + np.linspace(-0.184, 0.184, 8), z, depth))
        for side in (-1, 1):
            parts.append(shell.panel("trim", along + side * np.array([0.14, 0.154]), z, depth + 0.0018))
    for side in (-1, 1):
        pitch = np.linspace(0.185 if side > 0 else 0.08, np.pi - 0.035, 32)
        axis = np.stack([np.zeros_like(pitch), -np.cos(pitch), np.sin(pitch)], 1)
        centre = shell.pelvis + [0, 0, 0.42 * shell.scale]
        x = np.linspace(0.079, 0.135, 8)
        origins = np.broadcast_to(centre, (len(pitch), len(x), 3)).copy()
        origins[..., 0] = side * (x - 0.011 * np.sin(pitch[:, None])) * shell.scale
        rays = np.broadcast_to(axis[:, None], origins.shape)
        panel = sdf.march(field, origins.reshape(-1, 3), rays.reshape(-1, 3), 0.006, 0.27).reshape(origins.shape)
        panel += axis[:, None] * (0.013 * np.cos(pitch) ** 4)[:, None, None]
        parts.append(grid_part("shoulder", "strap" if side < 0 else "tunic", panel, ["spine_03"], False, centre))
        for edge in (panel[:, :2], panel[:, :-3:-1]):
            piping = edge.mean(1, keepdims=True) * 0.62 + edge * 0.38
            parts.append(grid_part("piping", "trim", piping + axis[:, None] * 0.002, ["spine_03"], False, centre))
    parts.extend(_medallion(shell(-0.72, 0.44, lift + 0.012), (-0.38, -1, 0.68), 0.033))
    return parts
