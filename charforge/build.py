import importlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy
import numpy as np

from charforge import human, muscles, proportion, skin, eyes, hair, jiggle, rig, texture, render, export, weights, motion, gear, face, cutout, contour, torso, wardrobe
from charforge.mesher import GridField, _set_vertices, _vertices, decimate, select, soften, subdivide, vertex_normals

PROTECTED = ("head", "neck", "hand", "foot", "ball", "thumb", "index", "middle", "ring", "pinky")


def protect_mask(body):
    names, w = rig.read_weights(body)
    return 1.0 - np.clip(w[:, [j for j, n in enumerate(names) if n.startswith(PROTECTED)]].sum(1), 0, 1)


def part_object(name, parts, armature):
    verts, faces, uvs, flows, materials = [], [], [], [], []
    for part in parts:
        base = len(verts)
        verts.extend(part.verts)
        faces.extend(tuple(i + base for i in f) for f in part.faces)
        uvs.extend(part.uvs)
        flows.extend(part.flows)
        materials.extend([part.material] * len(part.faces))
    return bind_mesh(name, armature, np.asarray(verts), faces, np.concatenate(uvs), np.concatenate(flows), np.asarray(materials))


def bind_mesh(name, armature, points, faces, uvs, flows, materials):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points.tolist(), [], faces)
    for layer, corners in (("UVMap", uvs), ("Flow", flows)):
        mesh.uv_layers.new(name=layer).data.foreach_set("uv", corners.ravel())
    mesh.uv_layers.active = mesh.uv_layers["UVMap"]
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bind(obj, armature)
    return obj, materials


def garments_from_patterns(outfit, armature, char):
    for name, parts in outfit.items():
        yield name, part_object(name, parts, armature)
    with asset(char, char.CLASSIC) as pattern:
        for name in ("Belt", "Skirt", "Mantle"):
            faces = np.split(pattern[name + "_corners"], np.cumsum(pattern[name + "_sizes"][:-1]))
            flow = pattern[name + "_flow"]
            yield name, bind_mesh("Classic" + name, armature, pattern[name + "_points"], faces, flow, flow, pattern[name + "_materials"])


def solidify(obj, thickness, materials):
    names, codes = np.unique(materials, return_inverse=True)
    obj.data.polygons.foreach_set("material_index", codes.astype(np.int32))
    modifier = obj.modifiers.new("Solidify", "SOLIDIFY")
    modifier.thickness = thickness
    modifier.offset = 1.0
    select([obj])
    bpy.ops.object.modifier_move_to_index(modifier=modifier.name, index=0)
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    codes = np.empty(len(obj.data.polygons), np.int32)
    obj.data.polygons.foreach_get("material_index", codes)
    obj.data.polygons.foreach_set("material_index", np.zeros_like(codes))
    return names[codes]


def bind(obj, armature):
    obj.parent = armature
    obj.modifiers.new("Armature", "ARMATURE").object = armature


