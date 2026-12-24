"""helms.py: helmets grown out of headphones. A band goes over the hair where the headband sits, a boss covers every ear cup; all in the rest pose of the head."""
import numpy as np
from scipy import ndimage
from scipy.spatial.transform import Rotation as R

from saga.forge import tailor as tl
from saga.forge.hull import Asset
from saga.forge.loot import KINDS, NOBODY, ball, curve, facing, rod, turned
from saga.forge.tailor import Piece, unit

CENTRE = np.array([0.0, 1.605, 0.012])
EAR = np.array([0.094, 1.586, 0.008])
UP, SIDE, FRONT = np.eye(3)[1], np.eye(3)[0], np.eye(3)[2]
BIN = np.radians(3)


class Head:
    """How far the hair and the skin reach from the middle of the head in every direction."""

    def __init__(self):
        asset = Asset()
        skin, hair = asset["skin.position"].astype(float), asset["hair.position"].astype(float)
        names = [b["name"] for b in asset.manifest["bones"]]
        own = asset["skin.skinIndex"][np.arange(len(skin)), asset["skin.skinWeight"].argmax(1)] == names.index("head")
        short = hair[hair[..., 1].min(1) > 1.50]
        crown = hair[:, :10]
        self.face = self.chart(skin[own])
        self.whole = self.chart(np.concatenate([skin[own], short.reshape(-1, 3), crown[crown[..., 1] > 1.55]]))

    def chart(self, points):
        off = points - CENTRE
        far = np.linalg.norm(off, axis=1)
        rows, columns = int(np.pi / BIN), int(2 * np.pi / BIN)
        tall = np.clip((np.arccos(off[:, 1] / far) / BIN).astype(int), 0, rows - 1)
        around = ((np.arctan2(off[:, 0], off[:, 2]) % (2 * np.pi)) / BIN).astype(int) % columns
        chart = np.zeros((rows, columns))
        np.maximum.at(chart, (tall, around), far)
        full = np.maximum(chart, ndimage.maximum_filter(chart, 3, mode=("nearest", "wrap")) * (chart == 0))
        return ndimage.gaussian_filter(ndimage.maximum_filter(full, 3, mode=("nearest", "wrap")), 1.4, mode=("nearest", "wrap"))

    def on(self, way, lift=0.0, chart=None):
        way = unit(way)
        tall, around = np.arccos(np.clip(way[..., 1], -1, 1)) / BIN - 0.5, (np.arctan2(way[..., 0], way[..., 2]) % (2 * np.pi)) / BIN - 0.5
        far = ndimage.map_coordinates(self.whole if chart is None else chart, [tall, around], order=1, mode="grid-wrap")
        return CENTRE + way * (far + lift)[..., None]


def bulk(points, head, grain=0.004, thick=0.011, back=0.006, sparse=0.014):
    """A helmet as the hands feel it: thin parts swollen into one solid with the head, its outside as points with normals."""
    low = points.min(0) - 0.04
    size = np.ceil((points.max(0) + 0.04 - low) / grain).astype(int)
    empty = np.ones(size, bool)
    empty[tuple(((points - low) / grain).astype(int).T)] = False
    away = ndimage.distance_transform_edt(empty) * grain
    spots = np.stack(np.indices(size), -1) * grain + low + grain / 2
    off = spots - CENTRE
    solid = (away < thick) | (np.linalg.norm(head.on(off) - CENTRE, axis=-1) > np.linalg.norm(off, axis=-1))
    solid = ndimage.binary_fill_holes(solid)
    field = ndimage.gaussian_filter(ndimage.distance_transform_edt(~solid) - ndimage.distance_transform_edt(solid), 1.0)
    slope = unit(np.stack(np.gradient(field), -1))
    skin = (np.abs(field) < 0.8) & (away < thick + grain)
    at, way = spots[skin] - slope[skin] * (field[skin, None] * grain + back), slope[skin]
    _, first = np.unique(np.column_stack([np.floor(at / sparse), np.round(way / 1.6)]).astype(int), axis=0, return_index=True)
    return at[first], way[first]


