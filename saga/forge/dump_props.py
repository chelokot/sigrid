import os
import sys

import bpy

out, source = sys.argv[sys.argv.index("--") + 1:][:2]
WANT = {"boulder_01": (7000, None), "namaqualand_boulder_04": (6000, None), "namaqualand_boulder_02": (5000, None), "rock_moss_set_01": (4000, None), "tree_stump_01": (6000, None), "dead_tree_trunk": (6000, None),
        "dry_branches_medium_01": (2600, None), "wooden_barrels_01": (5000, ("barrel01", "barrel02")), "wooden_crate_01": (5000, None), "wooden_bucket_01": (3000, None), "wooden_lantern_01": (4000, None), "stone_fire_pit": (3900, None), "wooden_axe_03": (3900, None)}
bpy.ops.wm.read_factory_settings(use_empty=True)
for name, (budget, only) in WANT.items():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(source, name, f"{name}.gltf"))
    for o in set(bpy.data.objects) - before:
        if o.type != "MESH" or only and not o.name.split("_")[-1].startswith(only):
            bpy.data.objects.remove(o)
            continue
        count = sum(len(p.vertices) - 2 for p in o.data.polygons)
        if count > budget:
            m = o.modifiers.new("d", "DECIMATE")
            m.ratio = budget / count
        o.name = o.data.name = o.name.replace("_LOD0", "")
        print("PROP", o.name, count, [round(v, 2) for v in o.dimensions])
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True, export_image_format="JPEG", export_jpeg_quality=82, export_yup=True)
