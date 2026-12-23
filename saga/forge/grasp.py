import json
import sys
from itertools import product
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as R

WORK = Path(__file__).resolve().parents[1] / "work"
RADIUS, FLESH = 0.0145, 0.0016
LIMITS = {"01": 92, "02": 108, "03": 72}
CLOSE = ("index", "middle", "ring", "pinky")


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


class Hand:
    def __init__(self):
        raw = np.load(WORK / "figure.npz")
        self.bones = {b["name"]: b for b in json.loads((WORK / "rig.json").read_text())["bones"]}
        names = list(raw["names"])
        chosen = [n for n in names if n.endswith("_r") and n.split("_")[0] in ("hand", "thumb", *CLOSE)]
        weights = raw["weights"][:, [names.index(n) for n in chosen]].astype(float)
        mine = weights.sum(1) > 0.6
        self.names, self.points, self.weights = chosen, raw["points"][mine].astype(float), weights[mine] / weights[mine].sum(1, keepdims=True)
        self.strongest = np.array(chosen)[self.weights.argmax(1)]
        self.rest = {n: np.array(self.bones[n]["matrix"]) for n in chosen}
        at = lambda n: self.rest[n][:3, 3]
        self.wrist, self.reach = at("hand_r"), unit(at("middle_01_r") - at("hand_r"))
        across = unit(at("index_01_r") - at("pinky_01_r"))
        palm = unit(np.cross(across, self.reach))
        curl = at("middle_03_r") - at("middle_01_r")
        self.palm = palm * np.sign(curl @ palm)
        self.across, self.sense = across, np.sign(np.cross(self.palm, across) @ self.reach)
        self.knuckles = (at("index_01_r") + at("pinky_01_r")) / 2
        self.turns = {n: R.identity() for n in chosen}
        self.hinge = {}
        for finger in CLOSE:
            along = unit(at(f"{finger}_02_r") - at(f"{finger}_01_r"))
            self.hinge[finger] = unit(np.cross(along, self.palm))

    def world(self):
        out = {}
        for n in self.names:
            parent = self.bones[n]["parent"]
            m = np.eye(4)
            m[:3, :3] = self.turns[n].as_matrix()
            pivot = self.rest[n][:3, 3]
            m[:3, 3] = pivot - m[:3, :3] @ pivot
            out[n] = (out[parent] if parent in out else np.eye(4)) @ m
        return out

    def posed(self, mask=slice(None)):
        world = self.world()
        blend = np.einsum("vb,bij->vij", self.weights[mask], np.array([world[n] for n in self.names]))
        return np.einsum("vij,vj->vi", blend[:, :3, :3], self.points[mask]) + blend[:, :3, 3]

    def gap(self, p, centre):
        d = p - centre
        return np.linalg.norm(d - np.outer(d @ self.axis, self.axis), axis=1) - RADIUS

    def seat(self, slide):
        palm = self.strongest == "hand_r"
        low, high = 0.0, 0.08
        base = self.knuckles + self.reach * slide
        for _ in range(30):
            middle = (low + high) / 2
            if self.gap(self.points[palm], base + self.palm * middle).min() < -FLESH:
                low = middle
            else:
                high = middle
        return base + self.palm * high

    def close(self, centre):
        angles = {}
        for finger in CLOSE:
            for joint in ("01", "02", "03"):
                name = f"{finger}_{joint}_r"
                own = np.isin(self.strongest, [name] + ([f"{finger}_03_r"] if joint == "02" else []))
                low = 0.0
                for angle in np.arange(0, LIMITS[joint] + 1, 3.0):
                    self.turns[name] = R.from_rotvec(self.hinge[finger] * np.radians(angle))
                    if self.gap(self.posed(own), centre).min() < -FLESH:
                        break
                    low = angle
                self.turns[name] = R.from_rotvec(self.hinge[finger] * np.radians(low))
                angles[name] = low
        return angles

    def hold(self, slide, tilt, press):
        self.axis = R.from_rotvec(self.palm * np.radians(tilt) * self.sense).apply(self.across)
        centre = self.seat(slide)
        for _ in range(2):
            self.turns = {n: R.identity() for n in self.names}
            angles = self.close(centre)
            centre = centre - self.palm * (self.gap(self.posed(self.strongest == "hand_r"), centre).min() + FLESH) * press
        return centre, self.close(centre)

    def thumb(self, centre):
        mine = np.char.startswith(self.strongest, "thumb")
        fingers = np.isin(np.array([s.split("_")[0] for s in self.strongest]), CLOSE)
        others = cKDTree(self.posed(fingers))
        pad = self.strongest[mine] == "thumb_03_r"
        along = unit(self.rest["thumb_02_r"][:3, 3] - self.rest["thumb_01_r"][:3, 3])
        inward = unit(np.cross(along, self.palm))
        spread = unit(np.cross(inward, along))

        def set_(v):
            self.turns["thumb_01_r"] = R.from_rotvec(inward * v[0] + spread * v[1] + along * v[2])
            self.turns["thumb_02_r"] = R.from_rotvec(inward * v[3])
            self.turns["thumb_03_r"] = R.from_rotvec(inward * v[4])

        def cost(v):
            set_(v)
            p = self.posed(mine)
            g = self.gap(p, centre)
            near = others.query(p)[0]
            order = np.sort(g[pad])[:40]
            return 4e5 * np.mean(np.clip(order, 0, None) ** 2) * 10 + 6e6 * np.mean(np.clip(-FLESH - g, 0, None) ** 2) + 6e6 * np.mean(np.clip(0.0025 - near, 0, None) ** 2) + 0.25 * np.sum(np.array(v) ** 2 * [1, 1, 3, 1, 1]) + 9 * np.clip(-np.array(v)[3:], 0, None).sum()

        best = min((minimize(cost, start, method="Powell", options={"maxiter": 60, "xtol": 1e-3, "ftol": 1e-4}) for start in ([0.3, 0, 0, 0.4, 0.4], [0.7, 0.5, 0.2, 0.3, 0.3], [0.5, -0.5, -0.2, 0.3, 0.3])), key=lambda r: r.fun)
        set_(best.x)
        return best


