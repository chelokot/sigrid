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
    corners = 8 if buckle else 24
    aspect = 1.55 if buckle else 1
    angle = (np.arange(corners) + 0.5) * (2 * np.pi / corners)
    outline = np.stack([np.cos(angle) * aspect, np.sin(angle)], 1)
    parts = [extrude("boss", "trim", outline * radius, p, side, up, 0.007, ["pelvis"]),
             extrude("boss", "belt", outline * radius * 0.91, p + normal * 0.003, side, up, 0.003, ["pelvis"])]
    repeats = 2 if buckle else 3
    a = np.arange(12 * repeats) * (2 * np.pi / (12 * repeats))
    radial = np.cos(a)[:, None] * side * aspect + np.sin(a)[:, None] * up
    for sign in (-1, 1):
        wave = sign * np.arcsin(np.cos(repeats * a)) * (2 / np.pi)
        height = 0.008 + sign * 0.0016 * np.sin(repeats * a)
        path = (0.56 + 0.235 * wave) * radius
        knot = p + (path + radius * np.array([[-0.067], [0], [0.067]]))[..., None] * radial
        knot += (height + np.array([[0], [0.001], [0]]))[..., None] * normal
        parts.append(grid_part("braid", "gold", knot, ["pelvis"], True, p - normal * radius))
    for count, size, offset, material in ((10, 0.32, 0.007, "gold"), (6, 0.248, 0.01, "teal"), (4, 0.115, 0.013, "gold")):
        a = np.arange(count) * (2 * np.pi / count)
        inset = np.stack((np.cos(a), np.sin(a)), 1) * radius * size
        parts.append(extrude("setting", material, inset, p + normal * offset, side, up, 0.004, ["pelvis"]))
    return parts


def _stud(point, tangent, up, size):
    side = tangent / np.linalg.norm(tangent)
    normal = np.cross(side, up)
    normal /= np.linalg.norm(normal)
    outline = np.array([(1, 0), (0, 1.45), (-1, 0), (0, -1.45)]) * size
    return extrude("stud", "gold", outline, point + normal * 0.002, side, np.cross(normal, side), 0.004, ["pelvis"])


def _satchel(shell, angle, lift):
    u = np.linspace(-1, 1, 15)
    v = np.linspace(0, 1, 10)[:, None]
    theta = angle + u * (0.32 - 0.09 * (2 * v - 1) ** 4)
    base = -0.006 + 0.016 * u ** 4
    z = base + (0.102 - base) * v
    gusset = np.sqrt((1 - u ** 2) * v * (1 - v))
    parts = [shell.panel("bracer", theta, z, lift + 0.007 + 0.047 * gusset)]
    for edge in (0, -1):
        parts.append(shell.panel("belt", theta[:, [edge]], z[:, [edge]], lift + np.array([-0.01, 0.007])))
    flap = 0.041 + 0.027 * u ** 2
    z = flap + (0.122 - flap) * v
    theta = angle + u * (0.31 - 0.089 * v ** 3)
    depth = lift + 0.012 + 0.023 * np.sqrt(1 - u ** 2) * (1 - v ** 3)
    parts.append(shell.panel("strap", theta, z, depth))
    parts.append(shell.panel("trim", theta[0], flap + np.array([[0.004], [0.0065]]), depth[0] + 0.001))
    for sign in (-1, 1):
        tab = angle + sign * 0.146 + np.linspace(-0.043, 0.043, 4)
        parts.append(shell.panel("belt", tab, 0.098 + 0.049 * v, lift + 0.008 + 0.019 * (1 - v)))
        ends = shell(tab, 0.136, lift + 0.013)
        parts.append(_stud(ends.mean(0), ends[-1] - ends[0], [0, 0, 1], 0.0043))
    parts.append(shell.panel("belt", angle + np.linspace(-0.054, 0.054, 5), np.linspace(0.019, 0.09, 8)[:, None], lift + 0.036))
    parts.extend(_medallion(shell(angle, 0.044, lift + 0.037), (np.sin(angle), -np.cos(angle), 0.28), 0.015))
    return parts


