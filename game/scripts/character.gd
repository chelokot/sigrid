class_name Character
extends Node3D

const GARMENTS: Array[String] = ["Breastband", "Panties", "Top", "Bottom", "Belt", "Skirt", "Mantle", "Boots", "Bracers", "Helmet", "Axe"]
const HIDING: Array[String] = ["Breastband", "Panties", "Top", "Bottom", "Belt", "Boots", "Bracers"]
const CONTACT: Array[String] = ["Belt", "Skirt", "Mantle"]
const OUTFITS := {"Nude": [], "Underwear": ["Breastband", "Panties"], "Bikini": ["Top", "Bottom"],
	"Dressed": ["Top", "Bottom", "Belt", "Skirt", "Mantle", "Boots", "Bracers", "Axe"],
	"Warrior": ["Top", "Bottom", "Belt", "Skirt", "Mantle", "Boots", "Bracers", "Axe", "Helmet"]}
const LAB_FADE := 0.35
const FLESH_DAMPING := 0.22
const TENDON := {"rest": 0.25, "turn": 0.8, "flex": 0.5}
const JUMP := {"skip": 0.22, "fade_in": 0.12, "fade_out": 0.4}
const PUNCH := {"fade_in": 0.06, "release": 0.42, "fade_out": 0.25}

@export var jiggle: Dictionary
@export var colliders: Array
@export var travel: Dictionary
@export var clips: PackedStringArray
@export var pushers: Array
@export var crown_centre: Vector3
@export var sim_count: int
@export var sim_width: int
@export var sim_bind: Texture2D
@export var sim_bones: Texture2D
@export var sim_weights: Texture2D
@export var sim_links: Texture2D
@export var sim_neighbors: Texture2D

var skeleton: Skeleton3D
var body: MeshInstance3D
var hair: MeshInstance3D
var eyes: Array[MeshInstance3D] = []
var garments := {}
var worn := {}
var tree: AnimationTree
var springs: Springs
var face: Face
var clip := ""
var body_binds := PackedInt32Array()
var hair_head_bind: Transform3D
var head_bone: int
var chest_bone: int
var pusher_bones := PackedInt32Array()
var pusher_lengths := PackedFloat32Array()
var skin_image: Image
var skin_texture: ImageTexture
var skin_history := PackedFloat32Array()
var frame_times := Vector2(1.0 / 60.0, 1.0 / 60.0)
var passes: Array[SubViewport] = []
var steps: Array[ShaderMaterial] = []
var reset_pending := 2
var poke_pending := Vector4.ZERO
var poke_direction := Vector3.ZERO


func _ready() -> void:
	skeleton = find_children("*", "Skeleton3D")[0]
	for node: MeshInstance3D in find_children("*", "MeshInstance3D", true, false):
		var mesh_name := String(node.name)
		if mesh_name == "Body":
			body = node
		elif mesh_name == "Hair":
			hair = node
		elif mesh_name.begins_with("Eye"):
			eyes.append(node)
		elif GARMENTS.has(mesh_name):
			garments[mesh_name] = node
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	head_bone = skeleton.find_bone("head")
	chest_bone = skeleton.find_bone("spine_03")
	body_binds = bind_bones(body, skeleton)
	var hair_binds := bind_bones(hair, skeleton)
	hair_head_bind = hair.skin.get_bind_pose(hair_binds.find(head_bone))
	for pusher: Dictionary in pushers:
		pusher_bones.append(skeleton.find_bone(pusher["bone"]))
		pusher_lengths.append(pusher["length"])
	_build_tree()
	face = Face.new()
	skeleton.add_child(face)
	face.setup([body, hair], eyes, _animated_shapes())
	springs = Springs.new()
	skeleton.add_child(springs)
	springs.setup(jiggle, colliders)
	_build_flesh()
	skeleton.skeleton_updated.connect(_on_pose)
	dress("Nude")
	play("Idle")


