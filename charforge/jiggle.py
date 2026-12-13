import json
from contextlib import contextmanager

import numpy as np

from . import sdf
from .mesher import _vertices
from .rig import read_weights, split_weights, write_weights
from .skeleton import MIRROR, mirror_name


def _sides(name, paired):
    return [(f"{name}_l", np.eye(3)), (f"{name}_r", MIRROR)] if paired else [(name, np.eye(3))]


def _influence(verts, tail, normal, along, region):
    width, length, depth, amount = region
    offset = verts - tail
    across = np.cross(normal, along)
    radius_squared = (offset @ across / (width / 2)) ** 2 + (offset @ along / (length / 2)) ** 2 + (np.minimum(offset @ normal, 0) / depth) ** 2
    s = np.clip(1 - radius_squared, 0, 1)
    return amount * s * s * (3 - 2 * s)


def bones(field, frames, specs):
    placed = []
    for name, spec in specs.items():
        if "anchor" not in spec:
            continue
        bone, t, lateral, front, angle = spec["anchor"]
        frame = frames.frame(bone)
        a = np.radians(angle)
        head = frame.point(t, lateral=lateral, front=front)
        direction = frame.front * np.cos(a) + frame.lateral * np.sin(a)
        for side, flip in _sides(name, spec["paired"]):
            h, d = flip @ head, flip @ direction
            tail = sdf.march(field, h, d[None])[0]
            normal = d - (d @ (flip @ frame.along)) * (flip @ frame.along)
            normal /= np.linalg.norm(normal)
            parent = mirror_name(spec["parent"]) if flip is MIRROR else spec["parent"]
            placed.append((side, h, tail, parent, normal, flip @ frame.along, spec["region"]))
    return placed


def breast_heads(arm_obj, spec):
    heads = {}
    for side in ("l", "r"):
        bone = arm_obj.data.bones[f"breast_{side}"]
        head, tail = np.array(bone.head_local), np.array(bone.tail_local)
        heads[bone.name] = tail - (tail - head) / np.linalg.norm(tail - head) * spec["length"]
    return heads


def breast_tips(arm_obj, spec):
    tips = []
    for side in ("l", "r"):
        bone = arm_obj.data.bones[f"breast_{side}"]
        head, tail = np.array(bone.head_local), np.array(bone.tail_local)
        axis = (tail - head) / np.linalg.norm(tail - head)
        tips.append((f"breast_tip_{side}", tail - axis * spec["back"], tail + axis * 0.012, bone.name))
    return tips


def weight(body_verts, names, w, placed, breast, tips):
    for side, head, tail, parent, normal, along, region in placed:
        names, w = split_weights(names, w, parent, {side: _influence(body_verts, tail, normal, along, region)})
    for side in ("breast_l", "breast_r"):
        column = names.index(side)
        old = w[:, column].copy()
        new = np.clip(old * breast["gain"], 0, breast["amount"])
        rest = np.maximum(1 - old, 1e-9)
        w *= ((1 - new) / rest)[:, None]
        w[:, column] = new
    for name, head, tail, parent in tips:
        axis = tail - head
        reach = np.clip(((body_verts - head) @ axis / (axis @ axis) + 1.0) / 1.2, 0, 1)
        names, w = names + [name], np.hstack([w, np.zeros((len(w), 1))])
        share = w[:, names.index(parent)] * reach * reach * (3 - 2 * reach) * breast["tip_share"]
        w[:, names.index(parent)] -= share
        w[:, -1] = share
    return names, w


def tag(arm_obj, specs):
    for bone in arm_obj.data.bones:
        stem = bone.name.rstrip("_0123456789") if bone.name.startswith("braid") else bone.name
        stem = stem[:-2] if stem.endswith(("_l", "_r")) else stem
        if stem in specs:
            follow = {"follow": specs[stem]["follow"] + bone.name[len(stem):]} if "follow" in specs[stem] else {}
            bone["jiggle"] = json.dumps({**specs[stem]["physics"], **follow, "length": round(bone.length, 4)})