def belt(field, frames, spec):
    shell = Pattern(field, frames, -0.04, 0.2)
    theta = np.linspace(0, 2 * np.pi, spec["segments"], endpoint=False)[None, :]

    def slope(a):
        return -0.01 * np.sin(a) - 0.012 * np.maximum(np.cos(a), 0) ** 6

    z = np.linspace(*spec["levels"], 10)[:, None] + slope(theta)
    lift = spec["lift"]
    crown = np.sin(np.linspace(0, np.pi, len(z))[:, None])
    parts = [shell.panel("belt", theta, z, lift + 0.0025 * crown, True)]
    for row, sign in ((z[0], 1), (z[-1], -1)):
        facing = shell(theta, row, np.array([[0.01], [lift - 0.003], [lift]]))
        parts.append(grid_part("welt", "belt", facing, ["pelvis"], True, shell.pelvis + [0, 0, 0.115]))
        parts.append(shell.panel("bracer", theta, row + sign * np.array([[0], [0.003], [0.009]]),
                                 lift + np.array([[0], [0.0035], [0.002]]), True))
        parts.append(shell.panel("trim", theta, row + sign * np.array([[0.004], [0.006]]), lift + 0.004, True))
    line = z.mean(0) + 0.012 * np.sin(theta)
    for material, half, depth in (("boot", 0.023, 0.004), ("strap", 0.019, 0.006)):
        parts.append(shell.panel(material, theta, line + np.linspace(-half, half, 5)[:, None], lift + depth, True))
    for t in (0.54, -0.54, 1.31, -1.31, 2.44, -2.44):
        loop = t + np.linspace(-0.069, 0.069, 5)
        local = slope(loop)
        v = np.linspace(0, 1, 9)[:, None]
        parts.append(shell.panel("belt", loop, local + np.linspace(*spec["levels"], 9)[:, None],
                                 lift + 0.002 + 0.008 * np.sin(np.pi * v) ** 0.5))
        for top in (0.096, 0.14):
            ends = shell(loop, local + top, lift + 0.01)
            parts.append(_stud(ends.mean(0), ends[-1] - ends[0], [0, 0, 1], 0.0048))
    parts.extend(_medallion(shell(0, line[0, 0], lift + 0.009), (0, -1, 0.23), 0.036, True))
    parts.extend(_satchel(shell, spec["pouch"], lift))
    return parts


def drape(obj, armature):
    from mathutils.kdtree import KDTree

    names, weights = rig.read_weights(obj)
    bones = armature.data.bones
    half_width = bones["thigh_l"].head_local.x
    points = (_vertices(obj) - bones["pelvis"].head_local) / half_width
    x, y, z = points.T
    radius = 0.3
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    source = weights.copy()
    for i, p in enumerate(points):
        _, indices, distances = zip(*tree.find_range(p, radius))
        blend = np.square(1 - np.square(np.array(distances) / radius))
        weights[i] = np.average(source[list(indices)], axis=0, weights=blend)

    def ease(v):
        t = np.clip(v, 0, 1)
        return t * t * (3 - 2 * t)

    rear = ease((y + 0.26) / 1.79)
    left = ease((0.77 + x) / 2.12)
    right = ease((0.77 - x) / 2.12)
    follow = ease((0.17 - z) / 1.21) * (1 - 0.79 * rear)
    hanging = ease((0.16 + 0.57 * rear - z) / 0.86)
    front = ease((1.67 - np.abs(x)) / 0.75) * ease((1.1 - z) / 0.77) * (1 - rear)
    panel = np.maximum(0.42 * front, hanging * np.maximum(rear, ease((1.59 - np.abs(x)) / 0.95)))
    weights *= 1 - panel[:, None]
    weights[:, names.index("pelvis")] += panel * (1 - follow * (left + right))
    weights[:, names.index("thigh_l")] += panel * follow * left
    weights[:, names.index("thigh_r")] += panel * follow * right
    weights[weights < 1e-4] = 0
    rig.write_weights(obj, names, weights / weights.sum(1, keepdims=True))


