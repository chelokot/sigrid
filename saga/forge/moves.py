import json
import os
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.signal import savgol_filter
from scipy.spatial.transform import Rotation as R
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import RotationSpline

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from saga.forge import mocap
from saga.forge.mocap import FPS

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(HERE, "work")
SOURCE = os.path.join(WORK, "base", "motion")
STRAIGHT = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r", "foot_l", "foot_r", "ball_l", "ball_r")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
rig = json.load(open(os.path.join(WORK, "rig.json")))["bones"]
rig = [b for b in rig if not b["jiggle"]]
NAMES = [b["name"] for b in rig]
SLOT = {n: i for i, n in enumerate(NAMES)}
PARENT = [SLOT[b["parent"]] if b["parent"] else None for b in rig]
REST = np.array([b["matrix"] for b in rig])
REST_R, REST_P = [R.from_matrix(m[:3, :3]) for m in REST], REST[:, :3, 3]
LOCAL_R = [REST_R[i] if p is None else REST_R[p].inv() * REST_R[i] for i, p in enumerate(PARENT)]
LOCAL_P = [REST_P[i] if p is None else REST_R[p].inv().apply(REST_P[i] - REST_P[p]) for i, p in enumerate(PARENT)]
LEG = np.linalg.norm(REST_P[SLOT["thigh_l"]] - REST_P[SLOT["calf_l"]]) + np.linalg.norm(REST_P[SLOT["calf_l"]] - REST_P[SLOT["foot_l"]])


