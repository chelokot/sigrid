import json
import struct

import numpy as np
from scipy.spatial.transform import Rotation as R
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import RotationSpline

FPS = 60
ZUP = R.from_matrix([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
GAME = {"pelvis": "DEF-hips", "spine_01": "DEF-spine.001", "spine_02": "DEF-spine.002", "spine_03": "DEF-spine.003", "neck_01": "DEF-neck", "head": "DEF-head"}
BVH = {"pelvis": "Hips", "spine_01": "Spine", "spine_03": "Spine1", "neck_01": "Neck", "head": "Head"}
for side, tag, word in (("l", "L", "Left"), ("r", "R", "Right")):
    GAME |= {f"clavicle_{side}": f"DEF-shoulder.{tag}", f"upperarm_{side}": f"DEF-upper_arm.{tag}", f"lowerarm_{side}": f"DEF-forearm.{tag}", f"hand_{side}": f"DEF-hand.{tag}",
             f"thigh_{side}": f"DEF-thigh.{tag}", f"calf_{side}": f"DEF-shin.{tag}", f"foot_{side}": f"DEF-foot.{tag}", f"ball_{side}": f"DEF-toe.{tag}"}
    GAME |= {f"{f}_0{k}_{side}": f"DEF-{'f_' if f != 'thumb' else ''}{f}.0{k}.{tag}" for f in ("thumb", "index", "middle", "ring", "pinky") for k in (1, 2, 3)}
    BVH |= {f"clavicle_{side}": f"{word}Shoulder", f"upperarm_{side}": f"{word}Arm", f"lowerarm_{side}": f"{word}ForeArm", f"hand_{side}": f"{word}Hand",
            f"thigh_{side}": f"{word}UpLeg", f"calf_{side}": f"{word}Leg", f"foot_{side}": f"{word}Foot", f"ball_{side}": f"{word}ToeBase"}
UNREAL = {name: "Head" if name == "head" else name for name in GAME}


class Take:
    def __init__(self, names, parents, rest_rotation, rest_position, rotation, position, mapping):
        self.names, self.parents, self.mapping = names, parents, mapping
        self.rest_rotation, self.rest_position = rest_rotation, rest_position
        self.rotation, self.position = rotation, position

    @property
    def frames(self):
        return self.position.shape[1]

    def cut(self, start, stop):
        a, b = int(start * FPS), int(stop * FPS)
        return Take(self.names, self.parents, self.rest_rotation, self.rest_position, [r[a:b] for r in self.rotation], self.position[:, a:b], self.mapping)


def chain(names, parents, local_r, local_p):
    order, done = [], set()
    while len(order) < len(names):
        for i, p in enumerate(parents):
            if i not in done and (p is None or p in done):
                order.append(i)
                done.add(i)
    world_r, world_p = [None] * len(names), [None] * len(names)
    for i in order:
        if parents[i] is None:
            world_r[i], world_p[i] = local_r[i], local_p[i]
        else:
            world_r[i], world_p[i] = world_r[parents[i]] * local_r[i], world_p[parents[i]] + world_r[parents[i]].apply(local_p[i])
    return world_r, world_p


def turned(world_r, world_p):
    return [ZUP * r for r in world_r], np.stack([ZUP.apply(p) for p in world_p])


def library(path):
    blob = open(path, "rb").read()
    size = struct.unpack("<I", blob[12:16])[0]
    doc, data = json.loads(blob[20:20 + size]), blob[28 + size:]
    nodes = doc["nodes"]
    parents = [None] * len(nodes)
    for i, node in enumerate(nodes):
        for c in node.get("children", ()):
            parents[c] = i
    names = [n["name"] for n in nodes]
    rest_q = np.array([n.get("rotation", (0, 0, 0, 1)) for n in nodes], float)
    rest_t = np.array([n.get("translation", (0, 0, 0)) for n in nodes], float)
    mapping = GAME if "DEF-hips" in names else UNREAL

    def values(index):
        accessor = doc["accessors"][index]
        view = doc["bufferViews"][accessor["bufferView"]]
        width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[accessor["type"]]
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        return np.frombuffer(data, np.float32, accessor["count"] * width, start).reshape(-1, width)

    def take(clip):
        animation = next(a for a in doc["animations"] if a["name"] == clip)
        times = [values(s["input"])[:, 0] for s in animation["samplers"]]
        grid = np.arange(0, max(t[-1] for t in times) + 1e-6, 1 / FPS)
        local_r = [R.from_quat(np.tile(q, (len(grid), 1))) for q in rest_q]
        local_p = [np.tile(t, (len(grid), 1)) for t in rest_t]
        for channel in animation["channels"]:
            node, kind = channel["target"]["node"], channel["target"]["path"]
            t, v = times[channel["sampler"]], values(animation["samplers"][channel["sampler"]]["output"]).astype(float)
            if kind == "rotation":
                local_r[node] = RotationSpline(t, R.from_quat(v))(np.clip(grid, t[0], t[-1])) if len(t) > 1 else R.from_quat(np.repeat(v, len(grid), 0))
            elif kind == "translation":
                local_p[node] = CubicSpline(t, v)(np.clip(grid, t[0], t[-1])) if len(t) > 1 else np.repeat(v, len(grid), 0)
        still_r, still_p = turned(*chain(names, parents, [R.from_quat(q[None]) for q in rest_q], [t[None] for t in rest_t]))
        moving_r, moving_p = turned(*chain(names, parents, local_r, local_p))
        return Take(names, parents, still_r, still_p[:, 0], moving_r, moving_p, mapping)
    return take


def recording(path):
    lines = [l.strip() for l in open(path, errors="replace")]
    names, parents, offsets, channels, stack = [], [], [], [], []
    skipping = False
    for i, line in enumerate(lines):
        word = line.split()
        if not word:
            continue
        if word[0] in ("ROOT", "JOINT"):
            parents.append(stack[-1] if stack else None)
            names.append(word[1])
            offsets.append(None)
            channels.append(None)
            stack.append(len(names) - 1)
        elif word[0] == "End":
            skipping = True
        elif word[0] == "OFFSET" and not skipping:
            offsets[stack[-1]] = np.array(word[1:4], float) / 100
        elif word[0] == "CHANNELS":
            channels[stack[-1]] = word[2:]
        elif word[0] == "}":
            if skipping:
                skipping = False
            else:
                stack.pop()
        elif word[0] == "MOTION":
            break
    rows = np.array([l.split() for l in lines[i + 3:] if l], float)
    step = float(lines[i + 2].split()[-1])
    at, local_r, local_p = 0, [], []
    for j, used in enumerate(channels):
        block = rows[:, at:at + len(used)]
        at += len(used)
        turn = [k for k, c in enumerate(used) if c.endswith("rotation")]
        local_r.append(R.from_euler("".join(used[k][0] for k in turn), block[:, turn], degrees=True))
        local_p.append(block[:, :3] / 100 if len(used) == 6 else np.tile(offsets[j], (len(rows), 1)))
    old, grid = np.arange(len(rows)) * step, np.arange(0, (len(rows) - 1) * step, 1 / FPS)
    local_r = [RotationSpline(old, r)(grid) for r in local_r]
    local_p = [CubicSpline(old, p)(grid) for p in local_p]
    offsets[0] = np.zeros(3)
    still_r, still_p = turned(*chain(names, parents, [R.identity(1) for _ in names], [o[None] for o in offsets]))
    moving_r, moving_p = turned(*chain(names, parents, local_r, local_p))
    return Take(names, parents, still_r, still_p[:, 0], moving_r, moving_p, BVH)