static func bind_bones(mesh: MeshInstance3D, skeleton: Skeleton3D) -> PackedInt32Array:
	var skin := mesh.skin
	var bones := PackedInt32Array()
	for bind in skin.get_bind_count():
		var bone := skin.get_bind_bone(bind)
		bones.append(bone if bone >= 0 else skeleton.find_bone(skin.get_bind_name(bind)))
	return bones


func _animated_shapes() -> Dictionary:
	var player: AnimationPlayer = find_children("*", "AnimationPlayer")[0]
	var shapes := {}
	for animation_name in player.get_animation_list():
		var animation := player.get_animation(animation_name)
		for track in animation.get_track_count():
			if animation.track_get_type(track) == Animation.TYPE_BLEND_SHAPE:
				shapes[String(animation.track_get_path(track).get_concatenated_subnames())] = true
	return shapes


func _build_tree() -> void:
	var player: AnimationPlayer = find_children("*", "AnimationPlayer")[0]
	var blend := AnimationNodeBlendTree.new()
	var transition := AnimationNodeTransition.new()
	transition.xfade_time = LAB_FADE
	blend.add_node("clips", transition)
	for animation_name in clips:
		transition.add_input(animation_name)
		var node := AnimationNodeAnimation.new()
		node.animation = animation_name
		blend.add_node("clip_" + animation_name, node)
		blend.connect_node("clips", transition.get_input_count() - 1, "clip_" + animation_name)
	var jump := AnimationNodeAnimation.new()
	jump.animation = "Jump"
	jump.use_custom_timeline = true
	jump.start_offset = JUMP["skip"]
	jump.timeline_length = player.get_animation("Jump").length - JUMP["skip"]
	jump.stretch_time_scale = false
	jump.loop_mode = Animation.LOOP_NONE
	blend.add_node("jump", jump)
	var leap := AnimationNodeOneShot.new()
	leap.fadein_time = JUMP["fade_in"]
	leap.fadeout_time = JUMP["fade_out"]
	blend.add_node("leap", leap)
	var punch := AnimationNodeAnimation.new()
	punch.animation = "Punch"
	punch.use_custom_timeline = true
	punch.timeline_length = PUNCH["release"] + PUNCH["fade_out"]
	punch.stretch_time_scale = false
	punch.loop_mode = Animation.LOOP_NONE
	blend.add_node("punch", punch)
	var strike := AnimationNodeOneShot.new()
	strike.fadein_time = PUNCH["fade_in"]
	strike.fadeout_time = PUNCH["fade_out"]
	strike.filter_enabled = true
	var upper := {}
	for bone in skeleton.get_bone_count():
		var walk := bone
		while walk >= 0:
			if skeleton.get_bone_name(walk) == "spine_01":
				upper[skeleton.get_bone_name(bone)] = true
				break
			walk = skeleton.get_bone_parent(walk)
	var punch_clip := player.get_animation("Punch")
	for track in punch_clip.get_track_count():
		var path := punch_clip.track_get_path(track)
		if upper.has(String(path.get_concatenated_subnames())):
			strike.set_filter_path(path, true)
	blend.add_node("strike", strike)
	var speed := AnimationNodeTimeScale.new()
	blend.add_node("speed", speed)
	blend.connect_node("leap", 0, "clips")
	blend.connect_node("leap", 1, "jump")
	blend.connect_node("strike", 0, "leap")
	blend.connect_node("strike", 1, "punch")
	blend.connect_node("speed", 0, "strike")
	blend.connect_node("output", 0, "speed")
	tree = AnimationTree.new()
	tree.tree_root = blend
	player.add_sibling(tree)
	tree.root_node = tree.get_path_to(player.get_node(player.root_node))
	tree.anim_player = tree.get_path_to(player)
	tree.active = true