def least(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    axis = np.cross(a, b)
    size = np.linalg.norm(axis)
    return R.identity() if size < 1e-8 else R.from_rotvec(axis / size * np.arctan2(size, a @ b))


class Motion:
    def __init__(self, local, pelvis):
        self.local, self.pelvis = local, pelvis

    @property
    def frames(self):
        return len(self.pelvis)

    def world(self):
        rotation, position = [None] * len(NAMES), [None] * len(NAMES)
        for i, p in enumerate(PARENT):
            if p is None:
                rotation[i], position[i] = R.from_quat(np.tile(LOCAL_R[i].as_quat(), (self.frames, 1))), np.tile(LOCAL_P[i], (self.frames, 1))
                continue
            rotation[i] = rotation[p] * self.local[i]
            position[i] = self.pelvis if NAMES[i] == "pelvis" else position[p] + rotation[p].apply(LOCAL_P[i])
        return rotation, position

    def turn(self, name, world_delta):
        rotation, _ = self.world()
        i = SLOT[name]
        self.local[i] = rotation[PARENT[i]].inv() * world_delta * rotation[i]

    def cut(self, a, b):
        return Motion([r[a:b] for r in self.local], self.pelvis[a:b].copy())

    def at(self, times):
        t = np.arange(self.frames)
        times = np.clip(times, 0, self.frames - 1)
        return Motion([RotationSpline(t, r)(times) for r in self.local], CubicSpline(t, self.pelvis)(times))


def blend(a, b, share):
    share = np.broadcast_to(share, a.frames)
    mix = lambda p, q: p * R.from_rotvec((p.inv() * q).as_rotvec() * share[:, None])
    return Motion([mix(p, q) for p, q in zip(a.local, b.local)], a.pelvis * (1 - share[:, None]) + b.pelvis * share[:, None])


def join(*motions, over=10):
    out = motions[0]
    for nxt in motions[1:]:
        k = np.linspace(0, 1, over + 2)[1:-1]
        middle = blend(out.cut(out.frames - over, out.frames), nxt.cut(0, over), k * k * (3 - 2 * k))
        parts = (out.cut(0, out.frames - over), middle, nxt.cut(over, nxt.frames))
        out = Motion([R.concatenate([p.local[i] for p in parts]) for i in range(len(NAMES))], np.concatenate([p.pelvis for p in parts]))
    return out


def retarget(take, neutral=None):
    names = {n: i for i, n in enumerate(take.names)}
    place = lambda bone: take.rest_position[names[take.mapping[bone]]]
    source_leg = np.linalg.norm(place("thigh_l") - place("calf_l")) + np.linalg.norm(place("calf_l") - place("foot_l"))
    ratio = LEG / source_leg
    follow = {b["parent"]: b["name"] for b in reversed(rig) if b["parent"] and b["name"].split("_")[0] not in ("thigh",)}
    follow |= {f"hand_{s}": f"middle_01_{s}" for s in "lr"} | {f"foot_{s}": f"ball_{s}" for s in "lr"}
    world, local = [None] * len(NAMES), [None] * len(NAMES)
    frames = take.frames
    for i, name in enumerate(NAMES):
        p = PARENT[i]
        hold = R.from_quat(np.tile(LOCAL_R[i].as_quat(), (frames, 1)))
        if name not in take.mapping:
            local[i] = hold
            world[i] = hold if p is None else world[p] * hold
            continue
        s = names[take.mapping[name]]
        align = R.identity()
        if name not in STRAIGHT:
            child = follow.get(name)
            own = REST[i][:3, 1]
            if child in take.mapping:
                align = least(own, take.rest_position[names[take.mapping[child]]] - take.rest_position[s])
            elif f"{name}_kept" in follow or p is not None:
                align = kept
        kept = align
        world[i] = take.rotation[s] * take.rest_rotation[s].inv() * align * REST_R[i]
        local[i] = (world[p].inv() if p is not None else R.identity()) * world[i]
        if neutral and name in neutral:
            local[i] = LOCAL_R[i] * neutral[name].inv() * LOCAL_R[i].inv() * local[i]
            world[i] = world[p] * local[i]
    hips = take.position[names[take.mapping["pelvis"]]] * ratio
    if "spine_02" not in take.mapping:
        a, b, c = SLOT["spine_01"], SLOT["spine_02"], SLOT["spine_03"]
        relative = (world[a] * LOCAL_R[b] * LOCAL_R[c]).inv() * world[c]
        half = R.from_rotvec(relative.as_rotvec() * 0.5)
        middle = world[a] * LOCAL_R[b] * LOCAL_R[c] * half * LOCAL_R[c].inv()
        local[b], local[c] = world[a].inv() * middle, middle.inv() * world[c]
    return Motion(local, hips)


def posture(take):
    easy = retarget(take)
    share = {"clavicle_l": 0.88, "clavicle_r": 0.88, "neck_01": 1.0}
    return {name: R.from_rotvec((LOCAL_R[SLOT[name]].inv() * easy.local[SLOT[name]].mean()).as_rotvec() * k) for name, k in share.items()}


def soles(motion):
    rotation, position = motion.world()
    out = {}
    for s in "lr":
        foot, ball = SLOT[f"foot_{s}"], SLOT[f"ball_{s}"]
        spot = lambda bone, at: position[bone] + rotation[bone].apply(REST_R[bone].inv().apply(at - REST_P[bone]))
        ankle, joint = REST_P[foot], REST_P[ball]
        out[s] = np.stack([spot(foot, np.array([ankle[0], ankle[1] + 0.035, 0.0])), spot(foot, np.array([joint[0], joint[1], 0.0])), spot(ball, np.array([joint[0], joint[1] - 0.045, 0.0]))])
    return out


def ground(motion):
    low = np.min([s[..., 2].min(0) for s in soles(motion).values()], 0)
    motion.pelvis[:, 2] -= np.percentile(low, 8)
    return motion


def facing(motion, yaw=None):
    rotation, _ = motion.world()
    if yaw is None:
        ahead = (rotation[SLOT["pelvis"]] * REST_R[SLOT["pelvis"]].inv()).apply([0, -1, 0]).mean(0)
        yaw = np.arctan2(ahead[0], -ahead[1])
    spin = R.from_euler("z", -yaw)
    i = SLOT["pelvis"]
    motion.local[i] = REST_R[0].inv() * spin * REST_R[0] * motion.local[i]
    motion.pelvis = spin.apply(motion.pelvis)
    return motion


def cycle(motion, low, high):
    rotation, position = motion.world()
    p = np.stack(position)
    p = (p - motion.pelvis * [1, 1, 0]).transpose(1, 0, 2).reshape(motion.frames, -1)
    speed = np.gradient(p, axis=0) * 6
    f = np.hstack([p, speed])
    best = None
    for length in range(int(low * FPS), min(int(high * FPS), motion.frames - 12)):
        cost = ((f[length:] - f[:-length]) ** 2).sum(1)
        cost = gaussian_filter1d(cost, 3)
        k = int(np.argmin(cost[4:-4])) + 4 if len(cost) > 10 else int(np.argmin(cost))
        value = cost[k] / (1 + 0.15 * length / FPS)
        if best is None or value < best[0]:
            best = (value, k, length)
    return best


def loop(motion, low, high, over=8, start=None):
    cost, k, length = cycle(motion, low, high)
    half = over // 2
    k = max(k, half)
    body = motion.cut(k, k + length + 1)
    travel = motion.pelvis[k + length] - motion.pelvis[k]
    n = body.frames
    fade = 0.5 * (1 - np.linspace(0, 1, n)) ** 0
    for i in range(len(NAMES)):
        gap = (body.local[i][-1].inv() * body.local[i][0]).as_rotvec()
        ramp = np.linspace(-0.5, 0.5, n)[:, None]
        body.local[i] = body.local[i] * R.from_rotvec(ramp * gap)
    ramp = np.linspace(-0.5, 0.5, n)[:, None]
    body.pelvis = body.pelvis + ramp * ((body.pelvis[0] - body.pelvis[-1]) * [0, 0, 1])
    return body, travel, cost


SUPPLE = 0.975
LEG = np.linalg.norm(LOCAL_P[SLOT["calf_l"]]) + np.linalg.norm(LOCAL_P[SLOT["foot_l"]])


def supple(reach):
    slack = 1 - SUPPLE
    return np.where(reach > SUPPLE, 1 - slack * np.exp(-(reach - SUPPLE) / slack), reach)


def settle(motion, velocity=0.0, loops=False, height=0.030, limit=0.9):
    points = soles(motion)
    t = np.arange(motion.frames) / FPS
    travel = np.stack([0 * t, -velocity * t, 0 * t], 1)
    rotation, position = motion.world()
    goals, sag = {}, np.zeros(motion.frames)
    edge = "wrap" if loops else "nearest"
    for s in "lr":
        p = points[s] + travel
        step = np.linalg.norm(np.gradient(p[..., :2], axis=1), axis=2) * FPS
        low = p[..., 2]
        active = np.argmin(low + 0.012 * step, 0)
        pick = lambda v: np.take_along_axis(v, active[None], 0)[0]
        planted = (pick(low) - (low.min() if velocity else 0) < height) & (gaussian_filter1d(pick(step), 1.0) < limit)
        planted[1:-1] |= planted[:-2] & planted[2:]
        fix = np.zeros((motion.frames, 3))
        spans, a = [], None
        for i, on in enumerate(np.append(planted, False)):
            if on and a is None:
                a = i
            if not on and a is not None:
                if i - a > 3:
                    spans.append((a, i))
                a = None
        known = np.zeros(motion.frames, bool)
        for a, b in spans:
            drift = np.zeros((b - a, 3))
            for i in range(a + 1, b):
                k = active[i]
                drift[i - a] = drift[i - a - 1] - (p[k, i] - p[k, i - 1]) * [1, 1, 0]
            whole = loops and a == 0 and b == motion.frames
            drift -= drift.mean(0)
            drift[:, 2] = -low[:, a:b].min(0)
            fix[a:b] = drift * (0.0 if whole and velocity == 0 and False else 1.0)
            known[a:b] = True
        if not known.any():
            continue
        frames = np.arange(motion.frames)
        source = np.flatnonzero(known)
        if loops:
            around = np.concatenate([source - motion.frames + 1, source, source + motion.frames - 1])
            values = np.concatenate([fix[source]] * 3)
        else:
            around, values = source, fix[source]
        gap = np.searchsorted(around, frames)
        before, after = np.clip(gap - 1, 0, len(around) - 1), np.clip(gap, 0, len(around) - 1)
        span = np.maximum(around[after] - around[before], 1)
        k = np.clip((frames - around[before]) / span, 0, 1)
        k = (k * k * (3 - 2 * k))[:, None]
        filled = np.where(known[:, None], fix, values[before] * (1 - k) + values[after] * k)
        filled[:, 2] = np.maximum(filled[:, 2], -low.min(0))
        goals[s] = position[SLOT[f"foot_{s}"]] + gaussian_filter1d(filled, 1.8, axis=0, mode=edge)
        span = goals[s] - position[SLOT[f"thigh_{s}"]]
        flat = np.linalg.norm(span[:, :2], axis=1)
        room = np.sqrt(np.maximum((SUPPLE * LEG) ** 2 - flat ** 2, 0))
        sag = np.maximum(sag, np.where(known, -span[:, 2] - room, 0))
    motion.pelvis[:, 2] -= gaussian_filter1d(maximum_filter1d(sag, 7, mode=edge), 3.0, mode=edge)
    for s, goal in goals.items():
        reach(motion, s, goal, rotation[SLOT[f"foot_{s}"]])
    return motion


def reach(motion, side, goal, foot_world):
    thigh, calf, foot = (SLOT[f"{n}_{side}"] for n in ("thigh", "calf", "foot"))
    rotation, position = motion.world()
    hip, knee, ankle = position[thigh], position[calf], position[foot]
    a, b = np.linalg.norm(knee - hip, axis=1), np.linalg.norm(ankle - knee, axis=1)
    want = (a + b) * supple(np.linalg.norm(goal - hip, axis=1) / (a + b))
    u, v = (knee - hip) / a[:, None], (ankle - knee) / b[:, None]
    bent, hinge = np.cross(u, v), rotation[calf].apply([1.0, 0, 0])
    axis = bent + 0.15 * hinge * (np.sign((bent * hinge).sum(1).mean()) or 1)
    axis /= np.linalg.norm(axis, axis=1, keepdims=True)
    now = np.arctan2((bent * axis).sum(1), (u * v).sum(1))
    bend = np.pi - np.arccos(np.clip((a * a + b * b - want * want) / (2 * a * b), -1, 1))
    motion.turn(calf_name := f"calf_{side}", R.from_rotvec(axis * (bend - now)[:, None]))
    _, position = motion.world()
    d, g = position[foot] - hip, goal - hip
    d, g = d / np.linalg.norm(d, axis=1, keepdims=True), g / np.linalg.norm(g, axis=1, keepdims=True)
    cross = np.cross(d, g)
    s = np.linalg.norm(cross, axis=1, keepdims=True)
    motion.turn(f"thigh_{side}", R.from_rotvec(cross / np.maximum(s, 1e-9) * np.arctan2(s, (d * g).sum(1, keepdims=True))))
    rotation, _ = motion.world()
    motion.local[foot] = rotation[calf].inv() * foot_world
    return calf_name


def fists(motion, pose, sides):
    for i, name in enumerate(NAMES):
        if name.split("_")[0] in FINGERS and name[-1] in sides:
            motion.local[i] = R.from_quat(np.tile(np.atleast_2d(pose.local[i].as_quat())[0], (motion.frames, 1)))
    return motion


EAR = np.array([0, -0.060 + 0.040 * 1.03, 1.632 * 1.03 - 0.105])
AHEAD = {"Run": 0.035, "Leap": 0.035, "Sneak": 0.055, "Crouch": 0.045, "Swing": 0.04, "Combo": 0.04, "Smash": 0.04, "Ready": 0.03, "Rest": 0.025}


def bearing(motion):
    rotation, position = motion.world()
    left = position[SLOT["upperarm_l"]] - position[SLOT["upperarm_r"]]
    left /= np.linalg.norm(left, axis=1, keepdims=True)
    front = np.cross([0, 0, 1.0], left)
    front *= -np.sign((front * rotation[SLOT["spine_03"]].apply(REST_R[SLOT["spine_03"]].inv().apply([0, 1.0, 0]))).sum(1, keepdims=True))
    skull = rotation[SLOT["head"]] * REST_R[SLOT["head"]].inv()
    ear = position[SLOT["head"]] + skull.apply(EAR - REST_P[SLOT["head"]])
    middle = (position[SLOT["upperarm_l"]] + position[SLOT["upperarm_r"]]) / 2
    return left, ((ear - middle) * front).sum(1).mean(), np.arcsin(np.clip(skull.apply([0, -1.0, 0])[:, 2], -1, 1)).mean()


def poise(motion, name):
    left, before, _ = bearing(motion)
    for _ in range(4):
        left, ahead, pitch = bearing(motion)
        spare = ahead - AHEAD.get(name, 0.016)
        for bone, share, reach_ in (("spine_01", 0.34, 0.62), ("spine_02", 0.33, 0.53), ("spine_03", 0.25, 0.42), ("neck_01", 0.08, 0.17)):
            motion.turn(bone, R.from_rotvec(-left * np.clip(share * spare / reach_, -0.05, 0.10)))
        _, _, pitch = bearing(motion)
        for bone, share in (("neck_01", 0.4), ("head", 0.6)):
            motion.turn(bone, R.from_rotvec(left * (pitch - np.radians(-3)) * share))
    left, ahead, pitch = bearing(motion)
    print(f"{name:7s} ear ahead of shoulder {100 * before:5.1f} -> {100 * ahead:4.1f} cm, face pitch {np.degrees(pitch):5.1f}")
    return motion


def carry(motion, side, wrist, hand_world, hint=None):
    upper, lower, hand = (SLOT[f"{n}_{side}"] for n in ("upperarm", "lowerarm", "hand"))
    for _ in range(2):
        rotation, position = motion.world()
        a, b = np.linalg.norm(LOCAL_P[lower]), np.linalg.norm(LOCAL_P[hand])
        root = position[upper]
        line = wrist - root
        span = (a + b) * supple(np.linalg.norm(line, axis=1, keepdims=True) / (a + b))
        line = line / np.linalg.norm(line, axis=1, keepdims=True)
        pole = np.array([0.75 if side == "l" else -0.75, 0.55, -0.35]) if hint is None else hint
        bow = pole - (line * pole).sum(1, keepdims=True) * line
        bow /= np.linalg.norm(bow, axis=1, keepdims=True)
        along = (a * a - b * b + span * span) / (2 * span)
        elbow = root + line * along + bow * np.sqrt(np.maximum(a * a - along * along, 0))
        for name, child, goal in ((f"upperarm_{side}", lower, elbow), (f"lowerarm_{side}", hand, wrist)):
            rotation, position = motion.world()
            motion.turn(name, R.concatenate([least(position[child][i] - position[SLOT[name]][i], goal[i] - position[SLOT[name]][i]) for i in range(motion.frames)]))
    rotation, _ = motion.world()
    motion.local[hand] = rotation[lower].inv() * hand_world
    return motion


def tame(motion, swing, lower, elbow):
    for s, sign in (("l", 1), ("r", -1)):
        i, j = SLOT[f"upperarm_{s}"], SLOT[f"lowerarm_{s}"]
        for slot, share in ((i, swing), (j, elbow)):
            middle = motion.local[slot].mean()
            motion.local[slot] = middle * R.from_rotvec((middle.inv() * motion.local[slot]).as_rotvec() * share)
        left, *_ = bearing(motion)
        front = np.cross(left, [0, 0, 1.0])
        motion.turn(f"upperarm_{s}", R.from_rotvec(-front * np.radians(lower) * sign + left * np.radians(17 if s == "l" else 4)))
    return motion


def bridge(motion, side, start, stop):
    lower, hand = SLOT[f"lowerarm_{side}"], SLOT[f"hand_{side}"]
    k = ease(np.arange(motion.frames), start, stop)[:, None]
    between = lambda r: r[start] * R.from_rotvec((r[start].inv() * r[stop]).as_rotvec() * k)
    inside = (np.arange(motion.frames) >= start) & (np.arange(motion.frames) <= stop)
    choose = lambda old, new: R.from_quat(np.where(inside[:, None], new.as_quat(), old.as_quat()))
    roll = excess(motion, lower, 1e-6)
    motion.local[lower] = choose(motion.local[lower], motion.local[lower] * roll.inv() * between(roll))
    motion.local[hand] = choose(motion.local[hand], between(motion.local[hand]))
    return motion


def unfold(motion, name, least=84):
    for _ in range(3):
        _, position = motion.world()
        up = position[SLOT["neck_01"]] - position[SLOT["pelvis"]]
        for s in "lr":
            thigh = position[SLOT[f"calf_{s}"]] - position[SLOT[f"thigh_{s}"]]
            axis = np.cross(thigh, up)
            size = np.linalg.norm(axis, axis=1)
            angle = np.arctan2(size, (thigh * up).sum(1))
            spare = gaussian_filter1d(np.maximum(np.radians(least) - angle, 0), 3)
            if name in ("Rest", "Sneak", "Crouch") or spare.max() < 0.01:
                continue
            for bone in ("spine_01", "spine_02", "spine_03"):
                motion.turn(bone, R.from_rotvec(axis / size[:, None] * (spare / 3)[:, None]))
            print(name, s, "unfolded", np.degrees(spare.max()).round(1))
    return motion


def untwist(motion, bend):
    for s in "lr":
        calf, foot, lower, hand = (SLOT[f"{n}_{s}"] for n in ("calf", "foot", "lowerarm", "hand"))
        spare = excess(motion, calf, 18)
        motion.local[calf] = motion.local[calf] * spare.inv()
        motion.local[foot] = spare * motion.local[foot]
        for _ in range(2):
            spare = excess(motion, hand, 40)
            motion.local[lower] = motion.local[lower] * spare
            motion.local[hand] = spare.inv() * motion.local[hand]
        spare = excess(motion, lower, 75)
        motion.local[lower] = spare.inv() * motion.local[lower]
        motion.local[SLOT[f"upperarm_{s}"]] = motion.local[SLOT[f"upperarm_{s}"]] * spare
        bent = (LOCAL_R[hand].inv() * motion.local[hand]).as_rotvec()
        size = np.linalg.norm(bent, axis=1, keepdims=True)
        motion.local[hand] = LOCAL_R[hand] * R.from_rotvec(bent * np.minimum(1, np.radians(bend) / np.maximum(size, 1e-6)))
    return motion


def excess(motion, slot, limit):
    x, y, z, w = (LOCAL_R[slot].inv() * motion.local[slot]).as_quat().T
    twist, limit = np.unwrap(2 * np.arctan2(y, w)), np.radians(limit)
    twist -= 2 * np.pi * np.round(np.median(twist) / (2 * np.pi))
    return R.from_rotvec(np.outer(twist - limit * np.tanh(twist / limit), [0, 1.0, 0]))


def ease(t, start, stop):
    k = np.clip((t - start) / (stop - start), 0, 1)
    return k ** 3 * (10 - 15 * k + 6 * k * k)


def triumph(stand, grasp):
    t = np.arange(int(4.0 * FPS)) / FPS
    motion = stand.at(np.abs((t * FPS + stand.frames - 1) % (2 * stand.frames - 2) - (stand.frames - 1)))
    dip = ease(t, 0.05, 0.42) * (1 - ease(t, 0.42, 0.78))
    up = ease(t, 0.42, 0.98)
    settle_ = 0.05 * np.exp(-np.clip(t - 0.98, 0, None) * 3.2) * np.sin(np.clip(t - 0.90, 0, None) * 9.5) * (t > 0.90)
    pump = 0.045 * np.sin(np.clip(t - 1.75, 0, 1.6) / 1.6 * 2 * np.pi * 2) * ease(t, 1.7, 2.0) * (1 - ease(t, 3.1, 3.4))
    left = bearing(motion)[0]
    front = np.cross(left, [0, 0, 1.0])
    front /= np.linalg.norm(front, axis=1, keepdims=True)
    lean = 0.13 * dip - 0.075 * up
    for bone, share in (("spine_01", 0.35), ("spine_02", 0.35), ("spine_03", 0.3)):
        motion.turn(bone, R.from_rotvec(left * (lean * share)[:, None]))
    motion.turn("clavicle_r", R.from_rotvec(front * (0.34 * up)[:, None]))
    rotation, position = motion.world()
    wrist, palm = {s: position[SLOT[f"hand_{s}"]].copy() for s in "lr"}, {s: rotation[SLOT[f"hand_{s}"]] for s in "lr"}
    shoulder = {s: position[SLOT[f"upperarm_{s}"]] for s in "lr"}
    arm = np.linalg.norm(LOCAL_P[SLOT["lowerarm_l"]]) + np.linalg.norm(LOCAL_P[SLOT["hand_l"]])
    path = lambda a, b, k, bulge: a * (1 - k)[:, None] + b * k[:, None] + bulge * (4 * k * (1 - k))[:, None]
    skyward = shoulder["r"] - left * 0.10 + front * 0.13 + np.array([0, 0, 1.0]) * (0.945 * arm + settle_ + pump)[:, None]
    crouched = wrist["r"] + (front * 0.10 - [0, 0, 0.03]) * dip[:, None]
    raised = path(crouched, skyward, up, front * 0.30 - left * 0.10)
    axis, forward = np.array(grasp["axis"]), np.array(grasp["reach"])
    unit = lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)
    shaft = unit(front * 0.42 + left * 0.10 + np.array([0, 0, 1.0]))
    reach_ = unit(np.array([0, 0, 1.0]) - shaft * shaft[:, 2:] + front * 0.0)
    basis = lambda u, v: R.from_matrix(np.stack([u, v, np.cross(u, v)], -1))
    held = basis(shaft, reach_) * basis(axis[None], unit(forward - axis * (forward @ axis))[None]).inv() * REST_R[SLOT["hand_r"]]
    turned = palm["r"] * R.from_rotvec((palm["r"].inv() * held).as_rotvec() * ease(t, 0.36, 0.92)[:, None])
    motion = carry(motion, "r", raised, turned, np.array([-0.55, -0.35, 0.0]))
    fist = shoulder["l"] + left * 0.17 + front * 0.16 + np.array([0, 0, -1.0]) * (0.60 * arm - 0.6 * pump)[:, None]
    motion = carry(motion, "l", path(wrist["l"], fist, ease(t, 0.38, 1.02), left * 0.06), palm["l"])
    drop = (0.055 * dip - 0.006 * up)[:, None] * [0, 0, 1.0]
    feet = {s: position[SLOT[f"foot_{s}"]].copy() for s in "lr"}
    soles_ = {s: rotation[SLOT[f"foot_{s}"]] for s in "lr"}
    motion.pelvis = motion.pelvis - drop
    for s in "lr":
        reach(motion, s, feet[s], soles_[s])
    return motion


