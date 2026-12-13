import json
import os
import sys
from math import radians

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asset import load, mesh, surface


def visible_samples(face, eye, centre, lateral, yaw):
    up = Vector((0, 0, 1))
    right = Matrix.Rotation(radians(yaw), 3, up) @ lateral
    forward = up.cross(right).normalized()
    count = 0
    for x in range(-80, 80):
        column = centre - forward * 0.125 + right * (x * 0.00025)
        for z in range(-56, 56):
            origin = column + up * (z * 0.00025)
            globe = eye.ray_cast(origin, forward)[3]
            if globe is not None:
                skin = face.ray_cast(origin, forward)[3]
                if skin is None or globe < skin:
                    count += 1
    return count


def check(arm, body):
    eyes = {side: mesh("Eye_" + side.upper()) for side in ("l", "r")}
    centres = {side: arm.matrix_world @ arm.data.bones["eye_" + side].head_local for side in eyes}
    globes = {side: surface(eye) for side, eye in eyes.items()}
    lateral = (centres["l"] - centres["r"]).normalized()
    views = {(side, yaw): [] for side in eyes for yaw in (-50, -30, -10, 0, 10, 30, 50)}
    for amount in (0.0, 0.5, 1.0):
        for side, eye in eyes.items():
            upper, lower = json.loads(eye["iris"])["lids"]
            for lid, angle in (("upper", upper), ("lower", -lower)):
                bone = arm.pose.bones[f"lid_{lid}_{side}"]
                rest = arm.matrix_world @ bone.bone.matrix_local
                axis = rest.to_quaternion().inverted() @ lateral
                bone.matrix_basis = Matrix.Rotation(amount * angle, 4, axis)
        bpy.context.view_layer.update()
        face = surface(body)
        for (side, yaw), samples in views.items():
            samples.append(visible_samples(face, globes[side], centres[side], lateral, yaw))
    for (side, yaw), (opened, half, closed) in views.items():
        result = f"Eye {side.upper()} at {yaw}°  {opened} → {half} → {closed} visible samples"
        assert opened > half > closed == 0, result
        print(result)


if __name__ == "__main__":
    arm, body = load(__file__, "Check open, half and closed eyelids on the exported GLB at 0.25 mm spacing.")
    for shape in ("Basis", "Lean", "Round"):
        print("Face", shape)
        if shape != "Basis":
            body.data.shape_keys.key_blocks[shape].value = 1
        check(arm, body)
        if shape != "Basis":
            body.data.shape_keys.key_blocks[shape].value = 0