def sheet(points, kind, edge=None, uv=None, way=None):
    rows, columns = points.shape[:2]
    flat = points.reshape(-1, 3)
    if uv is None:
        uv = np.stack([np.concatenate([np.zeros((rows, 1)), np.cumsum(np.linalg.norm(np.diff(points, axis=1), axis=2), 1)], 1), np.concatenate([np.zeros((1, columns)), np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=2), 0)], 0)], -1)
    piece = Piece(flat, tl.grid_tris(rows, columns), uv.reshape(-1, 2), np.tile(NOBODY, (len(flat), 1)), np.full(len(flat), 1.0) if edge is None else edge.ravel(), KINDS[kind])
    return facing(piece, way or (lambda p: p - CENTRE))


def ribbon(line, across, thick, kind):
    """A metal strip along a line of the head: a rounded back, both borders beaded."""
    v = np.array([-1, -1, -0.93, -0.80, -0.72, -0.4, 0, 0.4, 0.72, 0.80, 0.93, 1, 1])
    high = np.array([-3.0, 0.4, 1.0, 1.0, 0.45, 0.55, 0.62, 0.55, 0.45, 1.0, 1.0, 0.4, -3.0]) * thick
    return sheet(np.stack([line(across * a, h) for a, h in zip(v, high)]), kind)


def headband(head, width=0.013, thick=0.0035, kind="metal", lean=0.10):
    a = np.radians(np.linspace(-97, 97, 121))
    def line(across, lift):
        way = np.stack([np.sin(a), np.cos(a), np.full_like(a, lean) + across / 0.1], -1)
        return head.on(way, lift + 0.003)
    return ribbon(line, width, thick, kind)


def ring(head, front, side, back, width, thick, kind, chart=None, lift=0.003, span=np.pi, count=181):
    b = np.linspace(-span, span, count)
    def line(across, high):
        tall = np.where(np.abs(b) < np.pi / 2, side + (front - side) * np.cos(b), side + (side - back) * np.cos(b)) + across / 0.1
        return head.on(np.stack([np.sin(b), tall, np.cos(b)], -1), high + lift, chart)
    return ribbon(line, width, thick, kind)


def outer(piece, side, at=EAR, tilt=0.0):
    """From a lathe standing on +Y to the side of the head."""
    turn = R.from_euler("z", -np.pi / 2) if side > 0 else R.from_euler("z", np.pi / 2)
    piece.points = R.from_rotvec(UP * tilt * side).apply(turn.apply(piece.points)) + at * [side, 1, 1]
    return piece


def boss(side, size=0.036, gem=True, kind="metal"):
    out = lambda p: p * [1, 0.2, 1] + UP * 0.02
    pad = [(size - 0.004, -0.014), (size + 0.001, -0.009), (size + 0.002, -0.002), (size - 0.002, 0.004)]
    plate = [(size - 0.002, 0.000), (size + 0.0015, 0.003), (size + 0.0015, 0.007), (size - 0.002, 0.009), (size - 0.005, 0.0070), (size - 0.013, 0.0070), (size - 0.0145, 0.0095), (size - 0.017, 0.0095), (size - 0.018, 0.0075), (0.012, 0.012), (0.0105, 0.0155), (0.0085, 0.016), (1e-4, 0.016)]
    pieces = [outer(facing(turned(pad, np.zeros(3), "darkleather"), lambda p: p * [1, 0, 1]), side), outer(facing(turned(plate, np.zeros(3), kind), out), side)]
    if gem:
        pieces.append(outer(ball(UP * 0.0145, 0.0085, "amber", 14), side))
    dice = np.random.default_rng(5)
    for k, a in enumerate(np.linspace(0, 2 * np.pi, 17)[:-1]):
        spot = lambda r, t: np.array([r * np.cos(a + t), 0.0078, r * np.sin(a + t)])
        middle, height = size - 0.009, 0.0030
        strokes = [[spot(middle - height, 0), spot(middle + height, 0)]]
        pick = dice.integers(0, 4)
        strokes += [[[spot(middle + height, 0), spot(middle + height * 0.3, 0.085)]], [[spot(middle, 0), spot(middle + height, 0.085)]], [[spot(middle + height, 0), spot(middle + 0.0006, 0.08)], [spot(middle + 0.0006, 0.08), spot(middle - 0.001, 0)]], [[spot(middle - 0.0012, -0.06), spot(middle + 0.0012, 0.06)]]][pick]
        pieces += [outer(rod(np.linspace(*stroke, 4), 0.00075, "steel", 6), side) for stroke in strokes]
    for a in np.linspace(0, 2 * np.pi, 13)[:-1]:
        pieces.append(outer(ball(np.array([(size - 0.0215) * np.cos(a), 0.0095, (size - 0.0215) * np.sin(a)]), 0.0016, kind, 6), side))
    return pieces


