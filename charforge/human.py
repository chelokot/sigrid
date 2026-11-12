import os

import addon_utils
import bmesh
import bpy
import numpy as np

addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)

from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
from bl_ext.user_default.mpfb.services.targetservice import TargetService

from . import rig
from .mesher import keep_apart
from .skeleton import Frame

TARGETS = LocationService.get_mpfb_data("targets")


def _sided(targets):
    for name, weight in targets.items():
        folder, target = name.split("/")
        yield name, weight
        if target.startswith("l-"):
            yield f"{folder}/r-{target[2:]}", weight


def _coordinates(source):
    co = np.empty(len(source) * 3)
    source.foreach_get("co", co)
    return co.reshape(-1, 3)


def _relief(body, muscle, iterations):
    edges = np.empty(len(body.data.edges) * 2, int)
    body.data.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    degree = np.maximum(np.bincount(edges.ravel(), minlength=len(muscle)), 1)[:, None]
    smooth = muscle.copy()
    for _ in range(iterations):
        total = np.zeros_like(smooth)
        np.add.at(total, edges[:, 0], smooth[edges[:, 1]])
        np.add.at(total, edges[:, 1], smooth[edges[:, 0]])
        smooth = total / degree
    return muscle - smooth


def create(char):
    body = HumanService.create_human(macro_detail_dict=char.MACRO, scale=0.1)
    keys = body.data.shape_keys.key_blocks
    muscle = np.zeros((len(body.data.vertices), 3))
    for key in keys:
        if "universal" in key.name and "-$yn-" in key.name:
            sign = 1 if "max$mu" in key.name else -1
            muscle += sign * (_coordinates(key.data) - _coordinates(keys[0].data))
            key.slider_min, key.slider_max = -4.0, 4.0
            key.value += sign * char.MUSCLE_BOOST
    relief = char.RELIEF["amount"] * _relief(body, muscle, char.RELIEF["iterations"])
    for name, weight in _sided(char.TARGETS):
        key = TargetService.load_target(body, os.path.join(TARGETS, name + ".target.gz"))
        key.slider_max = max(1.0, weight)
        key.value = weight
    armature = HumanService.add_builtin_rig(body, char.RIG)
    TargetService.bake_targets(body)
    baked = _coordinates(body.data.vertices)
    names, w = rig.read_weights(body)
    region = 1 + sum((factor - 1) * w[:, [j for j, n in enumerate(names) if n.startswith(prefix)]].sum(1) for prefix, factor in char.RELIEF["regions"].items())
    body.data.vertices.foreach_set("co", keep_apart(baked, baked + relief * region[:, None], char.RELIEF["gap"]).ravel())
    body.modifiers.remove(body.modifiers["Hide helpers"])
    return body, armature


def _members(obj, group):
    index = obj.vertex_groups[group].index
    return np.array([any(g.group == index and g.weight > 0.5 for g in v.groups) for v in obj.data.vertices])


def _keep_only(obj, keep):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep[v.index]], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()


def split(body, parts):
    pieces = {}
    for name, group in parts.items():
        piece = body.copy()
        piece.data = body.data.copy()
        piece.name = piece.data.name = name
        bpy.context.scene.collection.objects.link(piece)
        _keep_only(piece, _members(body, group))
        pieces[name] = piece
    _keep_only(body, _members(body, "body"))
    for piece in [body, *pieces.values()]:
        for group in [g for g in piece.vertex_groups if g.name.startswith(("helper-", "joint-")) or g.name in (
                "HelperGeometry", "JointCubes", "body", "Left", "Mid", "Right")]:
            piece.vertex_groups.remove(group)
    return pieces


class Frames:
    def __init__(self, armature):
        self.bones = {b.name: (np.array(b.head_local), np.array(b.tail_local)) for b in armature.data.bones}
        self.bones["torso"] = (self.bones["pelvis"][0], self.bones["neck_01"][0])

    def frame(self, bone):
        return Frame(*self.bones[bone])

    def perineum(self, points):
        return points[(np.abs(points[:, 0]) < 0.004) & (np.abs(points[:, 2] - self.bones["pelvis"][0][2]) < 0.16), 2].min()