def guard(motion, share, low=0.20):
    rotation, position = motion.world()
    chest = rotation[SLOT["spine_03"]] * REST_R[SLOT["spine_03"]].inv()
    left, front, up = (chest.apply(axis) for axis in ([1.0, 0, 0], [0, -1.0, 0], [0, 0, 1.0]))
    wrist = position[SLOT["hand_l"]]
    ready = position[SLOT["upperarm_l"]] + left * 0.08 + front * 0.27 - up * low
    motion = carry(motion, "l", wrist + (ready - wrist) * share, rotation[SLOT["hand_l"]], left * 0.70 - front * 0.30 - up * 0.80)
    motion.local[SLOT["hand_l"]] = R.concatenate([LOCAL_R[SLOT["hand_l"]]] * motion.frames)
    return motion


def lap(motion, grasp):
    centre, axis, forward = (np.array(grasp[k]) for k in ("centre", "axis", "reach"))
    _, position = motion.world()
    hip, knee = ({s: position[SLOT[f"{n}_{s}"]].mean(0) for s in "lr"} for n in ("thigh", "calf"))
    middle, end = np.mean(list(hip.values()), 0), np.mean(list(knee.values()), 0)
    unit = lambda v: v / np.linalg.norm(v)
    frame = lambda u, v: np.column_stack([unit(u), unit(v - unit(u) * (unit(u) @ v)), np.cross(unit(u), unit(v - unit(u) * (unit(u) @ v)))])
    ahead, slope = unit(end - middle), unit(np.array([0.99, 0.10, 0.05]))
    right, left = SLOT["hand_r"], SLOT["hand_l"]
    held = R.from_matrix(frame(slope, ahead * [1, 1, 0.4] + [0, 0, -0.45]) @ frame(axis, forward).T)
    motion = carry(motion, "r", np.tile(middle + (end - middle) * 0.46 + [0, -0.010, 0.166] - slope * 0.150 + held.apply(REST_P[right] - centre), (motion.frames, 1)), R.from_quat(np.tile((held * REST_R[right]).as_quat(), (motion.frames, 1))))
    fingers, across = REST_P[SLOT["middle_01_l"]] - REST_P[left], REST_P[SLOT["pinky_01_l"]] - REST_P[SLOT["index_01_l"]]
    thigh = unit(knee["l"] - hip["l"])
    flat = R.from_matrix(frame(thigh + [-0.16, 0, -0.14], [1.0, 0, -0.12]) @ frame(fingers, across).T)
    return carry(motion, "l", np.tile(knee["l"] - thigh * 0.160 + [0.046, -0.026, 0.150], (motion.frames, 1)), R.from_quat(np.tile((flat * REST_R[left]).as_quat(), (motion.frames, 1))), np.array([0.85, 0.35, 0.1]))


