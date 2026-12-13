import os
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asset import load

REF_9_THIGHS_MM = [(-120, 17, 245), (-180, 18, 250), (-260, 42, 242), (-350, 72, 217)]
SIDE_V2_ARC_MM = [(60, 109), (0, 131), (-60, 127), (-130, 99), (-150, 94)]


def check(arm, body):
    pelvis = arm.matrix_world @ arm.data.bones["pelvis"].head_local
    evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    points = 1000 * np.array([evaluated.matrix_world @ v.co - pelvis for v in evaluated.data.vertices])
    vertices, weld = np.unique(points, axis=0, return_inverse=True)
    faces = weld[np.array([p.vertices[:] for p in evaluated.data.polygons])]
    x, _, z = vertices.T
    region = (np.abs(x) < 320) & (z > -405) & (z < 95)
    faces = faces[region[faces].all(1)]
    tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
    cuts = [(i, j) for i, j in tree.overlap(tree) if i < j and set(faces[i]).isdisjoint(faces[j])]
    assert not cuts, f"Hips or thighs intersect in {len(cuts)} non-adjacent face pairs"

    start = vertices[faces].reshape(-1, 3)
    end = vertices[np.roll(faces, 1, axis=1)].reshape(-1, 3)

    def section(height):
        hits = (start[:, 2] > height) != (end[:, 2] > height)
        a, b = start[hits], end[hits]
        t = (height - a[:, 2]) / (b[:, 2] - a[:, 2])
        return a + t[:, None] * (b - a)

    for height, inner, outer in REF_9_THIGHS_MM:
        lateral = section(height)[:, 0]
        for side in (-1, 1):
            leg = side * lateral[side * lateral > 0]
            error = max(abs(leg.min() - inner), abs(leg.max() - outer))
            assert error < 10, f"Thigh {side} differs from ref_9 by {error:.1f} mm at {height} mm"

    profile = {h: section(h)[:, 1].max() for h in range(-170, 61, 10)}
    for height, depth in SIDE_V2_ARC_MM:
        error = abs(profile[height] - depth)
        assert error < 10, f"Profile differs from side_left_v2 by {error:.1f} mm at {height} mm"
    bend = np.abs(np.diff(list(profile.values()), n=2)).max()
    assert bend < 5, f"Sharp change in the gluteal fold, {bend:.1f} mm over consecutive 10 mm intervals"
    print("Hips and thighs clear at rest, rear and side landmarks within 10 mm of the references")


if __name__ == "__main__":
    check(*load(__file__, "Check the exported GLB against the rear and side contours and detect self-intersection."))