def colliders(arm_obj, body_verts, names, w, bones):
    shapes = []
    for name in bones:
        bone = arm_obj.data.bones[name]
        head, tail = np.array(bone.head_local), np.array(bone.tail_local)
        members = [name] + [child.name for child in bone.children if "jiggle" in child and child.name in names and child.name not in bones]
        verts = body_verts[w[:, [names.index(member) for member in members]].sum(1) > 0.25]
        axis = tail - head
        t = np.clip((verts - head) @ axis / (axis @ axis), 0, 1)
        radius = np.median(np.linalg.norm(verts - (head + t[:, None] * axis), axis=1))
        shapes.append({"bone": name, "length": round(float(np.linalg.norm(axis)), 4), "radius": round(float(radius), 4)})
    arm_obj["colliders"] = json.dumps(shapes)


def _four_weights(weights, positions, uncertainty):
    rows = np.arange(len(weights))
    count = weights.shape[1]
    diagonal = np.arange(count)
    positions -= positions[:, :1].copy()
    gram = np.einsum("vktc,vjtc->vkj", positions, positions) / positions.shape[2]
    gram[:, diagonal, diagonal] += uncertainty ** 2
    inverse = np.linalg.inv(gram)
    sums = inverse.sum(2)
    projection = inverse - sums[:, :, None] * sums[:, None, :] / sums.sum(1)[:, None, None]
    fitted = weights.copy()
    for _ in range(count - 4):
        variance = projection.diagonal(axis1=1, axis2=2)
        cost = np.divide(fitted ** 2, variance, out=np.full_like(fitted, np.inf), where=variance > 0)
        drop = cost.argmin(1)
        direction = projection[rows, drop]
        pivot = direction[rows, drop]
        fitted -= direction * (fitted[rows, drop] / pivot)[:, None]
        fitted[rows, drop] = 0
        projection -= direction[:, :, None] * direction[:, None, :] / pivot[:, None, None]
        projection[rows, drop] = 0
        projection[rows, :, drop] = 0

    def peak_error(candidate):
        delta = np.einsum("vk,vktc->vtc", candidate - weights, positions)
        return (delta ** 2).sum(2).max(1)

    strongest = np.zeros_like(weights)
    keep = np.argsort(-weights, axis=1)[:, :4]
    strongest[rows[:, None], keep] = weights[rows[:, None], keep]
    strongest /= strongest.sum(1, keepdims=True)
    return np.where((peak_error(fitted) < peak_error(strongest))[:, None], fitted, strongest)


@contextmanager
def packed(arm, meshes, samples):
    index = {bone.name: i for i, bone in enumerate(arm.pose.bones)}
    uncertainty = np.array([0.01 if "jiggle" in bone.bone else 0.003 for bone in arm.pose.bones])
    originals = []
    try:
        for mesh in meshes:
            names, weights = read_weights(mesh)
            groups = np.array([i for i, name in enumerate(names) if name in index])
            joints = np.array([index[names[i]] for i in groups])
            count = (weights[:, groups] > 0).sum(1)
            if count.max() <= 4:
                continue
            originals.append((mesh, names, weights.copy()))
            points = np.column_stack((_vertices(mesh), np.ones(len(weights))))
            for size in np.unique(count[count > 4]):
                active = np.flatnonzero(count == size)
                for start in range(0, len(active), 256):
                    rows = active[start:start + 256]
                    cols = np.nonzero(weights[rows[:, None], groups])[1].reshape(-1, size)
                    bones = joints[cols]
                    selection = (rows[:, None], groups[cols])
                    shares = weights[selection]
                    positions = np.einsum("vktij,vj->vkti", samples[bones], points[rows])
                    weights[selection] = _four_weights(shares / shares.sum(1, keepdims=True), positions, uncertainty[bones])
            write_weights(mesh, names, weights)
        yield
    finally:
        for mesh, names, weights in originals:
            write_weights(mesh, names, weights)