def skirt(field, frames, spec):
    shell = Pattern(field, frames, -0.225, 0.14)
    f = np.linspace(0, 1, spec["rows"])[:, None]
    parts = []
    for material, a, b, high, low, point, layer in spec["panels"]:
        n = max(6, int((b - a) / 3.75))
        u = np.linspace(0, 1, n + 1)[None, :]
        bias = np.minimum(u / point, (1 - u) / (1 - point))
        arc = np.sin(np.pi * 0.5 * bias)
        hem = high + (low - high) * (bias if material == "strap" else 0.22 * bias + 0.78 * arc)
        z = spec["top"] + f * (hem - spec["top"])
        theta = np.radians(a + (b - a) * (u + 0.085 * f ** 2 * (point - u)))
        if material == "strap":
            theta -= 0.2 * f
        elif material == "tunic":
            theta += 0.22 * np.sign(a) * f ** 2 * np.cos(theta)
        fall = np.clip((-z + 0.041) / 0.25, 0, 1)
        wave = 11 * theta - 1.1 * fall + 0.6 * np.sin(theta * 4)
        fold = 0.009 * np.cos(wave) + 0.003 * np.sin(wave * 2)
        flare = 0.011 * np.exp(-((z + 0.036) / 0.065) ** 2) * np.clip(0.5 + np.cos(theta), 0, 1)
        side = np.sin(theta) ** 6 * np.clip(1.35 + 5 * np.cos(theta), 0, 1) * np.clip((0.073 - z) / 0.075, 0, 1)
        lift = spec["lift"] + layer * (0.003 + 0.006 * fall) + (1 - side) * (fall * (0.019 + fold) + flare) - 0.007 * side
        base = shell(theta, np.maximum(z, -0.079 - 0.137 * side), lift)
        base[..., 2] = shell.pelvis[2] + shell.scale * z
        radial = base[..., :2] - shell.pelvis[:2]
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
            for i, size in ((8, 0.005), (-5, 0.005), (-3, 0.009)):
                parts.append(_stud(base[i, j], base[i, j + 1] - base[i, j - 1], base[i - 1, j] - base[i + 1, j], size))
    return parts


def _neck(angle, neckline):
    return np.interp(angle, [0, 15, 30, 45, 54, 74, 90, 106, 128, 146, 180],
                     [neckline, 0.403, 0.435, 0.451, 0.446, 0.375, 0.342, 0.348, 0.417, 0.444, 0.407])


def _wrap(shell, neckline, lift):
    parts = []
    for sign, start, depth in ((-1, -1, 0.002), (1, -104, 0.005)):
        path = np.linspace(start, 47, int((47 - start) / 2) + 1)[:, None]
        level = np.where(path >= 0, _neck(path, neckline),
                         np.interp(path, [-104, -80, -55, -34, -15, 0], [0.123, 0.185, 0.233, 0.278, 0.325, neckline]))
        width = np.interp(path, [-104, -65, -12, 47], [0.027, 0.065, 0.027, 0.029])
        tuck = np.clip((path - 37) / 10, 0, 1)
        level -= 0.009 * tuck
        depth -= 0.01 * tuck
        theta = np.radians(path) * sign
        if sign > 0:
            u = np.linspace(0, 1, 14)
            fold = (1 - u) * (0.004 + 0.002 * np.sin(5 * np.pi * u)) - 0.006 * tuck
            parts.append(shell.panel("tunic", theta, level - width * (0.42 + 1.48 * u), lift + fold))
        u = np.linspace(0, 1, 6)
        hem = width * 0.8
        parts.append(shell.panel("brocade", theta, level - u * hem, lift + depth + 0.002 * np.sin(np.pi * u)))
        for offset in (0, hem - 0.0025):
            parts.append(shell.panel("trim", theta, level - offset - np.array([0, 0.0025]), lift + depth + 0.0015))
    return parts


def _harness(shell, lift):
    parts = []
    t = np.linspace(0, 1, 48)[:, None]
    for front in (True, False):
        if front:
            angle = np.interp(t, [0, 0.28, 0.55, 0.78, 1], [57, 25, 4, -19, -42])
        else:
            angle = 124 + 89 * t
        along = np.radians(angle)
        depth = lift + 0.002 + 0.008 * np.exp(-((t - 0.71) / 0.22) ** 2)
        level = 0.116 + (0.326 if front else 0.313) * t
        width = np.interp(t, [0, 0.53, 0.84, 1], [0.178, 0.165, 0.157, 0.15 if front else 0.1])
        u = np.linspace(-1, 1, 11)
        parts.append(shell.panel("boot", along + width * u, level, depth - 0.0015 * u ** 2))
        face = shell(along + width * u * 0.87, level, depth + 0.0016 - 0.001 * u ** 2)
        parts.append(grid_part("harness", "strap", face.transpose(1, 0, 2), ["pelvis"], False, shell.pelvis + [0, 0, 0.3]))
        for side in (-1, 1):
            parts.append(shell.panel("boot", along + width * side, level, depth - np.array([0.0015, 0.008])))
            edge = along + width * side * np.array([0.79, 0.845])
            parts.append(shell.panel("trim", edge, level, depth + 0.002))
        for index in (8, 10):
            section = slice(index, index + 2)
            slant = (0.01 if front else -0.01) * u
            parts.append(shell.panel("trim", along[section] + 0.84 * width[section] * u, level[section] + slant,
                                     depth[section] + 0.003 - 0.004 * u ** 8))
    parts.extend(_medallion(shell(np.radians(213), 0.427, lift + 0.01), (-0.31, 1, 0.13), 0.023))
    return parts


