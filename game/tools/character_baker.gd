class_name CharacterBaker

const GARMENTS: Array[String] = ["Breastband", "Panties", "Top", "Bottom", "Belt", "Skirt", "Mantle", "Boots", "Bracers", "Helmet", "Axe"]
const HIDING: Array[String] = ["Breastband", "Panties", "Top", "Bottom", "Belt", "Boots", "Bracers"]
const CONTACT: Array[String] = ["Belt", "Skirt", "Mantle"]
const PUSHERS := [["thigh_l", 0.3, 1.0], ["calf_l", 0.0, 0.9], ["upperarm_l", 0.3, 1.0], ["lowerarm_l", 0.0, 1.0],
	["thigh_r", 0.3, 1.0], ["calf_r", 0.0, 0.9], ["upperarm_r", 0.3, 1.0], ["lowerarm_r", 0.0, 1.0]]
const PUSH_MARGIN := 0.012
const FLESH_SCALE := 0.85
const TENDON_RADIUS := 0.011
const TUCK := 0.4
const CROWN_SECTORS := Vector2i(24, 8)
const CROWN_MARGIN := 0.012
const SIM_WIDTH := 256
const TEXTURE_QUALITY := 0.92


static func bake(glb: String, out: String) -> void:
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	var error := document.append_from_file(glb, state)
	assert(error == OK, "cannot read %s" % glb)
	var model: Node3D = document.generate_scene(state)
	model.name = "Model"
	var extras := _extras(state.json)
	var skeleton: Skeleton3D = model.find_children("*", "Skeleton3D")[0]
	var meshes := {}
	for node: MeshInstance3D in model.find_children("*", "MeshInstance3D"):
		meshes[String(node.name)] = node
		assert(node.transform.is_equal_approx(Transform3D.IDENTITY), "mesh %s is not in skeleton space" % node.name)
	var player: AnimationPlayer = model.find_children("*", "AnimationPlayer")[0]
	for animation_name in player.get_animation_list():
		player.get_animation(animation_name).loop_mode = Animation.LOOP_LINEAR

	var root := Node3D.new()
	root.name = "Character"
	root.set_script(load("res://scripts/character.gd"))
	root.add_child(model)
	var colliders: Array = JSON.parse_string(extras["Armature"]["colliders"])
	var jiggle := {}
	for bone_name: String in extras:
		if extras[bone_name].has("jiggle"):
			jiggle[bone_name] = JSON.parse_string(extras[bone_name]["jiggle"])
	root.set("jiggle", jiggle)
	root.set("colliders", colliders)
	root.set("travel", JSON.parse_string(extras["Armature"]["travel"]))
	root.set("clips", PackedStringArray(state.json["animations"].map(func(a: Dictionary) -> String: return a["name"])))

	var textures := {}
	for material_index in state.materials.size():
		var source: StandardMaterial3D = state.materials[material_index]
		textures[source.resource_name] = _portable(source.albedo_texture.get_image())
	var capsules := _capsules(skeleton, colliders)
	_bake_body(root, meshes["Body"], skeleton, jiggle, capsules, meshes, textures["Body"])
	_bake_hair(root, meshes["Hair"], meshes["Helmet"], textures["Hair"])
	for side in ["L", "R"]:
		_bake_eye(meshes["Eye_" + side], JSON.parse_string(extras["Eye_" + side]["iris"]), textures["Eyes"])
	for garment in GARMENTS:
		_bake_garment(meshes[garment], skeleton, capsules if CONTACT.has(garment) else [], textures["Outfit"])

	own(root, root)
	var scene := PackedScene.new()
	scene.pack(root)
	ResourceSaver.save(scene, out, ResourceSaver.FLAG_COMPRESS)
	print("baked character: %d simulated vertices" % root.get("sim_count"))
	root.free()


static func _extras(json: Dictionary) -> Dictionary:
	var result := {}
	for node: Dictionary in json["nodes"]:
		if node.has("extras"):
			result[node["name"]] = node["extras"]
	return result


static func _portable(image: Image) -> PortableCompressedTexture2D:
	image.generate_mipmaps()
	var texture := PortableCompressedTexture2D.new()
	texture.keep_compressed_buffer = true
	texture.create_from_image(image, PortableCompressedTexture2D.COMPRESSION_MODE_LOSSY, false, TEXTURE_QUALITY)
	return texture


static func own(node: Node, owner: Node) -> void:
	for child in node.get_children():
		child.owner = owner
		own(child, owner)


static func _family(skeleton: Skeleton3D, root_bone: int) -> Dictionary:
	var members := {}
	for bone in skeleton.get_bone_count():
		var walk := bone
		while walk >= 0:
			if walk == root_bone:
				members[bone] = true
				break
			walk = skeleton.get_bone_parent(walk)
	return members