def image(name, pixels, path):
    size = pixels.shape[0]
    img = bpy.data.images.new(name, size, size)
    img.pixels.foreach_set(np.concatenate([pixels, np.ones((size, size, 1))], -1).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    img.pack()
    return img


def bake_flow(name, targets, painter, size, path, visibility=None):
    pixels = np.zeros((size, size, 3))
    filled = np.zeros((size, size), bool)
    for obj, face_materials in targets:
        flow = np.empty(len(obj.data.loops) * 2)
        obj.data.uv_layers["Flow"].data.foreach_get("uv", flow)
        flow = flow.reshape(-1, 2)
        if visibility:
            light = visibility(obj)
            flow = np.column_stack((flow, light[[loop.vertex_index for loop in obj.data.loops]]))
        pix, pos, nrm, poly, sampled = texture.texels(obj, size, loop_attributes=flow)
        pixels[pix[:, 1], pix[:, 0]] = painter(face_materials[poly], pos, nrm, sampled)
        if visibility:
            pixels[pix[:, 1], pix[:, 0]] *= sampled[:, 2:]
        filled[pix[:, 1], pix[:, 0]] = True
    return image(name, texture.dilate(pixels, filled, 8), path)


def asset(char, name):
    return np.load(os.path.join(os.path.dirname(char.__file__), name))


def regions(body, spec):
    names, w = rig.read_weights(body)
    return sum(value * w[:, [j for j, n in enumerate(names) if n.startswith(prefix)]].sum(1) for prefix, value in spec.items())


def base(char):
    body, armature = human.create(char)
    helpers = human.split(body, char.PARTS)
    body.name = body.data.name = "Body"
    armature.name = armature.data.name = "Armature"
    proportion.reshape(armature, [body, *helpers.values()], char.PROPORTIONS)
    frames = human.Frames(armature)
    muscles.inflate(body, frames, *rig.read_weights(body), char.INFLATE)
    muscles.sculpt(body, GridField(body), frames, char.MUSCLES, protect_mask(body))
    skin.vulva(body, char.SKIN["vulva"])
    muscles.part(body, frames, char.CLEFT)
    shift = regions(body, char.SCULPT["amount"])[:, None] * asset(char, char.SCULPT["offsets"])
    for eye in helpers.values():
        socket = np.linalg.norm(_vertices(body) - _vertices(eye).mean(0), axis=1) < char.SCULPT["socket"]
        _set_vertices(eye, _vertices(eye) + shift[socket].mean(0))
    _set_vertices(body, _vertices(body) + shift)
    face.sculpt(body, [_vertices(eye).mean(0) for eye in helpers.values()], char.FACE)
    torso.sculpt(body, frames)
    contour.sculpt(body, frames)
    return body, armature, frames, eyes.eyeballs([helpers["Eye_L"], helpers["Eye_R"]], char.EYES["radius_scale"])


def lowpoly(body, char, centres):
    def keep():
        names, w = rig.read_weights(body)
        crotch = np.linalg.norm(_vertices(body) - skin.anus(_vertices(body), char.SKIN["vulva"]), axis=1) < char.LOWPOLY["crotch"]
        return (w[:, [j for j, n in enumerate(names) if n.startswith(char.LOWPOLY["keep"])]].sum(1) > 0.5) | crotch | face.features(body, centres, char.FACE["keep"])

    subdivide(body, keep())
    contour.round_seat(body)
    _set_vertices(body, _vertices(body) + regions(body, char.SCULPT["strength"])[:, None] * texture.sample(body, asset(char, char.SCULPT["detail"])))
    decimate(body, char.LOWPOLY["ratio"], keep())
    names, w = rig.read_weights(body)
    rig.write_weights(body, names, w / w.sum(1, keepdims=True))
    torso.soften_arms(body, names, w)
    fullness = face.refine(body, centres, char.FACE)
    smooth = sum(amount * np.clip(2 * w[:, [j for j, n in enumerate(names) if n.startswith(prefix)]].sum(1), 0, 1) for prefix, amount in char.LOWPOLY["smooth"].items())
    normals, nose = face.portrait_normals(body, centres)
    soften(body, char.LOWPOLY["facets"] * (1 - np.clip(smooth, -0.8, 0.8)) * (1 - nose), normals)
    return fullness


def main():
    name, out_dir = sys.argv[sys.argv.index("--") + 1:][:2]
    char = importlib.import_module("charforge.characters." + name)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, char.NAME)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0

    body, armature, frames, balls = base(char)
    field = GridField(body)

    head = hair.Head(field, [c for _, c, _ in balls], char.HAIR)
    hair_parts, chains = hair.hairstyle(head)
    centres = [c for _, c, _ in balls]
    outfit = gear.outfit(field, frames, head, cutout.surface(body), char.OUTFIT)
    strands = {key: rig.chain_bones(key, path, count, "head") for key, (path, count) in chains.items()}
    placed = jiggle.bones(field, frames, char.JIGGLE)
    rig.move_heads(armature, jiggle.breast_heads(armature, char.JIGGLE["breast"]))
    tips = jiggle.breast_tips(armature, char.JIGGLE["breast_tip"])
    rig.add_bones(armature, [(b, h, t, p) for b, h, t, p, *_ in placed] + tips + face.eye_bones(centres) +
                  [bone for bones in strands.values() for bone in bones])
    jiggle.tag(armature, char.JIGGLE)

    names, w = rig.read_weights(body)
    names, w = jiggle.weight(_vertices(body), names, w, placed, char.JIGGLE["breast"], tips)
    rig.write_weights(body, names, w)
    jiggle.colliders(armature, _vertices(body), names, w, char.COLLIDERS)
    fullness = lowpoly(body, char, centres)
    eye_radius = float(np.mean([r for _, _, r in balls]))
    face.rest_lids(body, centres, eye_radius, char.FACE["lids"])
    hair_parts += hair.lashes(skin.upper_lids(body, centres), centres, char.HAIR["lashes"])
    owners = np.concatenate([[part.bones[0]] * len(part.verts) for part in hair_parts])
    lids, lid_angles = face.lid_weights(body, centres, eye_radius, char.FACE["lids"])
    names, w = rig.read_weights(body)
    body_names, body_w = rig.split_weights(names, w, "head", lids)
    rig.write_weights(body, body_names, body_w)
    expressions = face.shapes(body, centres, eye_radius, char.FACE)
    basis = _vertices(body)
    face.add_shapes(body, {**expressions, "Lean": basis - fullness, "Round": basis + fullness * (2 / 3)})

    hair_obj, hair_materials = part_object("Hair", hair_parts, armature)
    soften(hair_obj, np.full(len(hair_obj.data.vertices), char.HAIR["facets"]))
    texture.unwrap(hair_obj)
    lash, roots = face.lash_anchors(hair_obj, hair_materials, body, centres)
    face.add_shapes(hair_obj, face.lash_shapes(hair_obj, (lash, roots), body, expressions))
    names, w = ["head"], np.ones((len(owners), 1))
    for key, bones in strands.items():
        rows = np.nonzero(owners == key)[0]
        names, w = rig.copy_weights(names, w, rows, *weights.chain(_vertices(hair_obj)[rows], chains[key][0], [b[0] for b in bones], "head"), slice(None))
    names, w = rig.copy_weights(names, w, lash, body_names, body_w, roots)
    rig.write_weights(hair_obj, names, w)
    for ball, centre, _ in balls:
        ball.vertex_groups["head"].name = f"eye_{'l' if centre[0] > 0 else 'r'}"
        bind(ball, armature)
    face.tag_eyes(balls, char.EYES, lid_angles)
    garments = []
    for name, (obj, materials) in garments_from_patterns(outfit, armature, char):
        texture.unwrap(obj)
        if name in char.OUTFIT_SOLID:
            materials = solidify(obj, char.OUTFIT_SOLID[name], materials)
        soften(obj, np.full(len(obj.data.vertices), char.LOWPOLY["cloth"][name]))
        rig.transfer_weights(body, obj, char.OUTFIT_BONES[name])
        if name == "Skirt":
            wardrobe.drape(obj, armature)
        garments.append((obj, materials))

    texture.pack([hair_obj], margin=0.004)
    texture.pack([g for g, _ in garments], margin=0.003)
    skin_img = skin.bake(body, frames, [(c, r) for _, c, r in balls], char.SKIN, asset(char, char.SKIN["face"]), 2048, out + "_skin.png")
    eye_img = eyes.bake(balls, char.EYES, 512, out + "_eyes.png")
    hair_img = bake_flow("Hair", [(hair_obj, hair_materials)], lambda m, p, n, f: hair.paint(m, p, n, f, char.HAIR_LOOK, asset(char, char.HAIR_LOOK["paint"]), head.eye), 1024, out + "_hair.png", hair.visibility)
    outfit_img = bake_flow("Outfit", garments, lambda m, p, n, f: gear.paint(m, p, n, f, char.OUTFIT_LOOK), 2048, out + "_outfit.png")
    for img, name in ((skin_img, "skin"), (hair_img, "hair"), (outfit_img, "outfit")):
        texture.grade(img, char.GRADE[name])
    outfit_material = render.atlas_material(outfit_img)
    outfit_material.name = "Outfit"
    outfit_material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.7
    for obj, _ in garments:
        obj.data.materials.append(outfit_material)
        obj.data.uv_layers.remove(obj.data.uv_layers["Flow"])
    for obj, img, spec in ((body, skin_img, char.SKIN_MATERIAL), (hair_obj, hair_img, char.HAIR_MATERIAL)):
        material = render.atlas_material(img)
        material.name = obj.name
        material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = spec["roughness"]
        material.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = spec["specular"]
        obj.data.materials.clear()
        obj.data.materials.append(material)
    skin_shader = body.data.materials[0].node_tree.nodes["Principled BSDF"]
    skin_shader.inputs["Subsurface Weight"].default_value = char.SKIN_MATERIAL["subsurface"]
    skin_shader.inputs["Subsurface Radius"].default_value = char.SKIN_MATERIAL["radius"]
    skin_shader.inputs["Subsurface Scale"].default_value = char.SKIN_MATERIAL["scale"]
    eye_material = render.atlas_material(eye_img)
    eye_material.name = "Eyes"
    eye_material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = char.EYES["roughness"]
    for ball, _, _ in balls:
        ball.data.materials.append(eye_material)
    hair_obj.data.uv_layers.remove(hair_obj.data.uv_layers["Flow"])

    meshes = [body, hair_obj] + [b for b, _, _ in balls] + [g for g, _ in garments]
    export.organize(char.NAME, armature, meshes)
    actions, samples = motion.bake_all(armature, body, [g for g, _ in garments if g.name in char.CLEARANCE["garments"]], char.CLEARANCE["margin"])
    for mesh in (body, hair_obj):
        face.animate(mesh, actions, char.FACE["curves"])
    print("TRIS", sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes), "BONES", len(armature.data.bones))
    with jiggle.packed(armature, [body, *(g for g, _ in garments)], samples):
        export.export_glb(out + ".glb", armature, meshes)
    for track in [*armature.animation_data.nla_tracks, *body.data.shape_keys.animation_data.nla_tracks, *hair_obj.data.shape_keys.animation_data.nla_tracks]:
        track.mute = True
    export.export_fbx(out + ".fbx", armature, meshes)
    bpy.ops.wm.save_as_mainfile(filepath=out + ".blend")


if __name__ == "__main__":
    main()
