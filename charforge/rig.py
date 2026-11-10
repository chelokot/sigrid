import bpy
import numpy as np
from mathutils import Matrix, Vector

from .mesher import select


def _add_bone(arm, name, head, tail, parent, deform=True):
    bone = arm.edit_bones.new(name)
    bone.head = Vector(head)
    bone.tail = Vector(tail)
    direction = np.asarray(tail, float) - np.asarray(head, float)
    direction /= np.linalg.norm(direction)
    bone.align_roll(Vector((0, 0, 1)) if abs(direction[1]) > 0.7 else Vector((0, -1, 0)))
    if parent:
        bone.parent = arm.edit_bones[parent]
        bone.use_connect = bool(np.allclose(bone.parent.tail, head, atol=1e-6))
    bone.use_deform = deform
    return bone


def chain_bones(name, path, count, parent):
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    stations = np.linspace(0, length[-1], count + 1)
    points = np.stack([np.interp(stations, length, path[:, i]) for i in range(3)], -1)
    names = [f"{name}_{i + 1:02d}" for i in range(count)]
    return [(bone, points[i], points[i + 1], names[i - 1] if i else parent) for i, bone in enumerate(names)]


def add_bones(arm_obj, specs):
    select([arm_obj])
    bpy.ops.object.mode_set(mode="EDIT")
    for name, head, tail, parent in specs:
        _add_bone(arm_obj.data, name, head, tail, parent)
    bpy.ops.object.mode_set(mode="OBJECT")


def move_heads(arm_obj, heads):
    select([arm_obj])
    bpy.ops.object.mode_set(mode="EDIT")
    for name, head in heads.items():
        arm_obj.data.edit_bones[name].head = Vector(head)
    bpy.ops.object.mode_set(mode="OBJECT")


def read_weights(obj):
    names = [g.name for g in obj.vertex_groups]
    w = np.zeros((len(obj.data.vertices), len(names)))
    for v in obj.data.vertices:
        for g in v.groups:
            w[v.index, g.group] = g.weight
    return names, w


def split_weights(names, w, parent, shares):
    for name, share in shares.items():
        take = w[:, names.index(parent)] * share
        w[:, names.index(parent)] -= take
        names, w = names + [name], np.hstack([w, take[:, None]])
    return names, w


def copy_weights(names, w, rows, source_names, source_w, source_rows):
    names = names + [n for n in source_names if n not in names]
    w = np.hstack([w, np.zeros((len(w), len(names) - w.shape[1]))])
    w[rows] = 0.0
    w[np.ix_(rows, [names.index(n) for n in source_names])] = source_w[source_rows]
    return names, w


def write_weights(obj, names, w):
    everything = list(range(len(obj.data.vertices)))
    for j, name in enumerate(names):
        group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
        group.remove(everything)
        for i in np.nonzero(w[:, j] > 1e-4)[0]:
            group.add([int(i)], float(w[i, j]), "REPLACE")


def transfer_weights(body_obj, garment_obj, allowed):
    for name in [g.name for g in body_obj.vertex_groups]:
        garment_obj.vertex_groups.new(name=name)
    dt = garment_obj.modifiers.new("Weights", "DATA_TRANSFER")
    dt.object = body_obj
    dt.use_vert_data = True
    dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"
    dt.layers_vgroup_select_src = "ALL"
    dt.layers_vgroup_select_dst = "NAME"
    select([garment_obj])
    bpy.ops.object.modifier_move_to_index(modifier=dt.name, index=0)
    bpy.ops.object.modifier_apply(modifier=dt.name)
    names, w = read_weights(garment_obj)
    keep = np.array([name.rsplit("_", 1)[0] in allowed or name in allowed for name in names])
    w[:, ~keep] = 0.0
    w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
    write_weights(garment_obj, names, w)


def pose_bone_world_rotation(arm_obj, bone_name, rotation):
    pb = arm_obj.pose.bones[bone_name]
    rest = arm_obj.data.bones[bone_name].matrix_local.to_3x3()
    local = rest.inverted() @ Matrix(rotation.tolist()) @ rest
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = local.to_quaternion()


def curl_fingers(arm_obj, curls, sides):
    bones = arm_obj.data.bones
    for side in sides:
        head = lambda name: np.array(bones[f"{name}_{side}"].head_local)
        wrist, middle = head("hand"), head("middle_01")
        across = head("index_01") - head("pinky_01")
        palm = np.cross(across, middle - wrist)
        palm /= np.linalg.norm(palm)
        if (np.array(bones[f"middle_03_{side}"].tail_local) - middle) @ palm < 0:
            palm = -palm
        for finger, angles in curls.items():
            toward = palm if finger != "thumb" else middle + palm * 0.02 - head("thumb_01")
            for i, degrees in enumerate(angles):
                bone = bones[f"{finger}_{i + 1:02d}_{side}"]
                direction = np.array(bone.tail_local) - np.array(bone.head_local)
                axis = np.cross(direction, toward)
                pose_bone_world_rotation(arm_obj, bone.name, np.array(Matrix.Rotation(np.radians(degrees), 3, Vector(axis / np.linalg.norm(axis)))))
    bpy.context.view_layer.update()
