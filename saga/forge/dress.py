import json
import os
import sys
import time

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from saga.forge import face
from saga.forge.figure import OFFSET, STATURE
from saga.forge import strands as st
from saga.forge import tailor as tl
from saga.forge.tailor import Piece, smooth, unit
from saga.forge import tongue as tg


HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK, OUT = os.path.join(HERE, "work"), os.path.join(HERE, "assets")
MATERIALS = ["wool", "leather", "darkleather", "metal", "linen", "knit", "boot", "steel", "wood", "amber", "shorts", "hide"]
MAT = {name: i for i, name in enumerate(MATERIALS)}
HAIR_POINTS, FUR_POINTS = 24, 8
clock = time.time()


def log(*items):
    print(f"{time.time() - clock:5.1f}s", *items, flush=True)


raw = np.load(os.path.join(WORK, "figure.npz"))
rig = json.load(open(os.path.join(WORK, "rig.json")))
points, weights, tris = raw["points"].astype(float), raw["weights"].astype(float), raw["tris"]
vertex_names = list(raw["names"])
bones = rig["bones"]
bone_index = {b["name"]: i for i, b in enumerate(bones)}
aligned = np.zeros((len(points), len(bones)))
for j, name in enumerate(vertex_names):
    if name in bone_index:
        aligned[:, bone_index[name]] = weights[:, j]
weights = aligned / np.maximum(aligned.sum(1, keepdims=True), 1e-9)
volume = tl.Volume(raw["field"], raw["field_origin"], float(raw["field_voxel"]))
figure = {"points": points, "weights": weights, "tris": tris, "volume": volume, "tree": tl.tree(points)}
head = {b["name"]: np.array(b["matrix"])[:3, 3] for b in bones}
tail = {b["name"]: head[b["name"]] + np.array(b["matrix"])[:3, 1] * b["length"] for b in bones}
eyes = raw["eyes"]
E = eyes[:, :3].mean(0)
x, y, z = points.T


def share(*prefixes):
    return weights[:, [i for i, b in enumerate(bones) if b["name"].startswith(prefixes)]].sum(1)


def one(bone):
    w = np.zeros(len(bones))
    w[bone_index[bone]] = 1
    return w


def limb(name, side):
    a, b = head[f"{name}_{side}"], tail[f"{name}_{side}"]
    d = b - a
    return (points - a) @ d / (d @ d)


sided = {"l": x > 0, "r": x < 0}
arm = share("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky", "arm_jiggle")
fingers = share("thumb", "index", "middle", "ring", "pinky")
far = lambda condition, value: np.where(condition, value, -0.05)
torso_axis = (np.array([0, -0.03, 0.8]), np.array([0, -0.03, 1.5]))
garments = []
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(5) as pool:
    list(pool.map(lambda job: volume.blurred(*job), [(1.0,), (2,), (3,), (4.0,), (5,), (8.0,), (3.0, -0.0075), (1.2,), (1.0, -0.006)]))
log("fields")

front = smooth(0.01, -0.06, y)
CENTRE = np.array([0.0, -0.03, 0.0])
turned = np.abs(np.arctan2(x, -(y - CENTRE[1])))
shoulder_t = np.where(x > 0, limb("upperarm", "l"), limb("upperarm", "r"))

neckline = 1.464 - front * np.clip(0.118 - 1.15 * np.abs(x), 0, 1)
sleeve = np.where((arm > 0.02) | (np.abs(x) > 0.15), (0.16 - shoulder_t) * 0.257, 0.06)
sleeve += (np.maximum(sleeve, 0.05) - sleeve) * smooth(0.55, 0.35, arm)
corset_top = 1.352 - 0.030 * np.exp(-(x / 0.040) ** 2) * front - 0.050 * np.exp(-((turned - 1.55) / 0.42) ** 2) + 0.020 * smooth(2.2, 2.9, turned)
shirt = np.minimum.reduce([z - corset_top + 0.035 + 0.055 * np.exp(-((turned - 1.55) / 0.5) ** 2), neckline - z, sleeve])
garments.append(tl.shell(figure, shirt, 0.0030, MAT["linen"], torso_axis, relax=12, clearance=0.0022, radius=0.14))

legs = np.minimum.reduce([z - 0.33, 1.09 - z])
garments.append(tl.shell(figure, far(arm < 0.1, legs), 0.0030, MAT["shorts"], torso_axis, relax=16, clearance=0.0022, radius=0.10))

corset_low = 1.062 - 0.034 * np.exp(-(x / 0.055) ** 2) * front + 0.012 * np.exp(-((turned - 1.5) / 0.6) ** 2)
corset = far(arm < 0.12, np.minimum(corset_top - z, z - corset_low))
trunk = points[(arm < 0.12) & (z > 1.0) & (z < 1.42)]


def taut(levels, clear):
    from scipy.spatial import ConvexHull
    spokes = np.linspace(-np.pi, np.pi, 241)
    aim = np.stack([np.sin(spokes), -np.cos(spokes)], 1)
    rows = []
    for level in levels:
        ring = trunk[np.abs(trunk[:, 2] - level) < 0.006][:, :2] - CENTRE[:2]
        planes = ConvexHull(ring).equations
        rows.append(np.min(-planes[:, 2] / np.maximum(aim @ planes[:, :2].T, 1e-6), 1) + clear)
    return spokes, gaussian_filter1d(np.array(rows), 3.0, axis=0)


hull_levels = np.arange(1.02, 1.40, 0.005)
hull_spokes, hull_reach = taut(hull_levels, 0.0)
from scipy.interpolate import RegularGridInterpolator
hull = RegularGridInterpolator((hull_levels, hull_spokes), hull_reach, bounds_error=False, fill_value=None)


def drawn(p, lift):
    flat = p[:, :2] - CENTRE[:2]
    reach_ = np.linalg.norm(flat, axis=1)
    goal = hull(np.stack([np.clip(p[:, 2], 1.02, 1.395), np.arctan2(flat[:, 0], -flat[:, 1])], 1)) + lift
    share_ = smooth(1.40, 1.33, p[:, 2]) * smooth(-0.02, 0.02, -(p[:, 1] - 0.02)) * 0.86
    short = np.maximum(goal - reach_, 0) * share_
    return p + np.column_stack([flat / reach_[:, None] * short[:, None], 0 * short])


def fitted(signed, lift, material, relax, clearance, rim):
    piece = tl.shell(figure, signed, lift, material, torso_axis, relax=relax, clearance=clearance, rim=rim, radius=0.13)
    piece.points = drawn(piece.points, lift)
    return piece


garments.append(fitted(corset, 0.0085, MAT["leather"], 60, 0.0062, 0.0050))
for lift, low, high in ((0.0115, 1.205, 1.232), (0.0115, 1.120, 1.147)):
    hoop = far(arm < 0.12, np.minimum(high - 0.010 * np.cos(turned) - z, z - low + 0.010 * np.cos(turned)))
    garments.append(fitted(hoop, lift, MAT["darkleather"], 30, 0.0095, 0.0030))
strap_at = 0.098 + 0.10 * np.clip(1.42 - z, 0, 0.1) * 0
strap = far((arm < 0.55) & (z > 1.30) & (z < 1.52), np.minimum(0.0150 - np.abs(np.abs(x) - strap_at), z - np.where(y < -0.02, 1.322, 1.345)))
garments.append(tl.shell(figure, strap, 0.0075, MAT["darkleather"], torso_axis, relax=8, clearance=0.0055, rim=0.0035, radius=0.13))


def band(level, height, lift, material, slope=0.0, tilt=0.0, segments=140, base=None, thick=0.0035):
    angles = np.linspace(-np.pi, np.pi, segments + 1)
    rows = np.array([-0.5, -0.5, -0.44, 0.0, 0.44, 0.5, 0.5])
    lifts = np.array([-thick, -0.0008, 0.0, 0.0004, 0.0, -0.0008, -thick])
    source = base or volume.blurred(2)
    directions = np.stack([np.sin(angles), -np.cos(angles), np.zeros_like(angles)], 1)
    grid = []
    for r, h in zip(rows, lifts):
        origins = CENTRE + [0, 0, level] + np.stack([0 * angles, 0 * angles, r * height + slope * np.cos(angles) + tilt * np.sin(angles)], 1)
        grid.append(source.ray(origins, directions, lift + h, 0.32, steps=400))
    points_ = np.concatenate(grid)
    girth = np.linalg.norm(np.diff(grid[3], axis=0), axis=1).sum()
    uv = np.stack([np.tile(angles / (2 * np.pi) * girth, len(rows)), np.repeat(rows * height, len(angles))], 1)
    piece = Piece(points_, tl.grid_tris(len(rows), len(angles)), uv, tl.nearest_weights(figure, points_), np.repeat((0.5 - np.abs(rows)) * height, len(angles)), material)
    return tl.outward(piece, points_.mean(0))


belt_level = 1.052
garments.append(band(belt_level, 0.046, 0.0165, MAT["darkleather"], slope=-0.010))
garments.append(band(belt_level - 0.040, 0.026, 0.0205, MAT["leather"], slope=-0.012, tilt=-0.026))