static func _capsules(skeleton: Skeleton3D, colliders: Array) -> Array:
	var result := []
	for pusher in PUSHERS:
		for collider: Dictionary in colliders:
			if collider["bone"] == pusher[0]:
				result.append({"bone": pusher[0], "from": pusher[1], "scale": pusher[2], "radius": collider["radius"], "length": collider["length"],
					"family": _family(skeleton, skeleton.find_bone(pusher[0]))})
	return result


static func _share(bones: PackedInt32Array, weights: PackedFloat32Array, binds: PackedInt32Array, vertex: int, members: Dictionary) -> float:
	var total := 0.0
	for k in 4:
		if members.has(binds[bones[4 * vertex + k]]):
			total += weights[4 * vertex + k]
	return total


static func _weld(positions: PackedVector3Array) -> PackedInt32Array:
	var keys := {}
	var master := PackedInt32Array()
	master.resize(positions.size())
	for i in positions.size():
		var p := positions[i]
		var key := Vector3i(roundi(p.x * 1e5), roundi(p.y * 1e5), roundi(p.z * 1e5))
		if not keys.has(key):
			keys[key] = i
		master[i] = keys[key]
	return master


static func _grid(positions: PackedVector3Array, cell: float) -> Dictionary:
	var grid := {}
	for i in positions.size():
		var key := Vector3i((positions[i] / cell).floor())
		if not grid.has(key):
			grid[key] = PackedInt32Array()
		grid[key].append(i)
	return grid


static func _near(grid: Dictionary, positions: PackedVector3Array, cell: float, point: Vector3, reach: float) -> bool:
	var centre := Vector3i((point / cell).floor())
	for dx in range(-1, 2):
		for dy in range(-1, 2):
			for dz in range(-1, 2):
				var key := centre + Vector3i(dx, dy, dz)
				if grid.has(key):
					for i in grid[key]:
						if positions[i].distance_to(point) < reach:
							return true
	return false


static func _links(indices: PackedInt32Array, master: PackedInt32Array) -> Dictionary:
	var links := {}
	for t in range(0, indices.size(), 3):
		for e in 3:
			var a := master[indices[t + e]]
			var b := master[indices[t + (e + 1) % 3]]
			if a != b:
				if not links.has(a):
					links[a] = {}
				if not links.has(b):
					links[b] = {}
				links[a][b] = true
				links[b][a] = true
	return links


static func _bind_position(mesh: MeshInstance3D, skeleton: Skeleton3D, bone_name: String) -> Vector3:
	var skin := mesh.skin
	var binds := Character.bind_bones(mesh, skeleton)
	return skin.get_bind_pose(binds.find(skeleton.find_bone(bone_name))).affine_inverse().origin


static func _tendon(positions: PackedVector3Array, normals: PackedVector3Array, top: Vector3, bottom: Vector3, outward: Vector3) -> PackedFloat32Array:
	var mask := PackedFloat32Array()
	mask.resize(positions.size())
	var axis := bottom - top
	for i in positions.size():
		var p := positions[i] - top
		var t := clampf(p.dot(axis) / axis.length_squared(), 0.0, 1.0)
		var distance := (p - axis * t).length()
		var facing := normals[i].dot(outward)
		mask[i] = exp(-pow(distance / TENDON_RADIUS, 2.0)) * sqrt(sin(PI * t)) * facing if facing > 0.0 else 0.0
	return mask


static func _rebuild(node: MeshInstance3D, custom: Array, material: Material) -> void:
	var source: ArrayMesh = node.mesh
	var arrays := source.surface_get_arrays(0)
	var flags := source.surface_get_format(0) & (Mesh.ARRAY_FLAG_USE_8_BONE_WEIGHTS)
	for channel in custom.size():
		arrays[Mesh.ARRAY_CUSTOM0 + channel] = custom[channel]
		flags |= Mesh.ARRAY_CUSTOM_RGBA_FLOAT << (Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT + channel * Mesh.ARRAY_FORMAT_CUSTOM_BITS)
	var mesh := ArrayMesh.new()
	mesh.blend_shape_mode = source.blend_shape_mode
	for shape in source.get_blend_shape_count():
		mesh.add_blend_shape(source.get_blend_shape_name(shape))
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, source.surface_get_blend_shape_arrays(0), {}, flags)
	mesh.surface_set_material(0, material)
	node.mesh = mesh


