import bpy
import numpy as np


def free_camera():
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    return cam


def add_backdrop(color, radius=9.0, fillet=3.0, height=9.0, segments=96):
    angle = np.linspace(0.0, np.pi / 2, 12)
    profile = [(0.0, 0.0), *zip(radius - fillet + fillet * np.sin(angle), fillet - fillet * np.cos(angle)), (radius, height)]
    turn = 2 * np.pi * np.arange(segments) / segments
    verts = [(r * np.cos(t), r * np.sin(t), z) for r, z in profile[1:] for t in turn] + [(0.0, 0.0, 0.0)]
    faces = [(k * segments + i, k * segments + (i + 1) % segments, (k + 1) * segments + (i + 1) % segments, (k + 1) * segments + i)
             for k in range(len(profile) - 2) for i in range(segments)]
    faces += [(len(verts) - 1, i, (i + 1) % segments) for i in range(segments)]
    mesh = bpy.data.meshes.new("Backdrop")
    mesh.from_pydata(verts, [], faces)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    backdrop = bpy.data.objects.new("Backdrop", mesh)
    bpy.context.scene.collection.objects.link(backdrop)
    material = flat_material("Backdrop", color, roughness=1.0)
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*(c * 0.25 for c in color), 1)
    shader.inputs["Emission Color"].default_value = (*color, 1)
    shader.inputs["Emission Strength"].default_value = 0.8
    backdrop.data.materials.append(material)
    return backdrop


def flat_material(name, color, roughness=0.75):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Specular IOR Level"].default_value = 0.2
    return mat


def atlas_material(image):
    mat = bpy.data.materials.new("Character")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.8
    bsdf.inputs["Specular IOR Level"].default_value = 0.2
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = image
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def normal_map(material, image):
    nodes, links = material.node_tree.nodes, material.node_tree.links
    texture, mapping = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeNormalMap")
    texture.image = image
    links.new(texture.outputs["Color"], mapping.inputs["Color"])
    links.new(mapping.outputs["Normal"], nodes["Principled BSDF"].inputs["Normal"])


def render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
