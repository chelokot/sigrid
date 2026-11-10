class_name Main
extends Node3D

signal warmed

const HORIZON := Color("d6c6a2")
const ZENITH := Color("9fa8ad")
const GROUND := Color("6b5a3a")
const SUN := Vector3(-0.45, 0.32, 0.83)
const KEY := {"color": Color("ffe0c0"), "energy": 1.7, "from": Vector3(-2.4, 3.0, 2.8)}
const RIMS := [[Vector3(2.2, 2.2, -2.0), 0.83], [Vector3(-2.3, 1.9, -2.2), 0.51]]
const FILL := {"color": Color("ffc9a0"), "energy": 0.15, "from": Vector3(1.8, 0.7, 2.6)}
const COMPATIBILITY_FOG := 0.012
const WARM_VIEWS := [[Vector3(0.0, 45.0, 0.1), Vector3.ZERO, 120.0], [Vector3(0.0, 1.5, 4.0), Vector3(0.0, 1.0, 0.0), 60.0],
	[Vector3(-1.2, 1.5, 2.2), Vector3(2.5, 1.2, -2.3), 60.0], [Vector3(0.0, 1.5, -4.0), Vector3(0.0, 1.0, 0.0), 60.0]]
const CAMERAS := {
	"Full": ["pelvis", Vector3(0, -0.05, 0), Vector3(1.9, 0.45, 3.6), 35.0], "Front": ["pelvis", Vector3(0, 0.05, 0), Vector3(0, 0.15, 3.4), 35.0],
	"Back": ["pelvis", Vector3(0, 0.05, 0), Vector3(0, 0.15, -3.4), 35.0], "Side": ["pelvis", Vector3(0, 0.05, 0), Vector3(3.4, 0.15, 0.2), 35.0],
	"Chest": ["spine_03", Vector3(0, 0, 0.05), Vector3(0.55, 0.1, 1.2), 35.0], "Hips": ["pelvis", Vector3(0, -0.1, -0.05), Vector3(-0.9, 0.1, -1.3), 35.0],
	"Profile": ["spine_03", Vector3(0, -0.05, 0.06), Vector3(1.05, 0.1, 0.24), 35.0], "Face": ["head", Vector3(0, 0.05, 0.06), Vector3(0.3, 0.03, 0.8), 26.0],
}

var character: Character
var world: World
var camera: Orbit
var environment: Environment
var ui: LabUI
var player: Player
var playing := false
var following := false
var anchor := Vector3.ZERO
var pressed_at := Vector2.INF
var options := {}
var shot_frames := 90
var warm := false
var bench := {}


func _ready() -> void:
	for argument in OS.get_cmdline_user_args():
		options[argument.get_slice("=", 0).trim_prefix("--")] = argument.get_slice("=", 1)
	if options.has("bench"):
		bench = {"frame": 0, "cpu": 0.0, "start": 0}
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
		RenderingServer.viewport_set_measure_render_time(get_viewport().get_viewport_rid(), true)
	_build_environment()
	_build_lights()
	camera = Orbit.new()
	camera.near = 0.02
	camera.far = 120.0
	add_child(camera)
	camera.make_current()
	world = load("res://baked/world.scn").instantiate()
	add_child(world)
	character = load("res://baked/sigrid.scn").instantiate()
	add_child(character)
	player = Player.new(character, world, camera)
	ui = LabUI.new()
	add_child(ui)
	ui.build(self, character.clips, Character.GARMENTS.filter(func(g: String) -> bool: return character.garments.has(g)))
	ui.play_requested.connect(func() -> void: set_playing(true))
	ui.resume_requested.connect(capture)
	ui.leave_requested.connect(func() -> void: set_playing(false))
	play_clip("Idle")
	ui.visible = not options.has("shot")
	set_process_unhandled_input(false)
	await _warm_up()
	set_process_unhandled_input(not options.has("shot"))
	if options.has("outfit"):
		dress(options["outfit"])
	if options.has("preset"):
		set_camera(options["preset"])
	if options.has("look"):
		var numbers: PackedFloat64Array = options["look"].split_floats(",")
		camera.look(Vector3(numbers[0], numbers[1], numbers[2]), Vector3(numbers[3], numbers[4], numbers[5]), numbers[6])