def feather(root, way, flat, length, wide, bend, kind, tip=0.5):
    """A blade with a quill: way is where it grows, flat is the side it shows."""
    way, flat = unit(way), unit(flat - way * (flat @ unit(way)))
    across = np.cross(way, flat)
    t, v = np.linspace(0, 1, 13), np.linspace(-1, 1, 7)
    spread = wide * np.minimum(1, (t / 0.18 + 0.25)) * np.sqrt(np.clip(1 - np.clip((t - tip) / (1 - tip), 0, 1) ** 2.4, 1e-5, 1))
    spine = root + np.outer(t * length, way) + np.outer(bend * length * t ** 2, across)
    show = spine[:, None] + across * (spread[:, None] * v)[..., None] + flat * (-0.10 * spread[:, None] * v ** 2 + 0.0004)[..., None]
    uv = np.stack(np.broadcast_arrays(v[None] * wide, t[:, None] * length), -1)
    front = sheet(show, kind, uv=uv, way=lambda p: np.broadcast_to(flat, p.shape))
    back = sheet(show - flat * 0.0011, kind, uv=uv, way=lambda p: np.broadcast_to(-flat, p.shape))
    return [front, back, rod(spine + flat * 0.0006, np.linspace(0.0014, 0.0003, 13), "bone" if kind == "feather" else kind, 6)]


def wing(side, root, kind, size=1.0, low=-12, high=78, out=0.24):
    """Three rows of feathers fanning from straight back to nearly straight up."""
    flat, pieces = np.array([side, 0.06, 0.0]), []
    for row, (count, long, wide, lift) in enumerate(((10, 0.165, 0.0135, 0.0), (9, 0.105, 0.0125, 0.0032), (8, 0.060, 0.0115, 0.0064))):
        for k, turn in enumerate(np.linspace(low, high, count)):
            share = k / (count - 1)
            a = np.radians(turn)
            way = np.array([side * out * (0.5 + share), np.sin(a), -np.cos(a)])
            length = size * long * (0.55 + 0.45 * np.sin(np.pi * (0.12 + 0.62 * share)))
            start = root + np.array([side * (lift + 0.0009 * k), 0.012 * np.sin(a), -0.012 * np.cos(a)]) * [1, size, size]
            pieces += feather(start, way, flat, length, wide * size, 0.16 * side, kind)
    return pieces


def valkyrie(head):
    pieces = [headband(head), ring(head, 0.52, 0.27, 0.10, 0.0085, 0.0030, "metal")]
    front = head.on(np.array([[0, 0.52, 1.0]]), 0.007)[0]
    pieces += [ball(front, 0.0085, "amber", 14), ball(front + [0.0145, 0.0, -0.002], 0.0035, "metal", 9), ball(front + [-0.0145, 0.0, -0.002], 0.0035, "metal", 9)]
    for side in (-1, 1):
        pieces += boss(side) + wing(side, EAR * [side, 1, 1] + [side * 0.010, 0.010, -0.010], "feather")
    return pieces


