"""Packs the built character into a VRM 1.0 file: ordinary meshes and spring bones for every program, full strands and cloth in optional extensions."""
import base64
import json
import struct
import sys

import numpy as np
from PIL import Image

from atlas import MOUTH, reader

SEAM = 0.012
STILL = 2e-5
REST = {"close": 0.10, "blinkL": 0.085, "blinkR": 0.085}
YUP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]])
CUPS = {"FLOAT": 5126, "UINT": 5125, "USHORT": 5123, "UBYTE": 5121}
KINDS = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}
KAPPA = np.radians(4.5)
FINGERS = {"index": "Index", "middle": "Middle", "ring": "Ring", "pinky": "Little"}
BRUSH = {
    "hair": {"thickness": 0.00024, "gloss": 0.85, "sway": 0.009, "colors": [[0.075, 0.024, 0.011], [0.215, 0.076, 0.031], [0.42, 0.200, 0.098]]},
    "fur": {"thickness": 0.00042, "gloss": 0.32, "sway": 0.006, "colors": [[0.030, 0.022, 0.018], [0.115, 0.080, 0.056], [0.33, 0.275, 0.22]]},
}
RIBBONS = {"hair": ("hair", False, 9000, 9, 0.0013), "braid": ("hair", True, 3200, 24, 0.0014), "fur": ("fur", False, 12000, 4, 0.0018)}
SWATCH = 64
CLOAK = (7, 6)
SHEETS = {"skirt": 0.0028, "strips": 0.0026, "cloak": 0.0042}
CLOTH = {
    "skirt": {"massPerArea": 0.45, "bendCompliance": 1e-5, "stretchCompliance": 0.0, "damping": 1.9, "pinnedRows": 2, "windDrag": 0.7},
    "cloak": {"massPerArea": 0.60, "bendCompliance": 2e-5, "stretchCompliance": 0.0, "damping": 1.2, "pinnedRows": 3, "windDrag": 1.0},
}
SPRINGS = {"braid": (1.0, 0.10, 0.40, 0.022), "lockl": (1.2, 0.05, 0.40, 0.008), "lockr": (1.2, 0.05, 0.40, 0.008), "cloak": (0.9, 0.08, 0.45, 0.03)}
FEELINGS = {
    "happy": {"smileL": 0.75, "smileR": 0.75, "cheek": 0.45, "dimple": 0.3, "squint": 0.2},
    "angry": {"browDownL": 1.0, "browDownR": 1.0, "sneer": 0.35, "press": 0.4, "frown": 0.3, "squint": 0.3},
    "sad": {"browInner": 1.0, "frown": 0.38, "chin": 0.45, "squint": 0.2},
    "relaxed": {"smileL": 0.3, "smileR": 0.3, "cheek": 0.15, "blink": 0.2},
    "surprised": {"browInner": 0.8, "browOuterL": 0.9, "browOuterR": 0.9, "jaw": 0.35, "funnel": 0.15},
    "aa": {"jaw": 0.55, "lowerDown": 0.2, "upperUp": 0.1},
    "ih": {"jaw": 0.15, "stretch": 0.4, "lowerDown": 0.35, "upperUp": 0.15},
    "ou": {"pucker": 0.8, "funnel": 0.3, "jaw": 0.12},
    "ee": {"jaw": 0.12, "stretch": 0.55, "smileL": 0.2, "smileR": 0.2, "lowerDown": 0.35},
    "oh": {"jaw": 0.4, "funnel": 0.5, "pucker": 0.35},
    "blink": {"blink": 1.0},
}
GAPS = {"jaw": 30.0, "sneer": 7.2, "funnel": 10.0, "upperUp": 7.9, "lowerDown": 6.0, "shrug": 4.6, "press": -2.3, "pucker": -1.4, "dimple": -2.0, "roll": -1.35, "chin": -6.8}
PAIRED = {"eyeBlink": "blink", "eyeSquint": "squint", "cheekSquint": "cheek", "browDown": "browDown", "browOuterUp": "browOuter", "noseSneer": "sneer", "mouthSmile": "smile", "mouthFrown": "frown", "mouthDimple": "dimple",
          "mouthStretch": "stretch", "mouthPress": "press", "mouthUpperUp": "upperUp", "mouthLowerDown": "lowerDown"}
WHOLE = {"browInnerUp": {"browInner": 1}, "jawOpen": {"jaw": 1}, "mouthClose": {"close": 1}, "mouthFunnel": {"funnel": 1}, "mouthPucker": {"pucker": 1}, "mouthRollLower": {"roll": 1}, "mouthRollUpper": {"rollUp": 1},
         "mouthShrugLower": {"chin": 1}, "mouthShrugUpper": {"shrug": 1}, "cheekPuff": {"puff": 1}, "mouthLeft": {"shift": 1},
         "tongueOut": {"tongue": 1, "tongueLift": 0.3, "tongueFall": 1, "jaw": 0.42}}


def smooth(x, low, high):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True).clip(1e-12)


def upright(normal):
    size = np.linalg.norm(normal, axis=1, keepdims=True)
    return np.where(size > 1e-6, normal / size.clip(1e-6), [0.0, 1.0, 0.0])


def quaternion(m):
    k = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0], [m[1, 0] + m[0, 1], m[1, 1] - m[0, 0] - m[2, 2], 0, 0], [m[2, 0] + m[0, 2], m[2, 1] + m[1, 2], m[2, 2] - m[0, 0] - m[1, 1], 0], [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], np.trace(m)]]) / 3
    values, vectors = np.linalg.eigh(k)
    return vectors[:, values.argmax()]


def basis(along, across):
    along = unit(along)
    across = unit(across - along * (across @ along))
    return np.stack([along, across, np.cross(along, across)], 1)


