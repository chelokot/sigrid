import os

import addon_utils
import bmesh
import bpy
import numpy as np

addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)

from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
from bl_ext.user_default.mpfb.services.targetservice import TargetService

from .skeleton import Frame

TARGETS = LocationService.get_mpfb_data("targets")


def _sided(targets):
    for name, weight in targets.items():
        folder, target = name.split("/")
        yield name, weight
        if target.startswith("l-"):
            yield f"{folder}/r-{target[2:]}", weight


def create(char):
    body = HumanService.create_human(macro_detail_dict=char.MACRO, scale=0.1)
    for key in body.data.shape_keys.key_blocks:
        if "universal" in key.name and "-$yn-" in key.name:
            key.slider_min, key.slider_max = -4.0, 4.0
            key.value += char.MUSCLE_BOOST if "max$mu" in key.name else -char.MUSCLE_BOOST
    for name, weight in _sided(char.TARGETS):
        key = TargetService.load_target(body, os.path.join(TARGETS, name + ".target.gz"))
        key.slider_max = max(1.0, weight)
        key.value = weight
    armature = HumanService.add_builtin_rig(body, char.RIG)
    TargetService.bake_targets(body)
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