def dome(head, front, side, back, lift, kind):
    b, t = np.linspace(-np.pi, np.pi, 145), np.linspace(0, 1, 44)
    low = np.where(np.abs(b) < np.pi / 2, side + (front - side) * np.cos(b), side + (side - back) * np.cos(b))
    tall = np.arctan(low) + (np.pi / 2 - 1e-3 - np.arctan(low)) * t[:, None]
    return sheet(head.on(np.stack([np.sin(b) * np.cos(tall), np.sin(tall), np.cos(b) * np.cos(tall)], -1), lift), kind)


def ram(head):
    pieces = [dome(head, 0.50, 0.30, 0.02, 0.004, "darkleather"), headband(head, 0.015, 0.005, "steel"), ring(head, 0.50, 0.30, 0.02, 0.011, 0.0045, "steel", lift=0.004)]
    a = np.radians(np.linspace(-62, 100, 81))
    pieces.append(ribbon(lambda across, lift: head.on(np.stack([np.full_like(a, across / 0.1), np.cos(a), -np.sin(a)], -1), lift + 0.0045), 0.012, 0.005, "steel"))
    for b in np.linspace(-np.pi, np.pi, 25)[:-1]:
        tall = 0.30 + (0.20 if abs(b) < np.pi / 2 else 0.28) * np.cos(b)
        pieces.append(ball(head.on(np.array([[np.sin(b), tall, np.cos(b)]]), 0.0065)[0], 0.0034, "metal", 8))
    for side in (-1, 1):
        t = np.linspace(0, 1, 240)
        turn, far = np.radians(100 - 470 * t), 0.062 * (1 - 0.62 * t) + 0.006
        middle = EAR * [side, 1, 1] + np.array([side * 0.018, 0.020, -0.040])
        path = np.stack([middle[0] + side * (0.052 * t ** 1.4), middle[1] + far * np.sin(turn), middle[2] - far * np.cos(turn) * -1], 1)
        size = 0.0255 * (1 - t) ** 0.72 + 0.0022
        ridges = 1 + 0.055 * np.abs(np.sin(np.pi * 24 * t ** 0.85)) - 0.03
        pieces += boss(side, 0.034, kind="steel") + [rod(path, size * ridges, "ramhorn", 28, up=(side, 0, 0))]
    return pieces


def plait(line, wide, size, turns, kind, strands=3, count=None):
    """Strands woven over and under one another along a line of the head; line(share, across, lift) gives the points."""
    t = np.linspace(0, 1, count or 14 * turns)
    pieces = []
    for k in range(strands):
        phase = 2 * np.pi * (turns * t + k / strands)
        pieces.append(rod(line(t, wide * np.sin(phase), size * (1.1 + 0.9 * np.sin(2 * phase))), size, kind, 8, closed=(False, False)))
    return pieces


def beast(at, ahead, up, size, kind="metal"):
    """The head of a dragon, looking ahead."""
    side = np.cross(up, ahead)
    put = lambda *spot: at + size * (spot[0] * side + spot[1] * up + spot[2] * ahead)
    skull = curve([put(0, 0.10, -1.5), put(0, 0.35, -0.5), put(0, 0.30, 0.2), put(0, 0.02, 1.0), put(0, -0.02, 1.75), put(0, -0.10, 2.15)], 40)
    pieces = [rod(skull, size * np.interp(np.linspace(0, 1, 40), [0, 0.25, 0.42, 0.62, 0.86, 1], [0.62, 0.80, 0.86, 0.52, 0.50, 0.30]), kind, 22, up=side)]
    jaw = curve([put(0, -0.45, -0.3), put(0, -0.62, 0.5), put(0, -0.72, 1.2), put(0, -0.60, 1.75)], 24)
    pieces.append(rod(jaw, size * np.interp(np.linspace(0, 1, 24), [0, 0.6, 1], [0.42, 0.30, 0.16]), kind, 14, up=side))
    for s in (-1, 1):
        pieces += [ball(put(s * 0.62, 0.62, 0.38), 0.20 * size, "amber", 10), ball(put(s * 0.26, 0.32, 1.95), 0.13 * size, kind, 8)]
        pieces.append(rod(curve([put(s * 0.25, 0.70, 0.95), put(s * 0.62, 0.98, 0.45), put(s * 0.95, 0.90, -0.35), put(s * 1.05, 1.25, -1.35)], 20), size * np.linspace(0.12, 0.05, 20) * [1 + 1.4 * np.sin(np.pi * v) for v in np.linspace(0, 1, 20)], kind, 10))
        pieces += [rod(np.linspace(put(s * 0.30, -0.02, 1.25 + 0.28 * k), put(s * 0.30, -0.38, 1.30 + 0.28 * k), 5), size * np.linspace(0.09, 0.02, 5), "bone", 7) for k in range(3)]
    return pieces


