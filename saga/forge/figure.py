import numpy as np

from . import face

FINGERS = {"index": (76, 77, 78, 79), "middle": (72, 73, 74, 75), "ring": (68, 69, 70, 71), "pinky": (64, 65, 66, 67)}
ARM, FOREARM, PALM = 21, 12, 9
THUMB = (80, 81, 82, 83)
STATURE = 1.03
NECK = 0.037
BACK = 0.040
OFFSET = np.array([0, BACK, 0.052 - NECK])
SOFT = {"thigh_front": dict(frequency=3.0, damping=0.26, inertia=0.22, limit=9, translate=0.35), "thigh_back": dict(frequency=2.7, damping=0.26, inertia=0.22, limit=9, translate=0.35),
        "calf_soft": dict(frequency=3.8, damping=0.26, inertia=0.20, limit=7, translate=0.30)}
TILES = {0: (0.0, 0.5, 0.5), 2: (0.5, 0.5, 0.5)}
CELLS = {(1, 1): (0.0, 0.25, 0.25), (3, 0): (0.25, 0.25, 0.25), (0, 1): (0.5, 0.25, 0.25), (2, 0): (0.75, 0.25, 0.25), (5, 0): (0.0, 0.0, 0.25), (6, 0): (0.25, 0.0, 0.25),
         (7, 0): (0.5, 0.0, 0.125), (8, 0): (0.625, 0.0, 0.125), (4, 0): (0.5, 0.125, 0.125), (2, 1): (0.625, 0.125, 0.125), (1, 0): (0.75, 0.0, 0.125)}


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def bell(z, at, width):
    return np.exp(-((z - at) / width) ** 2)


class Base:
    def __init__(self, path, level):
        data = np.load(path)
        self.points, self.quads = data[f"p{level}"].astype(float), data[f"l{level}"]
        sizes, sets = data[f"lt{level}"], data[f"fs{level}"]
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]])
        fan = [np.stack([self.quads[starts[sizes > k + 1]], self.quads[starts[sizes > k + 1] + k], self.quads[starts[sizes > k + 1] + k + 1]], 1) for k in range(1, sizes.max() - 1)]
        corner = [np.stack([starts[sizes > k + 1], starts[sizes > k + 1] + k, starts[sizes > k + 1] + k + 1], 1) for k in range(1, sizes.max() - 1)]
        self.tris = np.concatenate(fan)
        self.uvs = atlas(data[f"uv{level}"])[np.concatenate(corner)]
        self.owner = np.repeat(sets, sizes)
        self.member = lambda chosen: np.bincount(self.quads[np.isin(self.owner, chosen)], minlength=len(self.points)) > 0
        hands = [s for finger in FINGERS.values() for s in finger] + list(THUMB)
        left = self.points[:, 0] > 0
        mirrored = {s: s for s in np.unique(sets)}
        self.hand_sets = [s for s in mirrored if self.points[self.member([s])][:, 2].mean() > 0.6 and np.abs(self.points[self.member([s])][:, 0]).mean() > 0.33]
        self.arm_sets = [s for s in mirrored if s not in self.hand_sets and 0.14 < np.abs(self.points[self.member([s])][:, 0]).mean() and 0.8 < self.points[self.member([s])][:, 2].mean() < 1.4]
        self.arm = self.member(self.hand_sets + self.arm_sets).astype(float)
        ends = np.concatenate([self.tris[:, [0, 1]], self.tris[:, [1, 2]], self.tris[:, [2, 0]]])
        self.edges = np.concatenate([ends, ends[:, ::-1]])
        self.degree = np.bincount(self.edges[:, 0], minlength=len(self.points)).astype(float)

    def relax(self, values, rounds, pinned=None):
        source = values
        for _ in range(rounds):
            total = np.stack([np.bincount(self.edges[:, 0], values[self.edges[:, 1], k], len(self.points)) for k in range(values.shape[1])], 1) if values.ndim == 2 else np.bincount(self.edges[:, 0], values[self.edges[:, 1]], len(self.points))
            values = total / (self.degree[:, None] if values.ndim == 2 else self.degree)
            if pinned is not None:
                values = np.where(pinned if values.ndim == 1 else pinned[:, None], source, values)
        return values

    def border(self, a, b):
        both = self.member([a]) & self.member([b])
        return self.points[both].mean(0)