def on_torso(angle, height, lift):
    d = np.array([[np.sin(angle), -np.cos(angle), 0.0]])
    return volume.blurred(2).ray(CENTRE + np.array([[0, 0, height]]), d, lift, 0.32, steps=400)[0], d[0]


def dome(angle, height, lift, radius, stretch=(1, 1), depth=0.010, material="metal"):
    p, d = on_torso(angle, height, lift)
    n = unit(volume.blurred(5).normal(p[None])[0])
    profile = [(0.0, depth), (radius * 0.18, depth * 0.98), (radius * 0.30, depth * 0.72), (radius * 0.42, depth * 0.92), (radius * 0.62, depth * 0.80),
               (radius * 0.70, depth * 0.45), (radius * 0.80, depth * 0.55), (radius * 0.95, depth * 0.40), (radius, depth * 0.1), (radius * 0.98, -0.004)]
    return tl.outward(tl.lathe(profile, p, n, tl.nearest_weights(figure, p[None])[0], MAT[material], stretch=stretch), p - n * 0.05)


garments.append(dome(0.0, belt_level - 0.010, 0.0175, 0.029, stretch=(1.15, 0.98), depth=0.010))
for angle in np.linspace(0.34, 2.9, 10):
    for s in (1, -1):
        garments.append(dome(s * angle, belt_level - 0.010 * np.cos(angle), 0.0168, 0.0055, depth=0.0035))
for angle in np.linspace(-0.5, 0.5, 6):
    garments.append(dome(angle, belt_level - 0.040 - 0.012 * np.cos(angle) - 0.026 * np.sin(angle), 0.0208, 0.0048, depth=0.0030))
for level in (1.2085, 1.1235):
    spot = drawn(np.array([[0.0, -0.12, level]]), 0.0125)[0]
    garments.append(tl.outward(tl.lathe([(0, 0.0045), (0.004, 0.0042), (0.0065, 0.0026), (0.0085, 0.0036), (0.0105, 0.0024), (0.0115, 0.0), (0.011, -0.004)], spot, [0, -1.0, 0], tl.nearest_weights(figure, spot[None])[0], MAT["metal"]), spot + [0, 0.05, 0]))


def box(centre, along, out, size, weight, material, bulge=1.0, flap=False):
    along = unit(along)
    out = unit(out - along * (out @ along))
    side = np.cross(along, out)
    u = np.linspace(0, 2 * np.pi, 37)
    power = lambda v: np.sign(v) * np.abs(v) ** 0.45
    rows = []
    for t in np.linspace(0, np.pi, 15):
        r = np.sin(t) ** 0.40
        rows.append(centre + along * (-np.cos(t)) * size[1] + r * (power(np.cos(u))[:, None] * side * size[0] + power(np.sin(u))[:, None] * out * size[2] * bulge))
    rows = np.array(rows)
    uv = np.stack([np.tile(u / (2 * np.pi) * 4 * size[0], 15), np.repeat(np.linspace(-1, 1, 15) * size[1], 37)], 1)
    return tl.outward(Piece(rows.reshape(-1, 3), tl.grid_tris(15, 37), uv, np.tile(weight, (15 * 37, 1)), np.full(15 * 37, 0.004 if flap else 0.02), MAT[material]), centre)


pelvis = one("pelvis")
p, d = on_torso(2.42, belt_level - 0.055, 0.038)
garments.append(box(p, [0, 0, 1], d, (0.034, 0.036, 0.017), pelvis, "leather"))
garments.append(box(p + d * 0.006 + [0, 0, 0.014], [0, 0, 1], d, (0.036, 0.024, 0.016), pelvis, "darkleather", flap=True))
garments.append(tl.outward(tl.lathe([(0, 0.004), (0.004, 0.0036), (0.0055, 0.001), (0.0056, -0.003)], p + d * 0.0225 + [0, 0, 0.000], d, pelvis, MAT["metal"]), p))
p, d = on_torso(-2.35, belt_level - 0.045, 0.034)
garments.append(box(p, [0, 0, 1], d, (0.026, 0.030, 0.015), pelvis, "darkleather"))
sheath_a, da = on_torso(2.62, belt_level - 0.020, 0.036)
sheath_b, db = on_torso(-2.72, belt_level - 0.056, 0.036)
axis_ = unit(sheath_b - sheath_a)
middle = (sheath_a + sheath_b) / 2
middle[1] = max(sheath_a[1], sheath_b[1]) + 0.010
length = np.linspace(-0.115, 0.115, 24)
garments.append(tl.outward(tl.tube(middle + axis_ * length[:, None], np.interp(length, [-0.115, -0.105, 0.09, 0.115], [0.002, 0.012, 0.0185, 0.0185]), 18, pelvis, MAT["leather"], squash=0.42, up=[0, 1, 0]), middle))
haft = np.linspace(0.108, 0.205, 14)
garments.append(tl.outward(tl.tube(middle + axis_ * haft[:, None], np.interp(haft, [0.108, 0.115, 0.16, 0.195, 0.205], [0.015, 0.0105, 0.0115, 0.0130, 0.004]), 16, pelvis, MAT["wood"], squash=0.75, up=[0, 1, 0]), middle + axis_ * 0.15))
for at in (-0.112, -0.03, 0.085, 0.108):
    ring = np.linspace(at - 0.006, at + 0.006, 5)
    garments.append(tl.outward(tl.tube(middle + axis_ * ring[:, None], np.interp(at, [-0.115, 0.09], [0.0125, 0.0200]) + np.array([0, 0.0012, 0.0012, 0.0012, 0]), 18, pelvis, MAT["metal"], squash=0.46, up=[0, 1, 0]), middle + axis_ * at))

for side in "lr":
    t = limb("lowerarm", side)
    a, b = head[f"lowerarm_{side}"], tail[f"lowerarm_{side}"]
    length = np.linalg.norm(b - a)
    signed = far(sided[side] & (arm > 0.5) & (fingers < 0.05), np.minimum(t - 0.14 - 0.10 * np.clip((y - a[1]) / 0.04, -1, 1) * 0, 0.95 - t) * length)
    garments.append(tl.shell(figure, signed, 0.0045, MAT["leather"], (a, b), relax=18, clearance=0.0032, rim=0.0032, radius=0.036))
    for at in (0.26, 0.55, 0.84):
        signed = far(sided[side] & (arm > 0.5) & (fingers < 0.05), 0.0070 - np.abs(t - at) * length)
        garments.append(tl.shell(figure, signed, 0.0070, MAT["darkleather"], (a, b), relax=4, clearance=0.0060, rim=0.0022, radius=0.036))
    t = limb("upperarm", side)
    a, b = head[f"upperarm_{side}"], tail[f"upperarm_{side}"]
    if side == "l":
        for at in (0.50, 0.565):
            signed = far(sided[side] & (arm > 0.5), 0.0058 - np.abs(t - at) * np.linalg.norm(b - a))
            garments.append(tl.shell(figure, signed, 0.0040, MAT["metal"], (a, b), relax=8, clearance=0.0036, rim=0.0026, radius=0.045))
    a, b = head[f"thigh_{side}"], tail[f"thigh_{side}"]
    kneecap = np.array([b[0] + (0.002 if side == "l" else -0.002), -0.05, 0.505])
    guard = far(sided[side] & (y < b[1] - 0.012), 0.062 - np.hypot((x - kneecap[0]) * 1.25, (z - kneecap[2]) * np.where(z > kneecap[2], 0.72, 1.0)))
    garments.append(tl.shell(figure, guard, 0.0075, MAT["darkleather"], (a, b), relax=40, clearance=0.0060, rim=0.0042, radius=0.06))
strap = far(sided["l"] & (arm < 0.1), 0.0110 - np.abs(z - 0.735 - 0.10 * (np.abs(x) - 0.10)))
garments.append(tl.shell(figure, strap, 0.0065, MAT["darkleather"], (head["thigh_l"], tail["thigh_l"]), relax=14, clearance=0.0056, rim=0.0030, radius=0.085))
strap = far(sided["l"] & (arm < 0.1), 0.0085 - np.abs(z - 0.690 - 0.06 * (np.abs(x) - 0.10)))
garments.append(tl.shell(figure, strap, 0.0065, MAT["leather"], (head["thigh_l"], tail["thigh_l"]), relax=14, clearance=0.0056, rim=0.0030, radius=0.085))
log("fitted garments", len(garments))

grown = volume.blurred(3.0, -0.0075)
SEGMENTS = 56


