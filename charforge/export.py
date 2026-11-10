import bpy

from .mesher import select


def organize(name, arm_obj, meshes):
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    for obj in [arm_obj] + meshes:
        for owner in obj.users_collection:
            owner.objects.unlink(obj)
        collection.objects.link(obj)
    return collection


def export_glb(path, arm_obj, meshes):
    select([arm_obj] + meshes)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_skins=True, export_extras=True,
                              export_animations=True, export_animation_mode="NLA_TRACKS", export_optimize_animation_size=True,
                              export_image_format="JPEG", export_image_quality=92, export_yup=True, export_apply=False)


def export_fbx(path, arm_obj, meshes):
    select([arm_obj] + meshes)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
                             primary_bone_axis="Y", secondary_bone_axis="X", armature_nodetype="NULL",
                             path_mode="COPY", embed_textures=True, use_mesh_modifiers=True, bake_anim=True, bake_anim_use_all_actions=True,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True)