def vendel(head):
    front, flank, nape, lift = 0.47, 0.30, -0.02, 0.0045
    pieces = [dome(head, front, flank, nape, lift, "steel")]
    low = lambda b: np.where(np.abs(b) < np.pi / 2, flank + (front - flank) * np.cos(b), flank + (flank - nape) * np.cos(b))
    around = lambda t, across, high: head.on(np.stack([np.sin(2 * np.pi * t - np.pi), low(2 * np.pi * t - np.pi) + across / 0.1, np.cos(2 * np.pi * t - np.pi)], -1), high + lift)
    pieces += [ring(head, front, flank, nape, 0.0105, 0.0022, "darkleather", lift=lift)] + plait(around, 0.0046, 0.0021, 26, "metal", count=520)
    pieces += [rod(around(np.linspace(0, 1, 181), np.full(181, s * 0.0108), 0.0014), 0.0021, "metal", 9, closed=(False, False)) for s in (-1, 1)]
    a = np.radians(np.linspace(-60, 106, 121))
    ridge = lambda t, across, high: head.on(np.stack([across / 0.1, np.cos(np.radians(-60 + 166 * t)), -np.sin(np.radians(-60 + 166 * t))], -1), high + lift)
    whole = np.linspace(0, 1, 121)
    pieces += [ribbon(lambda across, high: head.on(np.stack([np.full_like(a, across / 0.1), np.cos(a), -np.sin(a)], -1), high + lift), 0.0125, 0.0034, "metal")]
    spine = ridge(whole, np.zeros(121), 0.0060)
    pieces.append(rod(spine, 0.0062 * (1 + 0.16 * np.abs(np.sin(np.pi * 30 * whole))), "steel", 16, up=(1, 0, 0)))
    ear = np.radians(np.linspace(-84, 84, 101))
    pieces.append(ribbon(lambda across, high: head.on(np.stack([np.sin(ear), np.cos(ear), np.full_like(ear, 0.10) + across / 0.1], -1), high + lift), 0.0105, 0.0030, "metal"))
    for s in (-1, 1):
        for fore in (True, False):
            start, end = (0.30, 1.22) if fore else (1.92, 2.84)
            knot = lambda t, across, high, start=start, end=end, s=s: head.on(np.stack([s * np.sin(start + (end - start) * t), np.interp(np.sin(np.pi * t), [0, 1], [0.95, 1.05]) - 0.10 + across / 0.1, np.cos(start + (end - start) * t)], -1), high + lift - 0.0008)
            pieces += plait(knot, 0.0125, 0.0019, 4, "metal", strands=4, count=150)
    pieces += beast(spine[0] + np.array([0, 0.004, 0.002]), unit(np.array([0, -0.42, 1.0])), unit(np.array([0, 1.0, 0.42])), 0.0095)
    for s in (-1, 1):
        x = np.linspace(0.0035, 0.066, 44)
        arch = np.stack([s * x, 1.6405 + 0.0105 * np.sin(np.pi * np.clip(x / 0.062, 0, 1)) - 0.16 * np.maximum(x - 0.050, 0), np.zeros(44)], 1)
        arch[:, 2] = [head_depth(head, *q[:2]) + 0.0095 for q in arch]
        arch[:, 2] = ndimage.gaussian_filter1d(arch[:, 2], 4)
        size = np.interp(np.linspace(0, 1, 44), [0, 0.25, 0.85, 1], [0.0050, 0.0062, 0.0040, 0.0048])
        pieces.append(rod(arch, size, "metal", 16))
        pieces += [ball(arch[k] + [0, 0, size[k] * 0.80], 0.0019, "amber", 7) for k in range(5, 40, 4)]
        end = unit(arch[-1] - arch[-6])
        pieces += beast(arch[-1], end, unit(np.cross(end, [0, 0, s]) * -1 + [0, 1e-3, 0]), 0.0042)
        pieces += cheek(head, s) + boss(s, 0.033)
    t, across = np.linspace(0, 1, 24)[:, None], np.linspace(-1, 1, 11)[None]
    ends = [np.array([0, y, head_depth(head, 0, y) + 0.0100]) for y in (1.657, 1.603)]
    line = ends[0] + (ends[1] - ends[0]) * t[..., None]
    wide = np.interp(t, [0, 0.12, 0.70, 0.86, 1], [0.0125, 0.0080, 0.0056, 0.0072, 0.0012])
    blade = line + np.array([1.0, 0, 0]) * (across * wide)[..., None] + FRONT * (0.0034 * (1 - np.abs(across)) - 0.0010)[..., None]
    rim = np.concatenate([blade[:, 0], blade[::-1, -1]])
    pieces += [sheet(blade, "steel", way=lambda p: np.tile(FRONT, (len(p), 1))), sheet(blade * [1, 1, 0] + (line[..., 2:] - 0.0022) * FRONT, "steel", way=lambda p: np.tile(-FRONT, (len(p), 1))), rod(rim, 0.0015, "metal", 9, closed=(False, False))]
    return pieces


