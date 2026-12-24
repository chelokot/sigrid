"""loot.py OUT: what Sigrid holds, as loot.json and loot.bin for the mask. Every piece stands on one handle: +Y runs up along the grip to the thumb, +X leaves the palm, -Z looks at the face of whoever holds it in the right hand."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from saga.forge import tailor as tl
from saga.forge.tailor import Piece, unit

WORK = Path(__file__).resolve().parents[1] / "work"
KINDS = {name: k for k, name in enumerate(("wool", "leather", "darkleather", "metal", "linen", "knit", "boot", "steel", "wood", "amber", "shorts", "hide"))}
KINDS |= {name: 14 + k for k, name in enumerate(("foam", "roast", "flesh", "bone", "golden", "pulp", "crust", "crumb", "scales", "horn"))}
NOBODY = np.zeros(1)
UP, OUT, FACE = np.eye(3)[1], np.eye(3)[0], -np.eye(3)[2]
GRIP = 0.0142
WALL, TOP, FOOT = 0.047, 0.112, -0.100
WIDE, SLIM = 0.079, 0.071


def noise(p, seed, octaves=3):
    """Smooth lumps between -1 and 1: a few random waves per octave."""
    dice = np.random.default_rng(seed)
    total = np.zeros(p.shape[:-1])
    for k in range(octaves):
        for _ in range(6):
            total += np.sin(p @ (unit(dice.normal(size=3)) * 2 ** k) + dice.uniform(0, 6.3)) * 0.6 ** k / 6
    return total


def drawn(points, columns, uv, edge, kind, middle):
    rows = len(points) // columns
    return tl.outward(Piece(points, tl.grid_tris(rows, columns), uv, np.tile(NOBODY, (len(points), 1)), edge, KINDS[kind]), middle)


def turned(profile, centre, kind, segments=96, carve=None, edge=None):
    """A lathe around +Y whose texture runs around and along, not from the axis."""
    around = np.linspace(0, 2 * np.pi, segments + 1)
    profile = np.array(profile, float)
    radius = profile[:, :1] + (carve(around) if carve else 0.0)
    points = np.stack([radius * np.cos(around), np.broadcast_to(profile[:, 1:], (len(profile), segments + 1)), radius * np.sin(around)], -1).reshape(-1, 3) + centre
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(profile, axis=0), axis=1))])
    uv = np.stack([np.tile(around * profile[:, 0].max(), len(profile)), np.repeat(along, segments + 1)], 1)
    piece = Piece(points, tl.grid_tris(len(profile), segments + 1), uv, np.tile(NOBODY, (len(points), 1)), np.repeat(np.full(len(profile), 1.0) if edge is None else edge, segments + 1), KINDS[kind])
    return piece


def facing(piece, way):
    """Turns the triangles so that their normals follow way(middle of the triangle)."""
    corners = piece.points[piece.tris]
    face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    if (face * way(corners.mean(1))).sum() < 0:
        piece.tris = piece.tris[:, ::-1]
    return piece


def rod(path, radii, kind, segments=20, up=(0, 0, 1), closed=(True, True)):
    path = np.asarray(path, float)
    radii = np.broadcast_to(np.asarray(radii, float), len(path)).copy()
    ways = unit(np.gradient(path, axis=0))
    for end, way in ((0, -1), (-1, 1)):
        if closed[end]:
            cap = [(path[end] + way * ways[end] * radii[end] * np.sin(a), radii[end] * np.cos(a)) for a in np.linspace(0.3, np.pi / 2, 5)]
            points, sizes = np.array([p for p, _ in cap]), np.array([max(r, 1e-5) for _, r in cap])
            path, radii = (np.concatenate([points[::-1], path]), np.concatenate([sizes[::-1], radii])) if end == 0 else (np.concatenate([path, points]), np.concatenate([radii, sizes]))
    piece = tl.tube(path, radii, segments, NOBODY, KINDS[kind], up=up)
    rows = np.repeat(path, segments + 1, 0)
    corners = piece.points[piece.tris]
    face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    if (face * (corners.mean(1) - rows[piece.tris].mean(1))).sum() < 0:
        piece.tris = piece.tris[:, ::-1]
    return piece


def curve(knots, count):
    knots = np.array(knots, float)
    t = np.linspace(0, len(knots) - 1, count)
    from scipy.interpolate import make_interp_spline
    return make_interp_spline(np.arange(len(knots)), knots, k=min(3, len(knots) - 1))(t)


def ball(centre, radius, kind, fine=10):
    a = np.linspace(0, np.pi, fine)
    return facing(turned(np.stack([np.maximum(np.sin(a), 1e-4) * radius, -np.cos(a) * radius], 1), centre, kind, 2 * fine), lambda p: p - centre)


def hoop(centre, radius, height, thick, kind, bulge=0.0):
    a = np.linspace(-1, 1, 7)
    profile = [(radius - 0.002, -height / 2)] + [(radius + thick * (1 - 0.6 * abs(v) ** 5) + bulge * (1 - v * v), v * height / 2) for v in a] + [(radius - 0.002, height / 2)]
    return facing(turned(profile, centre, kind), lambda p: (p - centre) * [1, 0, 1])


def tankard():
    centre = OUT * (WALL + WIDE)
    size = lambda y: np.interp(y, [FOOT, TOP], [WIDE, SLIM])
    staves = 15
    seams = lambda around: -0.0016 * np.exp(-((np.abs((around * staves / (2 * np.pi)) % 1 - 0.5) - 0.5) * 2 * np.pi * WIDE / staves / 0.0011) ** 2)
    levels = np.linspace(FOOT, TOP, 40)
    outside = facing(turned([(size(y), y) for y in levels], centre, "wood", staves * 14, seams), lambda p: (p - centre) * [1, 0, 1])
    lip = [(size(TOP) - v, TOP + h) for v, h in ((0.0, 0.0), (0.0008, 0.0022), (0.0030, 0.0034), (0.0058, 0.0024), (0.0070, 0.0))]
    inside = lip + [(size(TOP) - 0.0072, TOP - d) for d in np.linspace(0.004, 0.075, 12)]
    rim = turned(inside, centre, "wood", staves * 14)
    rim = facing(rim, lambda p: UP * 0.4 - unit((p - centre) * [1, 0, 1]))
    base = facing(turned([(size(FOOT), FOOT), (size(FOOT) - 0.004, FOOT - 0.004), (1e-4, FOOT - 0.004)], centre, "wood", staves * 14), lambda p: -UP * np.ones_like(p))
    pieces = [outside, rim, base]
    for y, high, thick in ((FOOT + 0.017, 0.015, 0.0022), (TOP - 0.020, 0.013, 0.0022)):
        pieces.append(hoop(centre + UP * y, size(y), high, thick, "steel"))
        pieces += [ball(centre + UP * y + (size(y) + thick) * np.array([np.cos(a), 0, np.sin(a)]), 0.0033, "metal", 7) for a in np.arange(0.3, 2 * np.pi, 2 * np.pi / 9)]
    middle = 0.004
    around, band = np.linspace(0, 2 * np.pi, 161), np.linspace(-0.024, 0.024, 9)
    swell = 0.0030 * (1 - np.abs(band / 0.024) ** 8)
    points = np.stack([np.stack([(size(middle + v) + s) * np.cos(around), np.full(161, middle + v), (size(middle + v) + s) * np.sin(around)], 1) for v, s in zip(band, swell)]).reshape(-1, 3) + centre
    strap = Piece(points, tl.grid_tris(9, 161), np.stack([np.tile(around * WIDE, 9), np.repeat(band, 161)], 1), np.tile(NOBODY, (len(points), 1)), np.repeat(band + 0.024, 161), KINDS["leather"])
    pieces.append(facing(strap, lambda p: (p - centre) * [1, 0, 1]))
    pieces += [hoop(centre + UP * (middle + s * 0.026), size(middle + s * 0.026), 0.0045, 0.0026, "metal") for s in (-1, 1)]
    path = curve([(WALL + 0.006, TOP - 0.030, 0), (WALL * 0.62, TOP - 0.026, 0), (0.004, 0.068, 0), (0, 0.040, 0), (0, 0, 0), (0, -0.040, 0), (0.004, -0.062, 0), (WALL * 0.62, -0.076, 0), (WALL + 0.004, FOOT + 0.021, 0)], 70)
    pieces.append(rod(path, np.interp(np.linspace(0, 1, 70), [0, 0.12, 0.26, 0.74, 0.88, 1], [0.0105, 0.0125, GRIP, GRIP, 0.0125, 0.0105]), "wood", 24))
    curl = [np.array([0.004 - 0.013 * np.cos(a) * (1 - a / 7), 0.078 + 0.013 * np.sin(a) * (1 - a / 7) + 0.004, 0]) for a in np.linspace(-0.6, 5.2, 34)]
    pieces.append(rod(curl, np.linspace(0.0075, 0.0030, 34), "metal", 14))
    return pieces


def star(centre, shape, bites, skin, meat, rows=90, columns=150, scale=1.0):
    """A surface seen from its centre in every direction; bites are balls taken away from it, their walls get the inner kind."""
    a, b = np.meshgrid(np.linspace(1e-3, np.pi - 1e-3, rows), np.linspace(0, 2 * np.pi, columns + 1), indexing="ij")
    ways = np.stack([np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b)], -1)
    whole = shape(ways)
    reach, bitten = whole.copy(), np.zeros(whole.shape, bool)
    for at, size in bites:
        near = ways @ at
        room = near ** 2 - at @ at + size ** 2
        far = np.where(room > 0, near - np.sqrt(np.maximum(room, 0)), np.inf)
        bitten |= (far > 0) & (far < reach)
        reach = np.where((far > 0) & (far < reach), far, reach)
    points = (ways * reach[..., None]).reshape(-1, 3) + centre
    uv = np.stack([(b * whole.mean()).ravel(), (a * whole.mean()).ravel()], 1)
    tris = tl.grid_tris(rows, columns + 1)
    raw = bitten.ravel()[tris].sum(1) >= 2
    pieces = []
    for mask, kind in ((~raw, skin), (raw, meat)):
        if mask.any():
            used, compact = np.unique(tris[mask], return_inverse=True)
            pieces.append(facing(Piece(points[used], compact.reshape(-1, 3), uv[used], np.tile(NOBODY, (len(used), 1)), np.full(len(used), 1.0), KINDS[kind]), lambda p: p - centre))
    return pieces


def bite(at, size, way, seed):
    """One mouthful: a big ball and the marks of the teeth around it."""
    dice = np.random.default_rng(seed)
    way, side = unit(way), unit(np.cross(way, UP + 0.01))
    top = np.cross(side, way)
    teeth = [(at - way * size * 0.42 + (side * np.cos(a) * 0.80 + top * np.sin(a) * 0.62) * size, size * dice.uniform(0.27, 0.34)) for a in np.linspace(0, 2 * np.pi, 13)[:-1]]
    return [(at, size)] + teeth


def leg(stage):
    centre = UP * 0.142
    def shape(way):
        y = way[..., 1]
        long = 1 / np.sqrt((1 - y ** 2) / 0.050 ** 2 + y ** 2 / np.where(y > 0, 0.060, 0.098) ** 2)
        around = np.arctan2(way[..., 2], way[..., 0])
        return long * (1 + 0.09 * np.cos(around - 0.6) * (1 - y * y) - 0.05 * np.exp(-(np.sin(around + 1.1 * y) / 0.10) ** 2) * (1 - y * y) + 0.055 * noise(way * 2.4, 4) + 0.020 * noise(way * 10, 5))
    spots = [(FACE * 0.052 + UP * 0.052, 0.030), (FACE * 0.063 + UP * 0.012 + OUT * 0.012, 0.028), (FACE * 0.040 + UP * 0.064 + OUT * 0.030, 0.029)]
    bites = [ball_ for k, (at, size) in enumerate(spots[:stage]) for ball_ in bite(at, size, at, k)]
    pieces = star(centre, shape, bites, "roast", "flesh")
    path = [(0.0015 * np.sin(v * 40), v, 0.001 * np.cos(v * 31)) for v in np.linspace(-0.074, 0.120, 40)]
    pieces.append(rod(path, np.interp(np.linspace(-0.074, 0.120, 40), [-0.074, -0.066, -0.052, -0.040, 0.06, 0.12], [0.0165, 0.0180, 0.0155, GRIP, GRIP, 0.012]), "bone", 20))
    return pieces + [ball(np.array([s * 0.011, -0.079, 0.0]), 0.0150, "bone", 12) for s in (-1, 1)]


def knife(tip):
    handle = np.linspace(-0.068, 0.056, 26)
    pieces = [rod([(0, y, 0) for y in handle], np.interp(handle, [-0.068, -0.055, 0.05, 0.056], [0.0155, GRIP, GRIP, 0.0150]), "wood", 20)]
    pieces += [facing(turned([(0.0146, 0), (0.0162, 0.002), (0.0162, 0.007), (0.0146, 0.009)], UP * y, "metal", 32), lambda p: p * [1, 0, 1]) for y in (-0.066, 0.050)]
    levels = np.linspace(0.056, tip, 12)
    wide = np.interp(levels, [0.056, tip - 0.03, tip], [0.0115, 0.0100, 0.0005])
    ring = np.array([(1, 0), (0.55, 0.0016), (-1, 0.0021), (-1, -0.0021), (0.55, -0.0016), (1, 0)])
    points = np.array([[(w * u, y, v * w / 0.0115) for u, v in ring] for y, w in zip(levels, wide)]).reshape(-1, 3)
    return pieces + [drawn(points, 6, points[:, [0, 1]], np.tile([0, 0.006, 0.1, 0.1, 0.006, 0], 12), "steel", UP * 0.1)]


def apple(stage):
    centre = UP * 0.112
    shape = lambda way: 0.043 * (1 - 0.30 * np.exp(-((1 - way[..., 1]) / 0.050)) - 0.20 * np.exp(-((1 + way[..., 1]) / 0.035)) + 0.030 * way[..., 1] + 0.012 * np.cos(5 * np.arctan2(way[..., 2], way[..., 0])) * (1 - way[..., 1]) / 2 + 0.012 * noise(way * 2, 3))
    spots = [(FACE * 0.046 + UP * 0.006, 0.0235), (FACE * 0.030 + UP * 0.026 + OUT * 0.026, 0.0225), (FACE * 0.030 - UP * 0.018 - OUT * 0.024, 0.0225)]
    bites = [ball_ for k, (at, size) in enumerate(spots[:stage]) for ball_ in bite(at, size, at, k + 5)]
    pieces = star(centre, shape, bites, "golden", "pulp")
    pieces.append(rod(curve([(0, 0.138, 0), (0.002, 0.150, 0.001), (0.007, 0.163, 0.002)], 10), np.linspace(0.0014, 0.0022, 10), "wood", 10))
    return pieces + knife(0.108)


def loaf(stage):
    centre = UP * 0.108
    def shape(way):
        cut = np.minimum(np.abs(way[..., 0]), np.abs(way[..., 1]))
        flat = 1 / np.sqrt(way[..., 0] ** 2 / 0.066 ** 2 + way[..., 1] ** 2 / 0.058 ** 2 + way[..., 2] ** 2 / 0.040 ** 2)
        return flat * (1 + 0.03 * noise(way * 3, 8) - 0.045 * np.exp(-(cut / 0.045) ** 2) * (np.abs(way[..., 2]) > 0.35))
    spots = [(UP * 0.052 + FACE * 0.012, 0.030), (UP * 0.036 + OUT * 0.042 + FACE * 0.006, 0.029), (UP * 0.030 - OUT * 0.044 + FACE * 0.010, 0.030)]
    bites = [ball_ for k, (at, size) in enumerate(spots[:stage]) for ball_ in bite(at, size, at, k + 11)]
    return star(centre, shape, bites, "crust", "crumb") + knife(0.100)


def fish(stage):
    centre = UP * 0.150
    def shape(way):
        wide = 0.030 * (1 - 0.35 * np.maximum(-way[..., 1], 0))
        return 1 / np.sqrt((way[..., 0] / 0.0165) ** 2 + (way[..., 1] / 0.088) ** 2 + (way[..., 2] / wide) ** 2)
    spots = [(UP * 0.080 + FACE * 0.012, 0.026), (UP * 0.058 + FACE * 0.024, 0.022), (UP * 0.052 - FACE * 0.018, 0.024)]
    bites = [ball_ for k, (at, size) in enumerate(spots[:stage]) for ball_ in bite(at, size, at, k + 21)]
    pieces = star(centre, shape, bites, "scales", "flesh", 130, 90)
    for low, high, wide, lean in ((0.056, 0.084, 0.030, 0.0), (0.140, 0.172, 0.016, 0.028)):
        for s in (-1, 1):
            t = np.linspace(0, 1, 9)[:, None]
            fin = np.concatenate([np.stack([np.full(9, x), low + (high - low) * t[:, 0], s * (lean * (1 - 0.3 * t[:, 0]) + wide * np.sin(np.pi * (0.25 + 0.6 * (1 - t[:, 0]))) * k)], 1) for k, x in ((0, 0.0012), (1, 0.0003), (1, -0.0003), (0, -0.0012))]) if lean == 0.0 else None
            if fin is not None:
                pieces.append(drawn(fin, 9, fin[:, [2, 1]], np.full(len(fin), 1.0), "scales", np.array([0, (low + high) / 2, s * 0.012])))
    stick = np.linspace(-0.070, 0.090, 26)
    return pieces + [rod([(0, y, 0) for y in stick], np.interp(stick, [-0.07, -0.062, 0.058, 0.09], [0.0155, GRIP, GRIP, 0.006]), "wood", 18), ball(np.array([0.0105, 0.196, 0.012]), 0.0042, "amber", 9), ball(np.array([-0.0105, 0.196, 0.012]), 0.0042, "amber", 9)]


HORN = curve([(0.034, -0.140, 0.010), (0.014, -0.095, 0.004), (0.002, -0.045, 0.0), (0, 0.0, 0.0), (0.004, 0.045, 0.002), (0.020, 0.095, 0.004), (0.054, 0.142, 0.004), (0.102, 0.172, 0.002)], 80)


def horn():
    along = np.linspace(0, 1, 80)
    size = np.interp(along, [0, 0.12, 0.32, 0.62, 0.8, 1], [0.0045, 0.0085, GRIP - 0.0015, GRIP + 0.0005, 0.027, 0.045])
    way = unit(HORN[-1] - HORN[-2])
    turn = R.align_vectors([way], [UP])[0]
    put = lambda piece: (setattr(piece, "points", turn.apply(piece.points) + HORN[-1]), piece)[1]
    pieces = [rod(HORN, size, "horn", 40, closed=(True, False))]
    inner = [(0.0465, -0.012), (0.0475, 0.0), (0.0462, 0.0036), (0.0438, 0.0040), (0.0422, 0.0020), (0.0415, -0.006), (0.034, -0.030)]
    pieces.append(put(facing(turned(inner[:4], np.zeros(3), "metal"), lambda p: p * [1, 0, 1] + UP * 0.01)))
    pieces.append(put(facing(turned(inner[3:], np.zeros(3), "metal"), lambda p: UP * 0.02 - p * [1, 0, 1])))
    for k in (4, 62):
        pieces.append(tl.outward(tl.tube(HORN[k - 2:k + 3], size[k - 2:k + 3] + [0.0002, 0.0018, 0.0022, 0.0018, 0.0002], 40, NOBODY, KINDS["metal"]), HORN[k]))
    return pieces + [ball(HORN[0], 0.0085, "metal", 12)]


def foam(centre, radius, seed, drips):
    """The head of the ale: a lumpy dome and what has run over."""
    around, out = np.linspace(0, 2 * np.pi, 121), np.linspace(0, 1, 30)
    flat = np.stack([np.outer(out, np.cos(around)), np.zeros((30, 121)), np.outer(out, np.sin(around))], -1)
    lumps = noise(flat * 5.5, seed) + 0.5 * noise(flat * 14, seed + 1)
    high = 0.021 * (1 - out[:, None] ** 4) + 0.0050 * lumps * (1 - out[:, None] ** 6) - 0.004 * out[:, None] ** 8
    points = flat * radius + high[..., None] * UP
    pieces = [facing(Piece(points.reshape(-1, 3) + centre, tl.grid_tris(30, 121), points.reshape(-1, 3)[:, [0, 2]], np.tile(NOBODY, (30 * 121, 1)), np.full(30 * 121, 1.0), KINDS["foam"]), lambda p: np.broadcast_to(UP, p.shape))]
    for angle, length, size, wall in drips:
        way = np.array([np.cos(angle), 0, np.sin(angle)])
        path = curve([centre + way * (radius - 0.012) + UP * 0.004, centre + way * (radius + 0.001) + UP * 0.0085, centre + way * (radius + 0.0085) + UP * 0.003, centre + way * (radius + 0.0095) - UP * length * 0.5, centre + way * (radius + 0.0095 + wall) - UP * length], 26)
        pieces.append(rod(path, size * np.interp(np.linspace(0, 1, 26), [0, 0.4, 0.8, 1], [1.2, 1.0, 0.75, 1.0]), "foam", 14, up=np.cross(way, UP)))
    return pieces


def felt(points, count=64):
    """A few points spread over the piece, enough to notice that it touches something."""
    points = points[np.linalg.norm(points[:, [0, 2]], axis=1) + np.maximum(points[:, 1] - 0.05, 0) > 0.022]
    chosen = [int(points[:, 1].argmax())]
    far = np.linalg.norm(points - points[chosen[0]], axis=1)
    while len(chosen) < count:
        chosen.append(int(far.argmax()))
        far = np.minimum(far, np.linalg.norm(points - points[chosen[-1]], axis=1))
    return points[chosen]


MOUTHS = {"tankard": OUT * (WALL + WIDE) + UP * (TOP + 0.002) + FACE * (SLIM - 0.003), "horn": HORN[-1] + FACE * 0.045 + UP * 0.003, "leg": UP * 0.194 + FACE * 0.045, "apple": UP * 0.118 + FACE * 0.041, "loaf": UP * 0.160 + FACE * 0.010, "fish": UP * 0.226 + FACE * 0.010}


def main(out):
    foamy = OUT * (WALL + WIDE) + UP * (TOP - 0.001)
    shelf = {"tankard": (tankard(), "tankard"), "foam": (foam(foamy, SLIM - 0.0068, 2, [(0.9, 0.040, 0.0085, 0.003), (1.35, 0.022, 0.0075, 0.002), (2.6, 0.030, 0.0080, 0.002), (4.1, 0.050, 0.0085, 0.004), (4.5, 0.024, 0.0070, 0.002), (5.4, 0.032, 0.0080, 0.003)]), "tankard"), "horn": (horn(), "horn")}
    for name, make in (("leg", leg), ("apple", apple), ("loaf", loaf), ("fish", fish)):
        for stage in range(4):
            shelf[f"{name}{stage}"] = (make(stage), name)
    grasp = json.loads((WORK / "grasp.json").read_text())
    upright = lambda v: [v[0], v[2], -v[1]]
    data, arrays, pieces = b"", {}, {}
    columns = {name: [] for name in ("position", "normal", "uv", "edge", "material", "index")}
    base = first = 0
    for name, (parts, slot) in shelf.items():
        p, t, uv, _, e, m = tl.merge(parts)
        n = np.concatenate([tl.weld_normals(q.points, q.tris) for q in parts])
        for key, value in zip(columns, (p, n, uv, e, m, t + base)):
            columns[key].append(value)
        pieces[name] = {"first": first, "count": 3 * len(t), "feel": felt(p).round(4).tolist(), "mouth": np.round(MOUTHS[slot], 4).tolist()}
        base, first = base + len(p), first + 3 * len(t)
        print(f"{name:9s} {len(t):6d} triangles, {np.round(np.ptp(p, 0) * 1000).astype(int)} mm")
    for name, parts in columns.items():
        value = np.concatenate(parts).astype(np.uint32 if name == "index" else np.float32)
        arrays[name] = [len(data), value.nbytes]
        data += value.tobytes()
    out = Path(out)
    (out / "loot.bin").write_bytes(data)
    grip = {"centre": upright(grasp["centre"]), "axis": upright(grasp["axis"]), "turns": {name[:-2]: upright(turn) for name, turn in grasp["world"].items()}}
    (out / "loot.json").write_text(json.dumps({"arrays": arrays, "pieces": pieces, "grip": grip}))


if __name__ == "__main__":
    main(sys.argv[1])