func _build_flesh() -> void:
	skin_image = Image.create_empty(9, body_binds.size(), false, Image.FORMAT_RGBAF)
	skin_texture = ImageTexture.create_from_image(skin_image)
	skin_history.resize(body_binds.size() * 36)
	var height := ceili(float(sim_count) / sim_width)
	var size := Vector2i(sim_width * 2, height)
	for index in 2:
		var viewport := SubViewport.new()
		viewport.size = size
		viewport.use_hdr_2d = true
		viewport.disable_3d = true
		viewport.transparent_bg = false
		viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		viewport.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
		var rect := ColorRect.new()
		rect.size = Vector2(size)
		var material := ShaderMaterial.new()
		material.shader = load("res://shaders/flesh_step.gdshader")
		for key: String in ["bind", "bones", "weights", "links", "neighbors"]:
			material.set_shader_parameter(key, get("sim_" + key))
		material.set_shader_parameter("skin", skin_texture)
		material.set_shader_parameter("width", sim_width)
		material.set_shader_parameter("count", sim_count)
		material.set_shader_parameter("size", Vector2(size))
		rect.material = material
		viewport.add_child(rect)
		add_child(viewport)
		passes.append(viewport)
		steps.append(material)
	steps[0].set_shader_parameter("state", passes[1].get_texture())
	steps[1].set_shader_parameter("state", passes[0].get_texture())
	var skin_material: ShaderMaterial = body.mesh.surface_get_material(0)
	skin_material.set_shader_parameter("flesh_state", passes[1].get_texture())
	skin_material.set_shader_parameter("flesh_size", Vector2(size))
	skin_material.set_shader_parameter("flesh_width", sim_width)


func _on_pose() -> void:
	var delta := get_process_delta_time()
	frame_times = Vector2(maxf(delta, 1e-4), frame_times.x)
	var fresh := PackedFloat32Array()
	fresh.resize(body_binds.size() * 12)
	for bind in body_binds.size():
		var matrix := skeleton.get_bone_global_pose(body_binds[bind]) * body.skin.get_bind_pose(bind)
		var b := matrix.basis
		var o := matrix.origin
		var row := [b.x.x, b.y.x, b.z.x, o.x, b.x.y, b.y.y, b.z.y, o.y, b.x.z, b.y.z, b.z.z, o.z]
		for k in 12:
			fresh[bind * 12 + k] = row[k]
	var width := 36
	for bind in body_binds.size():
		var base := bind * width
		for k in 12:
			var previous := skin_history[base + 12 + k] if reset_pending == 0 else fresh[bind * 12 + k]
			var current := skin_history[base + k] if reset_pending == 0 else fresh[bind * 12 + k]
			skin_history[base + 24 + k] = previous
			skin_history[base + 12 + k] = current
			skin_history[base + k] = fresh[bind * 12 + k]
	skin_image.set_data(9, body_binds.size(), false, Image.FORMAT_RGBAF, skin_history.to_byte_array())
	skin_texture.update(skin_image)
	for material in steps:
		material.set_shader_parameter("step_time", minf(delta, 1.0 / 30.0) / 2.0)
		material.set_shader_parameter("frequency", Lab.flesh_frequency / Lab.softness)
		material.set_shader_parameter("damping", FLESH_DAMPING / Lab.bounce)
		material.set_shader_parameter("coupling", Lab.flesh_coupling)
		material.set_shader_parameter("frame_time", frame_times.x)
		material.set_shader_parameter("previous_time", frame_times.y)
		material.set_shader_parameter("reset", reset_pending > 0)
	steps[0].set_shader_parameter("poke", Vector4.ZERO)
	if poke_pending.w > 0.0:
		steps[0].set_shader_parameter("poke", poke_pending)
		steps[0].set_shader_parameter("poke_direction", poke_direction)
		poke_pending = Vector4.ZERO
	reset_pending = maxi(reset_pending - 1, 0)

	var heads := PackedVector3Array()
	var axes := PackedVector3Array()
	for index in pusher_bones.size():
		var pose := skeleton.get_bone_global_pose(pusher_bones[index])
		heads.append(pose.origin)
		axes.append(pose.basis * Vector3(0.0, pusher_lengths[index], 0.0))
	var relative := skeleton.get_bone_global_pose(chest_bone).basis.get_rotation_quaternion().inverse() * skeleton.get_bone_global_pose(head_bone).basis.get_rotation_quaternion()
	var forward := relative * Vector3.BACK
	var yaw := atan2(forward.x, forward.z)
	var flex := maxf(0.0, -asin(clampf(forward.y, -1.0, 1.0)))
	var effort: float = TENDON["rest"] + 0.5 * minf(1.0, flex / TENDON["flex"])
	var skin_material: ShaderMaterial = body.mesh.surface_get_material(0)
	skin_material.set_shader_parameter("pusher_head", heads)
	skin_material.set_shader_parameter("pusher_axis", axes)
	skin_material.set_shader_parameter("tension", Vector2(effort + minf(1.0, maxf(0.0, -yaw) / TENDON["turn"]), effort + minf(1.0, maxf(0.0, yaw) / TENDON["turn"])))
	skin_material.set_shader_parameter("flesh_amount", Lab.flesh * Lab.strength)
	skin_material.set_shader_parameter("scatter", Lab.scatter)
	for garment: String in CONTACT:
		var material: ShaderMaterial = garments[garment].mesh.surface_get_material(0)
		material.set_shader_parameter("pusher_head", heads)
		material.set_shader_parameter("pusher_axis", axes)
	hair.mesh.surface_get_material(0).set_shader_parameter("crown", (skeleton.get_bone_global_pose(head_bone) * hair_head_bind) * crown_centre)