def boot(side):
    s = 1 if side == "l" else -1
    knee, ankle = head[f"calf_{side}"], head[f"foot_{side}"]
    toe = head[f"ball_{side}"]
    path, normal = [], []
    for level in np.linspace(0.425, 0.145, 22):
        t = (knee[2] - level) / (knee[2] - ankle[2])
        centre = knee + (ankle - knee) * t
        middle = points[(np.abs(z - level) < 0.012) & sided[side] & (arm < 0.1)].mean(0)
        path.append([middle[0], middle[1], level]), normal.append([0, 0, -1])
    pivot = np.array([ankle[0] + s * 0.012, ankle[1] - 0.060, 0.112])
    for a in np.linspace(8, 84, 16):
        r = np.radians(a)
        direction = np.array([0, np.cos(r), -np.sin(r)])
        depth = np.interp(a, [0, 40, 84], [0.066, 0.070, 0.058])
        path.append(pivot + direction * depth), normal.append([0, -np.sin(r), -np.cos(r)])
    for forward in np.linspace(0.012, 0.132, 15):
        path.append([pivot[0] + (toe[0] - ankle[0]) * (0.35 + 0.65 * forward / 0.142) - s * 0.012 * (1 - 0), pivot[1] - forward, np.interp(forward, [0, 0.14], [0.052, 0.030])]), normal.append([0, -1, 0])
    path, normal = np.array(path), np.array(normal, float)
    angles = np.linspace(0, 2 * np.pi, SEGMENTS + 1)
    rows = []
    for index_, (p, n) in enumerate(zip(path, normal)):
        lateral = np.array([1.0, 0, 0])
        up = np.cross(n, lateral)
        directions = np.cos(angles)[:, None] * lateral + np.sin(angles)[:, None] * up
        rows.append(grown.ray(np.tile(p, (len(angles), 1)), directions, 0.0065 * smooth(26, 12, index_), 0.125))
    rows = np.array(rows)
    for _ in range(3):
        rows[1:-1] = 0.25 * rows[:-2] + 0.5 * rows[1:-1] + 0.25 * rows[2:]
        rolled = 0.5 * rows + 0.25 * np.roll(rows[:, :-1], 1, 1)[:, list(range(SEGMENTS)) + [0]] + 0.25 * np.roll(rows[:, :-1], -1, 1)[:, list(range(SEGMENTS)) + [0]]
        rows = rolled
    level = rows[..., 2]
    slouch = 0.0022 * np.sin(level * 210 + 1.7 * np.sin(np.arange(SEGMENTS + 1) / SEGMENTS * 2 * np.pi)[None] * 1.4) * smooth(0.10, 0.15, level) * smooth(0.34, 0.24, level)
    outward_ = unit(rows - rows.mean(1, keepdims=True))
    rows = rows + outward_ * slouch[..., None]
    rows[..., 2] = np.where(rows[..., 2] < 0.004, -0.010, rows[..., 2])
    nose = np.array([*rows[-1].mean(0)[:2], 0.022])
    cap = np.stack([nose + (rows[-1] - nose) * np.cos(k * np.pi / 2) + [0, -0.017 * np.sin(k * np.pi / 2), 0] for k in (0.3, 0.55, 0.78, 1.0)])
    lip = np.stack([rows[0] - outward_[0] * 0.006, rows[0] - outward_[0] * 0.009 - [0, 0, 0.02]])[::-1]
    rows = np.concatenate([lip, rows, cap])
    flat = rows.reshape(-1, 3)
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rows, axis=0), axis=2).mean(1))])
    girth = np.linalg.norm(np.diff(rows, axis=1), axis=2).sum(1).mean()
    uv = np.stack([np.tile(angles / (2 * np.pi) * girth, len(rows)), np.repeat(length, len(angles))], 1)
    piece = Piece(flat, tl.grid_tris(len(rows), len(angles)), uv, tl.nearest_weights(figure, flat), np.repeat(length, len(angles)), MAT["boot"])
    straps = []
    for start, end, turns, phase in ((4, 22, 0.75, 0.3), (4, 22, -0.75, 0.3), (19, 25, 0.5, 1.1), (19, 25, -0.5, 1.1)):
        t = np.linspace(0, 1, 60)
        row, angle = start + (end - start) * t, ((phase + turns * t) % 1.0) * SEGMENTS
        i, j = np.minimum(row.astype(int), len(rows) - 2), angle.astype(int) % SEGMENTS
        f, g = (row - i)[:, None], (angle - np.floor(angle))[:, None]
        line = (rows[i + 2, j] * (1 - f) * (1 - g) + rows[np.minimum(i + 3, len(rows) - 1), j] * f * (1 - g) + rows[i + 2, j + 1] * (1 - f) * g + rows[np.minimum(i + 3, len(rows) - 1), j + 1] * f * g)
        n = unit(line - path[np.minimum(i, len(path) - 1)])
        tangent = unit(np.gradient(line, axis=0))
        across = unit(np.cross(n, tangent))
        profile = [(-0.0075, -0.001), (-0.007, 0.0035), (0.0, 0.0045), (0.007, 0.0035), (0.0075, -0.001)]
        ribbon = np.stack([line + across * a + n * (h + 0.0005) for a, h in profile], 1).reshape(-1, 3)
        run = np.repeat(np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]), 5)
        strip = Piece(ribbon, tl.grid_tris(60, 5), np.stack([run, np.tile([a for a, _ in profile], 60)], 1), tl.nearest_weights(figure, ribbon), np.tile([0, 0.001, 0.0075, 0.001, 0], 60), MAT["leather"])
        face = np.cross(ribbon[strip.tris[:, 1]] - ribbon[strip.tris[:, 0]], ribbon[strip.tris[:, 2]] - ribbon[strip.tris[:, 0]])
        if (face * np.repeat(n, 5, 0)[strip.tris[:, 0]]).sum() < 0:
            strip.tris = strip.tris[:, ::-1]
        straps.append(strip)
    return tl.outward(piece, flat.mean(0)), straps, rows


boots = {side: boot(side) for side in "lr"}
for side in "lr":
    garments.append(boots[side][0])
    garments += boots[side][1]
log("boots")

shoulder = volume.blurred(4.0)
right = smooth(0.02, -0.03, x)
yoke_low = np.where(y < -0.03, 1.440 - 0.075 * right * smooth(-0.05, -0.10, x), 1.405 - 0.030 * right)
reach_out = np.where(x > 0, -0.05, (0.46 - limb("upperarm", "r")) * 0.257)
inner = np.where(y < -0.03, np.where(x > 0, np.minimum(np.abs(x) - 0.066, 0.118 - np.abs(x)), np.abs(x) - 0.070 - 0.25 * np.maximum(1.47 - z, 0)) + 0.006 * np.sin(z * 90), 0.05)
yoke = np.minimum.reduce([np.where((arm > 0.3) & (x < 0), 0.05, z - yoke_low), 1.482 - 0.020 * front - z, np.where((arm > 0.02) | (np.abs(x) > 0.13), reach_out, 0.06), inner])
hide = tl.shell(figure, yoke, 0.0115, MAT["hide"], torso_axis, relax=30, clearance=0.0095, rim=0.005, radius=0.16)
garments.append(hide)
for at in ((0.092, 1.455), (-0.092, 1.440)):
    p = volume.blurred(2).ray(np.array([[at[0], -0.02, at[1]]]), np.array([[0, -1.0, 0]]), 0.022, 0.2, steps=400)[0]
    n = unit(volume.blurred(5).normal(p[None])[0])
    profile = [(0.0, 0.010), (0.005, 0.0098), (0.009, 0.0070), (0.013, 0.0088), (0.0170, 0.0070), (0.019, 0.0040), (0.0215, 0.0048), (0.024, 0.0030), (0.025, 0.0), (0.024, -0.005)]
    garments.append(tl.outward(tl.lathe(profile, p, n, tl.nearest_weights(figure, p[None])[0], MAT["metal"]), p - n * 0.05))

grasp = json.load(open(os.path.join(WORK, "grasp.json")))
grip, grip_axis, finger = (np.array(grasp[k]) for k in ("centre", "axis", "reach"))
finger = unit(finger - grip_axis * (finger @ grip_axis))
held = one("hand_r")
steps = np.linspace(-0.26, 0.42, 30)
shaft = grip + grip_axis * steps[:, None] + finger * (0.012 * np.sin((steps + 0.26) / 0.68 * np.pi * 1.6) * smooth(0.05, 0.16, np.abs(steps)))[:, None]
axe = [tl.outward(tl.tube(shaft, np.interp(steps, [-0.26, -0.24, -0.22, 0.3, 0.42], np.array([0.95, 1.12, 0.92, 0.92, 1.0]) * (grasp["radius"] - 0.0015)), 16, held, MAT["wood"], squash=1.0, up=finger), shaft.mean(0))]
for lo, hi in ((-0.07, 0.07),):
    turns = np.linspace(0, 1, 600)
    angle = turns * 2 * np.pi * 30
    core = grip + grip_axis * (lo + (hi - lo) * turns)[:, None]
    side_axis = np.cross(grip_axis, finger)
    axe.append(tl.tube(core + (grasp["radius"] - 0.0021) * (np.cos(angle)[:, None] * finger + np.sin(angle)[:, None] * side_axis), 0.0021, 6, held, MAT["leather"], up=grip_axis))
