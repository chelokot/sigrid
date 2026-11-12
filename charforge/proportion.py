import bpy
import numpy as np
from mathutils import Vector

from . import rig
from .mesher import _vertices, _set_vertices, keep_apart, select
from .motion import monotone
from .skeleton import Frame

TORSO = ("pelvis", "spine_01", "spine_02", "spine_03", "breast_l", "breast_r", "clavicle_l", "clavicle_r")


def _torso(frame, profile):
    scale = monotone([p[0] for p in profile], [p[1:] for p in profile], False)
    length = np.linalg.norm(frame.tail - frame.head)

    def warp(points):
        offset = points - frame.head
        along, lateral, front = offset @ frame.along, offset @ frame.lateral, offset @ frame.front
        width, forward, backward = scale(along / length).T
        return frame.head + np.outer(along, frame.along) + np.outer(lateral * width, frame.lateral) + np.outer(front * np.where(front > 0, forward, backward), frame.front)
    return warp


def _limb(frame, spec):
    scale = monotone([p[0] for p in spec["profile"]], [p[1:] for p in spec["profile"]], False)
    length = np.linalg.norm(frame.tail - frame.head)
    outward = frame.lateral * np.sign(frame.head[0])

    def warp(points):
        offset = points - frame.head
        along, lateral, front = offset @ frame.along, offset @ outward, offset @ frame.front
        out, inner, forward, backward = scale(along / length).T
        radius = np.maximum(lateral * lateral + front * front, 1e-12)
        radial = (out * np.maximum(lateral, 0) ** 2 + inner * np.minimum(lateral, 0) ** 2 + forward * np.maximum(front, 0) ** 2 + backward * np.minimum(front, 0) ** 2) / radius
        stretched = along + (spec["length"] - 1) * np.clip(along, 0, length)
        return frame.head + np.outer(stretched, frame.along) + np.outer(lateral * radial, outward) + np.outer(front * radial, frame.front)
    return warp


def _scaled(centre, factor):
    return lambda points: centre + (points - centre) * factor


def reshape(armature, meshes, spec):
    bones = {b.name: (np.array(b.head_local), np.array(b.tail_local), b.parent.name if b.parent else None) for b in armature.data.bones}
    torso = _torso(Frame(bones["pelvis"][0], bones["neck_01"][0]), spec["torso"])
    warps = {}

    def local(name):
        head, tail, _ = bones[name]
        if name in TORSO:
            return torso
        if name[:-2] in spec["limbs"]:
            return _limb(Frame(head, tail), spec["limbs"][name[:-2]])
        if name.rstrip("_lr") in spec["scale"]:
            return _scaled(head, spec["scale"][name.rstrip("_lr")])
        return lambda points: points

    def scaled_root(name):
        while name is not None and name.rstrip("_lr") not in spec["scale"]:
            name = bones[name][2]
        return name

    def warp(name):
        if scaled_root(name) not in (None, name):
            return warp(scaled_root(name))
        if name not in warps:
            head, _, parent = bones[name]
            shape = local(name)
            carried = name not in TORSO and parent is not None
            shift = warp(parent)(head[None])[0] - head if carried else np.zeros(3)
            warps[name] = lambda points, shape=shape, shift=shift: shape(points) + shift
        return warps[name]

    shaped = []
    for mesh in meshes:
        names, w = rig.read_weights(mesh)
        skinned = [j for j, name in enumerate(names) if name in bones]
        co = _vertices(mesh)
        shaped.append(keep_apart(co, sum(w[:, j, None] * warp(names[j])(co) for j in skinned) / w[:, skinned].sum(1, keepdims=True), spec["gap"]))
    ground = np.array([0.0, 0.0, min(co[:, 2].min() for co in shaped)])
    for mesh, co in zip(meshes, shaped):
        _set_vertices(mesh, co - ground)
    select([armature])
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in armature.data.edit_bones:
        if bone.parent:
            head, tail, _ = bones[bone.name]
            bone.head, bone.tail = (Vector(p) for p in warp(bone.name)(np.array([head, tail])) - ground)
    bpy.ops.object.mode_set(mode="OBJECT")