def mantle(field, frames, spec):
    shell = Pattern(field, frames, 0.07, 0.49)
    theta = np.linspace(0, 2 * np.pi, spec["segments"], endpoint=False)[None, :]
    degrees = np.degrees(np.arccos(np.cos(theta)))
    neck = _neck(degrees, spec["neckline"])
    lift = spec["lift"]
    z = np.linspace(spec["hem"], neck, 38).reshape(-1, spec["segments"])
    side_lift = 0.003 * np.exp(-((degrees - 95) / 21) ** 2)
    parts = [shell.panel("tunic", theta, z, lift + side_lift, True),
             shell.panel("teal", theta, neck + np.array([[-0.014], [0]]), lift + side_lift + 0.001, True),
             shell.panel("trim", theta, neck + np.array([[-0.003], [0]]), lift + side_lift + 0.002, True)]
    facing = shell(theta, neck - np.array([[0.004], [0]]), side_lift + np.array([[0.002], [lift + 0.002]]))
    parts.append(grid_part("facing", "tunic", facing, ["pelvis"], True, shell.pelvis + [0, 0, 0.3]))
    for sign in (-1, 1):
        t = np.linspace(0, 1, 24)[:, None]
        u = np.linspace(0, 1, 16)
        panel = 62 + 52 * u + 8 * np.sin(np.pi * t) + 5 * t
        level = 0.114 + t * (_neck(panel, spec["neckline"]) - 0.016 - 0.114)
        depth = lift + 0.003 * np.exp(-((panel - 95) / 21) ** 2) + 0.0015
        parts.append(shell.panel("tunic", np.radians(panel) * sign, level, depth))
        for edge in (0, -1):
            seam = panel[:, [edge]] + np.array([-0.8, 0, 0.8])
            parts.append(shell.panel("teal", np.radians(seam) * sign, level[:, [edge]], depth[:, [edge]] + 0.001))
    parts.extend(_wrap(shell, spec["neckline"], lift))
    parts.extend(_harness(shell, lift))
    for side in (-1, 1):
        pitch = np.linspace(0.08, np.pi - 0.035, 32)
        axis = np.stack([np.zeros_like(pitch), -np.cos(pitch), np.sin(pitch)], 1)
        centre = shell.pelvis + [0, 0, 0.42 * shell.scale]
        x = np.linspace(0.079, 0.135, 8)
        origins = np.broadcast_to(centre, (len(pitch), len(x), 3)).copy()
        origins[..., 0] = side * (x - 0.011 * np.sin(pitch[:, None])) * shell.scale
        rays = np.broadcast_to(axis[:, None], origins.shape)
        panel = sdf.march(field, origins.reshape(-1, 3), rays.reshape(-1, 3), 0.006, 0.27).reshape(origins.shape)
        panel += axis[:, None] * (0.012 * np.cos(pitch) ** 4)[:, None, None]
        parts.append(grid_part("shoulder", "strap" if side < 0 else "tunic", panel, ["spine_03"], False, centre))
        for edge in (panel[:, :2], panel[:, :-3:-1]):
            piping = edge.mean(1, keepdims=True) * 0.62 + edge * 0.38
            parts.append(grid_part("piping", "trim", piping + axis[:, None] * 0.002, ["spine_03"], False, centre))
            hem = edge[:, :1] - axis[:, None] * np.array([0, 0.003])[:, None]
            parts.append(grid_part("turn", "bracer" if side < 0 else "tunic", hem, ["spine_03"], False, centre))
    parts.extend(_medallion(shell(-0.72, 0.438, lift + 0.009), (-0.34, -1, 0.77), 0.036))
    parts.extend(_medallion(shell(0.74, 0.438, lift + 0.008), (0.34, -1, 0.77), 0.022))
    for part in parts:
        z = (part.verts[:, 2] - shell.pelvis[2]) / shell.scale
        part.verts[:, 0] *= 1 + 0.043 * np.exp(-((z - 0.208) / 0.065) ** 2)
    return parts