def atlas(uv):
    tile = np.floor(uv).astype(int)
    out = np.zeros_like(uv)
    for column, row in np.unique(tile, axis=0):
        chosen = (tile == (column, row)).all(1)
        if column == 0 and row % 2 == 0:
            x, y, size = TILES[row]
        else:
            x, y, size = CELLS[(column, row % 2)]
        out[chosen] = (uv[chosen] - [column, row]) * size + [x, y]
    return out


def proportion(p, arm):
    p = p.copy()
    trunk = 1 - np.reshape(arm, (-1,))
    x, y, z = p.T
    leg = np.where(x > 0, 1.0, -1.0) * np.interp(z, [0.0, 0.45, 0.8], [0.155, 0.112, 0.090])
    stout = trunk * (0.055 * bell(z, 0.66, 0.13) + 0.02 * bell(z, 0.34, 0.09)) * (z < 0.86)
    p[:, 0] += (x - leg) * stout
    p[:, 1] += (y - 0.0) * stout * 0.8
    p[:, 0] *= 1 + trunk * (-0.070 * bell(z, 1.055, 0.085) + 0.030 * bell(z, 0.86, 0.07))
    p[:, 1] += trunk * -0.035 * (y + 0.02) * bell(z, 1.05, 0.08)
    p[:, 0] += np.sign(x) * (1 - trunk) * 0.004
    full = trunk * 0.085 * bell(z, 1.418, 0.036)
    p[:, 0] += x * full * (np.abs(x) < 0.12)
    p[:, 1] += (y - 0.0) * full + trunk * BACK * face.smooth(1.290, 1.425, z)
    p[:, 2] = np.where(trunk > 0.5, np.where(z < 0.80, z * 1.065, z + 0.052 - NECK * face.smooth(1.325, 1.425, z)), z + 0.052)
    return p * STATURE


def joints(base):
    p, arm = base.points, base.arm > 0.5
    left = p[:, 0] > 0
    ring = lambda level, thick=0.012: p[(np.abs(p[:, 2] - level) < thick) & left & ~arm].mean(0)
    near = lambda a, b: np.array(a) * (1 - b)
    j = {"Root": (0, 0, 0.0), "pelvis": (0, 0.012, 0.885), "spine_01": (0, 0.018, 0.965), "spine_02": (0, 0.018, 1.060), "spine_03": (0, 0.026, 1.170), "neck_01": (0, 0.018, 1.368), "head": (0, -0.034, 1.468), "head_end": (0, -0.034, 1.640)}
    limb = {"clavicle": (0.018, -0.030, 1.338), "upperarm": (0.162, 0.018, 1.302), "lowerarm": base.border(ARM, FOREARM) + [0, 0.004, 0], "hand": base.border(FOREARM, PALM),
            "thigh": (0.088, 0.000, 0.858), "calf": ring(0.448) + [0, 0.006, 0], "foot": ring(0.082) + [0, 0.004, -0.008], "ball": (0.158, -0.082, 0.018), "toe": (0.170, -0.140, 0.010)}
    wrist = np.array(limb["hand"])
    for name, (first, second, third, tip) in FINGERS.items():
        web = base.border(first, PALM)
        limb[f"{name}_01"] = web + (wrist - web) / np.linalg.norm(wrist - web) * 0.019
        limb[f"{name}_02"], limb[f"{name}_03"] = base.border(first, second), base.border(second, third)
        limb[f"{name}_end"] = p[base.member([tip])].mean(0)
    limb["thumb_01"] = np.array([0.3560, -0.050, 0.838])
    limb["thumb_02"], limb["thumb_03"], limb["thumb_end"] = base.border(80, 81), base.border(81, 82), p[base.member([83])].mean(0)
    limb["middle_00"] = limb["middle_01"]
    placed = {name: proportion(np.array([at], float), np.zeros(1))[0] for name, at in j.items()}
    for name, at in limb.items():
        on_arm = float(name.split("_")[0] in ("upperarm", "lowerarm", "hand", "thumb", *FINGERS))
        at = proportion(np.array([at], float), np.array([on_arm]))[0]
        placed[name + "_l"], placed[name + "_r"] = at, at * [-1, 1, 1]
    return placed