for tip, way in ((0, -1), (-1, 1)):
    axe.append(tl.outward(tl.lathe([(grasp["radius"] * r, h) for r, h in ((0.93, 0.0), (0.86, 0.0035), (0.55, 0.0065), (0.0, 0.0075))], shaft[tip], unit(shaft[tip] - shaft[tip - way]), held, MAT["wood"]), shaft[tip]))
blade_base = shaft[-3]
side_axis = np.cross(grip_axis, finger)
across = np.linspace(0, 1, 26)
upper = np.interp(across, [0, 0.12, 0.35, 0.6, 0.85, 1.0], [0.028, 0.026, 0.026, 0.038, 0.062, 0.086])
lower = -np.interp(across, [0, 0.12, 0.3, 0.55, 0.8, 1.0], [0.030, 0.027, 0.030, 0.062, 0.100, 0.128])
reach = -0.018 + across * 0.150
thick = np.interp(across, [0, 0.16, 0.3, 0.85, 1.0], [0.0165, 0.0165, 0.0070, 0.0034, 0.0002])
rows_, levels = [], np.linspace(-1, 1, 13)
for i in range(len(across)):
    curve = np.interp(np.abs(levels), [0, 1], [0.0, -0.030 * across[i] ** 3])
    height = np.where(levels > 0, levels * upper[i], -levels * lower[i])
    bevel = thick[i] * (1 - 0.65 * np.abs(levels) ** 6)
    ring = [blade_base + grip_axis * h + finger * (reach[i] + c) + side_axis * t for h, c, t in zip(height, curve, bevel)]
    ring += [blade_base + grip_axis * h + finger * (reach[i] + c) - side_axis * t for h, c, t in zip(height[::-1], curve[::-1], bevel[::-1])]
    rows_.append(ring + ring[:1])
rows_ = np.array(rows_)
columns = rows_.shape[1]
uv = np.stack([np.repeat(reach, columns), ((rows_ - blade_base) @ grip_axis).ravel()], 1)
edge = np.repeat(0.132 - reach, columns)
axe.append(tl.outward(Piece(rows_.reshape(-1, 3), tl.grid_tris(len(across), columns), uv, np.tile(held, (rows_.shape[0] * columns, 1)), edge, MAT["steel"]), blade_base + finger * 0.05))
back = [rows_[0] * (1 - k) + (rows_[0].mean(0) - finger * 0.012 * k) * k for k in (0, 0.5, 1)]
axe.append(tl.outward(Piece(np.array(back).reshape(-1, 3), tl.grid_tris(3, columns), np.zeros((3 * columns, 2)), np.tile(held, (3 * columns, 1)), np.full(3 * columns, 0.2), MAT["steel"]), blade_base + finger * 0.05))
log("axe")

rng = np.random.default_rng(7)
scalp_level = lambda p: (p - E) * 1000
q = scalp_level(points)
bald = share("head") * (z > E[2] - 0.12)
line = np.interp(np.abs(q[:, 0]), [0, 12, 26, 42, 54, 63, 70, 76], [60, 61, 60, 54, 41, 19, -5, -28])
ear_front = 60.0
behind = smooth(ear_front + 24, ear_front + 34, q[:, 1]) * smooth(-84, -66, q[:, 2] + 0.18 * (q[:, 1] - 130))
above = smooth(0, 5, q[:, 2] - line) * (q[:, 1] < ear_front + 26) * smooth(8, 14, q[:, 2] + 0.0 * q[:, 1] + np.where(q[:, 1] > 30, -12, 0) + 14)
ear = np.zeros(len(points))
scalp = np.clip(np.maximum(above, behind), 0, 1) * (bald > 0.5)
normal = tl.normals(points, tris)
upright = volume.blurred(4.0)
ear_zone = (np.abs(q[:, 0]) > 62) & (q[:, 1] > 48) & (q[:, 1] < 102) & (q[:, 2] < 4) & (q[:, 2] > -58)
scalp = np.where(ear_zone | face.likeness()["ears"], 0, scalp)

GATHER = E + np.array([0.040, 0.150, -0.060])
chest = volume.blurred(5.0)
braid_path = np.array([[0.036, 0.146, -0.052], [0.058, 0.138, -0.095], [0.084, 0.108, -0.140], [0.108, 0.060, -0.176], [0.122, 0.012, -0.205], [0.118, -0.030, -0.250], [0.108, -0.052, -0.310],
                       [0.100, -0.060, -0.380], [0.098, -0.050, -0.450], [0.100, -0.030, -0.530]]) + E
for i in range(2, len(braid_path)):
    d = chest(braid_path[i][None])[0]
    if d < 0.040:
        braid_path[i] = chest.settle(braid_path[i][None], 0.040)[0]
braid_line = st.spline(braid_path, 160)
length_along = np.linspace(0, 1, 160)
braid_normal = unit(volume.blurred(8.0).normal(braid_line))
braid_radius = np.interp(length_along, [0, 0.08, 0.3, 0.75, 0.90, 1.0], [0.0225, 0.0235, 0.0215, 0.0165, 0.0125, 0.0085])


def march(root, layer, target, steps=46, back=1.0, pull=0.55, part=-0.020):
    p = root.copy()
    n = upright.normal(p)
    trail = [p.copy()]
    away = np.sign(root[:, 0] - part)[:, None]
    total = np.linalg.norm(target - root, axis=1)[:, None]
    for i in range(steps):
        rest = target - p
        gap = np.linalg.norm(rest, axis=1, keepdims=True)
        progress = np.clip(1 - gap / total, 0, 1)
        n = upright.normal(p)
        direction = unit(rest) * (pull + 1.5 * smooth(0.12, 0.04, gap)) + np.array([0, 1.0, 0.12]) * back * (1 - progress) + away * [0.50, 0, 0] * (1 - progress) ** 2 * (root[:, 1:2] < E[1] + 0.09)
        direction = unit(direction - n * (direction * n).sum(1, keepdims=True))
        stride = np.minimum(gap * 1.25 / (steps - i), 0.013)
        p = p + direction * stride
        height = layer * smooth(0, 0.10 * steps, i + 1)
        p = p + n * (height - upright(p))[:, None]
        trail.append(p.copy())
    return np.stack(trail, 1)


COUNT = 34000
root, root_tri, root_bary = st.sample_surface(points, tris, scalp * (1 + 1.5 * np.exp(-((q[:, 2] - line - 6) / 16) ** 2) * (q[:, 1] < 40)), COUNT, rng)
relative = scalp_level(root)
crown = np.exp(-((relative[:, 1] - 20) / 55) ** 2) * smooth(40, 95, relative[:, 2])
depth = rng.random(COUNT) ** 0.75
layer = 0.0035 + depth * (0.0105 + 0.0105 * crown + 0.004 * smooth(90, 150, relative[:, 1]))
target = np.tile(GATHER, (COUNT, 1)) + rng.normal(0, 0.0075, (COUNT, 3))
flow = march(root, layer, target)
seeds = rng.choice(COUNT, 620, replace=False)
_, owner = tl.tree(root[seeds] + 0).query(root + rng.normal(0, 0.0022, root.shape))
centre = flow[seeds][owner]
s = np.linspace(0, 1, flow.shape[1])[None, :, None]
cling = 0.62 * smooth(0.05, 0.45, s) * (0.55 + 0.45 * rng.random((COUNT, 1, 1)))
lifted = np.maximum(layer - layer[seeds][owner], -0.006)[:, None, None] * upright.normal(centre.reshape(-1, 3)).reshape(centre.shape)
flow = flow * (1 - cling) + (centre + lifted * 0.8 + (root - root[seeds][owner])[:, None] * 0.25) * cling
ridge = rng.normal(0, 1, (len(seeds), 1, 1))[owner] * 0.0022 + 0.0016 * np.sin(s * 9 + rng.random((len(seeds), 1, 1))[owner] * 6.3)
flow += upright.normal(flow.reshape(-1, 3)).reshape(flow.shape) * ridge * smooth(0.04, 0.3, s) * smooth(1.0, 0.8, s)
wild = rng.random(COUNT) < 0.05
drift = np.cumsum(rng.normal(0, 0.0011, flow.shape), 1)
flow += drift * np.where(wild, 1.0, 0.10)[:, None, None]
clearance = upright(flow.reshape(-1, 3)).reshape(flow.shape[:2])
flow += upright.normal(flow.reshape(-1, 3)).reshape(flow.shape) * np.maximum(0.0018 - clearance, 0)[..., None] * (s > 0.02)
throat = ((flow[..., 1] < E[1] + 0.075) & (flow[..., 2] < E[2] - 0.045)).any(1)
flow, owner, COUNT = flow[~throat], owner[~throat], int((~throat).sum())
flow = st.resample_all(flow, HAIR_POINTS)
log("scalp", flow.shape)