class File:
    def __init__(self):
        self.blob = bytearray()
        self.json = {"asset": {"version": "2.0", "generator": "sigrid forge/vrm.py"}, "scene": 0, "scenes": [{"name": "Sigrid", "nodes": []}], "nodes": [], "meshes": [], "skins": [], "materials": [], "textures": [], "images": [],
                     "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}], "accessors": [], "bufferViews": [], "extensionsUsed": [], "extensions": {}}

    def add(self, key, value):
        self.json[key].append(value)
        return len(self.json[key]) - 1

    def view(self, data, target=None):
        self.blob += b"\0" * (-len(self.blob) % 4)
        view = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data)}
        self.blob += data
        return self.add("bufferViews", view | ({"target": target} if target else {}))

    def accessor(self, values, kind="FLOAT", target=None, bounds=False, normalized=False):
        types = {"FLOAT": "<f4", "UINT": "<u4", "USHORT": "<u2", "UBYTE": "u1"}
        values = np.ascontiguousarray(values, types[kind])
        width = 1 if values.ndim == 1 else values.shape[1]
        entry = {"bufferView": self.view(values.tobytes(), target), "componentType": CUPS[kind], "count": len(values), "type": KINDS[width]}
        if normalized:
            entry["normalized"] = True
        if bounds:
            entry["min"], entry["max"] = ([float(v) for v in np.atleast_1d(f(values, 0))] for f in (np.min, np.max))
        return self.add("accessors", entry)

    def sparse(self, values, bounds):
        moved = np.where(np.abs(values).max(1) > STILL)[0]
        values = np.where(np.abs(values).max(1, keepdims=True) > STILL, values, 0).astype("<f4")
        if not len(moved):
            moved = np.array([0])
        entry = {"componentType": 5126, "count": len(values), "type": "VEC3",
                 "sparse": {"count": len(moved), "indices": {"bufferView": self.view(moved.astype("<u4").tobytes()), "componentType": 5125}, "values": {"bufferView": self.view(values[moved].tobytes())}}}
        if bounds:
            entry["min"], entry["max"] = [float(v) for v in values.min(0)], [float(v) for v in values.max(0)]
        return self.add("accessors", entry)

    def texture(self, name, data, mime):
        return self.add("textures", {"name": name, "sampler": 0, "source": self.add("images", {"name": name, "mimeType": mime, "bufferView": self.view(data)})})

    def save(self, path):
        self.blob += b"\0" * (-len(self.blob) % 4)
        self.json["buffers"] = [{"byteLength": len(self.blob)}]
        text = json.dumps(self.json, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        with open(path, "wb") as out:
            out.write(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(self.blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(self.blob), 0x004E4942) + self.blob)
        return 28 + len(text) + len(self.blob)


class Export:
    def __init__(self, assets, baked):
        self.manifest, self.array = reader(assets)
        self.baked, self.file = baked, File()
        self.names = [b["name"] for b in self.manifest["bones"]]
        self.bind = np.array([YUP @ np.array(b["matrix"], float).reshape(4, 4) for b in self.manifest["bones"]])
        self.parents = [self.names.index(b["parent"]) if b["parent"] else None for b in self.manifest["bones"]]
        self.sheets = {k: np.frombuffer(base64.b64decode(v["data"]), {"Float32Array": "<f4", "Uint32Array": "<u4"}[v["type"]]) for k, v in json.load(open(f"{baked}/sheets.json")).items()}
        self.shapes()
        self.joints()

    def at(self, name):
        return self.bind[self.names.index(name)][:3, 3]

    def shapes(self):
        self.targets = []
        for k, name in enumerate(self.manifest["shapes"]):
            if name[-1] in "LR" or name in ("jaw", "shift", "close") or name.startswith("tongue"):
                self.targets.append((name, k, None))
            else:
                self.targets += [(f"{name}{side}", k, i) for i, side in enumerate("LR")]

    def half(self, x, side):
        left = smooth(x, -SEAM, SEAM)
        return 1.0 if side is None else left if side == 0 else 1 - left

    def joints(self):
        """Rest pose of the nodes is a T-pose; the mesh keeps its own bind pose, so nothing is resampled."""
        turns = {}
        for side, sign in (("l", 1), ("r", -1)):
            shoulder, elbow, wrist = (self.at(f"{n}_{side}") for n in ("upperarm", "lowerarm", "hand"))
            hinge = np.cross(elbow - shoulder, wrist - elbow)
            out = np.array([sign, 0, 0.0])
            up = np.array([0, sign, 0.0]) if np.cross([sign, 0, 0], [0, 0, 1.0])[1] * sign > 0 else np.array([0, -sign, 0.0])
            up = np.cross(out, [0, 0, 1.0])
            for name, a, b in (("upperarm", shoulder, elbow), ("lowerarm", elbow, wrist)):
                turns[f"{name}_{side}"] = basis(out, up) @ basis(b - a, hinge).T
            middle, index, little = (self.at(f"{n}_01_{side}") for n in ("middle", "index", "pinky"))
            hand = basis(out, np.array([0, 0, 1.0])) @ basis(middle - wrist, index - little).T
            turns[f"hand_{side}"] = hand
            for finger in FINGERS:
                spots = [self.at(f"{finger}_0{k}_{side}") for k in (1, 2, 3)]
                spots.append(spots[2] + (self.bind[self.names.index(f"{finger}_03_{side}")][:3, 1]) * 0.02)
                for k in range(3):
                    turns[f"{finger}_0{k + 1}_{side}"] = basis(out, np.array([0, 0, 1.0])) @ basis(spots[k + 1] - spots[k], index - little).T
            for k in (1, 2, 3):
                turns[f"thumb_0{k}_{side}"] = hand
        self.world = self.bind.copy()
        head, settled = self.names.index("head"), self.sheets["settled"].reshape(-1, 4, 4).transpose(0, 2, 1)
        for i, name in enumerate(self.names):
            p = self.parents[i]
            if p is None:
                continue
            carried = self.world[p] @ np.linalg.inv(self.bind[p]) @ self.bind[i]
            if self.manifest["bones"][i].get("chain"):
                carried = self.world[head] @ np.linalg.inv(self.bind[head]) @ settled[i]
            if name in turns:
                carried[:3, :3] = turns[name] @ self.bind[i][:3, :3]
            self.world[i] = carried
        nodes = self.file.json["nodes"]
        for i, name in enumerate(self.names):
            p = self.parents[i]
            local = self.world[i] if p is None else np.linalg.inv(self.world[p]) @ self.world[i]
            nodes.append({"name": name, "translation": local[:3, 3].tolist(), "rotation": quaternion(local[:3, :3]).tolist()})
            if p is not None:
                nodes[p].setdefault("children", []).append(i)
        self.root = 0
        self.extra = []

    def joint(self, name, parent, place):
        """A bone that exists only in the export, given by its place in the bind pose."""
        node = len(self.file.json["nodes"])
        bind = np.eye(4)
        bind[:3, 3] = place
        world = self.world[parent] @ np.linalg.inv(self.bind[parent]) @ bind
        local = np.linalg.inv(self.world[parent]) @ world
        self.file.json["nodes"].append({"name": name, "translation": local[:3, 3].tolist(), "rotation": quaternion(local[:3, :3]).tolist()})
        self.file.json["nodes"][parent].setdefault("children", []).append(node)
        self.bind, self.world = np.concatenate([self.bind, bind[None]]), np.concatenate([self.world, world[None]])
        self.names.append(name)
        self.parents.append(parent)
        return node

    def material(self, name, kind=None, **more):
        entry = {"name": name, "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.6}} | more
        if kind:
            read = lambda part: open(f"{self.baked}/{kind}.{part}.jpg", "rb").read()
            surface = {"index": self.file.texture(f"{kind}_surface", read("surface"), "image/jpeg")}
            entry["pbrMetallicRoughness"] = {"baseColorTexture": {"index": self.file.texture(f"{kind}_color", read("color"), "image/jpeg")}, "metallicRoughnessTexture": surface, "metallicFactor": 1.0, "roughnessFactor": 1.0}
            entry |= {"normalTexture": {"index": self.file.texture(f"{kind}_normal", read("normal"), "image/jpeg")}, "occlusionTexture": surface}
        return self.file.add("materials", entry)

    def primitive(self, position, normal, uv, joints, weights, index, material, moves=None, color=None):
        used, index = np.unique(index, return_inverse=True)
        pick = lambda a: a[used]
        joints, weights = pick(joints).astype(int), pick(weights).astype(np.float64)
        for late in range(1, 4):
            for early in range(late):
                same = joints[:, early] == joints[:, late]
                weights[same, early] += weights[same, late]
                weights[same, late] = 0
        weights = np.where(weights < 1e-4, 0, weights)
        weights = (weights / weights.sum(1, keepdims=True)).astype("<f4")
        joints = np.where(weights > 0, joints, 0)
        put = self.file.accessor
        entry = {"attributes": {"POSITION": put(pick(position), target=34962, bounds=True), "NORMAL": put(upright(pick(normal)), target=34962), "TEXCOORD_0": put(pick(uv), target=34962), "JOINTS_0": put(joints, "USHORT" if joints.max() > 255 else "UBYTE", 34962), "WEIGHTS_0": put(weights, target=34962)},
                 "indices": put(index.ravel(), "UINT", 34963), "material": material}
        if color is not None:
            entry["attributes"]["COLOR_0"] = put(np.round(np.clip(pick(color), 0, 1) * 255), "UBYTE", 34962, normalized=True)
        if moves is not None:
            entry["targets"] = [{"POSITION": self.file.sparse(p[used], True)} | ({"NORMAL": self.file.sparse(n[used], False)} if n is not None else {}) for p, n in moves]
        return entry

    def mesh(self, name, primitives, targets=False):
        mesh = {"name": name, "primitives": primitives}
        if targets:
            mesh |= {"weights": [0.0] * len(self.targets), "extras": {"targetNames": [t[0] for t in self.targets]}}
        node = self.file.add("nodes", {"name": name, "mesh": self.file.add("meshes", mesh), "skin": 0})
        self.extra.append(node)
        return node

    def body(self):
        get = lambda k: self.array(f"skin.{k}")
        position, normal, uv, index = get("position"), get("normal"), get("uv") * [1, -1] + [0, 1], get("index")
        joints, weights, mask = get("skinIndex"), get("skinWeight"), get("scalp")[:, 0]
        layers = get("morph").view(np.float16).reshape(2 * len(self.manifest["shapes"]), -1, 4)[:, :len(position), :3].astype(np.float32)
        moves = []
        for name, k, side in self.targets:
            share = np.broadcast_to(self.half(position[:, 0], side), len(position))[:, None]
            moved = layers[2 * k] * share
            if self.manifest["shapes"][k] == "blink":
                for x, y, z, size in self.manifest["eyes"]:
                    centre = np.array([x, y, z])
                    away = position + moved - centre
                    far = np.linalg.norm(away, axis=1)
                    caught = (far < size + 0.0009) & (away[:, 2] > 0) & (np.linalg.norm(position - centre, axis=1) > size * 0.93) & (np.abs(moved).max(1) > 0)
                    moved = np.where(caught[:, None], centre + away / far[:, None].clip(1e-9) * (size + 0.0009) - position, moved)
            moves.append((moved, layers[2 * k + 1] * share))
        position, normal = position.copy(), normal.copy()
        for (name, _, _), (moved, bent) in zip(self.targets, moves):
            rest = REST.get(name, 0)
            position += moved * rest
            normal += bent * rest
        moves = [(moved * (1 - REST.get(name, 0)), bent * (1 - REST.get(name, 0))) for (name, _, _), (moved, bent) in zip(self.targets, moves)]
        inside = mask < MOUTH
        faces = inside[index].any(1)
        stir = np.zeros(len(position), bool)
        for p, _ in moves:
            stir |= np.abs(p).max(1) > STILL
        lively = stir[index].any(1) & ~faces
        skin, mouth = self.material("Skin", "skin"), self.material("Mouth", "mouth", doubleSided=True)
        both = [position, normal, uv, joints, weights]
        atlas = json.load(open(f"{self.baked}/atlas.json"))
        blob = open(f"{self.baked}/atlas.bin", "rb").read()
        self.atlas = lambda n: np.frombuffer(blob, TYPES[atlas[n]["type"]], int(np.prod(atlas[n]["shape"])), atlas[n]["offset"]).reshape(atlas[n]["shape"])
        source = self.atlas("mouth.source")
        lash = self.brows(moves)
        self.face = self.mesh("Face", [
            self.primitive(*both, index[lively], skin, moves),
            self.primitive(position[source], normal[source], self.atlas("mouth.uv") * [1, -1] + [0, 1], joints[source], weights[source], self.atlas("mouth.index"), mouth, [(p[source], n[source]) for p, n in moves]),
            lash], True)
        self.mesh("Body", [self.primitive(*both, index[~lively & ~faces], skin)])
        self.centres(position, joints, weights)

    def centres(self, position, joints, weights):
        main = joints[np.arange(len(joints)), weights.argmax(1)]
        def girth(bones, a, b, share=60):
            points = position[np.isin(main, [self.names.index(n) for n in bones])]
            along = np.clip((points - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
            return float(np.percentile(np.linalg.norm(points - a - along[:, None] * (b - a), axis=1), share))
        self.girth = girth

    def brows(self, _):
        line, bind, info, upper = (self.array(f"face.{k}") for k in ("position", "bind", "strand", "upper"))
        moves = self.array("face.morph")
        kept = np.where(info[:, 3] < 1.5)[0]
        t = np.linspace(0, 1, 8)
        def grow(points):
            along = unit(np.gradient(points, axis=1))
            side = unit(np.cross(along, [0, 0, 1.0]))
            width = np.where(info[kept, 3] < 0.5, 0.00013, 0.00016)[:, None] * (1 - t * 0.92) ** 0.8
            return np.stack([points - side * width[..., None], points + side * width[..., None]], 2).reshape(-1, 3), np.repeat(np.cross(side, along), 2, 1).reshape(-1, 3)
        position, normal = grow(line[kept].astype(float))
        targets = []
        for name, k, side in self.targets:
            share = self.half(line[kept][..., 0], side)
            moved = moves[kept, k][:, None] * np.broadcast_to(share, (len(kept), 8))[..., None]
            if self.manifest["shapes"][k] == "blink":
                lash = (info[kept, 3] < 0.5) & (upper[kept] > 0.5)
                moved = moved + np.array([0, -1, 0.12]) * (np.broadcast_to(share, (len(kept), 8)) * t * t * 0.0055 * lash[:, None])[..., None]
            moved = np.repeat(moved, 2, 1).reshape(-1, 3)
            position += moved * REST.get(name, 0)
            targets.append((moved * (1 - REST.get(name, 0)), None))
        seed = info[kept, 0]
        dark, light = np.array([0.105, 0.044, 0.024]), np.array([0.19, 0.080, 0.042])
        tint = np.where((info[kept, 3] < 0.5)[:, None], [0.012, 0.006, 0.004], dark + (light - dark) * seed[:, None])
        order = np.argsort(tint[:, 0])
        tint = tint[order[np.linspace(0, len(order) - 1, SWATCH).astype(int)]]
        column = np.empty(len(kept))
        column[order] = (np.arange(len(order)) * SWATCH // len(order) + 0.5) / SWATCH
        joints, weights = self.pair(bind[kept])
        material = self.file.add("materials", {"name": "Brows", "doubleSided": True, "pbrMetallicRoughness": {"baseColorTexture": {"index": self.paint("brows", np.tile(tint, (4, 1, 1)))}, "metallicFactor": 0.0, "roughnessFactor": 0.7}})
        return self.primitive(position, normal, np.stack([np.repeat(column, 16), np.tile(np.repeat(t, 2), len(kept))], 1), np.repeat(joints, 2, 1).reshape(-1, 4), np.repeat(weights, 2, 1).reshape(-1, 4), self.strip(len(kept), 8), material, targets)

    @staticmethod
    def pair(bind):
        joints, weights = np.zeros(bind.shape[:-1] + (4,), np.uint8), np.zeros(bind.shape[:-1] + (4,), np.float32)
        joints[..., :2] = np.round(bind[..., :2])
        weights[..., 0], weights[..., 1] = 1 - bind[..., 2], bind[..., 2]
        return joints, weights

    @staticmethod
    def strip(count, points):
        k = np.arange(points - 1) * 2
        quad = np.stack([k, k + 1, k + 2, k + 2, k + 1, k + 3], 1).ravel()
        return (np.arange(count)[:, None] * points * 2 + quad).reshape(-1, 3)

    def strands(self, title):
        name, hung, want, points, width = RIBBONS[title]
        line, bind, info = (self.array(f"{name}.{k}") for k in ("position", "bind", "strand"))
        rng = np.random.default_rng(7)
        chained = np.isin(np.round(bind[:, line.shape[1] // 2, 0]).astype(int), [i for i, b in enumerate(self.manifest["bones"]) if b.get("chain")])
        long = np.linalg.norm(np.diff(line, axis=1), axis=-1).sum(1)
        usual = (chained == hung) & (long < np.percentile(long[chained == hung], 99))
        kept = np.sort(rng.permutation(np.where(usual)[0])[:want])
        want = len(kept)
        at = np.linspace(0, line.shape[1] - 1, points)
        low = np.minimum(at.astype(int), line.shape[1] - 2)
        path = line[kept][:, low] * (1 - (at - low))[:, None] + line[kept][:, low + 1] * (at - low)[:, None]
        near = np.round(at).astype(int)
        along = unit(np.gradient(path.astype(float), axis=1))
        if name == "hair":
            chains = {c: [i for i, b in enumerate(self.manifest["bones"]) if b.get("chain") == c] for c in ("braid", "lockl", "lockr")}
            centre = np.where(path[..., 1:2] > self.at("head")[1] + 0.02, self.at("head") + [0, 0.10, 0.0], 0.0)
            owner = np.round(bind[kept][:, near, 0]).astype(int)
            tied = np.isin(owner, sum(chains.values(), []))
            centre = np.where(tied[..., None], self.bind[owner][..., :3, 3], centre)
            axis = np.where(tied[..., None], self.bind[owner][..., :3, 1], 0.0)
            out = path - centre
            out = unit(out - axis * (out * axis).sum(-1, keepdims=True))
        else:
            out = unit(path[:, -1:] - self.at("spine_03") * [1, 0, 1] - [0, 1, 0] * path[:, -1:]) * np.ones((1, points, 1))
            out = unit(out + [0, 0.5, 0])
        side = np.cross(along, out)
        side = unit(np.where(np.linalg.norm(side, axis=-1, keepdims=True) < 1e-3, [1.0, 0, 0], side))
        turn = rng.uniform(-0.5, 0.5, (want, 1, 1))
        side = unit(side * np.cos(turn) + np.cross(along, side) * np.sin(turn))
        t = np.linspace(0, 1, points)
        half = width / 2 * info[kept, 1:2] * (0.75 + 0.5 * info[kept, :1]) * (0.35 + 0.65 * smooth(t, 0, 0.16)) * (1 - t * 0.85 * np.clip(info[kept, 2:3], 0, 1))
        corners = np.stack([path - side * half[..., None], path + side * half[..., None]], 2).reshape(-1, 3)
        normal = np.repeat(unit(out + 0.35 * np.cross(side, along) * np.sign((np.cross(side, along) * out).sum(-1, keepdims=True))), 2, 1).reshape(-1, 3)
        light = bind[kept][:, near, 3]
        shade = 0.35 + 0.65 * smooth(light, 0, 0.62) if name == "hair" else (0.25 + 0.75 * smooth(t, 0, 0.75)) * (0.5 + 0.5 * light)
        uv = np.stack([np.broadcast_to((info[kept, :1] * (SWATCH - 1) + 0.5) / SWATCH, (want, points)), np.broadcast_to(t * 0.98 + 0.01, (want, points))], -1)
        joints, weights = self.pair(bind[kept][:, near])
        twice = lambda a: np.repeat(a, 2, 1).reshape(-1, a.shape[-1])
        color = np.repeat(np.repeat(shade[..., None], 3, -1), 2, 1).reshape(-1, 3)
        material = self.file.add("materials", {"name": title.capitalize(), "doubleSided": True, "pbrMetallicRoughness": {"baseColorTexture": {"index": self.swatch(name)}, "metallicFactor": 0.0, "roughnessFactor": 0.55 if name == "hair" else 0.85}})
        return self.mesh(title.capitalize(), [self.primitive(corners, normal, twice(uv), twice(joints), twice(weights), self.strip(want, points), material, color=np.c_[color, np.ones(len(color))])])

    def swatch(self, name):
        root, middle, tip = (np.array(c) for c in BRUSH[name]["colors"])
        seed, along = np.meshgrid(np.linspace(0, 1, SWATCH), np.linspace(0, 1, 256))
        mix = lambda a, b, s: a + (b - a) * s[..., None]
        if name == "hair":
            melt = np.clip(along * 0.9 + (seed - 0.5) * 0.35, 0, 1)
            color = mix(mix(root, middle, smooth(melt, 0, 0.30)), tip, smooth(melt, 0.45, 1.05) * 0.75) * (0.78 + 0.44 * np.random.default_rng(3).random(SWATCH))[:, None]
        else:
            color = mix(mix(root, middle, smooth(along, 0, 0.45)), tip, smooth(along + (seed - 0.5) * 0.5, 0.25, 0.95)) * (0.72 + 0.5 * seed)[..., None]
        return self.paint(name, np.clip(color * 1.25, 0, 1))

    def paint(self, name, color):
        shown = np.where(color < 0.0031308, color * 12.92, 1.055 * color ** (1 / 2.4) - 0.055)
        path = f"{self.baked}/{name}.png"
        Image.fromarray(np.round(shown * 255).astype(np.uint8)).save(path)
        return self.file.texture(f"{name}_color", open(path, "rb").read(), "image/png")

    def gear(self):
        source = self.atlas("gear.source")
        get = lambda k: self.array(f"gear.{k}")[source]
        return self.mesh("Costume", [self.primitive(get("position"), get("normal"), self.atlas("gear.uv") * [1, -1] + [0, 1], get("skinIndex"), get("skinWeight"), self.atlas("gear.index"), self.material("Costume", "gear", doubleSided=True))])

    def cloth(self, name):
        get = lambda k: self.sheets[f"{name}.{k}"]
        position, normal, uv = get("position").reshape(-1, 3), get("normal").reshape(-1, 3), get("sheet").reshape(-1, 2) * [1, -1] + [0, 1]
        index = get("index").reshape(-1, 3)
        if get("facing")[0] < 0:
            index = index[:, ::-1]
        table, share = get("table").reshape(-1, 16), get("share").reshape(-1, 16)
        grid = self.array(f"{'skirt' if name == 'strips' else name}.position")
        rows, columns = grid.shape[:2]
        if name == "cloak":
            joints, weights = self.hung
        else:
            owner, own = self.array("skirt.skinIndex"), self.array("skirt.skinWeight")
            whole = np.zeros((len(position), len(self.names)))
            for k in range(16):
                for j in range(4):
                    np.add.at(whole, (np.arange(len(position)), owner[table[:, k], j]), own[table[:, k], j] * share[:, k])
            joints = np.argsort(-whole, 1)[:, :4]
            weights = np.take_along_axis(whole, joints, 1).clip(0)
        thick = SHEETS[name]
        node = self.mesh(name.capitalize(), [self.primitive(position, normal, uv, joints, weights, index, self.material(name.capitalize(), name, doubleSided=True))])
        self.fabrics[name] = {"node": node, "rows": rows, "columns": columns, "position": position, "table": table, "share": share, "thickness": thick}
        return node

    def hang(self):
        """Spring chains for programs without a cloth solver."""
        get = lambda k: self.sheets[f"cloak.{k}"]
        position, table, share = get("position").reshape(-1, 3), get("table").reshape(-1, 16), get("share").reshape(-1, 16)
        rows, columns = self.array("cloak.position").shape[:2]
        across, down = CLOAK
        where = np.stack([(table // columns * share).sum(1) / (rows - 1), (table % columns * share).sum(1) / (columns - 1)], 1)
        spots = np.zeros((down + 1, across, 3))
        for r in range(down + 1):
            for c in range(across):
                gap = np.abs(where - [0.06 + 0.94 * r / down, c / (across - 1)]).sum(1)
                near = np.argsort(gap)[:12]
                spots[r, c] = position[near].mean(0)
        chest = self.names.index("spine_03")
        self.chains = []
        nodes = np.zeros((down, across), int)
        for c in range(across):
            parent, chain = chest, []
            for r in range(down):
                parent = nodes[r, c] = self.joint(f"cloak_{c}_{r}", parent, spots[r, c])
                chain.append(parent)
            chain.append(self.joint(f"cloak_{c}_end", parent, spots[down, c]))
            self.chains.append(chain)
        r, c = np.clip((where[:, 0] - 0.06) / 0.94, 0, 1) * down, np.clip(where[:, 1], 0, 1) * (across - 1)
        level, column = r - 0.5, np.minimum(c.astype(int), across - 2)
        above = np.clip(np.floor(level).astype(int), -1, down - 1)
        below, part, side = np.minimum(above + 1, down - 1), np.clip(level - above, 0, 1), c - column
        upper = lambda col: np.where(above < 0, chest, nodes[above.clip(0), col])
        joints = np.stack([upper(column), upper(column + 1), nodes[below, column], nodes[below, column + 1]], 1)
        weights = np.stack([(1 - part) * (1 - side), (1 - part) * side, part * (1 - side), part * side], 1)
        weights = np.where((above < 0)[:, None] & [True, True, False, False], (1 - part)[:, None] * [1, 0, 0, 0], weights)
        weights = np.where((above == below)[:, None], np.stack([1 - side, side, 0 * side, 0 * side], 1), weights)
        return joints, weights

    def eyes(self):
        rows, columns = 24, 32
        ring, turn = np.meshgrid(np.linspace(0, np.pi * 0.62, rows), np.linspace(0, 2 * np.pi, columns + 1), indexing="ij")
        ball = np.stack([np.sin(ring) * np.cos(turn), np.sin(ring) * np.sin(turn), np.cos(ring)], -1).reshape(-1, 3)
        flat = np.stack([np.sin(np.minimum(ring, np.pi / 2)) * np.cos(turn), np.sin(np.minimum(ring, np.pi / 2)) * np.sin(turn)], -1).reshape(-1, 2) * 0.995
        r, c = np.meshgrid(np.arange(rows - 1), np.arange(columns), indexing="ij")
        a = (r * (columns + 1) + c).ravel()
        index = np.concatenate([np.stack([a, a + columns + 1, a + columns + 2], 1), np.stack([a, a + columns + 2, a + 1], 1)])
        index = index[np.linalg.norm(np.cross(ball[index[:, 1]] - ball[index[:, 0]], ball[index[:, 2]] - ball[index[:, 0]]), axis=1) > 1e-9]
        size = self.manifest["eyes"][0][3] * 0.985
        put = self.file.accessor
        entry = {"attributes": {"POSITION": put(ball * size, target=34962, bounds=True), "NORMAL": put(ball, target=34962), "TEXCOORD_0": put(flat * [0.5, -0.5] + 0.5, target=34962)}, "indices": put(index.ravel(), "UINT", 34963), "material": self.material("Eyes", "eye")}
        mesh = self.file.add("meshes", {"name": "Eye", "primitives": [entry]})
        for side, node in self.sight.items():
            x = self.bind[node][0, 3]
            tilt = np.sign(x) * KAPPA / 2
            ball_node = self.file.add("nodes", {"name": f"eyeball_{side[0]}", "mesh": mesh, "rotation": [0, float(np.sin(tilt)), 0, float(np.cos(tilt))]})
            self.file.json["nodes"][node]["children"] = [ball_node]

    def bones(self):
        """Every joint comes before every mesh, so a joint has the same number in the skin and among the nodes."""
        self.sight = {"left" if x > 0 else "right": self.joint("eye_l" if x > 0 else "eye_r", self.names.index("head"), [x, y, z]) for x, y, z, _ in self.manifest["eyes"]}
        self.ends = {}
        for chain in ("braid", "lockl", "lockr"):
            bones = [i for i, b in enumerate(self.manifest["bones"]) if b.get("chain") == chain]
            last = self.bind[bones[-1]]
            self.ends[chain] = bones + [self.joint(f"{chain}_end", bones[-1], last[:3, 3] + last[:3, 1] * self.manifest["bones"][bones[-1]]["length"])]
        self.hung = self.hang()

    def colliders(self):
        n, at = self.names.index, self.at
        head = at("head")
        spots = {
            "head": [("head", head + [0, 0.085, 0.015], None, 0.088)],
            "neck": [("neck_01", at("neck_01"), head, self.girth(["neck_01"], at("neck_01"), head))],
            "trunk": [("spine_03", at("spine_03"), at("neck_01") - [0, 0.04, 0], self.girth(["spine_03"], at("spine_03"), at("neck_01"))), ("spine_01", at("pelvis"), at("spine_03"), self.girth(["spine_01", "spine_02", "pelvis"], at("pelvis"), at("spine_03")))],
            "shoulders": [(f"upperarm_{s}", at(f"upperarm_{s}"), at(f"lowerarm_{s}"), self.girth([f"upperarm_{s}"], at(f"upperarm_{s}"), at(f"lowerarm_{s}"))) for s in "lr"],
            "legs": [(f"{a}_{s}", at(f"{a}_{s}"), at(f"{b}_{s}"), self.girth([f"{a}_{s}"], at(f"{a}_{s}"), at(f"{b}_{s}"), 80)) for s in "lr" for a, b in (("thigh", "calf"), ("calf", "foot"))],
        }
        colliders, groups = [], []
        for name, list_ in spots.items():
            group = []
            for bone, a, b, radius in list_:
                inside = lambda p: (np.linalg.inv(self.bind[n(bone)]) @ np.r_[p, 1])[:3].tolist()
                shape = {"sphere": {"offset": inside(a), "radius": radius}} if b is None else {"capsule": {"offset": inside(a), "radius": radius, "tail": inside(b)}}
                group.append(len(colliders))
                colliders.append({"node": n(bone), "shape": shape})
            groups.append({"name": name, "colliders": group})
        springs = []
        for name, chain, touch in [("braid", self.ends["braid"], [0, 1, 2, 3]), ("lockl", self.ends["lockl"], [0, 1, 2]), ("lockr", self.ends["lockr"], [0, 1, 2])] + [(f"cloak {i}", c, [2, 3, 4]) for i, c in enumerate(self.chains)]:
            stiffness, gravity, drag, radius = SPRINGS[name.split()[0]]
            springs.append({"name": name, "joints": [{"node": int(j), "hitRadius": radius, "stiffness": stiffness, "gravityPower": gravity, "gravityDir": [0, -1, 0], "dragForce": drag} for j in chain], "colliderGroups": touch})
        return {"specVersion": "1.0", "colliders": colliders, "colliderGroups": groups, "springs": springs}

    def humanoid(self):
        bones = {"hips": "pelvis", "spine": "spine_01", "chest": "spine_02", "upperChest": "spine_03", "neck": "neck_01", "head": "head"}
        for side, s in (("left", "l"), ("right", "r")):
            bones |= {f"{side}{a}": f"{b}_{s}" for a, b in {"Shoulder": "clavicle", "UpperArm": "upperarm", "LowerArm": "lowerarm", "Hand": "hand", "UpperLeg": "thigh", "LowerLeg": "calf", "Foot": "foot", "Toes": "ball", "ThumbMetacarpal": "thumb_01", "ThumbProximal": "thumb_02", "ThumbDistal": "thumb_03"}.items()}
            bones |= {f"{side}{title}{part}": f"{finger}_0{k}_{s}" for finger, title in FINGERS.items() for k, part in ((1, "Proximal"), (2, "Intermediate"), (3, "Distal"))}
        found = {k: {"node": self.names.index(v)} for k, v in bones.items()}
        return found | {f"{side}Eye": {"node": node} for side, node in self.sight.items()}

    def expressions(self):
        places = {name: i for i, (name, _, _) in enumerate(self.targets)}
        def binds(shares):
            return [{"node": self.face, "index": places[n], "weight": float(w)} for shape, w in shares.items() for n in ([shape] if shape in places else [f"{shape}L", f"{shape}R"])]
        def one(shares, **more):
            """Lips that would sink into each other are kept apart by the jaw."""
            gap = sum(GAPS.get(shape.rstrip("LR"), 0) * w * (0.5 if shape[-1] in "LR" else 1) for shape, w in shares.items())
            if gap < 0:
                shares = shares | {"jaw": shares.get("jaw", 0) - gap / GAPS["jaw"]}
            return {"isBinary": False, "overrideBlink": "none", "overrideLookAt": "none", "overrideMouth": "none", "morphTargetBinds": binds(shares)} | more
        preset = {name: one(shares) for name, shares in FEELINGS.items()} | {"blinkLeft": one({"blinkL": 1}), "blinkRight": one({"blinkR": 1}), "neutral": one({})}
        custom = {}
        for name, shape in PAIRED.items():
            custom |= {f"{name}{side}": one({f"{shape}{side[0]}": 1}) for side in ("Left", "Right")}
        custom |= {name: one(shares) for name, shares in WHOLE.items()}
        return {"preset": preset, "custom": custom}

    def shared(self):
        """Full strands, cloth grids and soft flesh for programs that can simulate them."""
        put = self.file.accessor
        groups = []
        for name in BRUSH:
            line, bind, info = (self.array(f"{name}.{k}") for k in ("position", "bind", "strand"))
            count, points = line.shape[:2]
            low, high = line.reshape(-1, 3).min(0), line.reshape(-1, 3).max(0)
            size = float((high - low).max())
            packed = np.round((line.reshape(-1, 3) - low) / size * 65535)
            chain = [[i for i, b in enumerate(self.manifest["bones"]) if b.get("chain") == c] for c in ("braid", "lockl", "lockr")] if name == "hair" else []
            groups.append({"name": name, "replaces": [node for title, node in self.fibres.items() if RIBBONS[title][0] == name], "skin": 0, "strands": count, "pointsPerStrand": points, "offset": low.tolist(), "scale": size,
                           "POSITION": put(np.c_[packed, np.zeros(len(packed))], "USHORT", normalized=True), "BINDING": put(np.c_[bind[..., :2].reshape(-1, 2), np.round(bind[..., 2:].reshape(-1, 2) * 255)], "UBYTE"),
                           "STRAND": put(np.clip(np.c_[info[:, :3], info[:, 3] / 4 + 0.5] * [255, 127, 255, 255], 0, 255).round(), "UBYTE"),
                           "thickness": BRUSH[name]["thickness"], "gloss": BRUSH[name]["gloss"], "windSway": BRUSH[name]["sway"], "rootColor": BRUSH[name]["colors"][0], "middleColor": BRUSH[name]["colors"][1], "tipColor": BRUSH[name]["colors"][2], "chains": chain})
        sheets = []
        for name, look in CLOTH.items():
            made = self.fabrics[name]
            grid, share = np.zeros((made["rows"] * made["columns"], 3)), np.zeros((made["rows"] * made["columns"], 1))
            strong = made["share"].argmax(1)
            exact = made["table"][np.arange(len(strong)), strong], made["share"].max(1)
            order = np.argsort(exact[1])
            grid[exact[0][order]] = made["position"][order]
            share[exact[0][order]] = exact[1][order][:, None]
            owner, own = self.array(f"{name}.skinIndex"), self.array(f"{name}.skinWeight")
            sheets.append({"name": name, "node": made["node"], "replaces": [f"cloak {i}" for i in range(len(self.chains))] if name == "cloak" else [], "skin": 0, "rows": made["rows"], "columns": made["columns"], "closed": name == "skirt",
                           "POSITION": put(grid, bounds=True), "JOINTS_0": put(owner, "UBYTE"), "WEIGHTS_0": put(own), "thickness": made["thickness"], "colliderGroups": [2, 3, 4]} | look)
        flesh = [{"node": i, "length": b["jiggle"]["length"], "frequency": b["jiggle"]["frequency"], "damping": b["jiggle"]["damping"], "inertia": b["jiggle"]["inertia"], "limitDegrees": b["jiggle"]["limit"], "translate": b["jiggle"]["translate"]} for i, b in enumerate(self.manifest["bones"]) if b["jiggle"]]
        return {"WAYTUBER_strands": {"specVersion": "0.1", "groups": groups}, "WAYTUBER_cloth": {"specVersion": "0.1", "cloths": sheets}, "WAYTUBER_jiggle": {"specVersion": "0.1", "bones": flesh}}

    def write(self, path, portrait):
        self.fabrics = {}
        self.bones()
        self.body()
        self.gear()
        self.fibres = {name: self.strands(name) for name in RIBBONS}
        for name in SHEETS:
            self.cloth(name)
        self.eyes()
        springs = self.colliders()
        picture = f"{self.baked}/thumbnail.jpg"
        shot = Image.open(portrait).convert("RGB")
        side = min(shot.size)
        shot.crop(((shot.width - side) // 2, 0, (shot.width + side) // 2, side)).resize((1024, 1024), Image.LANCZOS).save(picture, quality=92)
        thumbnail = self.file.json["textures"][self.file.texture("thumbnail", open(picture, "rb").read(), "image/jpeg")]["source"]
        self.file.json["textures"].pop()
        middle = np.mean([e[:3] for e in self.manifest["eyes"]], 0) - self.at("head")
        look = lambda degrees: {"inputMaxValue": 90.0, "outputScale": degrees}
        vrm = {"specVersion": "1.0",
               "meta": {"name": "Sigrid", "version": "1.0", "authors": ["chelokot"], "copyrightInformation": "chelokot", "contactInformation": "https://github.com/chelokot/sigrid", "references": ["https://github.com/chelokot/sigrid"], "thumbnailImage": thumbnail,
                        "licenseUrl": "https://vrm.dev/licenses/1.0/", "avatarPermission": "everyone", "allowExcessivelyViolentUsage": False, "allowExcessivelySexualUsage": False, "commercialUsage": "personalNonProfit", "allowPoliticalOrReligiousUsage": False,
                        "allowAntisocialOrHateUsage": False, "creditNotation": "required", "allowRedistribution": True, "modification": "allowModificationRedistribution"},
               "humanoid": {"humanBones": self.humanoid()}, "expressions": self.expressions(),
               "lookAt": {"type": "bone", "offsetFromHeadBone": middle.tolist(), "rangeMapHorizontalInner": look(24.0), "rangeMapHorizontalOuter": look(26.0), "rangeMapVerticalDown": look(18.0), "rangeMapVerticalUp": look(17.0)}}
        self.file.json["extensions"] = {"VRMC_vrm": vrm, "VRMC_springBone": springs} | self.shared()
        self.file.json["extensionsUsed"] = list(self.file.json["extensions"])
        inverse = np.linalg.inv(self.bind).transpose(0, 2, 1).reshape(-1, 16)
        self.file.json["skins"] = [{"name": "Sigrid", "skeleton": self.root, "joints": list(range(len(self.bind))), "inverseBindMatrices": self.file.accessor(inverse)}]
        self.file.json["scenes"][0]["nodes"] = [self.root] + self.extra
        triangles = {m["name"]: sum(self.file.json["accessors"][p["indices"]]["count"] // 3 for p in m["primitives"]) for m in self.file.json["meshes"]}
        if "--sizes" in sys.argv:
            views, sizes = self.file.json["bufferViews"], {}
            for m in self.file.json["meshes"]:
                for p in m["primitives"]:
                    for key, a in [*p["attributes"].items(), ("indices", p["indices"])]:
                        sizes[f"{m['name']} {key}"] = views[self.file.json["accessors"][a]["bufferView"]]["byteLength"]
                    for t in p.get("targets", []):
                        for key, a in t.items():
                            sizes[f"{m['name']} moves {key}"] = sizes.get(f"{m['name']} moves {key}", 0) + sum(views[part["bufferView"]]["byteLength"] for part in (self.file.json["accessors"][a].get("sparse", {}).get(k) for k in ("indices", "values")) if part)
            sizes |= {i["name"]: views[i["bufferView"]]["byteLength"] for i in self.file.json["images"]}
            print({k: round(v / 1e6, 1) for k, v in sorted(sizes.items(), key=lambda x: -x[1])[:24]})
        print(path, f"{self.file.save(path) / 1e6:.1f} MB", triangles, "all", sum(triangles.values()))


TYPES = {"float32": np.float32, "uint32": np.uint32}

if __name__ == "__main__":
    assets, baked, portrait, out = sys.argv[1:5]
    Export(assets, baked).write(out, portrait)