CHAIN = [("Root", None, None), ("pelvis", "Root", "spine_01"), ("spine_01", "pelvis", "spine_02"), ("spine_02", "spine_01", "spine_03"), ("spine_03", "spine_02", "neck_01"), ("neck_01", "spine_03", "head"), ("head", "neck_01", "head_end")]
LIMB = [("clavicle", "spine_03", "upperarm"), ("upperarm", "clavicle", "lowerarm"), ("lowerarm", "upperarm", "hand"), ("hand", "lowerarm", "middle_01"), ("thigh", "pelvis", "calf"), ("calf", "thigh", "foot"), ("foot", "calf", "ball"), ("ball", "foot", "toe")]
for finger in ("thumb", *FINGERS):
    LIMB += [(f"{finger}_01", "hand", f"{finger}_02"), (f"{finger}_02", f"{finger}_01", f"{finger}_03"), (f"{finger}_03", f"{finger}_02", f"{finger}_end")]


def bones(base):
    at = joints(base)
    rows = []
    paired = [(f"{n}_{s}", p if p in at else f"{p}_{s}", f"{t}_{s}") for s in "lr" for n, p, t in LIMB]
    for name, parent, end in CHAIN + paired:
        head, tail = at[name], at[end] if end else at[name] + [0, 0, 0.03]
        along = unit(tail - head)
        hint = np.array([0.0, -1.0, 0.0]) if name.split("_")[0] not in ("foot", "ball") else np.array([0.0, 0.0, 1.0])
        z = unit(hint - along * (hint @ along))
        matrix = np.eye(4)
        matrix[:3, 0], matrix[:3, 1], matrix[:3, 2], matrix[:3, 3] = np.cross(along, z), along, z, head
        rows.append({"name": name, "parent": parent, "matrix": matrix.tolist(), "length": float(np.linalg.norm(tail - head)), "jiggle": None})
    lookup = {r["name"]: r for r in rows}
    for name, spring in SOFT.items():
        for s in "lr":
            parent = lookup[f"{'calf' if name.startswith('calf') else 'thigh'}_{s}"]
            head, along = np.array(parent["matrix"])[:3, 3], np.array(parent["matrix"])[:3, 1]
            matrix = np.eye(4)
            out = np.array([0.0, -1.0 if name == "thigh_front" else 1.0, 0.0])
            matrix[:3, 0], matrix[:3, 1], matrix[:3, 2] = np.cross(out, [0, 0, 1.0]), out, [0, 0, 1.0]
            matrix[:3, 3] = head + along * parent["length"] * (0.30 if name.startswith("calf") else 0.40)
            rows.append({"name": f"{name}_{s}", "parent": parent["name"], "matrix": matrix.tolist(), "length": 0.09, "jiggle": {**spring, "gravity": 0.2, "squash": 0.1, "length": 0.09}})
    return rows


def soften(points, names, weights, rows):
    lookup = {r["name"]: r for r in rows}
    for name in SOFT:
        for s in "lr":
            bone, parent = lookup[f"{name}_{s}"], lookup[lookup[f"{name}_{s}"]["parent"]]
            m = np.array(bone["matrix"])
            local = points - m[:3, 3]
            facing = unit(local * [1, 1, 0]) @ m[:3, 1]
            reach = 0.055 if name.startswith("calf") else 0.095
            amount = 0.42 * np.exp(-(local[:, 2] / reach) ** 2) * np.clip(facing * 0.8 + 0.2, 0, 1)
            source = names.index(parent["name"])
            taken = weights[:, source] * amount
            weights[:, source] -= taken
            weights[:, names.index(bone["name"])] += taken
    return weights


