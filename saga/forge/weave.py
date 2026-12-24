"""Two hands laced together, for the live mask. The fingers start as thin sticks that already lie through each other
and grow to their real thickness, so they can never end up inside one another; then the hands are drawn apart step by step."""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R

from grasp import CLOSE, Hand, unit

GAP = 0.0012
START = (0.10, 0.03, -0.04, -0.12)
WANTED = np.concatenate([np.tile([0, 0.30, 0.50, 0.20], 4), [0.052, 0.010, -0.60, 0]])
LOOSE = np.concatenate([np.tile([0.15, 0.35, 0.35, 0.25], 4), [0.015, 0.006, 0.35, 0.25]])
FAR, STEP = 0.20, 0.012


def distances(a, b):
    """Between every segment of one list and every segment of the other."""
    u, v, w = (a[:, 1] - a[:, 0])[:, None], (b[:, 1] - b[:, 0])[None], a[:, 0][:, None] - b[:, 0][None]
    dot = lambda x, y: (x * y).sum(-1)
    uu, uv, vv, uw, vw = dot(u, u), dot(u, v), dot(v, v), dot(u, w), dot(v, w)
    s = np.clip((uv * vw - vv * uw) / np.maximum(uu * vv - uv ** 2, 1e-12), 0, 1)
    t = np.clip((uv * s + vw) / vv, 0, 1)
    s = np.clip((uv * t - uw) / uu, 0, 1)
    return np.linalg.norm(w + u * s[..., None] - v * t[..., None], axis=-1)


class Pair:
    """A hand in its own axes (along the fingers, toward the index, and square to both) and its mirror image across from it."""

    def __init__(self):
        hand = self.hand = Hand()
        across = unit(hand.across - hand.reach * (hand.across @ hand.reach))
        self.axes = np.stack([hand.reach, across, np.cross(hand.reach, across)])
        own = lambda p: (p - hand.knuckles) @ self.axes.T
        points = own(hand.points)
        self.wrist, self.palm = own(hand.wrist), np.array([0.0, 0.0, 1.0])
        self.hinges = [self.axes @ hand.hinge[f] for f in CLOSE]
        self.joints, self.radii = [], []
        for finger in CLOSE:
            line = [own(hand.rest[f"{finger}_0{k}_r"][:3, 3]) for k in (1, 2, 3)]
            along = unit(line[2] - line[1])
            line.append(line[2] + along * ((points[hand.strongest == f"{finger}_03_r"] - line[2]) @ along).max())
            for k in range(3):
                way, near = line[k + 1] - line[k], points[hand.strongest == f"{finger}_0{k + 1}_r"] - line[k]
                share = near @ way / (way @ way)
                near = (near - np.outer(share, way))[(share > 0.2) & (share < 0.9)]
                self.radii.append(np.median(np.linalg.norm(near, axis=1)))
            line[3] = line[3] - along * self.radii[-1]
            self.joints.append(np.array(line))
        self.room = np.add.outer(self.radii, self.radii)
        finger = np.arange(12) // 3
        self.others = finger[:, None] < finger[None]

    def turns(self, k, v):
        splay, *bends = v[4 * k:4 * k + 4]
        first = R.from_rotvec(self.palm * splay) * R.from_rotvec(self.hinges[k] * bends[0])
        return [first, *(R.from_rotvec(self.hinges[k] * bend) for bend in bends[1:])]

    def bent(self, k, v):
        line, at, turn = self.joints[k], [self.joints[k][0]], R.identity()
        for j, step in enumerate(self.turns(k, v)):
            turn = turn * step
            at.append(at[-1] + turn.apply(line[j + 1] - line[j]))
        return np.array(at)

    def way(self, v, left):
        tilt, yaw = v[18:20]
        turn = R.from_rotvec([0, 0, yaw]) * R.from_rotvec([0, tilt, 0])
        mirror = np.array([-1, 1, 1]) if left else np.ones(3)
        return lambda p: turn.apply(p) * mirror, np.array([-v[16] / 2, v[17] / 2 * (-1 if left else 1), 0]) * mirror

    def bones(self, v, left):
        turn, shift = self.way(v, left)
        lines = [turn(self.bent(k, v)) + shift for k in range(4)]
        return np.concatenate([np.stack([line[:-1], line[1:]], 1) for line in lines])

    def strain(self, v, size, wanted, loose):
        right, left = self.bones(v, False), self.bones(v, True)
        room = self.room * size
        through = np.clip(room + GAP * size - distances(right, left), 0, None).ravel() * 900
        beside = np.clip(room - distances(right, right) - 0.001, 0, None)[self.others] * 500
        bends = v[:16].reshape(4, 4)
        past = np.concatenate([np.clip(-bends[:, 2:], 0, None).ravel(), np.clip(bends[:, 1:] - [1.4, 1.6, 1.0], 0, None).ravel()]) * 20
        return np.concatenate([through, beside, (v - wanted) / loose * 0.35, past])

    def laced(self):
        v = WANTED.copy()
        v[0:16:4] = START
        for size in (0.05, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 1.0):
            v = least_squares(self.strain, v, args=(size, WANTED, LOOSE), max_nfev=60).x
        deep, tight = v, LOOSE.copy()
        tight[16:18] = 0.0005, 0.004
        for far in np.arange(deep[16] + STEP, FAR, STEP):
            v, wanted = v.copy(), deep.copy()
            v[16] = wanted[16] = far
            v = least_squares(self.strain, v, args=(1.0, wanted, tight), max_nfev=120).x
            gap = (distances(self.bones(v, False), self.bones(v, True)) - self.room).min()
            print(f"{1000 * far:4.0f} mm between the knuckles, {1000 * gap:5.1f} mm between the fingers")
            yield v

    def told(self, v):
        upright = lambda p: [round(float(c), 5) for c in (p[0], p[2], -p[1])]
        plain = lambda p: [round(float(c), 5) for c in p]
        turns = {f"{f}_0{j + 1}": upright(self.axes.T @ turn.as_rotvec()) for k, f in enumerate(CLOSE) for j, turn in enumerate(self.turns(k, v))}
        hands = []
        for left in (True, False):
            turn, shift = self.way(v, left)
            hands.append({"wrist": plain(turn(self.wrist) + shift), "across": plain(turn([0, 1, 0])), "along": plain(turn([1, 0, 0]))})
        return {"far": round(float(v[16]), 4), "hands": hands, "turns": turns | {f"thumb_0{k}": [0.0, 0.0, 0.0] for k in (1, 2, 3)}}


if __name__ == "__main__":
    pair = Pair()
    steps = [pair.told(v) for v in pair.laced()]
    Path(sys.argv[1], "weave.json").write_text(json.dumps(steps))