def main():
    hand = Hand()
    best = None
    for slide, tilt, press in product(np.arange(-0.020, -0.0079, 0.003), (-6, 0, 6), (0, 0.5)):
        centre, angles = hand.hold(slide, tilt, press)
        gap = np.array([hand.gap(hand.posed(hand.strongest == n), centre).min() for n in angles])
        bend = np.array([[angles[f"{f}_{j}_r"] for j in ("01", "02", "03")] for f in CLOSE])
        palm = hand.gap(hand.posed(hand.strongest == "hand_r"), centre).min()
        score = np.sum(np.abs(gap) < 0.0022) - 0.02 * np.abs(bend.mean(0) - [68, 82, 42]).sum() - 0.03 * bend.std(0).sum() - 300 * abs(palm)
        print(f"slide {1000 * slide:5.1f} mm tilt {tilt:3d} press {press:.1f} contacts {np.sum(np.abs(gap) < 0.0022):2d}/12 palm {1000 * palm:4.1f} mm  mean flexion {bend.mean(0).round(0)}  score {score:.2f}")
        if best is None or score > best[0]:
            best = (score, slide, tilt, press)
    centre, angles = hand.hold(*best[1:])
    result = hand.thumb(centre)
    gaps = {n: round(1000 * float(hand.gap(hand.posed(hand.strongest == n), centre).min()), 1) for n in hand.names}
    print("angles", angles, "thumb", np.degrees(result.x).round(0), "gap mm", gaps)
    turns = {n: (R.from_matrix(hand.rest[n][:3, :3]).inv() * t * R.from_matrix(hand.rest[n][:3, :3])).as_quat().tolist() for n, t in hand.turns.items() if n != "hand_r"}
    (WORK / "grasp.json").write_text(json.dumps({"centre": centre.tolist(), "axis": hand.axis.tolist(), "reach": hand.reach.tolist(), "radius": RADIUS, "turns": turns, "world": {n: t.as_rotvec().tolist() for n, t in hand.turns.items() if n != "hand_r"}}))


if __name__ == "__main__":
    sys.exit(main())