def lid_edges(q, centre, radius, side):
    d = (q - centre * [side, 1, 1]) * [side, 1, 1]
    r = np.linalg.norm(d, axis=1)
    lift, turn = np.degrees(np.arctan2(d[:, 2], -d[:, 1])), np.degrees(np.arctan2(d[:, 0], -d[:, 1]))
    near = (r > radius * 0.93) & (r < radius * 1.22) & (d[:, 1] < radius * 0.35)
    grid = np.arange(-62, 63, 2.0)
    top, low = np.full(len(grid), np.nan), np.full(len(grid), np.nan)
    for i, at in enumerate(grid):
        phi = np.sort(lift[near & (np.abs(turn - at) < 3.0)])
        phi = phi[np.abs(phi) < 48]
        if len(phi) > 6:
            gap = np.argmax(np.diff(phi))
            if phi[gap + 1] - phi[gap] > 4:
                low[i], top[i] = phi[gap], phi[gap + 1]
    known = ~np.isnan(top)
    middle = np.interp(grid, grid[known], ((top + low) / 2)[known])
    edge = lambda v: np.where(known, np.nan_to_num(v), middle)
    soft = lambda v: np.convolve(np.pad(v, 2, mode="edge"), [0.1, 0.2, 0.4, 0.2, 0.1], "valid")
    return d, r, lift, turn, grid, soft(edge(top)), soft(edge(low)), (grid[known].min(), grid[known].max())


def expressions(base, points, rest):
    q = (points / STATURE - OFFSET - face.EYE) * 1000
    lookup = {}
    smooth = face.smooth
    head = q[:, 2] > -135
    centre, radius = face.eyeball()
    lids = {"blink": np.zeros_like(q), "squint": np.zeros_like(q)}
    margins = []
    for s in (1.0, -1.0):
        d, r, lift, turn, grid, top, low, span = lid_edges(q, centre, radius, s)
        margins.append(np.column_stack([grid, top, low]))
        zone = head & (d[:, 1] < radius * 0.4) & (r < radius * 2.2) & (r > radius * 0.93)
        up, down = np.interp(turn, grid, top), np.interp(turn, grid, low)
        inside = smooth(74, 58, np.abs(turn)) * smooth(2.0, 1.35, r / radius) * zone
        middle = (up + down) / 2
        for name, meet, upper_share, lower_share in (("blink", 0.10, 1.0, 1.0), ("squint", 0.46, 0.13, 0.92)):
            goal = down + (up - down) * meet
            travel = np.where(lift > middle, (goal - up) * upper_share * smooth(44, 0, np.clip(lift - up, 0, None)), (goal - down) * lower_share * smooth(34, 0, np.clip(down - lift, 0, None)))
            angle = np.radians(travel * inside)
            flat = d[:, 1:]
            turned = np.column_stack([d[:, 0], flat[:, 0] * np.cos(angle) + flat[:, 1] * np.sin(angle), -flat[:, 0] * np.sin(angle) + flat[:, 1] * np.cos(angle)])
            rim = np.maximum(np.linalg.norm(turned, axis=1), radius * 1.045)[:, None]
            turned = np.where((np.abs(angle) > 1e-3)[:, None] & (d[:, 1] < 0)[:, None], unit(turned) * rim, turned)
            lids[name] += (turned - d) * [s, 1, 1]
    result = dict(lids)
    fitted = face.likeness()
    for key in fitted.files:
        if key.startswith("shape_"):
            result[key[6:]] = fitted[key] if len(q) == len(fitted[key]) else np.zeros_like(q)
    return {name: delta / 1000 * STATURE for name, delta in result.items()}, margins


def create(path, level):
    base = Base(path, level)
    rest = (base.points - face.EYE) * 1000
    shaped = face.shape(base.points)
    points = proportion(shaped, base.relax(base.arm, (1, 3, 6)[level]))
    centre, radius = face.eyeball()
    eye = lambda s: (centre * [s, 1, 1] / 1000 + face.EYE + OFFSET) * STATURE
    eyes = np.array([[*eye(s), radius / 1000 * STATURE] for s in (1, -1)])
    return base, points, rest, eyes