static func _data_texture(values: PackedFloat32Array, width: int, channels: int) -> ImageTexture:
	var height := ceili(float(values.size()) / channels / width)
	values.resize(width * height * channels)
	var image := Image.create_from_data(width, height, false, Image.FORMAT_RGBAF if channels == 4 else Image.FORMAT_RF, values.to_byte_array())
	return ImageTexture.create_from_image(image)


static func _bake_body(root: Node3D, node: MeshInstance3D, skeleton: Skeleton3D, jiggle: Dictionary, capsules: Array, meshes: Dictionary, albedo: Texture2D) -> void:
	var arrays := node.mesh.surface_get_arrays(0)
	var positions: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var normals: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
	var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var count := positions.size()
	var binds := Character.bind_bones(node, skeleton)
	var soft_bones := {}
	for bone_name: String in jiggle:
		if not bone_name.begins_with("braid"):
			soft_bones[skeleton.find_bone(bone_name)] = true
	var softness := PackedFloat32Array()
	softness.resize(count)
	for i in count:
		softness[i] = minf(1.0, _share(bones, weights, binds, i, soft_bones) * 1.6)

	var skull := _bind_position(node, skeleton, "head")
	var sternum := (_bind_position(node, skeleton, "clavicle_l") + _bind_position(node, skeleton, "clavicle_r")) * 0.5
	var neck := []
	for side in [1.0, -1.0]:
		neck.append(_tendon(positions, normals, skull + Vector3(0.045 * side, -0.005, -0.012), sternum + Vector3(0.016 * side, 0.0, 0.03), Vector3(side, 0.0, 1.0).normalized()))

	var master := _weld(positions)
	var slot := PackedInt32Array()
	slot.resize(count)
	slot.fill(-1)
	var active := PackedInt32Array()
	for i in count:
		if master[i] == i and (softness[i] > 0.02 or neck[0][i] > 0.02 or neck[1][i] > 0.02):
			slot[i] = active.size()
			active.append(i)

	var limbs := {}
	for capsule: Dictionary in capsules:
		limbs.merge(capsule["family"])
	var links := _links(indices, master)
	var hide_bits := PackedInt32Array()
	hide_bits.resize(count)
	for bit in HIDING.size():
		var garment: PackedVector3Array = meshes[HIDING[bit]].mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
		var grid := _grid(garment, 0.025)
		var mask := {}
		for i in count:
			if master[i] == i and _near(grid, garment, 0.025, positions[i], 0.025):
				mask[i] = true
		for ring in 2:
			var eroded := {}
			for v: int in mask:
				var inside := true
				for u: int in links.get(v, {}):
					if not mask.has(u):
						inside = false
						break
				if inside:
					eroded[v] = true
			mask = eroded
		for i in count:
			if mask.has(master[i]):
				hide_bits[i] |= 1 << bit
	var cover_bits := PackedInt32Array()
	cover_bits.resize(count)
	for bit in GARMENTS.size():
		var garment: PackedVector3Array = meshes[GARMENTS[bit]].mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
		var grid := _grid(garment, 0.02)
		for v in active:
			if _near(grid, garment, 0.02, positions[v], 0.025):
				cover_bits[v] |= 1 << bit

	var custom0 := PackedFloat32Array()
	var custom1 := PackedFloat32Array()
	custom0.resize(count * 4)
	custom1.resize(count * 4)
	for i in count:
		var m := master[i]
		custom0[4 * i] = slot[m]
		custom0[4 * i + 1] = hide_bits[i]
		custom0[4 * i + 2] = cover_bits[m]
		custom0[4 * i + 3] = 255 if _share(bones, weights, binds, m, limbs) > 0.3 else 0
		custom1[4 * i] = neck[0][m]
		custom1[4 * i + 1] = neck[1][m]
		custom1[4 * i + 2] = softness[m]

	var bind := PackedFloat32Array()
	var bone_data := PackedFloat32Array()
	var weight_data := PackedFloat32Array()
	var link_data := PackedFloat32Array()
	var neighbors := PackedFloat32Array()
	for v in active:
		bind.append_array([positions[v].x, positions[v].y, positions[v].z, softness[v]])
		for k in 4:
			bone_data.append(bones[4 * v + k])
			weight_data.append(weights[4 * v + k])
		var around: Dictionary = links.get(v, {})
		link_data.append_array([neighbors.size(), 0.0, 0.0, 0.0])
		for u: int in around:
			if slot[u] >= 0:
				neighbors.append(slot[u])
		link_data[link_data.size() - 3] = neighbors.size() - link_data[link_data.size() - 4]
	root.set("sim_count", active.size())
	root.set("sim_width", SIM_WIDTH)
	root.set("sim_bind", _data_texture(bind, SIM_WIDTH, 4))
	root.set("sim_bones", _data_texture(bone_data, SIM_WIDTH, 4))
	root.set("sim_weights", _data_texture(weight_data, SIM_WIDTH, 4))
	root.set("sim_links", _data_texture(link_data, SIM_WIDTH, 4))
	root.set("sim_neighbors", _data_texture(neighbors, SIM_WIDTH, 1))
	root.set("pushers", capsules.map(func(c: Dictionary) -> Dictionary: return {"bone": c["bone"], "from": c["from"], "length": c["length"], "radius": c["radius"] * c["scale"]}))

	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/skin.gdshader")
	material.set_shader_parameter("albedo", albedo)
	material.set_shader_parameter("pusher_radius", PackedFloat32Array(capsules.map(func(c: Dictionary) -> float: return c["radius"] * c["scale"] * FLESH_SCALE)))
	material.set_shader_parameter("pusher_from", PackedFloat32Array(capsules.map(func(c: Dictionary) -> float: return c["from"])))
	_rebuild(node, [custom0, custom1], material)


