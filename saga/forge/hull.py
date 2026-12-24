import json
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
CELL = 0.019
REGIONS = {"trunk": ("pelvis", "spine", "clavicle", "neck"), "head": ("head",), "arm_l": ("upperarm_l", "lowerarm_l"), "arm_r": ("upperarm_r", "lowerarm_r"),
           "hand_l": ("hand_l", "thumb", "index", "middle", "ring", "pinky"), "hand_r": ("hand_r", "thumb", "index", "middle", "ring", "pinky"),
           "leg_l": ("thigh", "calf", "foot", "ball"), "leg_r": ("thigh", "calf", "foot", "ball")}
CLOTHS = ("skirt", "strips", "cloak")


def region(name):
    for k, (key, heads) in enumerate(REGIONS.items()):
        if name.startswith(heads) and (key[-2] != "_" or name.endswith(key[-2:])):
            return k
    return 0


class Asset:
    def __init__(self, folder=ROOT / "assets"):
        self.folder = folder
        self.manifest = json.loads((folder / "sigrid.json").read_text())
        self.blob = np.memmap(folder / "sigrid.bin", np.uint8, "r")

    def __getitem__(self, name):
        a = self.manifest["arrays"][name]
        size = int(np.prod(a["shape"])) * np.dtype(a["type"]).itemsize
        return np.frombuffer(self.blob[a["offset"]:a["offset"] + size].tobytes(), a["type"]).reshape(a["shape"])

    def append(self, arrays):
        old = [a["offset"] for name, a in self.manifest["arrays"].items() if name.split(".")[0] in {n.split(".")[0] for n in arrays}]
        end = min(old, default=len(self.blob))
        self.manifest["arrays"] = {k: a for k, a in self.manifest["arrays"].items() if a["offset"] < end}
        with open(self.folder / "sigrid.bin", "r+b") as out:
            out.truncate(end)
            out.seek(end)
            for name, array in arrays.items():
                out.write(b"\0" * (-out.tell() % 16))
                self.manifest["arrays"][name] = {"offset": out.tell(), "type": array.dtype.name, "shape": list(array.shape)}
                out.write(array.tobytes())
        (self.folder / "sigrid.json").write_text(json.dumps(self.manifest))


def outward(asset, name):
    grid = asset[f"{name}.position"].astype(float)
    normal = np.cross(np.gradient(grid, axis=1), np.gradient(grid, axis=0))
    centre = np.array([0, 0, -0.01]) if name != "cloak" else np.array([0, 0, 0.02])
    away = (grid - centre) * [1, 0, 1]
    normal *= np.sign((normal * away).sum(-1, keepdims=True))
    return grid.reshape(-1, 3), (normal / np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-9)).reshape(-1, 3)


def radial(asset, points, bone):
    up = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]])
    frame = np.array([up @ np.array(b["matrix"]) for b in asset.manifest["bones"]])
    start, way = frame[bone, :3, 3], frame[bone, :3, 1]
    out = points - start - way * np.maximum(((points - start) * way).sum(1, keepdims=True), 0)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def pieces(position, faces):
    _, weld = np.unique(np.round(position / 1e-5).astype(int), axis=0, return_inverse=True)
    a, b = weld.ravel()[np.concatenate([faces[:, :2], faces[:, 1:]])].T
    return connected_components(coo_matrix((np.ones(len(a)), (a, b)), (len(position),) * 2))[1][weld.ravel()] + 1


def worn_over(points, piece, grid, normal):
    away, near = cKDTree(grid).query(points)
    above = (away < 0.07) & (((points - grid[near]) * normal[near]).sum(1) > -0.004)
    share = np.bincount(piece, above) / np.maximum(np.bincount(piece), 1)
    small = [np.ptp(points[piece == k], axis=0).max() < 0.16 if 0.3 < share[k] < 1 and k else False for k in range(len(share))]
    return above | np.array(small)[piece]


def seen(position, normal, views=96, cell=0.004):
    """Which points can be looked at from outside: the lining of the mouth, the nostrils and the eye sockets cannot."""
    k = np.arange(views) + 0.5
    tilt, turn = np.arccos(1 - 2 * k / views), k * np.pi * (1 + 5 ** 0.5)
    times = np.zeros(len(position), int)
    for way in np.column_stack([np.cos(turn) * np.sin(tilt), np.sin(turn) * np.sin(tilt), np.cos(tilt)]):
        across = np.linalg.svd(way[None])[2][1:]
        spot, depth = np.round(position @ across.T / cell).astype(int), position @ way
        spot -= spot.min(0) - 1
        front = np.full(spot.max(0) + 2, -np.inf)
        for shift in np.ndindex(3, 3):
            np.maximum.at(front, tuple((spot + shift - 1).T), depth)
        times += (normal @ way > 0.2) & (depth > front[tuple(spot.T)] - 1.5 * cell)
    return times > 2