plait, plait_core = st.braid(braid_line, braid_normal, braid_radius, 7.0, 2300, 0, rng, flat=0.70, loose=0.10)
plait += np.cumsum(rng.normal(0, 0.00055, plait.shape), 1) * (rng.random(len(plait)) < 0.12)[:, None, None]
starts = np.linspace(0, 0.72, 4)
pieces = []
for start in starts:
    lo, hi = int(start * 159), int(min(start + 0.31, 1.0) * 159)
    chunk = plait[:, lo:hi + 1]
    pieces.append((chunk, np.linspace(lo, hi, chunk.shape[1]) / 159))
braid_strands = np.concatenate([st.resample_all(c, HAIR_POINTS) for c, _ in pieces])
braid_core = np.concatenate([plait_core] * len(pieces))
end = braid_line[-1]
down = unit(braid_line[-1] - braid_line[-6])
tuft_root = end + rng.normal(0, 0.0030, (1500, 3))
t = np.linspace(0, 1, HAIR_POINTS)[None, :, None]
tuft_length = 0.095 * (0.55 + 0.5 * rng.random((1500, 1, 1)))
spread = rng.normal(0, 1, (1500, 1, 3))
tuft = tuft_root[:, None] + down * t * tuft_length + spread * 0.0080 * np.sin(np.pi * np.clip(t * 0.8, 0, 1)) + [0, -0.004, 0] * np.sin(t * 5)
log("braid", braid_strands.shape)


def side_braid(side):
    s_ = 1 if side == "l" else -1
    guide = E + np.array([[s_ * 0.050, -0.006, 0.058], [s_ * 0.066, 0.016, 0.050], [s_ * 0.077, 0.045, 0.043], [s_ * 0.079, 0.080, 0.028], [s_ * 0.071, 0.115, 0.002], [s_ * 0.052 + 0.006, 0.142, -0.030], [0.038 + s_ * 0.012, 0.152, -0.052]])
    guide = upright.settle(st.spline(guide, 120), np.interp(np.linspace(0, 1, 120), [0, 0.1, 0.8, 1], [0.008, 0.0195, 0.021, 0.018]))
    nrm = upright.normal(guide)
    radius = np.interp(np.linspace(0, 1, 120), [0, 0.12, 1], [0.0045, 0.0088, 0.0082])
    core, share_ = st.braid(guide, nrm, radius, 5.5, 260, 0, rng, flat=0.8, loose=0.06)
    parts = [core[:, a:b] for a, b in ((0, 45), (37, 82), (75, 120))]
    return np.concatenate([st.resample_all(c, HAIR_POINTS) for c in parts]), np.concatenate([share_] * 3)


side_l, side_r = side_braid("l"), side_braid("r")


def lock(guide, count, radius, wave, seed):
    line_ = st.spline(guide, 60)
    tangent, a, b = st.frame_along(line_, np.array([0.0, 1.0, 0.2]))
    t_ = np.linspace(0, 1, 60)
    offset = rng.normal(0, 1, (count, 2)).clip(-2, 2)
    width = radius * np.interp(t_, [0, 0.15, 0.6, 1], [0.55, 1.0, 0.8, 0.15])
    phase = seed + rng.normal(0, 0.25, count)[:, None]
    curl = wave * smooth(0.1, 0.6, t_)
    out = line_[None] + (offset[:, :1] * width + curl * np.sin(t_ * 8.5 + phase))[..., None] * a[None] + (offset[:, 1:] * width + curl * np.cos(t_ * 8.5 + phase))[..., None] * b[None]
    trim = 0.62 + 0.38 * rng.random(count)
    return np.stack([st.resample(out[i][:max(12, int(60 * trim[i]))], HAIR_POINTS) for i in range(count)]).astype(np.float32)


def wisp(s_, start, out, drop, curl, count, radius, seed):
    t_ = np.linspace(0, 1, 9)
    x_ = start + (out - start) * np.sin(np.pi / 2 * np.clip(t_ * 2.1, 0, 1)) ** 1.15 + curl * np.sin(2.6 * np.pi * t_ + seed) * t_
    z_ = 0.058 + 0.014 * smooth(0.10, 0.0, t_) + 0.010 * np.sin(np.pi * np.clip(t_ * 3.2, 0, 1)) - drop * np.clip(t_ - 0.10, 0, 1) ** 1.25 / 0.9 ** 1.25
    y_ = -0.014 + 0.026 * smooth(0.10, 0.0, t_) + 0.028 * smooth(0.12, 0.45, t_) - 0.010 * smooth(0.5, 1.0, t_) + 0.6 * curl * np.cos(2.6 * np.pi * t_ + seed) * t_
    guide = E + np.stack([s_ * x_, y_, z_], 1)
    guide[1:] = upright.lift(guide[1:], np.interp(t_[1:], [0, 0.2, 1], [0.006, 0.010, 0.012]))
    return lock(guide, count, radius, 0.0018 + 0.35 * abs(curl), seed)


lock_guides = {"lockr": E + np.array([[-0.020, -0.014, 0.060], [-0.052, -0.012, 0.056], [-0.074, 0.002, 0.026], [-0.080, 0.010, -0.014], [-0.076, 0.008, -0.056], [-0.071, 0.004, -0.096], [-0.072, 0.002, -0.128]]),
               "lockl": E + np.array([[0.004, -0.014, 0.060], [0.044, -0.014, 0.058], [0.070, 0.000, 0.030], [0.079, 0.010, -0.010], [0.076, 0.008, -0.050], [0.071, 0.004, -0.086]])}
lock_strands = {"lockr": np.concatenate([wisp(-1, 0.022, 0.078, 0.190, 0.005, 170, 0.0030, 0.3), wisp(-1, 0.028, 0.080, 0.165, 0.007, 130, 0.0026, 1.7), wisp(-1, 0.034, 0.076, 0.125, 0.006, 90, 0.0022, 3.1),
                                         wisp(-1, 0.018, 0.070, 0.105, 0.004, 40, 0.0013, 4.4), wisp(-1, 0.040, 0.083, 0.205, 0.008, 70, 0.0020, 5.2)]),
                "lockl": np.concatenate([wisp(1, -0.004, 0.076, 0.160, 0.005, 160, 0.0029, 1.1), wisp(1, 0.008, 0.079, 0.140, 0.007, 120, 0.0025, 2.6), wisp(1, 0.022, 0.075, 0.110, 0.006, 80, 0.0021, 0.6),
                                         wisp(1, -0.010, 0.068, 0.090, 0.004, 36, 0.0012, 5.0), wisp(1, 0.030, 0.082, 0.185, 0.008, 60, 0.0019, 3.9)])}
rim = scalp * smooth(1.0, 0.2, scalp) + 0.25 * scalp * smooth(16, 4, np.abs(q[:, 2] - line - 4)) * (q[:, 1] < 40)
baby_root, *_ = st.sample_surface(points, tris, rim, 1500, rng)
baby = march(baby_root, 0.0015 + 0.006 * rng.random(1500), np.tile(GATHER, (1500, 1)), steps=46)
baby = np.stack([st.resample(b[:int(6 + 9 * k)], HAIR_POINTS) for b, k in zip(baby + np.cumsum(rng.normal(0, 0.0009, baby.shape), 1), rng.random(1500))]).astype(np.float32)
log("locks")


def chain_bones(name, path, count):
    line_ = st.resample(path, count + 1)
    added = []
    for i in range(count):
        a, b = line_[i], line_[i + 1]
        d = unit(b - a)
        side_ = unit(np.cross(d, [0, 1, 0.01]))
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = side_, d, np.cross(side_, d), a
        parent = f"{name}_{i - 1}" if i else "head"
        bone_index[f"{name}_{i}"] = len(bones)
        bones.append({"name": f"{name}_{i}", "parent": parent, "matrix": m.tolist(), "length": float(np.linalg.norm(b - a)), "jiggle": None, "chain": name})
        added.append(len(bones) - 1)
    return line_, added


full_braid = np.concatenate([braid_line, [end + down * 0.09]])
chains = {"braid": chain_bones("braid", full_braid, 10), "lockl": chain_bones("lockl", lock_guides["lockl"][1:], 5), "lockr": chain_bones("lockr", lock_guides["lockr"][1:], 5)}
head_bone = bone_index["head"]


def bind_chain(p, name, blend=1.0):
    line_, ids = chains[name]
    dense = st.resample(line_, 200)
    _, i = tl.tree(dense).query(p.reshape(-1, 3))
    t_ = i / 199 * len(ids) - 0.5
    lo = np.floor(t_).astype(int)
    f = t_ - lo
    table = np.array([head_bone] + ids + [ids[-1]])
    b0, b1 = table[np.clip(lo + 1, 0, len(ids))], table[np.clip(lo + 2, 0, len(ids) + 1)]
    return np.stack([b0, b1, f], -1).reshape(p.shape[:2] + (3,))


def rigid(p, bone):
    out = np.zeros(p.shape[:2] + (3,))
    out[..., :2] = bone
    return out


def off_face(p, *aligned_):
    local = scalp_level(p)
    stray = ((np.abs(local[..., 0]) < 64) & (local[..., 2] < 30) & (local[..., 1] < 22) & (local[..., 2] > -118)).any(1)
    return [p[~stray], *[a[~stray] for a in aligned_]]


