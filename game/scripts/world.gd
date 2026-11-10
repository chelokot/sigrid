class_name World
extends Node3D

const MIRROR_TEXELS := 1024

@export var colliders: Array
@export var bounds: float
@export var mirror: Dictionary
@export var grass_mesh: Mesh
@export var grass_buffer: PackedFloat32Array
@export var grass_tints: Texture2D

var flame: Node3D
var fire_light: OmniLight3D
var clouds: MeshInstance3D
var reflection: SubViewport
var reflector: Camera3D
var glass: MeshInstance3D
var glass_basis: Basis
var time := 0.0


func _ready() -> void:
	flame = $Flame
	fire_light = $FireLight
	clouds = $Clouds
	_build_grass()
	_build_mirror()


func height(x: float, z: float) -> float:
	return Terrain.height(x, z)


func _build_grass() -> void:
	var multimesh := MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.mesh = grass_mesh
	multimesh.instance_count = grass_buffer.size() / 12
	multimesh.buffer = grass_buffer
	var node := MultiMeshInstance3D.new()
	node.name = "Grass"
	node.multimesh = multimesh
	node.material_override = grass_mesh.surface_get_material(0).duplicate()
	node.material_override.set_shader_parameter("tints", grass_tints)
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(node)


func _build_mirror() -> void:
	var width: float = mirror["width"]
	var tall: float = mirror["height"]
	var yaw := atan2(-mirror["x"], -mirror["z"])
	reflection = SubViewport.new()
	reflection.size = Vector2i(MIRROR_TEXELS, roundi(MIRROR_TEXELS * tall / width))
	reflection.msaa_3d = Viewport.MSAA_2X
	reflection.render_target_update_mode = SubViewport.UPDATE_WHEN_VISIBLE
	reflector = Camera3D.new()
	reflector.projection = Camera3D.PROJECTION_FRUSTUM
	reflector.keep_aspect = Camera3D.KEEP_HEIGHT
	reflector.cull_mask = 1
	reflection.add_child(reflector)
	add_child(reflection)
	glass = MeshInstance3D.new()
	var quad := QuadMesh.new()
	quad.size = Vector2(width, tall)
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/mirror.gdshader")
	material.set_shader_parameter("reflection", reflection.get_texture())
	quad.material = material
	glass.mesh = quad
	glass.layers = 2
	glass.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	glass_basis = Basis(Vector3.UP, yaw)
	glass.transform = Transform3D(glass_basis, Vector3(mirror["x"], tall / 2.0 + 0.38, mirror["z"]) + glass_basis.z * 0.001)
	add_child(glass)
	var notifier := VisibleOnScreenNotifier3D.new()
	notifier.aabb = AABB(Vector3(-width / 2.0, -tall / 2.0, -0.05), Vector3(width, tall, 0.1))
	glass.add_child(notifier)
	notifier.screen_entered.connect(func() -> void: reflection.render_target_update_mode = SubViewport.UPDATE_ALWAYS)
	notifier.screen_exited.connect(func() -> void: reflection.render_target_update_mode = SubViewport.UPDATE_DISABLED)


func _reflect(viewer: Camera3D) -> void:
	var normal := glass_basis.z
	var centre := glass.global_position
	var eye := viewer.global_position
	var distance := (eye - centre).dot(normal)
	var mirrored := eye - normal * 2.0 * distance
	var facing := glass_basis.rotated(Vector3.UP, PI)
	reflector.global_transform = Transform3D(facing, mirrored)
	var local := facing.inverse() * (centre - mirrored)
	reflector.set_frustum(mirror["height"], Vector2(local.x, local.y), maxf(absf(distance), 0.01), 60.0)
	reflector.environment = viewer.environment


func _process(delta: float) -> void:
	time += delta
	var flicker := 0.8 + 0.12 * sin(time * 13.0) + 0.08 * sin(time * 29.0 + 1.3)
	flame.scale = Vector3(1.0, flicker, 1.0)
	flame.rotation.y = time * 0.7
	fire_light.light_energy = 2.0 * flicker
	clouds.rotation.y = time * 0.004
	var viewer := get_viewport().get_camera_3d()
	if viewer:
		_reflect(viewer)
