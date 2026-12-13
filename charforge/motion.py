import json
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

from .rig import curl_fingers, read_weights

FPS = 30
SIDES = {"l": 1.0, "r": -1.0}
RELAXED = {"thumb": (6, 10, 10), "index": (10, 16, 10), "middle": (13, 20, 12), "ring": (17, 24, 14), "pinky": (21, 28, 16)}
SHRUG = 18.0
LUMBAR = 0.3
EXERTION_BONES = ("thigh", "calf", "upperarm", "lowerarm")
EFFORT = {"lift": 14.0, "calm": 4.5, "turn": 7.0}
OVERLAP = 0.6
FOLLOW = 0.3
LIMB = ("clavicle", "upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky", "arm_jiggle")
FIST = {"thumb": (30, 38, 34), "index": (72, 95, 55), "middle": (78, 95, 55), "ring": (84, 95, 55), "pinky": (88, 95, 55)}


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _euler(degrees):
    return Euler([np.radians(d) for d in degrees], "XYZ").to_matrix()


def _rx(degrees, v):
    return np.array(_euler((degrees, 0, 0))) @ np.asarray(v, float)


class Body:
    def __init__(self, arm):
        self.rest = {b.name: (np.array(b.head_local), np.array(b.tail_local)) for b in arm.data.bones}
        self.length = {name: np.linalg.norm(t - h) for name, (h, t) in self.rest.items()}
        self.ankle = {s: self.rest[f"foot_{s}"][0] for s in SIDES}
        self.ball = {s: self.rest[f"ball_{s}"][0] * [1, 1, 0] for s in SIDES}
        self.heel = {s: self.ankle[s] * [1, 1, 0] + [0.0, 0.045, 0.0] for s in SIDES}
        self.hip = {s: self.rest[f"thigh_{s}"][0] for s in SIDES}
        self.knee = {s: self.rest[f"calf_{s}"][0] for s in SIDES}
        self.leg = self.length["thigh_l"] + self.length["calf_l"]


def _update():
    bpy.context.view_layer.update()


def _reset(arm):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)


def _rotate(arm, name, degrees):
    pb = arm.pose.bones[name]
    rest = arm.data.bones[name].matrix_local.to_3x3()
    pb.rotation_quaternion = (rest.inverted() @ _euler(degrees) @ rest).to_quaternion()


def _pelvis(arm, offset, degrees):
    rest = arm.data.bones["pelvis"].matrix_local
    head = rest.to_translation()
    arm.pose.bones["pelvis"].matrix = Matrix.Translation(head + Vector(offset)) @ _euler(degrees).to_4x4() @ Matrix.Translation(-head) @ rest


def _orient(arm, name, along, front):
    pb = arm.pose.bones[name]
    rest = np.array(arm.data.bones[name].matrix_local.to_3x3())
    rest_along = rest[:, 1]
    hint = np.array([0.0, -1.0, 0.0])
    rest_front = _unit(hint - (hint @ rest_along) * rest_along)
    along = _unit(along)
    front = _unit(front - (front @ along) * along)
    source = np.stack([np.cross(rest_along, rest_front), rest_along, rest_front], 1)
    target = np.stack([np.cross(along, front), along, front], 1)
    pb.matrix = Matrix.Translation(pb.head) @ Matrix((target @ source.T @ rest).tolist()).to_4x4()
    _update()


def _aim(arm, name, target):
    pb = arm.pose.bones[name]
    turn = (pb.tail - pb.head).normalized().rotation_difference((Vector(target) - pb.head).normalized()).to_matrix().to_4x4()
    pb.matrix = Matrix.Translation(pb.head) @ turn @ Matrix.Translation(-pb.head) @ pb.matrix
    _update()


def _leg(arm, body, side, ankle, pole, foot, toe, local):
    hip = np.array(arm.pose.bones[f"thigh_{side}"].head)
    upper, lower = body.length[f"thigh_{side}"], body.length[f"calf_{side}"]
    reach = np.asarray(ankle, float) - hip
    distance = min(np.linalg.norm(reach), (upper + lower) * 0.9995)
    direction = _unit(reach)
    bend = np.asarray(pole, float) - hip
    bend = _unit(bend - (bend @ direction) * direction)
    along = (upper * upper - lower * lower + distance * distance) / (2 * distance)
    knee = hip + direction * along + bend * np.sqrt(max(upper * upper - along * along, 0.0))
    _orient(arm, f"thigh_{side}", knee - hip, bend)
    _orient(arm, f"calf_{side}", hip + direction * distance - knee, bend)
    rest = arm.data.bones[f"foot_{side}"].matrix_local.to_3x3()
    world = _euler(foot) @ rest
    calf = arm.pose.bones[f"calf_{side}"]
    shin = calf.matrix.to_3x3() @ arm.data.bones[f"calf_{side}"].matrix_local.to_3x3().inverted() @ world
    pb = arm.pose.bones[f"foot_{side}"]
    pb.matrix = Matrix.Translation(pb.head) @ world.to_quaternion().slerp(shin.to_quaternion(), float(local)).to_matrix().to_4x4()
    _update()
    _rotate(arm, f"ball_{side}", (toe, 0.0, 0.0))


def _arm(arm, body, side, upper_dir, lower_dir):
    upper, lower = _unit(upper_dir), _unit(lower_dir)
    mirror = np.array([SIDES[side], 1.0, 1.0])
    natural = np.cross(upper * mirror, [1.0, 0.0, 0.0]) * mirror + [0.0, -0.3, 0.0]
    natural = _unit(natural - (natural @ upper) * upper)
    bend = lower - (lower @ upper) * upper
    bend -= 2 * min(0.0, bend @ natural) * natural
    lower = _unit((lower @ upper) * upper + bend)
    front = bend + natural * max(0.0, 0.5 - np.linalg.norm(bend))
    _orient(arm, f"upperarm_{side}", upper, front)
    elbow = np.array(arm.pose.bones[f"lowerarm_{side}"].head)
    _aim(arm, f"lowerarm_{side}", elbow + lower * body.length[f"lowerarm_{side}"])