func _build_environment() -> void:
	var sky_material := ShaderMaterial.new()
	sky_material.shader = load("res://shaders/sky.gdshader")
	sky_material.set_shader_parameter("horizon", HORIZON)
	sky_material.set_shader_parameter("zenith", ZENITH)
	sky_material.set_shader_parameter("ground", GROUND)
	sky_material.set_shader_parameter("sun", SUN.normalized())
	var sky := Sky.new()
	sky.sky_material = sky_material
	sky.radiance_size = Sky.RADIANCE_SIZE_128
	environment = Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_energy = 0.45
	environment.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	environment.tonemap_mode = Environment.TONE_MAPPER_AGX
	environment.tonemap_exposure = 1.35
	environment.adjustment_enabled = true
	environment.adjustment_contrast = 1.1
	environment.adjustment_saturation = 1.0
	environment.fog_enabled = true
	environment.fog_mode = Environment.FOG_MODE_DEPTH
	environment.fog_light_color = HORIZON
	environment.fog_density = 1.0
	environment.fog_depth_begin = 10.0
	environment.fog_depth_end = 70.0
	environment.fog_sky_affect = 0.0
	if RenderingServer.get_current_rendering_method() == "gl_compatibility":
		environment.fog_mode = Environment.FOG_MODE_EXPONENTIAL
		environment.fog_density = COMPATIBILITY_FOG
		environment.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	environment.ssao_enabled = true
	environment.ssao_radius = 0.4
	environment.ssao_intensity = 1.6
	var world := WorldEnvironment.new()
	world.environment = environment
	add_child(world)


func _build_lights() -> void:
	var key := DirectionalLight3D.new()
	key.light_color = KEY["color"]
	key.light_energy = KEY["energy"]
	key.shadow_enabled = true
	key.shadow_bias = 0.03
	key.shadow_normal_bias = 1.0
	key.shadow_blur = 1.5
	key.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	key.directional_shadow_max_distance = 24.0
	add_child(key)
	key.look_at_from_position(KEY["from"], Vector3.ZERO)
	for rim: Array in RIMS:
		var light := DirectionalLight3D.new()
		light.light_color = Color("9fc0ff")
		light.light_energy = rim[1]
		add_child(light)
		light.look_at_from_position(rim[0], Vector3.ZERO)
	var fill := DirectionalLight3D.new()
	fill.light_color = FILL["color"]
	fill.light_energy = FILL["energy"]
	add_child(fill)
	fill.look_at_from_position(FILL["from"], Vector3.ZERO)


func _warm_up() -> void:
	ui.set_loading(true)
	for garment: String in character.garments:
		character.wear(garment, true)
	for view: Array in WARM_VIEWS:
		camera.look(view[0], view[1], view[2])
		await get_tree().process_frame
	await get_tree().process_frame
	dress("Nude")
	set_camera("Full")
	ui.set_loading(false)
	warm = true
	warmed.emit()


func set_camera(preset: String) -> void:
	var spec: Array = CAMERAS[preset]
	var target: Vector3 = character.bone_position(spec[0]) + spec[1]
	camera.look(target + spec[2], target, spec[3])


func play_clip(clip: String) -> void:
	character.play(clip)
	ui.mark_clip(clip)


func dress(outfit: String) -> void:
	character.dress(outfit)
	for garment: String in character.garments:
		ui.mark_garment(garment, character.worn[garment])


func wear(garment: String, on: bool) -> void:
	character.wear(garment, on)


func shake() -> void:
	for pulse in 4:
		character.springs.kick(character.global_basis * Vector3(1.1 * (1.0 if pulse % 2 == 0 else -1.0), 0.0, 0.0))
		await get_tree().create_timer(0.14).timeout


func set_follow(on: bool) -> void:
	following = on
	anchor = character.bone_position("spine_02")