def cheek(head, side):
    """A hinged plate that covers the side of the jaw and leaves the face open."""
    u, v = np.linspace(0, 1, 36), np.linspace(-1, 1, 15)
    rows = []
    for k in u:
        tall = 0.20 - 1.20 * k
        middle, wide = 0.86 + 0.10 * np.sin(np.pi * k) - 0.20 * k ** 2, 0.27 * (1 - 0.15 * np.sin(np.pi * k)) * (1 - 0.80 * max(0, (k - 0.55) / 0.45) ** 2)
        turn = np.pi / 2 - (middle - 0.55 + v * wide)
        rows.append(head.on(np.stack([side * np.sin(turn), np.full(15, tall), np.cos(turn)], -1), 0.0110 + 0.0018 * (1 - v ** 2), head.face))
    plate = ndimage.gaussian_filter1d(np.array(rows), 1.5, axis=0)
    out = lambda sign: lambda p: np.tile([sign * side, 0, sign * 0.35], (len(p), 1))
    rim = np.concatenate([plate[:, 0], plate[-1], plate[::-1, -1], plate[0, ::-1]])
    pieces = [sheet(plate, "steel", way=out(1)), sheet(plate - [side * 0.0022, 0, 0], "steel", way=out(-1)), rod(rim, 0.0024, "metal", 10, closed=(False, False))]
    def inlay(t, across, high):
        row, column = 3 + t * 27, 7 + across / 0.0030 * 2.2
        spot = np.stack([ndimage.map_coordinates(plate[..., c], [row, column], order=1) for c in range(3)], -1)
        return spot + np.array([side, 0, 0.35]) * (high - 0.0005)[:, None]
    return pieces + plait(inlay, 0.0045, 0.0016, 4, "metal", strands=3, count=130)


def head_depth(head, x, y):
    """How far forward the brow, the nose or the hair above them stands."""
    return max(face_depth(head, x, y), 0.0)