def spread(motion, degrees):
    for s, sign in (("l", 1), ("r", -1)):
        rotation, _ = motion.world()
        pelvis = rotation[SLOT["pelvis"]] * REST_R[SLOT["pelvis"]].inv()
        axis = pelvis.apply([0, 1.0, 0])
        motion.turn(f"upperarm_{s}", R.from_rotvec(-axis * np.radians(degrees) * sign))
    return motion


def still(motion, name="pelvis"):
    track = motion.pelvis[:, :2]
    track -= np.linspace(0, 1, motion.frames)[:, None] * (track[-1] - track[0])
    track -= track.mean(0)
    return motion


def steady(motion, seconds):
    rotation, _ = motion.world()
    for name in ("neck_01", "head"):
        i = SLOT[name]
        q = rotation[i].as_quat()
        q[1:] *= np.cumprod(np.sign((q[1:] * q[:-1]).sum(1)))[:, None]
        q[:-1] = gaussian_filter1d(q[:-1], seconds * FPS, axis=0, mode="wrap")
        q[-1] = q[0]
        rotation[i] = R.from_quat(q)
        motion.local[i] = rotation[PARENT[i]].inv() * rotation[i]
    return motion


def sheet(motions, path, count=12, size=170, angle=50):
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (count * size, len(motions) * int(size * 1.5)), "white")
    draw = ImageDraw.Draw(image)
    a = np.radians(angle)
    view = np.array([[np.cos(a), np.sin(a), 0], [0, 0, 1]])
    for row, (name, motion) in enumerate(motions.items()):
        _, position = motion.world()
        p = np.stack(position)
        for c, f in enumerate(np.linspace(0, motion.frames - 1, count).astype(int)):
            flat = (p[:, f] - motion.pelvis[f] * [1, 1, 0]) @ view.T
            to = lambda q: (c * size + size / 2 + q[0] * size * 0.62, (row + 1) * size * 1.5 - 14 - q[1] * size * 0.62)
            draw.line((c * size, (row + 1) * size * 1.5 - 14, (c + 1) * size, (row + 1) * size * 1.5 - 14), fill=(200, 200, 200))
            for i, parent in enumerate(PARENT):
                if parent:
                    colour = (200, 30, 30) if NAMES[i].endswith("_l") else (30, 60, 200) if NAMES[i].endswith("_r") else (0, 0, 0)
                    draw.line((*to(flat[parent]), *to(flat[i])), fill=colour, width=3 if NAMES[i].split("_")[0] not in FINGERS else 1)
            draw.text((c * size + 4, row * size * 1.5 + 4), f"{name} {f / FPS:.2f}", fill=(0, 0, 0))
    image.save(path)


