import json

import bpy
import numpy as np
from mathutils import Vector


def check(arm):
    scene = bpy.context.scene
    fps = scene.render.fps
    speed = json.loads(arm["travel"])
    timing = {key: round(t * fps) for key, t in json.loads(arm["leap"]).items()}
    start, end = timing["launch"], timing["land"]
    assert 0 < speed["Run"] == speed["Leap"]
    assert start < end < timing["exit"]
    animation = arm.animation_data
    animation.use_nla = False
    bones = arm.pose.bones
    skirt = bpy.data.objects["Skirt"]
    a, b = np.array([edge.vertices[:] for edge in skirt.data.edges]).T

    def lengths(mesh):
        points = np.empty((len(mesh.vertices), 3), dtype=np.float32)
        mesh.vertices.foreach_get("co", points.ravel())
        return np.linalg.norm(points[a] - points[b], axis=1)

    rest = lengths(skirt.data)
    graph = bpy.context.evaluated_depsgraph_get()

    def sample(name):
        animation.action = animation.nla_tracks[name].strips[0].action
        poses = []
        for frame in range(round(animation.action.frame_range[1]) + 1):
            scene.frame_set(frame)
            pose = {bone.name: tuple(bone.head) for bone in bones}
            head = bones["head"]
            pose["pitch"] = (head.matrix @ head.bone.matrix_local.inverted()).to_euler().x
            pose["stretch"] = (lengths(skirt.evaluated_get(graph).data) / rest).max()
            for side in ("l", "r"):
                pose[f"grip_{side}"] = (bones[f"middle_03_{side}"].tail - bones[f"hand_{side}"].head).length
                foot = bones[f"foot_{side}"]
                pivot = arm.data.bones[f"ball_{side}"].head_local.copy()
                pivot.z = 0
                origin = Vector((0, -speed[name] * frame / fps, 0))
                pose[f"contact_{side}"] = tuple(origin + foot.matrix @ foot.bone.matrix_local.inverted() @ pivot)
            poses.append(pose)
        peak = max(pose["stretch"] for pose in poses)
        print(f"{name} peak skirt stretch {peak:.2f}×")
        assert peak < 4, f"{name} splits the hem"
        return {key: np.array([pose[key] for pose in poses]) for key in poses[0]}

    run, leap = sample("Run"), sample("Leap")
    for name, clip in (("Run", run), ("Leap", leap)):
        pitch = np.degrees(np.abs(np.diff(clip["pitch"], 2))).max()
        recoil = np.abs(np.diff(clip["head"][:, 1], 2)).max()
        print(f"{name} peak head acceleration {pitch:.2f}° and {recoil * 1000:.1f} mm per frame²")
        assert pitch < 2 and recoil < 0.045, f"{name} snaps the head"
        for side in ("l", "r"):
            assert np.ptp(clip[f"grip_{side}"]) > 0.005, f"{name} freezes the {side} hand"
    half = (len(run["pelvis"]) - 1) // 2
    for side, offset, plant in (("l", 0, end), ("r", half, start - 6)):
        for clip, frame in ((run, offset), (leap, plant)):
            contact = clip[f"contact_{side}"][frame:frame + 7]
            slide = np.linalg.norm(contact - contact[0], axis=1).max()
            print(f"{side} stance from frame {frame} moves {slide * 1000:.4f} mm")
            assert slide < 0.001 and np.abs(contact[:, 2]).max() < 0.001
        assert run[f"foot_{side}"][:, 2].max() > 0.45
        for bone in ("foot", "hand"):
            positions = run[f"{bone}_{side}"]
            assert np.allclose(positions[0], positions[-1], atol=0.001)
        assert np.all(leap[f"hand_{side}"][:, 2] < leap["head"][:, 2])
    flight = leap["pelvis"][start:end + 1, 2]
    assert np.allclose(np.diff(flight, 2) * fps ** 2, -9.81, atol=0.01)
    apex = start + flight.argmax()
    assert leap["calf_l"][apex, 1] + 0.4 < leap["calf_r"][apex, 1]
    assert leap["hand_r"][apex, 1] + 0.4 < leap["hand_l"][apex, 1]
    print(f"Leap rises {np.ptp(flight):.3f} m over {(end - start) / fps:.3f} s of flight")


if __name__ == "__main__":
    check(bpy.data.objects["Armature"])
