import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from charforge import jiggle, rig
from charforge.mesher import _vertices


def check(arm, meshes):
    samples = []
    for track in arm.animation_data.nla_tracks:
        action = track.strips[0].action
        arm.animation_data.action = action
        for frame in range(0, int(action.frame_range[1]) + 1, 5):
            bpy.context.scene.frame_set(frame)
            samples.append([np.array(bone.matrix @ bone.bone.matrix_local.inverted())[:3] for bone in arm.pose.bones])
    samples = np.swapaxes(np.asarray(samples), 0, 1)
    index = {bone.name: i for i, bone in enumerate(arm.pose.bones)}
    original = {mesh: rig.read_weights(mesh) for mesh in meshes}
    peaks = []
    with jiggle.packed(arm, meshes, samples):
        for mesh, (names, weights) in original.items():
            groups = [i for i, name in enumerate(names) if name in index]
            joints = np.array([index[names[i]] for i in groups])
            before, after = weights[:, groups], rig.read_weights(mesh)[1][:, groups]
            assert (after > 0).sum(1).max() <= 4
            assert np.isfinite(after).all() and after.min() >= 0
            points = np.column_stack((_vertices(mesh), np.ones(len(weights))))
            for row in np.flatnonzero((before > 0).sum(1) > 4):
                active = np.flatnonzero(before[row])
                poses = samples[joints[active]] @ points[row]
                full = before[row, active] / before[row, active].sum()
                fitted = after[row, active] / after[row, active].sum()
                strongest = full.copy()
                strongest[np.argsort(-full)[4:]] = 0
                strongest /= strongest.sum()
                delta = np.stack([strongest - full, fitted - full])
                displacement = np.einsum("ab,btc->atc", delta, poses)
                peaks.append(np.linalg.norm(displacement, axis=2).max(1) * 1000)
    for mesh, (names, weights) in original.items():
        restored, values = rig.read_weights(mesh)
        assert names == restored and np.array_equal(weights, values)
    old, new = np.array(peaks).T
    print(f"{len(peaks)} vertices across {samples.shape[1]} poses. Peak error {old.max():.2f} → {new.max():.2f} mm")
    print(f"Over 5 mm {(old > 5).sum()} → {(new > 5).sum()}")
    assert new.max() < old.max()
    assert np.all(new <= old + 0.1)


if __name__ == "__main__":
    check(bpy.data.objects["Armature"], [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name in {"Body", "Top", "Bottom", "Panties", "Breastband"}])