def _reach(arm, body, side, target, pole):
    shoulder = np.array(arm.pose.bones[f"upperarm_{side}"].head)
    upper, lower = body.length[f"upperarm_{side}"], body.length[f"lowerarm_{side}"]
    reach = np.asarray(target, float) - shoulder
    distance = min(np.linalg.norm(reach), (upper + lower) * 0.999)
    direction = _unit(reach)
    bend = np.asarray(pole, float) - shoulder
    bend = _unit(bend - (bend @ direction) * direction)
    along = (upper * upper - lower * lower + distance * distance) / (2 * distance)
    elbow = shoulder + direction * along + bend * np.sqrt(max(upper * upper - along * along, 0.0))
    _arm(arm, body, side, elbow - shoulder, shoulder + direction * distance - elbow)


def _flatten(arm, side, weight):
    pb = arm.pose.bones[f"hand_{side}"]
    free = pb.matrix.to_quaternion()
    s = SIDES[side]
    _orient(arm, f"hand_{side}", np.array([s * 0.2, -1.0, -0.12]), np.array([-s, 0.0, 0.0]))
    pb.matrix = Matrix.Translation(pb.head) @ free.slerp(pb.matrix.to_quaternion(), weight).to_matrix().to_4x4()
    _update()


def _shrug(arm, side, elevation):
    s = SIDES[side]
    _rotate(arm, f"clavicle_{side}", (0.0, -s * elevation, 0.0))
    _update()


def apply(arm, body, pose):
    _reset(arm)
    _pelvis(arm, *pose["pelvis"])
    for name, degrees in pose["rotate"].items():
        _rotate(arm, name, degrees)
    _update()
    for side, leg in pose["legs"].items():
        _leg(arm, body, side, *leg)
    for side, (upper_dir, lower_dir) in pose["arms"].items():
        if f"clavicle_{side}" not in pose["rotate"]:
            _shrug(arm, side, SHRUG * max(0.0, _unit(upper_dir)[2]) ** 1.5)
        _arm(arm, body, side, upper_dir, lower_dir)
    for side, (target, pole, palm) in pose["reach"].items():
        _shrug(arm, side, SHRUG * max(0.0, _unit(np.asarray(target) - np.array(arm.pose.bones[f"upperarm_{side}"].head))[2]) ** 1.5)
        _reach(arm, body, side, target, pole)
        _flatten(arm, side, float(palm))
    for side, grip in pose["hands"].items():
        curl_fingers(arm, {f: tuple(r + (c - r) * grip for r, c in zip(RELAXED[f], FIST[f])) for f in RELAXED}, (side,))


def _shape(node):
    if isinstance(node, dict):
        return {k: _shape(v) for k, v in node.items()}
    if isinstance(node, tuple):
        return [_shape(v) for v in node]
    return int(np.size(node))


def _flat(node):
    if isinstance(node, dict):
        return np.concatenate([np.zeros(0)] + [_flat(v) for v in node.values()])
    if isinstance(node, tuple):
        return np.concatenate([_flat(v) for v in node])
    return np.ravel(np.asarray(node, float))


def _unflat(shape, values, i=0):
    if isinstance(shape, dict):
        out = {}
        for k, s in shape.items():
            out[k], i = _unflat(s, values, i)
        return out, i
    if isinstance(shape, list):
        items = []
        for s in shape:
            item, i = _unflat(s, values, i)
            items.append(item)
        return tuple(items), i
    return (values[i] if shape == 1 else values[i:i + shape]), i + shape


def monotone(times, values, loop):
    times, values = np.asarray(times, float), np.asarray(values, float)
    if loop:
        period = times[-1] - times[0]
        times = np.concatenate([[times[-2] - period], times, [times[1] + period]])
        values = np.concatenate([values[-2:-1], values, values[1:2]])
    secant = np.diff(values, axis=0) / np.diff(times)[:, None]
    slope = np.zeros_like(values)
    slope[1:-1] = np.where(secant[:-1] * secant[1:] > 0, (secant[:-1] + secant[1:]) / 2, 0.0)
    slope[0], slope[-1] = secant[0], secant[-1]
    flat = secant == 0
    a = np.where(flat, 0.0, slope[:-1] / np.where(flat, 1.0, secant))
    b = np.where(flat, 0.0, slope[1:] / np.where(flat, 1.0, secant))
    scale = np.where(a * a + b * b > 9, 3 / np.sqrt(np.maximum(a * a + b * b, 1e-12)), 1.0)
    slope[:-1] = np.where(flat, 0.0, scale * a * secant)
    slope[1:] = np.where(flat, 0.0, scale * b * secant)

    def at(t):
        if loop:
            t = times[1] + (t - times[1]) % period
        i = np.clip(np.searchsorted(times, t, side="right") - 1, 0, len(times) - 2)
        h = (times[i + 1] - times[i])[..., None]
        u = np.clip((t - times[i])[..., None] / h, 0, 1)
        return ((2 * u ** 3 - 3 * u ** 2 + 1) * values[i] + (u ** 3 - 2 * u ** 2 + u) * h * slope[i]
                + (-2 * u ** 3 + 3 * u ** 2) * values[i + 1] + (u ** 3 - u ** 2) * h * slope[i + 1])
    return at


def keyed(keys, loop=False):
    shape = _shape(keys[0][1])
    curve = monotone([k for k, _ in keys], [_flat(p) for _, p in keys], loop)
    return lambda t: _unflat(shape, curve(t))[0]


def step(body, side, forward=0.0, lift=0.0, roll=0.0, yaw=0.0, track=1.0):
    s = SIDES[side]
    ankle = body.ankle[side]
    pivot = body.ball[side] if roll > 0 else body.heel[side]
    turn = np.array(_euler((roll, 0.0, s * yaw)))
    placed = pivot + turn @ (ankle - pivot) + [ankle[0] * (track - 1), -forward, lift]
    toe = -max(roll, 0.0) * float(np.clip(1 - lift / 0.03, 0, 1))
    return placed, (roll, 0.0, s * yaw), toe


def leg(body, side, forward=0.0, lift=0.0, roll=0.0, yaw=0.0, track=1.0, knee=(0.0, -0.7, 0.35)):
    ankle, foot, toe = step(body, side, forward, lift, roll, yaw, track)
    return ankle, ankle + np.asarray(knee) * [SIDES[side], 1, 1], foot, toe, 0.0


def hip_at(body, side, pelvis):
    offset, degrees = pelvis
    head = body.rest["pelvis"][0]
    return head + np.asarray(offset) + np.array(_euler(degrees)) @ (body.hip[side] - head)


