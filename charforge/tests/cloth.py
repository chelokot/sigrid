import os
import sys

from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asset import load, mesh, surface

REF_9_HEMS_MM = [(0, -111, 69), (30, -54, 72), (45, -28, 75), (60, -5, 78), (90, 33, 84), (120, 56, 89), (145, 66, 89)]


def check(arm, body):
    skin = surface(body)
    cloth = {}
    for name in ("Bottom", "Panties", "Top", "Breastband"):
        garment = mesh(name)
        cloth[name] = surface(garment)
        cuts = cloth[name].overlap(skin)
        assert not cuts, f"{name} intersects the body in {len(cuts)} face pairs at rest"
        region = "glute_low" if name in ("Bottom", "Panties") else "breast_tip"
        weighted = {group.group for vertex in garment.data.vertices for group in vertex.groups if group.weight > 0}
        for side in ("l", "r"):
            bone = f"{region}_{side}"
            assert garment.vertex_groups[bone].index in weighted, f"{name} does not follow {bone}"
        print(f"{name} clears the body and follows both {region} bones")

    pelvis = arm.matrix_world @ arm.data.bones["pelvis"].head_local
    for x, lower, upper in REF_9_HEMS_MM:
        for lateral in ((-x, x) if x else (0,)):
            visible = []
            for z in range(-130, 150):
                origin = pelvis + Vector((lateral / 1000, 0.4, z / 1000))
                fabric = cloth["Bottom"].ray_cast(origin, (0, -1, 0))[3]
                if fabric is not None:
                    depth = skin.ray_cast(origin, (0, -1, 0))[3]
                    if depth is None or fabric < depth:
                        visible.append(z)
            assert visible and len(visible) == visible[-1] - visible[0] + 1, f"Gap at {lateral} mm"
            error = max(abs(visible[0] - lower), abs(visible[-1] - upper))
            assert error < 10, f"Rear hems at {lateral} mm differ from ref_9 by {error} mm"
    print("Both rear leg openings and waistband within 10 mm of ref_9 at every station")


if __name__ == "__main__":
    check(*load(__file__, "Check the exported GLB for garment coverage, clearance and weights."))