def pace(motion):
    points = soles(motion)
    speeds = []
    for p in points.values():
        move = np.gradient(p, axis=1) * FPS
        low = p[..., 2] < 0.022
        flat = np.abs(move[..., 2]) < 0.25
        speeds += move[..., 1][low & flat].tolist()
    return float(np.median(speeds))


def advance(motion, travel=None):
    span = motion.frames - 1
    if travel is None:
        speed = pace(motion)
    else:
        speed = float(-travel[1] / span * FPS)
        motion.pelvis[:, :2] -= np.linspace(0, 1, motion.frames)[:, None] * travel[:2]
    motion.pelvis[:, 0] -= motion.pelvis[:, 0].mean()
    motion.pelvis[:, 1] -= motion.pelvis[:, 1].mean() - 0.012 * 1.03
    return speed


def closed(motion):
    for i in range(len(NAMES)):
        motion.local[i] = R.concatenate([motion.local[i][:-1], motion.local[i][:1]])
    motion.pelvis[-1] = motion.pelvis[0]
    return motion


def library():
    root = SOURCE + "/universal-animation-library"
    one = mocap.library(f"{root}/Animation Library[Standard]/Godot/AnimationLibrary_Godot_Standard.glb")
    two = mocap.library(f"{root}-2/Universal Animation Library 2 [Standard]/Unreal-Godot/UAL2_Standard.glb")
    woman = lambda name: mocap.recording(f"{SOURCE}/f1/Female1_{name}.bvh")
    easy, upright = posture(one("Idle_Loop")), posture(woman("D2_Wait").cut(34.3, 38.5))
    act = lambda take: retarget(take, easy)
    game = lambda take: ground(still(act(take)))
    real = lambda name, a, b: ground(facing(retarget(woman(name).cut(a, b), upright)))
    grasp = json.load(open(os.path.join(WORK, "grasp.json")))
    curl = {n: np.array(v) for n, v in grasp["world"].items()}
    curl |= {n[:-1] + "l": v * [1, -1, -1] for n, v in curl.items()}
    grip = Motion([LOCAL_R[i] * REST_R[i].inv() * R.from_rotvec(curl.get(name, np.zeros(3))) * REST_R[i] for i, name in enumerate(NAMES)], np.zeros((1, 3)))
    loose = {"thumb": (24, 14, 10), "index": (20, 30, 14), "middle": (25, 34, 18), "ring": (29, 36, 20), "pinky": (32, 36, 18)}

    def relaxed(share):
        turns = {f"{finger}_0{k + 1}_l": np.radians(angle * share) * curl[f"{finger}_02_l"] / np.linalg.norm(curl[f"{finger}_02_l"]) for finger, angles in loose.items() for k, angle in enumerate(angles)}
        turns["thumb_01_l"] = curl["thumb_01_l"] * np.radians(loose["thumb"][0] * share) / np.linalg.norm(curl["thumb_01_l"])
        return Motion([LOCAL_R[i] * REST_R[i].inv() * R.from_rotvec(turns.get(name, np.zeros(3))) * REST_R[i] for i, name in enumerate(NAMES)], np.zeros((1, 3)))

    clips, speeds = {}, {}
    hands = lambda m: fists(fists(m, grip, "r"), relaxed(1), "l")

    for name, take, span, window in (("Walk", "B03_Walk1", (0.0, 3.4), (0.9, 1.35)), ("Run", "C03_Run", (0.0, 9.0), (0.55, 0.85))):
        body, travel, cost = loop(real(take, *span), *window)
        speeds[name] = advance(body, travel)
        if name == "Run":
            calm = clips["Walk"]
            for bone, share in (("clavicle_l", 0.78), ("clavicle_r", 0.7), ("upperarm_r", 0.62), ("lowerarm_r", 0.55), ("hand_r", 0.7), ("upperarm_l", 0.18), ("lowerarm_l", 0.15)):
                i = SLOT[bone]
                quiet = calm.local[i].mean()
                body.local[i] = R.from_quat(np.stack([(r * R.from_rotvec((r.inv() * quiet).as_rotvec() * share)).as_quat() for r in body.local[i]]))
        if name == "Walk":
            body = spread(body, 0.5)
            body.turn("upperarm_l", R.from_rotvec(np.cross(bearing(body)[0], [0, 0, 1.0]) * 0.09))
            body.turn("lowerarm_l", R.from_rotvec(bearing(body)[0] * -0.22))
        else:
            body = tame(body, 0.72, 5, 0.8)
        body = ground(hands(body))
        for _ in range(3):
            body = settle(body, speeds[name], True, height=0.035, limit=1.6 if name == "Run" else 0.8)
        clips[name] = closed(guard(body, 0.5, 0.40) if name == "Run" else body)
    for name, span in (("Stand", (34.3, 38.5)), ("Idle", (4.9, 8.3))):
        body, _, cost = loop(real("D2_Wait", *span), 2.9, 3.9)
        body = spread(body, 0)
        body.turn("upperarm_r", R.from_rotvec(-np.cross(bearing(body)[0], [0, 0, 1.0]) * 0.11))
        body.turn("upperarm_l", R.from_rotvec(np.cross(bearing(body)[0], [0, 0, 1.0]) * 0.04))
        body.turn("lowerarm_l", R.from_rotvec(bearing(body)[0] * -0.24))
        clips[name] = closed(settle(ground(hands(still(body))), 0.0, True))
    clips["Stand"] = steady(clips["Stand"], 0.35)
    for name, take in (("Sneak", "Crouch_Fwd_Loop"), ("Crouch", "Crouch_Idle_Loop"), ("Ready", "Sword_Idle"), ("Rest", "Sitting_Idle_Loop")):
        body = hands(game(one(take)))
        speeds[name] = pace(body) if name == "Sneak" else 0.0
        if name == "Rest":
            body = fists(lap(poise(body, name), grasp), relaxed(0.45), "l")
        if name == "Ready":
            body = guard(body, 0.7)
        clips[name] = closed(settle(body, speeds[name], True))
    clips["Swing"] = guard(settle(hands(ground(act(one("Sword_Attack"))))), 0.8)
    combo = act(two("Sword_Regular_Combo"))
    clips["Combo"] = guard(settle(hands(ground(combo))), 0.8)
    clips["Smash"] = guard(settle(hands(ground(act(two("Sword_Regular_C"))))), 0.8)
    clips["Cheer"] = bridge(triumph(clips["Stand"], grasp), "r", 20, 56)

    rise, land = act(one("Jump_Start")), act(one("Jump_Land"))
    crouch = join(clips["Stand"].cut(0, 14), hands(ground(rise.cut(0, 6))).at(np.full(16, 0.0)), over=12)
    air = hands(rise.at(np.linspace(3, 64, 34)))
    fall = hands(land.at(np.arange(4, 74)))
    jump = join(crouch, air, fall, over=9)
    clips["Jump"] = ballistic(settle(jump), 18, 18 + 31)
    run = clips["Run"]
    span = run.frames - 1
    tour = Motion([R.concatenate([r[:-1]] * 4) for r in run.local], np.concatenate([run.pelvis[:-1]] * 4))
    toes = np.min([s[..., 2].min(0) for s in soles(tour).values()], 0)
    airborne = np.convolve(toes > 0.03, np.ones(4), "same") >= 3
    starts = np.flatnonzero(airborne[1:] & ~airborne[:-1]) + 1
    stops = np.flatnonzero(~airborne[1:] & airborne[:-1]) + 1
    launch = int(starts[starts > span + 2][0])
    touch = int(stops[stops > launch][0])
    hang = 34
    k = np.linspace(0, 1, hang + 1)
    k = k + 0.55 * np.sin(2 * np.pi * k) / (2 * np.pi)
    lead = 12
    times = np.concatenate([np.arange(launch - lead, launch), launch + k * (touch - launch), touch + 1 + np.arange(20)])
    leap = tour.at(times)
    beat = np.clip((np.arange(leap.frames) - lead) / hang, 0, 1)
    fly = np.sin(np.pi * beat) ** 2
    left, *_ = bearing(leap)
    front = np.cross(left, [0, 0, 1.0])
    for s, sign, rise in (("l", 1, -0.05), ("r", -1, 0.45)):
        leap.turn(f"upperarm_{s}", R.from_rotvec(front * sign * (rise * fly)[:, None] - left * (0.30 * np.sin(2 * np.pi * beat))[:, None]))
        leap.turn(f"lowerarm_{s}", R.from_rotvec(left * (0.45 * fly)[:, None]))
        leap.turn(f"calf_{s}", R.from_rotvec(left * (0.35 * np.sin(np.pi * np.clip(beat * 1.6 - 0.6, 0, 1)) ** 2)[:, None]))
    clips["Leap"] = ballistic(leap, lead, lead + hang)
    clips = {name: loosen(untwist(unfold(motion, name), 180 if name == "Rest" else 66), name in LOOPS) for name, motion in clips.items()}
    speeds["Leap"] = speeds["Run"]
    meta = {"launch": lead / FPS, "land": (lead + hang) / FPS, "exit": (len(times) - 1) / FPS, "phase": float(((launch - lead) % span) / span), "resume": float((times[-1] % span) / span)}
    return clips, speeds, meta