def face_depth(head, x, y):
    if not hasattr(head, "front"):
        asset = Asset()
        skin = asset["skin.position"].astype(float)
        head.front = skin[(skin[:, 1] > 1.50) & (skin[:, 2] > 0.02)]
    near = np.hypot(head.front[:, 0] - x, head.front[:, 1] - y) < 0.005
    return head.front[near, 2].max()


def raven(side):
    """A bird that sits on the ear and looks ahead, its wings laid back along the head."""
    at = EAR * [side, 1, 1] + np.array([side * 0.022, 0.014, 0.0])
    spine = curve(at + np.array([(0, -0.010, -0.085), (0, -0.002, -0.050), (side * 0.004, 0.0, -0.015), (side * 0.006, 0.012, 0.018), (side * 0.006, 0.030, 0.036), (side * 0.006, 0.036, 0.050), (side * 0.006, 0.034, 0.062)]), 70)
    size = np.interp(np.linspace(0, 1, 70), [0, 0.2, 0.42, 0.62, 0.74, 0.86, 0.95, 1], [0.004, 0.0135, 0.0205, 0.0190, 0.0140, 0.0148, 0.0100, 0.0070])
    pieces = [rod(spine, size * 0.96, "raven", 28, up=(1, 0, 0))]
    head = spine[62]
    beak = curve([head + [0, 0.001, 0.004], head + [0, 0.002, 0.022], head + [0, -0.003, 0.036], head + [0, -0.0115, 0.043]], 24)
    pieces += [rod(beak, np.interp(np.linspace(0, 1, 24), [0, 0.5, 1], [0.0082, 0.0058, 0.0009]), "horn", 16, up=(1, 0, 0)), rod(curve([head + [0, -0.004, 0.004], head + [0, -0.006, 0.018], head + [0, -0.010, 0.031]], 14), np.linspace(0.0060, 0.0010, 14), "horn", 14, up=(1, 0, 0))]
    pieces += [ball(head + [s * 0.0102, 0.0045, 0.000], 0.0030, "amber", 10) for s in (-1, 1)]
    dice = np.random.default_rng(3)
    for row in range(24, 66, 3):
        for a in np.linspace(-2.4, 2.4, 11) + dice.uniform(-0.1, 0.1):
            out = np.array([side * np.cos(a), np.sin(a), 0])
            pieces += feather(spine[row] + out * size[row] * 0.93, np.array([0.10 * out[0], 0.10 * out[1] - 0.12, -1]), out, 0.027 - 0.0002 * row, 0.0068, 0.0, "raven")[:1]
    pieces += wing(side, at + [side * 0.014, 0.004, -0.004], "raven", 0.92, -8, 52, 0.14)
    for turn in np.linspace(-0.22, 0.22, 5):
        pieces += feather(spine[4], np.array([side * 0.05, -0.12 + turn, -1]), np.array([side, 0.1, 0]), 0.075, 0.010, 0.0, "raven")
    return pieces


def ravens(head):
    pieces = [headband(head, 0.010, 0.0032, "steel"), ring(head, 0.52, 0.27, 0.10, 0.0070, 0.0028, "steel")]
    front = head.on(np.array([[0, 0.52, 1.0]]), 0.006)[0]
    way = R.align_vectors([unit(front - CENTRE)], [UP])[0]
    disc = facing(turned([(0.0135, -0.003), (0.0145, 0.0), (0.0140, 0.0022), (0.0115, 0.0022), (0.0105, 0.0010), (0.0060, 0.0026), (1e-4, 0.0030)], np.zeros(3), "metal", 48), lambda p: p * [1, 0.2, 1] + UP * 0.02)
    disc.points = way.apply(disc.points) + front
    pieces += [disc, ball(front + unit(front - CENTRE) * 0.0025, 0.0052, "amber", 12)]
    for side in (-1, 1):
        pieces += boss(side, 0.031, gem=False, kind="steel") + raven(side)
    return pieces


HELMS = {"valkyrie": valkyrie, "ram": ram, "vendel": vendel, "ravens": ravens}