func play(clip_name: String, fade := LAB_FADE) -> void:
	if clip == clip_name:
		return
	clip = clip_name
	(tree.tree_root as AnimationNodeBlendTree).get_node("clips").xfade_time = fade
	tree.set("parameters/clips/transition_request", clip_name)


func jump() -> void:
	tree.set("parameters/leap/request", AnimationNodeOneShot.ONE_SHOT_REQUEST_FIRE)


func jumping() -> bool:
	return tree.get("parameters/leap/active")


func punch() -> void:
	tree.set("parameters/strike/request", AnimationNodeOneShot.ONE_SHOT_REQUEST_FIRE)


func punching() -> bool:
	return tree.get("parameters/strike/active")


func set_speed(scale: float) -> void:
	tree.set("parameters/speed/scale", scale)


func wear(garment: String, on: bool) -> void:
	worn[garment] = on
	garments[garment].visible = on
	var hide := 0
	var cover := 0
	for bit in GARMENTS.size():
		if worn.get(GARMENTS[bit], false):
			cover |= 1 << bit
	for bit in HIDING.size():
		if worn.get(HIDING[bit], false):
			hide |= 1 << bit
	var skin_material: ShaderMaterial = body.mesh.surface_get_material(0)
	skin_material.set_shader_parameter("worn_hide", hide)
	skin_material.set_shader_parameter("worn_cover", cover)
	hair.mesh.surface_get_material(0).set_shader_parameter("helmet", worn.get("Helmet", false))


func dress(outfit: String) -> void:
	for garment in GARMENTS:
		wear(garment, OUTFITS[outfit].has(garment))


func reset() -> void:
	springs.reset()
	reset_pending = 2


func poke(point: Vector3, direction: Vector3, strength: float) -> void:
	springs.poke(point, direction * 3.2)
	var local := body.global_transform.affine_inverse()
	var inside := local * point
	poke_pending = Vector4(inside.x, inside.y, inside.z, strength)
	poke_direction = local.basis * direction


func bone_position(bone_name: String) -> Vector3:
	return skeleton.global_transform * skeleton.get_bone_global_pose(skeleton.find_bone(bone_name)).origin


func set_faceted(on: bool) -> void:
	for node: MeshInstance3D in [body, hair] + garments.values():
		node.mesh.surface_get_material(0).set_shader_parameter("faceted", on)