LOOPS = {"Walk", "Run", "Stand", "Idle", "Sneak", "Crouch", "Ready", "Rest"}


def loosen(motion, loops, window=9, order=3):
    pad = window
    def smooth(track):
        track = np.concatenate([track[-pad - 1:-1], track, track[1:pad + 1]]) if loops else track
        out = savgol_filter(track, window, order, axis=0)
        return out[pad:-pad] if loops else out
    for i, r in enumerate(motion.local):
        q = r.as_quat()
        q[1:] *= np.cumprod(np.sign((q[1:] * q[:-1]).sum(1)))[:, None]
        if loops and (q[0] * q[-1]).sum() < 0:
            continue
        motion.local[i] = R.from_quat(smooth(q))
    motion.pelvis = smooth(motion.pelvis)
    return motion


def ballistic(motion, launch, landing):
    low = np.min([s[..., 2].min(0) for s in soles(motion).values()], 0)
    t = np.arange(motion.frames)
    flight = (landing - launch) / FPS
    u = np.clip((t - launch) / FPS, 0, flight)
    arc = 0.5 * 9.81 * u * (flight - u)
    share = np.clip(np.minimum(t - launch + 3, landing + 3 - t) / 6, 0, 1)
    knee = share * 0.35
    motion.pelvis[:, 2] += -low * (1 - share) + np.where((t > launch) & (t < landing), arc - np.minimum(low, 0) * share, 0)
    motion.pelvis[:, 2] = np.where((t > launch - 4) & (t < landing + 4), gaussian_filter1d(motion.pelvis[:, 2], 1.5), motion.pelvis[:, 2])
    return motion