def swing(body, side, pitch, knee, point, hip):
    p, k = np.radians(pitch), np.radians(knee)
    thigh = np.array([0.0, -np.sin(p), -np.cos(p)])
    front = np.array([0.0, -np.cos(p), np.sin(p)])
    shin = thigh * np.cos(k) - front * np.sin(k)
    knee_point = hip + thigh * body.length[f"thigh_{side}"]
    return knee_point + shin * body.length[f"calf_{side}"], knee_point + front * 0.5, (point, 0.0, 0.0), 0.0, 1.0


def blend(a, b, w):
    return _unflat(_shape(a), _flat(a) * (1 - w) + _flat(b) * w)[0]


def arms(swing=0.0, out=0.24, bend=18.0):
    return {side: (_rx(swing * s, (s * out, 0.0, -1.0)), _rx(swing * s - bend, (s * out * 0.55, 0.0, -1.0))) for side, s in SIDES.items()}


def _deformed(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    co = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    evaluated.to_mesh_clear()
    return co.reshape(-1, 3) @ np.array(obj.matrix_world)[:3, :3].T + np.array(obj.matrix_world)[:3, 3]


def _faces(obj):
    return [tuple(p.vertices) for p in obj.data.polygons]


class Clearance:
    def __init__(self, body, garments, margin):
        self.body, self.garments, self.margin = body, garments, margin
        names, w = read_weights(body)
        faces = _faces(body)
        self.probe, self.faces = {}, {}
        for side in SIDES:
            limb = w[:, [j for j, n in enumerate(names) if n.startswith(LIMB) and n.endswith(f"_{side}")]].sum(1)
            distal = w[:, [j for j, n in enumerate(names) if n.startswith(LIMB[2:9]) and n.endswith(f"_{side}")]].sum(1)
            self.probe[side] = np.nonzero(distal > 0.5)[0]
            self.faces[side] = [f for f in faces if limb[list(f)].max() < 0.05]
        self.garment_faces = [_faces(g) for g in garments]

    def push(self, side):
        co = _deformed(self.body)
        trees = [BVHTree.FromPolygons(co.tolist(), self.faces[side])]
        trees += [BVHTree.FromPolygons(_deformed(g).tolist(), f) for g, f in zip(self.garments, self.garment_faces)]
        points, pushes = [], []
        for p in co[self.probe[side]]:
            for tree in trees:
                location, normal, _, _ = tree.find_nearest(Vector(p), 0.04)
                if location is None:
                    continue
                gap = (p - np.array(location)) @ np.array(normal)
                if gap < self.margin:
                    points.append(p)
                    pushes.append(np.array(normal) * (self.margin - gap))
        if not points:
            return None
        return np.mean(points, 0), np.max(np.linalg.norm(pushes, axis=1)) * _unit(np.sum(pushes, 0))


def _swing_arm(arm, side, rotation):
    angle = np.linalg.norm(rotation)
    if angle < 1e-9:
        return
    pb = arm.pose.bones[f"upperarm_{side}"]
    turn = Matrix.Rotation(angle, 4, Vector(rotation / angle))
    pb.matrix = Matrix.Translation(pb.head) @ turn @ Matrix.Translation(-pb.head) @ pb.matrix
    _update()


def _correction(arm, clearance, side, iterations=6):
    total = np.zeros(3)
    shoulder = np.array(arm.pose.bones[f"upperarm_{side}"].head)
    for _ in range(iterations):
        hit = clearance.push(side)
        if hit is None:
            break
        centre, push = hit
        lever = centre - shoulder
        rotation = np.cross(lever, push) / (lever @ lever)
        _swing_arm(arm, side, rotation)
        total += rotation
    return total


def _smooth(values, loop, reach=4, sigma=2.0):
    count = len(values)
    index = lambda i: i % count if loop else int(np.clip(i, 0, count - 1))
    norms = np.linalg.norm(values, axis=1)
    dilated = np.array([values[max((index(i + k) for k in range(-reach, reach + 1)), key=lambda j: norms[j])] for i in range(count)])
    kernel = np.exp(-0.5 * (np.arange(-3 * sigma, 3 * sigma + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    offsets = np.arange(-3 * sigma, 3 * sigma + 1).astype(int)
    return np.array([sum(k * dilated[index(i + o)] for k, o in zip(kernel, offsets)) for i in range(count)])


def _add(rotate, name, degrees):
    return {**rotate, name: tuple(np.add(rotate[name], degrees))}


def secondary(pose_at, duration):
    h = 2.0 / FPS
    period = duration / max(1, round(duration / 3.6))

    def pose(t):
        p = pose_at(t)
        before, after = (np.asarray(pose_at(t + d)["pelvis"][0]) for d in (-h, h))
        accel = (before + after - 2 * np.asarray(p["pelvis"][0])) / (h * h)
        lumbar = -LUMBAR * p["pelvis"][1][0]
        bounce = float(np.clip(OVERLAP * accel[2], -6.0, 6.0))
        sway = float(np.clip(OVERLAP * accel[0], -4.0, 4.0))
        breath = np.sin(2 * np.pi * t / period)
        look = np.add(p["rotate"]["head"], p["rotate"]["neck_01"]) * FOLLOW
        rotate = _add(p["rotate"], "spine_01", tuple(np.add((0.6 * lumbar + 0.5 * bounce, 0.5 * sway, 0.0), look / 3)))
        rotate = _add(rotate, "spine_02", tuple(2 * look / 3))
        rotate = _add(rotate, "neck_01", tuple(-look))
        rotate = _add(rotate, "spine_02", (0.4 * lumbar + 0.5 * bounce - 1.2 * breath, 0.5 * sway, 0.0))
        rotate = _add(rotate, "neck_01", (-0.6 * bounce, -0.5 * sway, 0.0))
        return {**p, "rotate": rotate}
    return pose


def _exertion(heights, limbs):
    lift = np.abs(np.gradient(np.gradient(heights))) * FPS * FPS
    turn = np.array([max(a.rotation_difference(b).angle for a, b in zip(now, after)) for now, after in zip(limbs, limbs[1:] + limbs[:1])]) * FPS
    raw = np.maximum(lift / EFFORT["lift"], (turn - EFFORT["calm"]) / EFFORT["turn"])
    return _smooth(np.clip(raw, 0, 1)[:, None], loop=True, reach=3, sigma=2.0)[:, 0]


def _mirror(rotation):
    return rotation * [1.0, -1.0, -1.0]


def record(arm, body, name, duration, pose_at, symmetric, clearance, samples):
    if name not in ("Run", "Leap"):
        pose_at = secondary(pose_at, duration)
    frames = range(int(round(duration * FPS)) + 1)
    clearance_frames = frames[:-1] if name == "Run" else frames
    corrections = {side: [] for side in SIDES}
    for frame in clearance_frames:
        apply(arm, body, pose_at(frame / FPS))
        for side in SIDES:
            corrections[side].append(_correction(arm, clearance, side))
    corrections = {side: _smooth(np.array(c), loop=True) for side, c in corrections.items()}
    if symmetric:
        mirrored = _mirror(corrections["r"])
        left = np.where((np.linalg.norm(corrections["l"], axis=1) >= np.linalg.norm(mirrored, axis=1))[:, None], corrections["l"], mirrored)
        corrections = {"l": left, "r": _mirror(left)}
    print("CLEARANCE", name, {side: round(float(np.degrees(np.linalg.norm(c, axis=1).max())), 1) for side, c in corrections.items()})
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = action
    previous = {}
    heights, limbs = [], []
    for frame in frames:
        apply(arm, body, pose_at(frame / FPS))
        for side in SIDES:
            _swing_arm(arm, side, corrections[side][frame % len(clearance_frames)])
        if frame % 5 == 0:
            samples.append([np.array(bone.matrix @ bone.bone.matrix_local.inverted())[:3] for bone in arm.pose.bones])
        heights.append(arm.pose.bones["pelvis"].head.z)
        limbs.append([arm.pose.bones[f"{b}_{s}"].matrix.to_quaternion() for b in EXERTION_BONES for s in SIDES])
        for pb in arm.pose.bones:
            q = pb.rotation_quaternion.copy()
            if pb.name in previous and previous[pb.name].dot(q) < 0:
                q.negate()
            pb.rotation_quaternion = q
            previous[pb.name] = q
            pb.keyframe_insert("rotation_quaternion", frame=frame, group=pb.name)
        arm.pose.bones["pelvis"].keyframe_insert("location", frame=frame, group="pelvis")
    effort = _exertion(np.array(heights), limbs)
    action["exertion"] = (effort * (0.22 if name == "Sway" else 1)).tolist()
    return action


def idle(body):
    def pose(t):
        lean = np.cos(2 * np.pi * t / 8.0)
        breath = np.sin(2 * np.pi * t / 4.0)
        free = {"l": max(lean, 0.0) ** 0.8, "r": max(-lean, 0.0) ** 0.8}
        legs = {side: leg(body, side, forward=0.07 * free[side], roll=12 * free[side], yaw=6 + 12 * free[side], track=1.45 + 0.15 * free[side]) for side in SIDES}
        swing = {"l": (_rx(2 + breath, (0.26, 0.02, -1.0)), _rx(-14 - 3 * free["l"], (0.1, 0.0, -1.0))),
                 "r": ((-0.62, 0.1 + 0.02 * breath, -0.78), (0.58, -0.3, -0.58))}
        return {"pelvis": ((-0.03 * lean, 0.0, -0.012 * abs(lean)), (0.0, 5.0 * lean, 5.0 * lean)),
                "rotate": {"spine_01": (0.0, -2.0 * lean, -2.0 * lean), "spine_02": (-1.2 * breath, -2.5 * lean, -2.0 * lean),
                           "spine_03": (-1.0 * breath, -1.5 * lean, 0.0), "neck_01": (2.0, 2.0 * lean, 0.0),
                           "head": (2.0 + 1.5 * np.sin(2 * np.pi * t / 4 + 1.0), 3.0 * lean, 16.0 * np.sin(2 * np.pi * t / 8 + 0.6) ** 3)},
                "legs": legs, "arms": swing, "reach": {}, "hands": {"l": 0.1, "r": 0.35}}
    return 8.0, pose, 0.0


def sway(body):
    duration = 4.0
    legs = {side: leg(body, side, yaw=9, track=1.55) for side in SIDES}

    def pose(t):
        phase = 2 * np.pi * t / duration

        def tilt(delay):
            angle = phase - 2 * np.pi * delay / duration
            return 0.78 * np.sin(angle) + 0.22 * np.sin(3 * angle - 0.6)

        hips, ribs, shoulders = tilt(0.23), tilt(0.13), tilt(0.09)
        rebound = np.sin(4 * phase - 0.4)
        pelvis = ((-0.053 * hips, 0.012 * np.cos(2 * phase), -0.024 + 0.014 * rebound),
                  (-3 + 2.8 * np.cos(4 * phase), -6 * hips, 6 * hips))
        rotate = {"spine_01": (1 - 2.5 * rebound, 5 * hips, -2 * hips),
                  "spine_02": (1.4 * rebound, 5 * ribs, -3 * ribs),
                  "spine_03": (0.0, 3 * shoulders, -3 * shoulders),
                  "neck_01": (1.5, 3 * tilt(0.04), 4.0 * shoulders),
                  "head": (2 + 3 * np.cos(2 * phase), 7 * tilt(0), 9 * np.cos(phase))}
        swing = {side: ((sign * 0.35 - 0.19 * tilt(0.20), 0.06 + sign * 0.12 * ribs, -1.0),
                        (sign * 0.18 - 0.23 * tilt(0.31), -0.19 + sign * 0.12 * hips, -1.0))
                 for side, sign in SIDES.items()}
        return {"pelvis": pelvis, "rotate": rotate, "legs": legs, "arms": swing,
                "reach": {}, "hands": {"l": 0.06, "r": 0.06}}

    return duration, pose, 0.0


def _gait(body, duration, stride, keys, pelvis, spine, arm_swing, grip, track):
    foot = monotone([k[0] for k in keys], [k[1:] for k in keys], loop=True)
    planted = next(i for i, k in enumerate(keys) if k[2] > 0) - 1
    speed = stride * (keys[0][1] - keys[planted][1]) / ((keys[planted][0] - keys[0][0]) * duration)

    def pose(t):
        p = (t / duration) % 1.0
        legs = {}
        for side, phase in (("l", p), ("r", (p + 0.5) % 1.0)):
            forward, lift, roll, knee_up = foot(phase)
            legs[side] = leg(body, side, forward * stride, lift, roll, yaw=7, track=track, knee=(0.12, -0.7, 0.35 + knee_up))
        swing = np.cos(2 * np.pi * (p - 0.06))
        return {"pelvis": pelvis(p), "rotate": spine(p, swing), "legs": legs, "arms": arm_swing(swing), "reach": {}, "hands": {"l": grip, "r": grip}}
    return duration, pose, speed


def walk(body):
    keys = [(0.0, 0.5, 0.0, -16.0, 0.0), (0.1, 0.34, 0.0, 0.0, 0.0), (0.3, 0.0, 0.0, 0.0, 0.0), (0.45, -0.24, 0.0, 6.0, 0.0),
            (0.6, -0.5, 0.0, 42.0, 0.2), (0.7, -0.38, 0.07, 28.0, 0.5), (0.82, 0.02, 0.085, 2.0, 0.4), (0.93, 0.42, 0.025, -12.0, 0.1),
            (1.0, 0.5, 0.0, -16.0, 0.0)]

    def pelvis(p):
        return ((0.024 * np.sin(2 * np.pi * (p - 0.05)), 0.0, -0.022 + 0.012 * np.cos(4 * np.pi * (p - 0.3))),
                (3.0, -5.0 * np.sin(2 * np.pi * (p - 0.05)), -7.0 * np.cos(2 * np.pi * p)))

    def spine(p, swing):
        return {"spine_01": (1.0, 2.0 * np.sin(2 * np.pi * (p - 0.05)), 3.5 * np.cos(2 * np.pi * p)),
                "spine_02": (1.0, 1.5 * np.sin(2 * np.pi * (p - 0.05)), 4.0 * np.cos(2 * np.pi * p)),
                "spine_03": (0.0, 0.0, 2.0 * np.cos(2 * np.pi * p)), "neck_01": (-1.0, -1.5 * np.sin(2 * np.pi * (p - 0.05)), -4.0 * np.cos(2 * np.pi * p)),
                "head": (0.5 * np.cos(4 * np.pi * (p - 0.3)), 0.0, -2.5 * np.cos(2 * np.pi * p))}

    def swing_arms(swing):
        return {side: (_rx(17 * s * swing, (s * 0.25, 0.0, -1.0)), _rx(17 * s * swing - 16 - 18 * max(0.0, -s * swing), (s * 0.12, 0.0, -1.0)))
                for side, s in SIDES.items()}
    return _gait(body, 1.08, 0.66, keys, pelvis, spine, swing_arms, 0.15, 0.72)


def _drive(rotate, side, extension, follow):
    sign = SIDES[side]
    rotate[f"clavicle_{side}"] = (0, sign * (3 * extension - 1), sign * 5 * extension)
    rotate[f"hand_{side}"] = (4 + 6 * follow, sign * (3 - 4 * follow), sign * (-4 + 5 * follow))


def run(body):
    period, speed = 20, 3.95
    front = 0.296
    contact = [(f, front - speed * f / FPS, 0, roll, 0.47) for f, roll in enumerate((3, 1.5, 0.5, 2, 9, 24, 46))]
    keys = contact + [(7, -0.590, 0.095, 61, 0.49), (8, -0.620, 0.225, 76, 0.56), (10, -0.520, 0.415, 84, 0.62),
                      (12, -0.245, 0.386, 67, 0.61), (14, 0.070, 0.271, 43, 0.57), (16, 0.333, 0.156, 17, 0.53),
                      (18, 0.418, 0.095, 1, 0.47), (19, 0.381, 0.049, 2, 0.47), (period, *contact[0][1:])]
    foot = monotone([k[0] for k in keys], [k[1:] for k in keys], loop=True)

    def pose(t):
        frame = t * FPS % period
        phase = frame * 2 * np.pi / period
        compression = np.cos(2 * (phase - 0.3 * np.pi))
        shift = np.cos(phase - 0.62)
        twist = np.cos(phase + 0.58)
        pelvis = ((0.021 * shift, 0, -0.056 - 0.036 * compression), (15 + 2 * compression, -5 * shift, -11 * twist))
        rib = np.cos(phase + 0.43)
        shoulder = np.cos(phase + 0.24)
        recoil = np.cos(2 * (phase - 0.4 * np.pi))
        rotate = {"spine_01": (-3 - compression + 1.6 * recoil, 3 * shift, 7 * rib),
                  "spine_02": (4 + 1.2 * recoil, 3.5 * shift, 9 * rib),
                  "spine_03": (-1 - 0.8 * recoil, 1.5 * shift, 6 * shoulder),
                  "neck_01": (-7 - compression - 0.8 * recoil, -1.7 * shift, -7 * shoulder),
                  "head": (-4 - 0.4 * recoil, -1.3 * shift, -3 * rib)}
        legs, arms, hands = {}, {}, {}
        for side, sign in SIDES.items():
            forward, lift, roll, track = foot(frame + (period / 2 if side == "r" else 0))
            legs[side] = leg(body, side, forward, lift, roll, yaw=4, track=track, knee=(0.012, -1, 0))
            drive = sign * np.cos(phase + 0.54)
            forearm = sign * np.cos(phase + 0.28)
            follow = sign * np.sin(phase + 0.12)
            _drive(rotate, side, drive, follow)
            arms[side] = (_rx(14 + 46 * drive, (sign * (0.32 + 0.12 * drive), 0, -1)),
                          _rx(-85 + 61 * forearm, (sign * (-0.14 + 0.27 * forearm - 0.07 * follow), 0, -1)))
            hands[side] = 0.26 - 0.09 * forearm + 0.04 * follow
        return {"pelvis": pelvis, "rotate": rotate, "legs": legs, "arms": arms, "reach": {}, "hands": hands}
    return period / FPS, pose, speed


LEAP = {"launch": 12 / FPS, "land": 28 / FPS, "exit": 30 / FPS}


def leap(body):
    _, stride, speed = run(body)
    start, end = LEAP["launch"], LEAP["land"]
    load = monotone([6, 9, 10, 11, 12], [[-0.045], [-0.181], [-0.176], [-0.121], [-0.042]], loop=False)
    absorb = monotone([28, 29, 30, 31, 33, 35], [[-0.042], [-0.116], [-0.161], [-0.172], [-0.091], [-0.025]], loop=False)
    leading = monotone([6, 8, 10, 13, 17, 21, 24, 27, 28],
                       [[16, 110, 84], [47, 126, 67], [68, 109, 46], [80, 90, 29], [84, 76, 22],
                        [75, 58, 14], [58, 36, 7], [34, 20, 2], [26, 21, 3]], loop=False)
    trailing = monotone([12, 14, 17, 21, 25, 28, 31],
                        [[-19, 17, 46], [-23, 40, 62], [-17, 73, 78], [-8, 97, 90],
                         [1, 108, 91], [16, 110, 84], [64, 124, 49]], loop=False)
    gesture = monotone([6, 9, 13, 18, 24, 28, 31, 35],
                       [[17, 1, 15, -90, 10, -70], [26, 0, 29, -63, 2, -92],
                        [13, 12, 62, -5, -50, -136], [9, 16, 66, 27, -56, -134],
                        [12, 11, 55, 16, -36, -118], [16, 7, 42, -18, -23, -100],
                        [28, 1, 21, -48, -1, -70], [14, -8, -20, -121, 55, -29]], loop=False)
    balance = monotone([6, 10, 14, 18, 24, 27, 30, 34],
                       [[13, 4, 0], [24, 7, -1], [14, 3, 0.8], [11, 3, 1],
                        [13, 6, 0.4], [17, 8, 0], [24, 7, -0.8], [15, 4, 0]], loop=False)

    def pose(t):
        frame = t * FPS
        grounded = stride(t + 4 / FPS if t <= start else t - end)
        if frame <= 6 or frame >= 35:
            return grounded
        rise = min(1.0, (frame - 6) / 5, (35 - frame) / 5)
        mix = rise * rise * (3 - 2 * rise)
        if t < start:
            z = load(frame)[0]
        elif t <= end:
            z = -0.042 + 4.905 * (t - start) * (end - t)
        else:
            z = absorb(frame)[0]
        lean, twist, left, wrist_l, right, wrist_r = gesture(frame)
        chest, gaze, follow = balance(frame)
        pelvis = ((-0.028 * np.cos(np.pi * (t - start) / (end - start)), 0, z), (lean, 2, -twist))
        rotate = {"spine_01": (0.6 * (chest - lean) - 2, -2, 0.6 * twist),
                  "spine_02": (0.4 * (chest - lean) + 3, -1, 0.8 * twist),
                  "spine_03": (-1, 0, 0.6 * twist), "neck_01": (0.6 * (gaze - chest), 1, -0.6 * twist),
                  "head": (0.4 * (gaze - chest), 0, -0.4 * twist)}
        _drive(rotate, "l", (left - 14) / 46, follow)
        _drive(rotate, "r", (right - 14) / 46, -follow)
        arms = {"l": (_rx(left, (0.41, 0, -1)), _rx(wrist_l, (0.14, 0, -1))),
                "r": (_rx(right, (-0.30, 0, -1)), _rx(wrist_r, (-0.08 - 0.007 * right, 0, -1)))}
        legs = grounded["legs"].copy()
        for side, angles in (("l", leading), ("r", trailing)):
            if (side == "l" and t < end) or (side == "r" and t > start):
                ankle, pole, foot, toe, _ = swing(body, side, *angles(frame), hip_at(body, side, pelvis))
                legs[side] = ankle, pole, foot, toe, 0.0
        return blend(grounded, {"pelvis": pelvis, "rotate": rotate, "legs": legs, "arms": arms,
                                "reach": {}, "hands": {"l": 0.17 - 0.12 * follow, "r": 0.23 - 0.12 * follow}}, mix)
    return 52 / FPS, pose, speed


def jump(body, duration=1.8):
    g, launch, flight = 9.81, 0.5, 0.5
    speed = g * flight / 2
    height = monotone([0.0, 0.12, 0.36, launch], [[0.0], [-0.03], [-0.25], [0.02]], loop=False)
    settle = monotone([launch + flight, launch + flight + 0.16, launch + flight + 0.5, duration], [[0.02], [-0.27], [0.0], [0.0]], loop=False)

    def z_at(t):
        if t < launch:
            return float(height(t)[0])
        if t < launch + flight:
            u = t - launch
            return 0.02 + speed * u - 0.5 * g * u * u
        return float(settle(t)[0])

    def pose(t):
        z = z_at(t)
        crouch = np.clip(-z / 0.27, 0, 1)
        air = max(z - 0.02, 0.0)
        push = np.clip((t - launch + 0.1) / 0.1, 0, 1) * np.clip((launch + 0.12 - t) / 0.12, 0, 1)
        land = np.clip((t - launch - flight + 0.03) / 0.05, 0, 1) * np.clip((launch + flight + 0.1 - t) / 0.07, 0, 1)
        reach = np.clip((t - 0.32) / 0.2, 0, 1) * np.clip((launch + flight + 0.15 - t) / 0.25, 0, 1)
        legs = {side: leg(body, side, forward=-0.04 * crouch, lift=air * 0.75, roll=38 * push + 22 * land + 30 * air / 0.3, yaw=8, track=1.08,
                          knee=(0.0, -0.8, 0.2)) for side in SIDES}
        for side, value in legs.items():
            legs[side] = value[:4] + (float(np.clip(air / 0.08, 0, 1)) * 0.8,)
        swing = {side: (_rx(-158 * reach + 40 * crouch * (1 - reach), (s * 0.34, 0.0, -1.0)), _rx(-165 * reach + 25 * crouch - 12, (s * 0.25, 0.0, -1.0)))
                 for side, s in SIDES.items()}
        return {"pelvis": ((0.0, 0.07 * crouch, z), (22 * crouch - 4 * reach, 0.0, 0.0)),
                "rotate": {"spine_01": (12 * crouch, 0, 0), "spine_02": (8 * crouch - 5 * reach, 0, 0), "neck_01": (-14 * crouch + 4 * reach, 0, 0), "head": (-6 * crouch, 0, 0)},
                "legs": legs, "arms": swing, "reach": {}, "hands": {"l": 0.2 * (1 - reach), "r": 0.2 * (1 - reach)}}
    return duration, pose, 0.0


def squat(body):
    legs = {side: leg(body, side, yaw=24, track=1.5, knee=(0.3, -0.9, 0.3)) for side in SIDES}

    def key(drop, back, tilt, chest, head, arm_pose, grip):
        return {"pelvis": ((0.0, back, -drop), (tilt, 0.0, 0.0)), "rotate": {"spine_01": (chest, 0, 0), "spine_02": (chest * 0.7, 0, 0), "neck_01": (head, 0, 0), "head": (head * 0.7, 0, 0)},
                "legs": legs, "arms": arm_pose, "reach": {}, "hands": {"l": grip, "r": grip}}
    forward = {side: ((s * 0.16, -1.0, -0.12), (s * 0.08, -1.0, -0.02)) for side, s in SIDES.items()}
    stand = key(0.0, 0.0, 0.0, 0.0, 2.0, arms(0.0, 0.26, 16), 0.1)
    deep = key(body.leg * 0.6, 0.05, 12, 16, -20, forward, 0.1)
    bottom = key(body.leg * 0.61, 0.055, 12, 17, -21, forward, 0.1)
    return 3.2, keyed([(0.0, stand), (1.35, deep), (1.8, bottom), (2.95, stand), (3.2, stand)], loop=True), 0.0


def split(body):
    hip_height = body.hip["l"][2] - body.ankle["l"][2]
    shoulder_pole = {side: np.array([s * 0.9, 0.6, 1.4]) for side, s in SIDES.items()}

    def spread(drop, lean, back, hands):
        legs = {}
        height = max(hip_height - drop, 0.02)
        width = np.sqrt(max((body.leg * 0.99) ** 2 - height ** 2, 0.0))
        open_ = np.clip(width / body.leg, 0, 1)
        for side, s in SIDES.items():
            ankle = np.array([body.hip[side][0] + s * width, body.hip[side][1] - 0.02, body.ankle[side][2]])
            pole = np.array([body.hip[side][0] + s * width * 0.5, body.hip[side][1] - 0.4 * (1 - open_), 0.3 + 0.6 * open_])
            legs[side] = (ankle, pole, (-60.0 * open_ ** 2, 0.0, s * (12 + 70 * open_ ** 2)), 0.0, 0.0)
        hip = body.hip["l"]
        spots = [np.array([hip[0] + 0.05, hip[1] - 0.17, hip[2] - drop - 0.16]), np.array([hip[0] + width * 0.4, hip[1] - 0.11, hip[2] - drop + 0.14]),
                 np.array([0.17, -0.3, 0.075]), np.array([0.2, -0.13, 0.075])]
        target = sum(w * spot for w, spot in zip(hands, spots)) / sum(hands)
        palm = (hands[2] + hands[3]) / sum(hands)
        reach = {side: (target * [s, 1, 1], shoulder_pole[side], palm) for side, s in SIDES.items()}
        return {"pelvis": ((0.0, 0.02 + back, -drop), (4 + lean, 0.0, 0.0)), "rotate": {"spine_01": (4 + lean * 0.6, 0, 0), "spine_02": (2 + lean * 0.4, 0, 0), "neck_01": (-6 - lean * 0.5, 0, 0), "head": (-4, 0, 0)},
                "legs": legs, "arms": {}, "reach": reach, "hands": {"l": 0.05 * (1 - palm), "r": 0.05 * (1 - palm)}}
    floor = hip_height - 0.09
    stand = spread(0.0, -2, 0.0, (1.0, 0.0, 0.0, 0.0))
    settle = spread(0.025, 2, 0.0, (1.0, 0.0, 0.0, 0.0))
    wide = spread(0.1, 8, 0.0, (1.0, 0.25, 0.0, 0.0))
    low = spread(floor * 0.6, 14, 0.0, (0.2, 1.0, 0.0, 0.0))
    down = spread(floor, 2, 0.0, (0.0, 0.2, 0.0, 1.0))
    reaching = spread(floor * 0.85, 16, 0.0, (0.0, 0.3, 1.0, 0.0))
    lean = spread(floor, 30, 0.0, (0.0, 0.0, 1.0, 0.0))
    planted = spread(floor, 16, 0.0, (0.0, 0.0, 1.0, 0.0))
    loaded = spread(floor * 0.97, 32, -0.02, (0.0, 0.0, 1.0, 0.0))
    extended = spread(floor * 0.5, 24, 0.07, (0.0, 0.0, 1.0, 0.0))
    released = spread(floor * 0.2, 12, 0.03, (0.7, 0.3, 0.0, 0.0))
    return 5.6, keyed([(0.0, stand), (0.8, wide), (1.6, low), (1.95, reaching), (2.35, down), (2.8, lean), (3.3, planted), (3.85, loaded), (4.1, extended),
                       (4.4, released), (4.85, settle), (5.2, stand), (5.6, stand)], loop=True), 0.0


def kick(body):
    guard_arms = {side: ((s * 0.25, -0.55, -0.8), (-s * 0.12, -0.45, 0.88)) for side, s in SIDES.items()}
    kick_arms = {"l": guard_arms["l"], "r": ((-0.45, 0.45, -1.0), (-0.3, 0.3, -1.0))}
    support = leg(body, "l", forward=0.0, yaw=10, track=1.05, knee=(0.1, -0.9, 0.35))
    planted = leg(body, "r", forward=-0.12, roll=10, yaw=16, track=1.1)
    times = [0.0, 0.2, 0.3, 0.42, 0.56, 0.68, 0.8, 0.92, 1.05, 1.15, 1.4, 1.9]
    angles = monotone(times, [[0, 15, 0], [0, 15, 0], [35, 70, 15], [100, 115, 30], [150, 6, 45], [155, 4, 45], [140, 95, 35], [95, 118, 28],
                              [35, 60, 12], [0, 15, 0], [0, 15, 0], [0, 15, 0]], loop=True)
    airborne = monotone(times, [[0], [0], [1], [1], [1], [1], [1], [1], [1], [0], [0], [0]], loop=True)
    body_keys = monotone(times, [[0, 0, 0], [3, 4, -0.015], [-3, 0, -0.01], [-8, -2, -0.015], [-15, -4, -0.02], [-16, -4, -0.02], [-11, -3, -0.02],
                                 [-6, -1, -0.015], [-1, 1, -0.01], [3, 4, -0.015], [1, 1, -0.005], [0, 0, 0]], loop=True)
    kick_amount = monotone(times, [[0], [0], [0.2], [0.6], [1], [1], [0.8], [0.5], [0.2], [0], [0], [0]], loop=True)

    def pose(t):
        pitch, knee, point = angles(t)
        tilt, lean, bounce = body_keys(t)
        reach = float(np.clip(kick_amount(t)[0], 0, 1))
        pelvis = ((0.03, -0.01 * reach, -0.05 + bounce), (tilt, 0.0, 6.0))
        right = blend(planted, swing(body, "r", pitch, knee, point, hip_at(body, "r", pelvis)), float(np.clip(airborne(t)[0], 0, 1)))
        arm_pose = {"l": guard_arms["l"], "r": blend(guard_arms["r"], kick_arms["r"], reach)}
        return {"pelvis": pelvis,
                "rotate": {"spine_01": (lean, 0, -4), "spine_02": (lean * 0.7, 0, -4), "neck_01": (-lean * 0.8, 0, 3), "head": (-lean * 0.5, 0, 2)},
                "legs": {"l": support, "r": right}, "arms": arm_pose, "reach": {}, "hands": {"l": 1.0, "r": 1.0}}
    return 1.9, pose, 0.0


def _crouched(body, drop, lean):
    return {"pelvis": ((0.0, 0.06 * drop / 0.3, -body.leg * drop), (lean, 0.0, 0.0)),
            "rotate": {"spine_01": (lean * 0.6, 0, 0), "spine_02": (lean * 0.4, 0, 0), "neck_01": (-lean * 0.9, 0, 0), "head": (-lean * 0.5, 0, 0)}}


def crouch(body):
    legs = {"l": leg(body, "l", forward=0.08, yaw=20, track=1.4, knee=(0.35, -0.9, 0.3)), "r": leg(body, "r", forward=-0.06, roll=14, yaw=24, track=1.4, knee=(0.35, -0.9, 0.3))}
    ready = {side: ((s * 0.32, -0.55, -0.78), (s * 0.08, -0.95, -0.2)) for side, s in SIDES.items()}

    def pose(t):
        breath = np.sin(2 * np.pi * t / 3.0)
        low = _crouched(body, 0.3 + 0.006 * breath, 20.0)
        low["rotate"]["spine_02"] = (8.0 - 1.5 * breath, 0, 0)
        return {**low, "legs": legs, "arms": ready, "reach": {}, "hands": {"l": 0.5, "r": 0.5}}
    return 3.0, pose, 0.0


def sneak(body):
    keys = [(0.0, 0.5, 0.0, -10.0, 0.0), (0.2, 0.2, 0.0, 0.0, 0.0), (0.4, -0.15, 0.0, 8.0, 0.0), (0.6, -0.5, 0.0, 30.0, 0.1),
            (0.72, -0.34, 0.05, 20.0, 0.35), (0.86, 0.1, 0.06, 0.0, 0.3), (0.95, 0.42, 0.02, -8.0, 0.1), (1.0, 0.5, 0.0, -10.0, 0.0)]

    def pelvis(p):
        low = _crouched(body, 0.28 + 0.01 * np.cos(4 * np.pi * (p - 0.3)), 18.0)["pelvis"]
        return ((0.03 * np.sin(2 * np.pi * (p - 0.05)), low[0][1], low[0][2]), (18.0, -4.0 * np.sin(2 * np.pi * (p - 0.05)), -8.0 * np.cos(2 * np.pi * p)))

    def spine(p, swing):
        low = _crouched(body, 0.28, 18.0)["rotate"]
        return {**low, "spine_02": (low["spine_02"][0], 0.0, 5.0 * np.cos(2 * np.pi * p)), "head": (low["head"][0], 0.0, -3.0 * np.cos(2 * np.pi * p))}

    def swing_arms(swing):
        return {side: (_rx(14 * s * swing, (s * 0.32, -0.45, -0.85)), _rx(14 * s * swing - 50, (s * 0.1, -0.3, -1.0))) for side, s in SIDES.items()}
    return _gait(body, 1.3, 0.44, keys, pelvis, spine, swing_arms, 0.45, 1.25)


def punch(body):
    legs = {"l": leg(body, "l", forward=0.14, yaw=12, track=1.3), "r": leg(body, "r", forward=-0.12, roll=16, yaw=30, track=1.3)}
    guard = {side: ((s * 0.3, -0.5, -0.8), (-s * 0.15, -0.45, 0.88)) for side, s in SIDES.items()}

    def key(twist, right, lunge):
        arms_pose = {"l": guard["l"], "r": right}
        return {"pelvis": ((0.0, -0.03 * lunge, -0.02 - 0.015 * lunge), (4.0 + 4 * lunge, 0.0, 0.0)),
                "rotate": {"spine_01": (2.0, 0, twist * 0.3), "spine_02": (2.0 + 3 * lunge, 0, twist * 0.35), "spine_03": (0.0, 0, twist * 0.35),
                           "neck_01": (-2.0, 0, -twist * 0.55), "head": (-2.0 - 2 * lunge, 0, -twist * 0.35)},
                "legs": legs, "arms": arms_pose, "reach": {}, "hands": {"l": 1.0, "r": 1.0}}
    rest = key(0.0, guard["r"], 0.0)
    cocked = key(-8.0, ((-0.34, -0.25, -0.9), (0.12, -0.35, 0.93)), 0.0)
    thrown = key(26.0, ((0.1, -1.0, 0.06), (0.08, -1.0, 0.1)), 1.0)
    return 0.8, keyed([(0.0, rest), (0.1, cocked), (0.2, thrown), (0.3, thrown), (0.52, rest), (0.8, rest)], loop=True), 0.0


MOTIONS = {"Idle": (idle, False), "Sway": (sway, False), "Walk": (walk, False), "Run": (run, False), "Crouch": (crouch, False), "Sneak": (sneak, False), "Jump": (jump, True), "Leap": (leap, False),
           "Punch": (punch, False), "Squat": (squat, True), "Split": (split, True), "Kick": (kick, False)}


def bake_all(arm, mesh, garments, margin):
    bpy.context.scene.render.fps = FPS
    body = Body(arm)
    clearance = Clearance(mesh, garments, margin)
    actions, travel, samples = [], {}, []
    for name, (make, symmetric) in MOTIONS.items():
        duration, pose, travel[name] = make(body)
        actions.append(record(arm, body, name, duration, pose, symmetric, clearance, samples))
    arm["travel"] = json.dumps({name: round(speed, 4) for name, speed in travel.items()})
    arm["leap"] = json.dumps(LEAP)
    for action in actions:
        track = arm.animation_data.nla_tracks.new()
        track.name = action.name
        track.strips.new(action.name, 0, action)
    arm.animation_data.action = None
    _reset(arm)
    return actions, np.swapaxes(np.asarray(samples), 0, 1)