static func _bake_hair(root: Node3D, node: MeshInstance3D, helmet: MeshInstance3D, albedo: Texture2D) -> void:
	var positions: PackedVector3Array = node.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var shell: PackedVector3Array = helmet.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var rim := INF
	var centre := Vector3.ZERO
	for p in shell:
		rim = minf(rim, p.y)
		centre += p / shell.size()
	centre.y = rim
	var inner := PackedFloat32Array()
	inner.resize(CROWN_SECTORS.x * CROWN_SECTORS.y)
	inner.fill(INF)
	for p in shell:
		var k := _sector(p, centre)
		inner[k] = minf(inner[k], p.distance_to(centre))
	var custom0 := PackedFloat32Array()
	custom0.resize(positions.size() * 4)
	for i in positions.size():
		var p := positions[i]
		custom0[4 * i] = 1.0 if p.y < rim + 0.012 else minf(TUCK, (inner[_sector(p, centre)] - CROWN_MARGIN) / p.distance_to(centre))
	root.set("crown_centre", centre)
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/hair.gdshader")
	material.set_shader_parameter("albedo", albedo)
	_rebuild(node, [custom0], material)


static func _sector(p: Vector3, centre: Vector3) -> int:
	var d := p - centre
	var around := int(floor((atan2(d.z, d.x) / PI + 1.0) / 2.0 * CROWN_SECTORS.x)) % CROWN_SECTORS.x
	var up := clampi(int(floor(atan2(d.y, Vector2(d.x, d.z).length()) / (PI / 2.0) * CROWN_SECTORS.y)), 0, CROWN_SECTORS.y - 1)
	return up * CROWN_SECTORS.x + around


static func _bake_eye(node: MeshInstance3D, iris: Dictionary, albedo: Texture2D) -> void:
	var positions: PackedVector3Array = node.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var custom0 := PackedFloat32Array()
	for p in positions:
		custom0.append_array([p.x, p.y, p.z, 0.0])
	var blender := func(v: Array) -> Vector3: return Vector3(v[0], v[2], -v[1])
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/eye.gdshader")
	material.set_shader_parameter("albedo", albedo)
	material.set_shader_parameter("eye_centre", blender.call(iris["centre"]))
	material.set_shader_parameter("eye_axis", blender.call(iris["axis"]).normalized())
	material.set_shader_parameter("eye_pupil", float(iris["pupil"]) + 2.5)
	node.set_meta("lids", iris["lids"])
	_rebuild(node, [custom0], material)


static func _bake_garment(node: MeshInstance3D, skeleton: Skeleton3D, capsules: Array, albedo: Texture2D) -> void:
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/garment.gdshader")
	material.set_shader_parameter("albedo", albedo)
	if capsules.is_empty():
		node.mesh.surface_set_material(0, material)
		return
	var arrays := node.mesh.surface_get_arrays(0)
	var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
	var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
	var binds := Character.bind_bones(node, skeleton)
	var custom0 := PackedFloat32Array()
	for i in arrays[Mesh.ARRAY_VERTEX].size():
		var exempt := 0
		for bit in capsules.size():
			if _share(bones, weights, binds, i, capsules[bit]["family"]) > 0.3:
				exempt |= 1 << bit
		custom0.append_array([exempt, 0.0, 0.0, 0.0])
	material.set_shader_parameter("pusher_radius", PackedFloat32Array(capsules.map(func(c: Dictionary) -> float: return c["radius"] * c["scale"] + PUSH_MARGIN)))
	material.set_shader_parameter("pusher_from", PackedFloat32Array(capsules.map(func(c: Dictionary) -> float: return c["from"])))
	material.set_shader_parameter("pushing", true)
	_rebuild(node, [custom0], material)