func set_depth_of_field(on: bool) -> void:
	if not on:
		camera.attributes = null
		return
	var attributes := CameraAttributesPractical.new()
	attributes.dof_blur_far_enabled = true
	attributes.dof_blur_near_enabled = true
	attributes.dof_blur_amount = 0.08
	camera.attributes = attributes


func set_playing(on: bool) -> void:
	playing = on
	ui.set_playing(on)
	if on:
		player.enter()
		capture()
		return
	player.exit()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if OS.has_feature("web"):
		JavaScriptBridge.eval("navigator.keyboard && navigator.keyboard.unlock(); document.fullscreenElement && document.exitFullscreen();")
	play_clip("Idle")
	character.reset()
	set_camera("Full")


func capture() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	ui.set_paused(false)
	if OS.has_feature("web"):
		JavaScriptBridge.eval("document.fullscreenElement || document.documentElement.requestFullscreen().then(() => navigator.keyboard && navigator.keyboard.lock()).catch(() => {});")


func _poke(screen: Vector2) -> void:
	var origin := camera.project_ray_origin(screen)
	var direction := camera.project_ray_normal(screen)
	var best := INF
	for collider: Dictionary in character.colliders:
		var pose := character.skeleton.global_transform * character.skeleton.get_bone_global_pose(character.skeleton.find_bone(collider["bone"]))
		var head := pose.origin
		var axis := pose.basis * Vector3(0.0, collider["length"], 0.0)
		var closest := Geometry3D.get_closest_points_between_segments(origin, origin + direction * 50.0, head, head + axis)
		var centre: Vector3 = closest[1]
		var along := (centre - origin).dot(direction)
		var miss := (origin + direction * along).distance_to(centre)
		var radius: float = collider["radius"]
		if miss < radius and along > 0.0:
			var hit := along - sqrt(radius * radius - miss * miss)
			best = minf(best, hit)
	if best < INF:
		character.poke(origin + direction * best, direction, 1.6)


func _unhandled_input(event: InputEvent) -> void:
	if playing:
		if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
			player.handle(event)
		elif event is InputEventMouseButton and event.pressed:
			capture()
		return
	if camera.handle(event):
		return
	if event is InputEventMouseButton and (event as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT:
		var button := event as InputEventMouseButton
		if button.pressed:
			pressed_at = button.position
		elif button.position.distance_to(pressed_at) < 4.0:
			_poke(button.position)


func _measure() -> void:
	const WARMUP := 120
	const SAMPLES := 600
	bench["frame"] += 1
	if bench["frame"] == WARMUP:
		bench["start"] = Time.get_ticks_usec()
	elif bench["frame"] > WARMUP:
		var viewport := get_viewport().get_viewport_rid()
		bench["cpu"] += RenderingServer.viewport_get_measured_render_time_cpu(viewport) + RenderingServer.get_frame_setup_time_cpu()
	if bench["frame"] == WARMUP + SAMPLES:
		var wall: float = (Time.get_ticks_usec() - bench["start"]) / 1000.0 / SAMPLES
		print("BENCH %s frame %.2f ms (%.0f fps), render cpu %.2f ms" % [get_viewport().get_visible_rect().size, wall, 1000.0 / wall, bench["cpu"] / SAMPLES])
		get_tree().quit()


func _process(delta: float) -> void:
	if not bench.is_empty():
		_measure()
	if playing:
		player.update(delta)
		ui.set_paused(Input.mouse_mode != Input.MOUSE_MODE_CAPTURED)
	else:
		if following:
			var now := character.bone_position("spine_02")
			camera.shift(now - anchor)
			anchor = now
		camera.update(delta)
		if camera.attributes:
			var focus := camera.global_position.distance_to(camera.target)
			var attributes := camera.attributes as CameraAttributesPractical
			attributes.dof_blur_far_distance = focus * 1.35
			attributes.dof_blur_far_transition = focus
			attributes.dof_blur_near_distance = focus * 0.6
			attributes.dof_blur_near_transition = focus * 0.4
	if options.has("shot") and warm:
		shot_frames -= 1
		if shot_frames == 0:
			get_viewport().get_texture().get_image().save_png(options["shot"])
			get_tree().quit()