flow, owner = off_face(flow, owner)
baby, = off_face(baby)
throat = ((baby[..., 1] < E[1] + 0.075) & (baby[..., 2] < E[2] - 0.045)).any(1)
baby = baby[~throat]
braid_strands, = off_face(braid_strands)
core = volume.blurred(1.0)
groups = [flow, side_l[0], side_r[0], baby, braid_strands, tuft.astype(np.float32), lock_strands["lockl"], lock_strands["lockr"]]
light = st.occlusion(groups, core=core)
binding = [rigid(flow, head_bone)] + [rigid(g, head_bone) for g in groups[1:4]] + [bind_chain(braid_strands, "braid"), bind_chain(tuft, "braid"), bind_chain(lock_strands["lockl"], "lockl"), bind_chain(lock_strands["lockr"], "lockr")]
widths = np.concatenate([np.full(len(g), w) for g, w in zip(groups, (1.0, 0.85, 0.85, 0.5, 1.0, 0.95, 0.8, 0.8))])
taper = np.concatenate([np.full(len(g), t) for g, t in zip(groups, (0.0, 0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0))])
hair = {"position": np.concatenate(groups), "bind": np.concatenate(binding), "light": np.concatenate(light), "seed": rng.random(len(widths)), "width": widths, "taper": taper,
        "tone": np.concatenate([rng.normal(0, 1, len(seeds))[owner], *[rng.normal(0, 0.6, len(g)) for g in groups[1:]]])}
log("hair", hair["position"].shape)

for name, at, radius in (("braid", 0.985, 0.0098), ("braid", 0.945, 0.0112), ("braid", 0.52, 0.0208)):
    i = int(at * 159)
    c, d = braid_line[i], unit(braid_line[min(i + 2, 159)] - braid_line[i - 2])
    profile = [(radius * 0.92, -0.0060), (radius * 1.08, -0.0050), (radius * 1.0, -0.0024), (radius * 1.05, 0.0), (radius * 1.0, 0.0024), (radius * 1.08, 0.0050), (radius * 0.92, 0.0060)]
    b = bind_chain(c[None, None], name)[0, 0]
    w = np.zeros(len(bones))
    w[int(b[0])] += 1 - b[2]
    w[int(b[1])] += b[2]
    garments.append(tl.outward(tl.lathe(profile, c, d, w, MAT["metal"], stretch=(1.0, 0.86) if radius < 0.018 else (1.05, 0.80), up=braid_normal[i]), c))

for piece in garments + axe:
    if piece.weights.shape[1] < len(bones):
        piece.weights = np.pad(piece.weights, ((0, 0), (0, len(bones) - piece.weights.shape[1])))
weights = np.pad(weights, ((0, 0), (0, len(bones) - weights.shape[1])))
figure["weights"] = weights


