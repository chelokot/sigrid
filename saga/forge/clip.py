import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as R

from hull import CLOTHS, REGIONS, Asset, outward, region, surface, worn_over

ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = {"cloth": 0.002, "limb": 0.003, "axe": 0.002, "braid": 0.012, "layer": 0.002}
JOINTS = {"hand": dict(swing=72, twist=50), "lowerarm": dict(swing=150, twist=95), "foot": dict(swing=62, twist=35), "calf": dict(swing=150, twist=25), "neck_01": dict(swing=45, twist=50), "head": dict(swing=45, twist=55)}
RIVALS = {"hand_l": ("trunk", "head", "leg_l", "leg_r", "arm_r", "hand_r"), "hand_r": ("trunk", "head", "leg_l", "leg_r", "arm_l", "hand_l"), "arm_l": ("trunk", "head", "leg_l", "leg_r"), "arm_r": ("trunk", "head", "leg_l", "leg_r"), "leg_l": ("leg_r",), "leg_r": ("leg_l",)}


class Model:
    def __init__(self):
        read = Asset()
        bones = read.manifest["bones"]
        self.names = [b["name"] for b in bones]
        up = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]])
        self.inverse = np.linalg.inv(np.array([up @ np.array(b["matrix"]) for b in bones]))
        info = json.loads((ROOT / "work/clip/info.json").read_text())
        self.info = [(name, count, np.array(index).reshape(-1, 3), np.array(rest, float).reshape(-1, 3)) for name, count, index, rest in info["cloth"]]
        self.morphs = info["morphs"]
        self.size = len(self.names) * 16 + sum(count * 3 for _, count, _, _ in self.info) + 10 + len(self.morphs)
        body, axe = surface(read), {k: read[f"axe.{k}"] for k in ("position", "normal", "skinIndex", "skinWeight")}
        short = lambda part: dict(p=part["position"].astype(float), n=part["normal"].astype(float), i=part["skinIndex"].astype(int), w=part["skinWeight"].astype(float))
        self.body, self.axe = short(body), short(axe)
        labels = np.array([list(REGIONS)[region(n)] for n in self.names])
        self.label = labels[self.body["i"][np.arange(len(self.body["i"])), self.body["w"].argmax(1)]]
        trunk = np.flatnonzero(labels == "trunk")
        self.rooted = (self.body["w"] * np.isin(self.body["i"], trunk)).sum(1) > 0.02
        self.rooted |= (np.char.startswith(self.label, "leg")) & (np.abs(self.body["p"][:, 0]) < 0.045)
        position, bind = read["hair.position"].astype(float), read["hair.bind"].astype(float)
        braid = [k for k, n in enumerate(self.names) if n.startswith("braid")]
        chosen = np.isin(bind[..., 0].astype(int), braid[1:])
        self.hair = dict(p=position[chosen][::7], i=np.column_stack([bind[chosen][::7, 0], bind[chosen][::7, 1]]).astype(int), w=np.column_stack([1 - bind[chosen][::7, 2], bind[chosen][::7, 2]]))
        self.baseline = self.limbs(self.body["p"], self.body["n"])
        tree = cKDTree(self.body["p"])
        for k, (name, count, faces, rest) in enumerate(self.info):
            if name == "strips":
                a, b, c = rest[faces].transpose(1, 0, 2)
                normal = sum(np.column_stack([np.bincount(faces[:, i], np.cross(b - a, c - a)[:, j], count) for j in range(3)]) for i in range(3))
                normal *= np.sign((normal * rest * [1, 0, 1]).sum()) / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
                self.info[k] = name, count, faces, rest + normal * 0.006
        self.tucked = {name: self.depth(rest, tree, self.body["p"], self.body["n"], 0.08)[0] > 0 for name, _, _, rest in self.info}
        rest = np.linalg.inv(self.inverse)
        self.parent = [self.names.index(b["parent"]) if b["parent"] else -1 for b in bones]
        self.local = np.array([self.inverse[p] @ rest[k] if p >= 0 else rest[k] for k, p in enumerate(self.parent)])
        spot = cKDTree(self.body["p"])
        shell = np.concatenate([read[f"{kind}.position"][read[f"{kind}.index"].reshape(-1, 3)] for kind in ("skin", "gear")]).astype(float)
        gap, corner = spot.query(shell.reshape(-1, 3))
        self.shell = corner.reshape(-1, 3)[(gap.reshape(-1, 3) < 1e-5).all(1)]
        self.over = {}
        for name in CLOTHS:
            grid, normal = outward(read, name)
            spots = next(rest for n, _, _, rest in self.info if n == name)
            gap, around = cKDTree(self.body["p"]).query(spots, k=12)
            lifted = ((self.body["p"][around] - spots[:, None]) * normal[cKDTree(grid).query(spots)[1]][:, None]).sum(2)
            self.tucked[name] |= ((lifted > 0.001) & (gap < 0.022)).any(1)
            self.over[name] = ~worn_over(self.body["p"], body["piece"], grid, normal)
        edges = lambda faces: np.unique(np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1), axis=0)
        self.edges = {name: edges(faces) for name, _, faces, _ in self.info} | {"axe": edges(read["axe.index"].reshape(-1, 3))}
        self.faces = {name: faces for name, _, faces, _ in self.info}
        self.seams = {name: self.neighbours(faces) for name, _, faces, _ in self.info}

    @staticmethod
    def neighbours(faces):
        edge = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
        order = np.lexsort(edge.T)
        same = np.flatnonzero((edge[order[1:]] == edge[order[:-1]]).all(1))
        return np.column_stack([order[same], order[same + 1]]) % len(faces)

    @staticmethod
    def crumpled(cloth, faces, seams):
        n = np.cross(cloth[faces[:, 1]] - cloth[faces[:, 0]], cloth[faces[:, 2]] - cloth[faces[:, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        return ((n[seams[:, 0]] * n[seams[:, 1]]).sum(1) < 0.5).mean()

    def pose(self, part, bones, normals=False):
        m = np.einsum("bij,bjk->bik", bones, self.inverse)
        blend = np.einsum("vk,vkij->vij", part["w"], m[part["i"]])
        p = np.einsum("vij,vj->vi", blend[:, :3, :3], part["p"]) + blend[:, :3, 3]
        if not normals:
            return p
        n = np.einsum("vij,vj->vi", blend[:, :3, :3], part["n"])
        return p, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)

    @staticmethod
    def depth(points, tree, surface, normal, reach):
        away, near = tree.query(points, k=4, distance_upper_bound=reach)
        found = np.isfinite(away)
        near = np.where(found, near, 0)
        inside = np.where(found, -np.einsum("vkc,vkc->vk", points[:, None] - surface[near], normal[near]), -1)
        solid = found.all(1) & (inside > 0).all(1)
        return np.where(solid, np.minimum(inside.min(1), away[:, 0]), 0), near[:, 0]

    def proven(self, points, depth, p, allowed):
        bad = np.flatnonzero(depth > 0.001)
        if not len(bad):
            return depth
        shell = self.shell[allowed[self.shell].all(1)]
        a, b, c = p[shell].transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
        k = cKDTree((a + b + c) / 3).query(points[bad], k=24)[1]
        q, a, b, c, normal = points[bad][:, None], a[k], b[k], c[k], normal[k]
        height = ((q - a) * normal).sum(2)
        flat = q - height[..., None] * normal
        side = lambda u, v: (np.cross(v - u, flat - u) * normal).sum(2) >= 0
        rim = lambda u, v: flat - u - np.clip(((flat - u) * (v - u)).sum(2) / np.maximum(((v - u) ** 2).sum(2), 1e-12), 0, 1)[..., None] * (v - u)
        away = np.where(side(a, b) & side(b, c) & side(c, a), 0, np.minimum.reduce([np.linalg.norm(rim(*pair), axis=2) for pair in ((a, b), (b, c), (c, a))]))
        reach = np.hypot(away, height)
        close = reach < reach.min(1, keepdims=True) + 1e-4
        depth[bad] = np.minimum(depth[bad], np.where((close & (height > 0)).any(1), 0, reach.min(1)))
        return depth

    def limbs(self, p, n):
        out, label = {}, self.label
        for part, rivals in RIVALS.items():
            mine = np.flatnonzero((label == part) & ~self.rooted) if part[:3] in ("arm", "leg") else np.flatnonzero(label == part)
            theirs = np.flatnonzero(np.isin(label, rivals))
            out[part] = mine, self.depth(p[mine], cKDTree(p[theirs]), p[theirs], n[theirs], 0.06)[0]
        return out

    def strain(self, bones):
        for k, name in enumerate(self.names):
            limit = JOINTS.get(name) or JOINTS.get(name[:-2])
            if not limit:
                continue
            turn = R.from_matrix((np.linalg.inv(self.local[k]) @ np.linalg.inv(bones[self.parent[k]]) @ bones[k])[:3, :3])
            x, y, z, w = turn.as_quat()
            twist = abs(np.degrees(2 * np.arctan2(y, w)))
            twist = min(twist, 360 - twist)
            swing = np.degrees(2 * np.arccos(np.clip(np.hypot(y, w), 0, 1)))
            for kind, value in (("twist", twist), ("swing", swing)):
                if value > limit[kind]:
                    yield f"{name} {kind}", value

    def shown(self, points, depth, near, p, n, label):
        bad = np.flatnonzero(depth > 0.001)
        for part in np.unique(label[near[bad]]):
            mine, other = bad[label[near[bad]] == part], np.flatnonzero(label != part)
            leave = points[mine] + n[near[mine]] * (depth[mine, None] + 0.003)
            away, k = cKDTree(p[other]).query(leave)
            depth[mine[(away < 0.03) & (((leave - p[other][k]) * n[other][k]).sum(1) < 0.002)]] = 0
        return depth

    def check(self, frame):
        bones = frame[:len(self.names) * 16].reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
        at = len(self.names) * 16
        cloths = {}
        for name, count, _, _ in self.info:
            cloths[name] = frame[at:at + count * 3].reshape(-1, 3).astype(float)
            at += count * 3
        report = {f"joint {key}": (1, value, bones[self.names.index(key.split()[0])][:3, 3].round(3).tolist(), "degrees") for key, value in self.strain(bones)}
        p, n = self.pose(self.body, bones, True)
        tree = cKDTree(p)
        def note(kind, points, depth, tolerance, extra=None):
            bad = depth > tolerance
            if bad.any():
                k = np.argmax(depth)
                report[kind] = (int(bad.sum()), float(depth.max() * 1000), points[k].round(3).tolist(), "" if extra is None else str(extra[k]))
        for name, cloth in cloths.items():
            if np.isnan(cloth[0, 0]):
                continue
            over = self.over[name]
            d, near = self.depth(cloth, cKDTree(p[over]), p[over], n[over], 0.05)
            note(f"{name} in body", cloth, self.proven(cloth, self.shown(cloth, d * ~self.tucked[name], near, p[over], n[over], self.label[over]), p, over), TOLERANCE["cloth"], self.label[over][near])
        worn = [name for name, cloth in cloths.items() if not np.isnan(cloth[0, 0])]
        axe = self.pose(self.axe, bones) if frame[at] > 0.5 else None
        for under, above in [(a, b) for k, a in enumerate(worn) for b in worn[k + 1:]] + ([(name, "axe") for name in worn] if axe is not None else []):
            count, where = self.crossings(axe if above == "axe" else cloths[above], self.edges[above], cloths[under], self.faces[under])
            if count:
                report[f"{above} through {under}"] = (count, 0.0, where, "")
        for name in worn:
            count, where = self.crossings(cloths[name], self.edges[name], cloths[name], self.faces[name])
            if count:
                report[f"{name} through itself"] = (count, 0.0, where, "")
            share = self.crumpled(cloths[name], self.faces[name], self.seams[name])
            if share > 0.004:
                report[f"{name} crumpled"] = (1, share * 100, None, "percent")
        for part, (mine, d) in self.limbs(p, n).items():
            note(f"{part} in body", p[mine], np.maximum(d - self.baseline[part][1], 0) * (self.baseline[part][1] < 0.002), TOLERANCE["limb"])
        if axe is not None:
            other = self.label != "hand_r"
            wrist = np.linalg.norm(axe - bones[self.names.index("hand_r")][:3, 3], axis=1) > 0.16
            d, near = self.depth(axe[wrist], cKDTree(p[other]), p[other], n[other], 0.05)
            note("axe in body", axe[wrist], self.proven(axe[wrist], d, p, other), TOLERANCE["axe"], self.label[other][near])
        hair = self.pose(self.hair, bones)
        d, near = self.depth(hair, tree, p, n, 0.08)
        note("braid in body", hair, self.proven(hair, self.shown(hair, d, near, p, n, self.label), p, np.ones(len(p), bool)), TOLERANCE["braid"], self.label[near])
        return report

    @staticmethod
    def crossings(points, edges, cloth, faces):
        a, b = points[edges[:, 0]], points[edges[:, 1]]
        t = cloth[faces]
        centre = t.mean(1)
        reach = np.linalg.norm(t - centre[:, None], axis=2).max() + np.linalg.norm(b - a, axis=1).max() / 2
        away, near = cKDTree(centre).query((a + b) / 2, k=10, distance_upper_bound=min(reach, 0.03))
        edge, slot = np.nonzero(np.isfinite(away))
        if not len(edge):
            return 0, None
        o, d, tri = a[edge], (b - a)[edge], t[near[edge, slot]]
        e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        f = 1 / np.where(np.abs(det) < 1e-14, 1e-14, det)
        s = o - tri[:, 0]
        u = f * (s * h).sum(1)
        q = np.cross(s, e1)
        v = f * (d * q).sum(1)
        w = f * (e2 * q).sum(1)
        apart = (faces[near[edge, slot]][:, :, None] != edges[edge][:, None]).all((1, 2)) | (points is not cloth)
        hit = apart & (u >= 0) & (v >= 0) & (u + v <= 1) & (w > 0) & (w < 1)
        return int(hit.sum()), (o[hit].mean(0).round(3).tolist() if hit.any() else None)


def work(job):
    global model
    if "model" not in globals():
        model = Model()
    name, start, stop = job
    frames = np.memmap(ROOT / f"work/clip/{name}.f32", np.float32, "r").reshape(-1, model.size)
    return [(name, f, model.check(np.array(frames[f]))) for f in range(start, min(stop, len(frames)))]


def main(names, workers, every):
    size = Model().size
    jobs = []
    for name in names:
        frames = (ROOT / f"work/clip/{name}.f32").stat().st_size // 4 // size
        jobs += [(name, f, f + 1) for f in range(0, frames, every)]
    table = defaultdict(list)
    with ProcessPoolExecutor(workers) as pool:
        for rows in pool.map(work, jobs, chunksize=6):
            for name, f, report in rows:
                for kind, found in report.items():
                    table[(name, kind)].append((f, *found))
    print(f"checked {len(jobs)} frames of {len(names)} takes")
    for (name, kind), rows in sorted(table.items(), key=lambda row: -max(r[2] for r in row[1]) * len(row[1])):
        worst = max(rows, key=lambda r: (r[2], r[1]))
        print(f"{name:10s} {kind:22s} frames {len(rows):4d}  worst {worst[2]:6.1f} mm at frame {worst[0]:3d}, {worst[1]:5d} points {worst[4]}")
    (ROOT / "work/clip/report.json").write_text(json.dumps({f"{a}|{b}": rows for (a, b), rows in table.items()}))
    print("clean" if not table else f"{sum(len({r[0] for r in rows}) for rows in table.values())} frame findings")
    return bool(table)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1].split(","), int(sys.argv[2]), int(sys.argv[3])))