if __name__ == "__main__":
    clips, speeds, leap = library()
    store, travel = {}, {}
    for name, motion in clips.items():
        if name != "Rest":
            poise(motion, name)
        slides, sunk = [], []
        for p in soles(motion).values():
            world = p + np.stack([np.zeros(motion.frames), -speeds.get(name, 0.0) * np.arange(motion.frames) / FPS, np.zeros(motion.frames)], 1)
            low = p[..., 2]
            active = low.argmin(0)
            v = np.linalg.norm(np.diff(world[..., :2], axis=1), axis=2) * FPS
            on = (low.min(0)[1:] < 0.012) & (active[1:] == active[:-1])
            slides += v[active[1:], np.arange(motion.frames - 1)][on].tolist()
            sunk.append(low.min())
        print(f"{name:7s} {motion.frames / FPS:5.2f}s speed {speeds.get(name, 0):5.2f}  slide median {100 * np.median(slides or [0]):5.1f} p90 {100 * np.percentile(slides or [0], 90):5.1f} cm/s  lowest {100 * min(sunk):5.1f} cm")
        if name in ("Combo", "Smash"):
            route = gaussian_filter1d(motion.pelvis[:, :2], 6, axis=0, mode="nearest")
            travel[name] = (route - route[0]).round(5).tolist()
            motion.pelvis[:, :2] -= route - [0, 0.012]
        store[name + "_q"] = np.stack([r.as_quat() for r in motion.local], 1).astype(np.float32)
        store[name + "_p"] = motion.pelvis.astype(np.float32)
    np.savez(os.path.join(WORK, "motion.npz"), **store)
    json.dump({"bones": NAMES, "clips": {n: {"duration": (m.frames - 1) / FPS, "speed": speeds.get(n, 0.0), "frames": m.frames, "travel": travel.get(n)} for n, m in clips.items()}, "leap": leap}, open(os.path.join(WORK, "motion.json"), "w"))
    if len(sys.argv) > 1:
        sheet(clips, sys.argv[1], 14)