def fur(source, mask, count, length, droop, clump, lay):
    p_, tris_ = source
    root_, *_ = st.sample_surface(p_, tris_, mask, count, rng)
    n = volume.blurred(3).normal(root_)
    seeds_ = root_[rng.choice(count, max(count // 55, 4), replace=False)]
    _, near = tl.tree(seeds_).query(root_)
    size = length * (0.55 + 0.6 * rng.random((count, 1)))
    lean = lay(root_)
    direction = unit(n * 0.85 + lean + rng.normal(0, 0.22, root_.shape) + (seeds_[near] - root_) / length * clump)
    path, p, d = [root_], root_.copy(), direction
    for i in range(FUR_POINTS - 1):
        p = p + d * size / (FUR_POINTS - 1)
        d = unit(d + (np.array([0, 0, -1]) * droop + lean * 0.45 + rng.normal(0, 0.10, d.shape)) / (FUR_POINTS - 1) * 1.6)
        d_out = volume(p)
        p = p + volume.normal(p) * np.maximum(0.004 - d_out, 0)[:, None]
        path.append(p)
    return np.stack(path, 1).astype(np.float32), root_


mantle_axis = np.array([0, -0.02, 1.48])
lay_mantle = lambda p: unit((p - mantle_axis) * [1, 1, 0.3]) * 0.38 + [0, 0, -0.75]
hide_tris = hide.tris
fur_mantle, mantle_root = fur((hide.points, hide_tris), 1.0 - ((hide.points[:, 1] > 0.02) & (hide.points[:, 2] < 1.408) & (hide.points[:, 0] > -0.15)), 46000, 0.043, 1.3, 0.55, lay_mantle)
cuffs, cuff_roots = [], []
for side in "lr":
    rows = boots[side][2]
    ring_rows = rows[1:5]
    ring_points = ring_rows.reshape(-1, 3)
    ring_tris = tl.grid_tris(4, SEGMENTS + 1)
    middle = rows[2].mean(0)
    strands_, r_ = fur((ring_points, ring_tris), np.ones(len(ring_points)), 7000, 0.029, 1.1, 0.4, lambda p, m=middle: unit((p - m) * [1, 1, 0]) * 0.5 + [0, 0, -0.15])
    cuffs.append(strands_)
    cuff_roots.append(r_)
fur_all = np.concatenate([fur_mantle, *cuffs])
fur_light = np.concatenate(st.occlusion([fur_mantle, *cuffs], voxel=0.005, gain=0.55, core=volume.blurred(1.0, -0.006)))
fur_index, fur_share = tl.top_weights(tl.nearest_weights(figure, np.concatenate([mantle_root, *cuff_roots])), 2)
fur_bind = np.repeat(np.concatenate([fur_index, fur_share[:, 1:]], 1)[:, None].astype(float), FUR_POINTS, 1)
pelt = np.concatenate([np.zeros(len(fur_mantle)), np.ones(sum(map(len, cuffs)))])
log("fur", fur_all.shape)

lash_rows, lash_morphs, brow_rows = [], [], []
shape_names = [k[6:] for k in raw.files if k.startswith("shape_")]
for cx, cy, cz, r in sorted(eyes.tolist()):
    s_ = np.sign(cx)
    d = points - [cx, cy, cz]
    distance = np.linalg.norm(d, axis=1)
    polar = np.degrees(np.arccos(np.clip(-d[:, 1] / distance, -1, 1)))
    around = np.degrees(np.arctan2(d[:, 2], d[:, 0] * s_))
    near = (distance > r * 0.96) & (distance < r * 1.16) & (d[:, 1] < 0) & (share("head") > 0.5)
    margin = []
    for a in np.linspace(-172, 180, 45):
        pick = np.flatnonzero(near & (np.abs((around - a + 180) % 360 - 180) < 6))
        if len(pick):
            margin.append(pick[np.argmin(polar[pick])])
    margin = np.array(margin)
    level = points[margin]
    lateral = (level[:, 0] - cx) * s_
    corner_in, corner_out = level[np.argmin(lateral)], level[np.argmax(lateral)]
    chord = np.interp(lateral, [lateral.min(), lateral.max()], [corner_in[2], corner_out[2]])
    if cx > 0:
        mirror = np.array([-1, 1, 1])
        lash_rows += [(path * mirror, base * mirror, upper_lid) for path, base, upper_lid in lash_rows]
        lash_morphs += [deltas * mirror for deltas in lash_morphs]
    for upper_lid, count, reach_ in () if cx > 0 else ((True, 260, 0.0084), (False, 90, 0.0034)):
        chosen = margin[(level[:, 2] > chord) == upper_lid]
        rim_ = points[chosen]
        lat = (rim_[:, 0] - cx) * s_
        order = np.argsort(lat)
        lat, rim_, chosen = lat[order], rim_[order], chosen[order]
        lat, first = np.unique(np.round(lat, 5), return_index=True)
        rim_, chosen = rim_[first], chosen[first]
        u = np.sort(rng.random(count)) ** 0.9 * 0.93 + 0.06
        at = lat[0] + (lat[-1] - lat[0]) * u
        along_rim = lambda values: gaussian_filter1d(median_filter(values, size=(9, 1), mode="nearest"), 1.0, axis=0, mode="nearest")
        rim_ = along_rim(rim_)
        lash_morphs.append(np.stack([np.stack([np.interp(at, lat, column) for column in along_rim(raw["shape_" + n][chosen]).T], 1) for n in shape_names], 1))
        base = np.stack([np.interp(at, lat, rim_[:, k]) for k in range(3)], 1)
        out_ = unit(base - [cx, cy, cz])
        base = base + out_ * 0.0006
        fan = (u - 0.42)[:, None] * np.array([[s_ * 1.05, 0.0, 0.0]])
        rise = np.array([0, 0, 1.0]) if upper_lid else np.array([0, 0, -0.65])
        size = reach_ * (0.55 + 0.75 * np.sin(np.pi * np.clip(u * 0.85 + 0.12, 0, 1)) ** 1.2 * (0.6 + 0.4 * u)) * (0.7 + 0.45 * rng.random(count))
        step = np.linspace(0, 1, FUR_POINTS)[None, :, None]
        tuft = ((np.floor(u * 30) + 0.5) / 30 - u)[:, None, None] * (lat[-1] - lat[0]) * np.array([s_ * 0.75, 0, 0])
        ahead = unit(np.array([0, -1.0, 0]) + fan + 0.045 * rng.normal(0, 1, (count, 3)) * [1, 0.2, 0.4])[:, None]
        sag = -0.10 if upper_lid else 0.10
        lash_rows.append((base[:, None] + size[:, None, None] * (ahead * (step * 1.0 - 0.30 * step ** 2) + rise * (sag * step + 0.46 * step ** 2)) + tuft * step ** 1.6, base, upper_lid))
    span = np.array([13, 16, 26, 38, 50, 57])
    brow = face.likeness()["marks"][22:27]
    arch = np.interp(span, brow[:, 0], brow[:, 2] + [-9.0, -7.0, -4.0, -1.0, 0.4])
    half = np.array([2.0, 3.4, 3.7, 3.1, 2.0, 0.6])
    u = rng.random(1100)
    bx = 13 + 44 * u ** 0.95
    v = rng.uniform(-1, 1, 1100)
    bz = np.interp(bx, span, arch) + v * np.interp(bx, span, half)
    origin = E + np.stack([s_ * bx, np.full(1100, -90.0), bz], 1) / 1000
    hit = volume.ray(E + np.stack([s_ * bx, np.full(1100, 10.0), bz], 1) / 1000, np.tile([0, -1.0, 0], (1100, 1)), 0.0, 0.08)
    slope = np.gradient(arch, span)
    along = np.interp(bx, span, slope)
    turn = np.interp(bx, [13, 22, 36, 57], [0.80, 0.45, 0.22, 0.0]) - v * 0.35
    direction = unit(np.stack([s_ * np.cos(np.arctan(along) + turn), np.full(1100, -0.10), np.sin(np.arctan(along) + turn)], 1))
    step = np.linspace(0, 1, FUR_POINTS)[None, :, None]
    size = (0.0085 * (0.7 + 0.5 * rng.random(1100)) * np.interp(bx, [13, 20, 40, 57], [0.75, 1.0, 1.0, 0.7]))[:, None, None]
    bend = np.stack([np.full(1100, s_ * 0.3), np.zeros(1100), -v * 0.35 - 0.2], 1)[:, None]
    path = hit[:, None] + size * (direction[:, None] * step + bend * step ** 2 * 0.5)
    flat_ = path.reshape(-1, 3)
    path = (flat_ + volume.normal(flat_) * (np.maximum(0.0006 - volume(flat_), 0) - np.maximum(volume(flat_) - 0.0016, 0))[:, None]).reshape(path.shape)
    brow_rows.append((path, hit, False))
face_rows = lash_rows + brow_rows
down_count = 1
face_mask = share("head") * (scalp < 0.05) * (z > E[2] - 0.125) * smooth(0.10, 0.02, y + 0.06) * (z > E[2] - 0.075) * (np.linalg.norm(points - eyes[0, :3], axis=1) > 0.022) * (np.linalg.norm(points - eyes[1, :3], axis=1) > 0.022)
limbs = 0.35 * share("lowerarm", "upperarm") * (fingers < 0.02)
fuzz_root, *_ = st.sample_surface(points, tris, face_mask, down_count, rng)
fuzz_n = volume.blurred(1.2).normal(fuzz_root)
lay = unit(np.array([0, 0.5, -1.0]) + 0.4 * rng.normal(0, 1, fuzz_root.shape))
step = np.linspace(0, 1, FUR_POINTS)[None, :, None]
fuzz = fuzz_root[:, None] + (0.0022 + 0.0022 * rng.random((down_count, 1, 1))) * (fuzz_n[:, None] * step * 0.62 + lay[:, None] * step ** 1.5 * 0.85)
face_position = np.concatenate([r[0] for r in face_rows] + [fuzz]).astype(np.float32)
face_root = np.concatenate([r[1] for r in face_rows] + [fuzz_root])
kind = np.concatenate([np.full(len(r[0]), 0 if i < len(lash_rows) else 1) for i, r in enumerate(face_rows)] + [np.full(down_count, 2)])
is_upper = np.concatenate([np.full(len(r[0]), float(r[2])) for r in face_rows] + [np.zeros(down_count)])
near_d, near_i = figure["tree"].query(face_root, k=3)
brow_root = np.concatenate([r[1] for r in brow_rows])
raw = dict(raw)
raw["shape_blink"] = raw["shape_blink"] * smooth(0.001, 0.007, cKDTree(brow_root).query(points)[0])[:, None]
share_ = 1 / (near_d + 1e-5)
share_ /= share_.sum(1, keepdims=True)
face_morph = np.stack([(raw["shape_" + n][near_i] * share_[..., None]).sum(1) for n in shape_names], 1).astype(np.float32)
face_morph[:sum(map(len, lash_morphs))] = np.concatenate(lash_morphs)
face_morph[np.arange(len(kind))[kind == 1], shape_names.index("blink")] = 0
log("lashes, brows, down", face_position.shape)

cover = np.full(len(points), -1.0)
cover = np.maximum(cover, np.where(np.abs(x) > 0.11, shirt, np.minimum(shirt, 1.40 - z)))
cover = np.maximum(cover, far(arm < 0.1, legs))
cover = np.maximum(cover, corset)
cover = np.maximum(cover, np.where(arm < 0.1, 0.36 - z, -1))
for side in "lr":
    length = np.linalg.norm(tail[f"lowerarm_{side}"] - head[f"lowerarm_{side}"])
    t = limb("lowerarm", side)
    cover = np.maximum(cover, np.where(sided[side] & (arm > 0.5) & (fingers < 0.01), np.minimum(t - 0.14, 0.95 - t) * length, -1))
fitted = face.likeness()
from_lips = scalp_level(points) - fitted["marks"][62] * [0, 1, 1]
throat = raw["inside"] & (from_lips[:, 2] > -40) & (from_lips[:, 2] < 21) & (np.hypot(np.maximum(np.abs(from_lips[:, 0]) - 23, 0), np.linalg.norm(from_lips[:, 1:], axis=1)) > 7)
visible = (cover[tris] < 0.016).any(1) & ~throat[tris].any(1)
corner = raw["uvs"][visible].reshape(-1, 2)
flat = tris[visible].reshape(-1)
key = np.column_stack([flat, np.round(corner * 1e5)])
unique, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
skin_tris = inverse.reshape(-1, 3)
skin_vertices = flat[first]
skin_uv = corner[first]
log("skin", len(skin_vertices), skin_tris.shape)

belt_ring = volume.blurred(3)


def skirt_grid(columns, rows, falls, lift, flare, level, folds, depth):
    angles = np.linspace(-np.pi, np.pi, columns, endpoint=False)
    directions = np.stack([np.sin(angles), -np.cos(angles), 0 * angles], 1)
    top = belt_ring.ray(CENTRE + np.stack([0 * angles, 0 * angles, level - 0.010 * np.cos(angles)], 1), directions, lift, 0.32, steps=400)
    fall = np.interp(np.abs(angles), *falls)
    grid = np.zeros((rows, columns, 3))
    grid[0] = top
    for r in range(1, rows):
        step_ = fall / (rows - 1)
        p = grid[r - 1] + np.stack([directions[:, 0] * flare, directions[:, 1] * flare, -np.ones(columns)], 1) * step_[:, None]
        gap = belt_ring(p)
        p += directions * np.maximum(lift - gap, 0)[:, None]
        grid[r] = p
    ripple = np.sin(angles * folds)[None, :] * np.linspace(0, 1, rows)[:, None] ** 0.8 * depth
    return grid + directions[None] * (ripple + depth * np.linspace(0, 1, rows)[:, None])[..., None]


skirt = skirt_grid(112, 20, ([0.0, 0.50, 0.62, 1.2, 2.2, np.pi], [0.27, 0.245, 0.30, 0.42, 0.52, 0.55]), 0.0100, 0.24, 1.045, 14, 0.017)
strips = skirt_grid(112, 9, ([0.0, 0.8, 1.6, np.pi], [0.115, 0.150, 0.175, 0.150]), 0.0165, 0.30, 1.040, 0, 0.0)
back_angles = np.linspace(-1.0, 1.0, 45)
collar_angle = back_angles * 1.12
ring_dirs = np.stack([np.sin(collar_angle), np.cos(collar_angle), 0 * collar_angle], 1)
cloak_top = shoulder.ray(np.tile([0, 0.0, 0.0], (45, 1)) + np.stack([0 * collar_angle, 0 * collar_angle, 1.415 + 0.022 * np.abs(back_angles) ** 2], 1), ring_dirs, 0.017, 0.32, steps=400)
cloak = np.zeros((48, 45, 3))
cloak[0] = cloak_top
fall = 1.08 / 47
spread_dirs = unit(np.stack([np.sin(collar_angle * 0.8), 0.75 * np.cos(collar_angle * 0.8) + 0.30, 0 * collar_angle], 1))
for r in range(1, 48):
    p = cloak[r - 1] + spread_dirs * fall * 0.20 + [0, 0, -fall * 0.98]
    gap = shoulder(p)
    cloak[r] = p + spread_dirs * np.maximum(0.022 - gap, 0)[:, None]
fold = np.sin(back_angles * 21.0 + 0.6 * np.sin(back_angles * 5)) + 0.4 * np.sin(back_angles * 37.0 + 1.0)
cloak += (spread_dirs * fold[:, None])[None] * (0.004 + 0.026 * np.linspace(0, 1, 48) ** 0.7)[:, None, None] * smooth(1.0, 0.85, np.abs(back_angles))[None, :, None]
log("cloth")

packed, manifest = [], {}


def store(name, array, kind_):
    array = np.ascontiguousarray(array).astype(kind_)
    offset = sum(len(b) for b in packed)
    pad = (-offset) % 4
    if pad:
        packed.append(b"\0" * pad)
        offset += pad
    manifest[name] = {"offset": offset, "type": str(array.dtype), "shape": list(array.shape)}
    packed.append(array.tobytes())


def yup(p):
    p = np.asarray(p)
    return np.stack([p[..., 0], p[..., 2], -p[..., 1]], -1)


def zup(p):
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def store_mesh(name, p, n, t, uv, w, extra):
    index, share__ = tl.top_weights(w)
    store(name + ".position", yup(p), np.float32)
    store(name + ".normal", yup(n), np.float32)
    store(name + ".uv", uv, np.float32)
    store(name + ".skinIndex", index, np.uint8)
    store(name + ".skinWeight", share__, np.float32)
    store(name + ".index", t, np.uint32)
    for key_, (value, kind_) in extra.items():
        store(f"{name}.{key_}", value, kind_)


lift = lambda p: (p / 1000 + face.EYE + OFFSET) * STATURE
bag, bag_tris, bag_kind = lift(fitted["mouth_points"].astype(float)), fitted["mouth_tris"], fitted["mouth_kind"]
bag_moves = {name: fitted["mouth_shape_" + name] / 1000 * STATURE if "mouth_shape_" + name in fitted.files else np.zeros_like(bag) for name in shape_names}
parents, middles, bag_tris = tg.refined(yup(bag) * 1000, yup(tl.weld_normals(bag, bag_tris)), bag_tris)
halved = lambda values: np.concatenate([values, values[parents].mean(1)])
bag, bag_kind, bag_moves = np.concatenate([bag, zup(middles) / 1000]), np.append(bag_kind, bag_kind[parents[:, 0]]), {name: halved(delta) for name, delta in bag_moves.items()}
lick, lick_turn, along_tongue = tg.tongue(yup(bag) * 1000, bag_tris, {name: yup(delta) * 1000 for name, delta in bag_moves.items()})
bag_normal, bag_bone = tl.weld_normals(bag, bag_tris), np.zeros((len(bag), len(bones)))
bag_bone[:, bone_index["head"]] = 1
ROW = 2048
depth_ = -(-(len(skin_vertices) + len(bag)) // ROW)
morph = np.zeros((2 * (len(shape_names) + len(tg.SHAPES)), depth_ * ROW, 4), np.float16)
skull = tris[(points[tris][:, :, 2] > 1.35).all(1)]
still = tl.normals(points, skull)
for k, name in enumerate(shape_names):
    delta = raw["shape_" + name].astype(float)
    bag_delta = bag_moves[name]
    turn_ = np.where((np.abs(delta) > 1e-7).any(1)[:, None], tl.normals(points + delta, skull) - still, 0)
    morph[2 * k, :len(skin_vertices) + len(bag), :3] = yup(np.concatenate([delta[skin_vertices], bag_delta]))
    morph[2 * k + 1, :len(skin_vertices) + len(bag), :3] = yup(np.concatenate([turn_[skin_vertices], tl.weld_normals(bag + bag_delta, bag_tris) - bag_normal]))
for k, name in enumerate(tg.SHAPES, len(shape_names)):
    morph[2 * k, len(skin_vertices):len(skin_vertices) + len(bag), :3] = lick[name] / 1000
    morph[2 * k + 1, len(skin_vertices):len(skin_vertices) + len(bag), :3] = lick_turn[name]
store("skin.morph", morph.view(np.uint16), np.uint16)
mask = np.concatenate([np.column_stack([scalp, raw["lips"], raw["arm"], raw["shade"]])[skin_vertices], np.column_stack([-bag_kind, along_tongue, np.zeros(len(bag)), np.ones(len(bag))])])
stack = lambda skin_part, bag_part: np.concatenate([skin_part, bag_part])
store_mesh("skin", stack(points[skin_vertices], bag), stack(normal[skin_vertices], bag_normal), stack(skin_tris, bag_tris + len(skin_vertices)), stack(skin_uv, np.zeros((len(bag), 2))), stack(weights[skin_vertices], bag_bone), {"scalp": (mask, np.float32)})
gp, gt, guv, gw, ge, gm = tl.merge(garments)
store_mesh("gear", gp, tl.weld_normals(gp, gt), gt, guv, gw, {"edge": (ge, np.float32), "material": (gm, np.float32)})
ap, at_, auv, aw, ae, am = tl.merge(axe)
store_mesh("axe", ap, tl.weld_normals(ap, at_), at_, auv, aw, {"edge": (ae, np.float32), "material": (am, np.float32)})
for name, position, bind, light_, extra in (
        ("hair", hair["position"], hair["bind"], hair["light"], np.stack([hair["seed"], hair["width"], hair["taper"], hair["tone"]], 1)),
        ("fur", fur_all, fur_bind, fur_light, np.stack([rng.random(len(fur_all)), np.ones(len(fur_all)), np.ones(len(fur_all)), pelt], 1)),
        ("face", face_position, rigid(face_position, head_bone), np.ones(face_position.shape[:2]), np.stack([rng.random(len(kind)), np.ones(len(kind)), np.ones(len(kind)), kind], 1))):
    store(name + ".position", yup(position), np.float32)
    store(name + ".bind", np.concatenate([bind, np.clip(light_, 0, 1)[..., None]], -1), np.float32)
    store(name + ".strand", extra, np.float32)
store("face.morph", np.pad(yup(face_morph), ((0, 0), (0, len(tg.SHAPES)), (0, 0))), np.float32)
store("face.upper", is_upper, np.float32)


def sway(grid):
    rows, columns, _ = grid.shape
    belted = smooth(0.14, 0.03, np.linspace(0, rows / 20, rows))[:, None, None]
    follow = 0.86 * smooth(0.03, 0.75, np.linspace(0, rows / 20, rows))[:, None]
    left = smooth(-0.62, 0.62, np.sin(np.linspace(-np.pi, np.pi, columns, endpoint=False)))[None]
    share = np.zeros((rows, columns, len(bones)))
    share[..., bone_index["pelvis"]] = 1 - follow
    share[..., bone_index["thigh_l"]] = follow * left
    share[..., bone_index["thigh_r"]] = follow * (1 - left)
    return (share * (1 - belted) + tl.nearest_weights(figure, grid[0])[None] * belted).reshape(-1, len(bones))


for name, grid in (("skirt", skirt), ("strips", strips), ("cloak", cloak)):
    store(name + ".position", yup(grid), np.float32)
    anchor_index, anchor_weight = tl.top_weights(sway(grid) if name != "cloak" else tl.nearest_weights(figure, grid.reshape(-1, 3)))
    store(name + ".skinIndex", anchor_index, np.uint8)
    store(name + ".skinWeight", anchor_weight, np.float32)

meta = json.load(open(os.path.join(WORK, "motion.json")))
data = np.load(os.path.join(WORK, "motion.npz"))
moving, clips, leap = meta["bones"], meta["clips"], meta["leap"]
for name in clips:
    store(f"clip.{name}.q", data[name + "_q"], np.float32)
    store(f"clip.{name}.p", data[name + "_p"], np.float32)
eye_middle = yup(E)
manifest_file = {"arrays": manifest, "bones": bones, "moving": moving, "colliders": rig["colliders"], "clips": clips, "leap": leap, "materials": MATERIALS, "shapes": shape_names + tg.SHAPES,
                 "mouth": (np.array([fitted["marks"][[62, 66], 2].mean(), abs(fitted["marks"][[48, 54], 0]).mean() * 0.835, fitted["marks"][[48, 54], 2].mean()]) * STATURE).tolist(),
                 "eyes": [[*yup(e[:3]).tolist(), float(e[3])] for e in eyes], "chains": {k: len(v[1]) for k, v in chains.items()},
                 "axe": {"grip": yup(grip).tolist(), "axis": yup(grip_axis).tolist(), "blade": yup(blade_base + finger * 0.12).tolist()}}
os.makedirs(OUT, exist_ok=True)
json.dump(manifest_file, open(os.path.join(OUT, "sigrid.json"), "w"))
with open(os.path.join(OUT, "sigrid.bin"), "wb") as f:
    f.write(b"".join(packed))
log("wrote", sum(len(b) for b in packed) / 1e6, "MB", "gear", len(gp), len(gt))