def surface(asset):
    body = asset["skin.scalp"][:, 0] > -0.5
    skin = {k: asset[f"skin.{k}"][body] for k in ("position", "normal", "skinIndex", "skinWeight")} | {"piece": np.zeros(body.sum(), int)}
    head = [b["name"] for b in asset.manifest["bones"]].index("head")
    inner = skin["skinIndex"][np.arange(body.sum()), skin["skinWeight"].argmax(1)] == head
    inner[inner] = ~seen(skin["position"][inner].astype(float), skin["normal"][inner].astype(float))
    print("lining of the head", int(inner.sum()))
    skin = {k: a[~inner] for k, a in skin.items()}
    gear = {k: asset[f"gear.{k}"] for k in ("position", "normal", "skinIndex", "skinWeight")}
    gear["piece"] = pieces(gear["position"], asset["gear.index"].reshape(-1, 3))
    away, near = cKDTree(skin["position"]).query(gear["position"])
    strongest = gear["skinIndex"][np.arange(len(away)), gear["skinWeight"].argmax(1)]
    outer = (gear["normal"] * np.where(away[:, None] < 0.012, skin["normal"][near], radial(asset, gear["position"], strongest))).sum(1) > 0.25
    hanging = np.array([b["name"].startswith(("braid", "lock")) for b in asset.manifest["bones"]])
    outer &= ~hanging[strongest]
    whole = {k: np.concatenate([skin[k], gear[k][outer]]) for k in skin}
    tree = cKDTree(whole["position"])
    hidden = np.zeros(len(whole["position"]), bool)
    for reach in (0.004, 0.009, 0.016):
        far, above = tree.query(whole["position"] + whole["normal"] * reach)
        lifted = ((whole["position"][above] - whole["position"]) * whole["normal"]).sum(1)
        hidden |= (far < 0.004) & (lifted > 0.6 * reach) & ((whole["normal"] * whole["normal"][above]).sum(1) > 0.5)
    kept = {k: a[~hidden] for k, a in whole.items()}
    grain = np.round(kept["position"] / 0.004).astype(int)
    first = np.unique(np.column_stack([grain, np.round(kept["normal"]).astype(int)]), axis=0, return_index=True)[1]
    away, near = cKDTree(kept["position"][first]).query(kept["position"], k=40, distance_upper_bound=0.022)
    around = np.where(np.isfinite(away)[..., None], kept["normal"][first[np.minimum(near, len(first) - 1)]], 0)
    around *= np.maximum((around * kept["normal"][:, None]).sum(-1, keepdims=True) + 0.2, 0)
    normal = around.sum(1)
    kept["normal"] = normal / np.linalg.norm(normal, axis=1, keepdims=True)
    return kept


def sample(points, bones):
    p, n = points["position"].astype(float), points["normal"].astype(float)
    kind = np.array([region(b["name"]) for b in bones])
    strongest = points["skinIndex"][np.arange(len(p)), points["skinWeight"].argmax(1)]
    side = np.round(n / 1.3).astype(int)
    key = np.column_stack([np.floor(p / CELL).astype(int), side, kind[strongest]])
    _, group = np.unique(key, axis=0, return_inverse=True)
    group = group.ravel()
    count = np.bincount(group)
    mean = lambda a: np.column_stack([np.bincount(group, a[:, c]) for c in range(a.shape[1])]) / count[:, None]
    centre, normal = mean(p), mean(n)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    rank = ((p - centre[group]) ** 2).sum(1)
    order = np.lexsort((rank, group))
    first = order[np.unique(group[order], return_index=True)[1]]
    return dict(position=p[first], normal=normal, skinIndex=points["skinIndex"][first], skinWeight=points["skinWeight"][first], region=kind[strongest[first]], piece=points["piece"][first])


def main():
    asset = Asset()
    hull = sample(surface(asset), asset.manifest["bones"])
    p = hull["position"]
    skip = np.zeros(len(p), int)
    for bit, name in enumerate(CLOTHS):
        grid, normal = outward(asset, name)
        skip |= worn_over(p, hull["piece"], grid, normal).astype(int) << bit
        print(name, "ignores", int((skip >> bit & 1).sum()))
    axe = asset["axe.position"].astype(float)
    _, first = np.unique(np.floor(axe / 0.016).astype(int), axis=0, return_index=True)
    print("hull", len(p), {k: int((hull["region"] == i).sum()) for i, k in enumerate(REGIONS)}, "axe", len(first))
    asset.append({"hull.position": p.astype(np.float32), "hull.normal": hull["normal"].astype(np.float32), "hull.skinIndex": hull["skinIndex"], "hull.skinWeight": hull["skinWeight"].astype(np.float32),
                  "hull.region": np.column_stack([hull["region"], skip]).astype(np.uint8), "hull.axe": axe[first].astype(np.float32)})


if __name__ == "__main__":
    sys.exit(main())
