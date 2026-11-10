extends SceneTree

var failures: Array[String] = []


func _init() -> void:
	var main: Node = load("res://main.tscn").instantiate()
	root.add_child(main)
	current_scene = main
	await main.warmed
	await _frames(10)
	var character: Character = main.character
	await _check_warm(main)
	await _check_flesh(character)
	await _check_springs(character)
	await _check_face(character)
	await _check_outfits(main, character)
	await _check_play(main, character)
	print("CHECK %s" % ("OK" if failures.is_empty() else "FAILED: " + ", ".join(failures)))
	quit(0 if failures.is_empty() else 1)


func _frames(count: int) -> void:
	for i in count:
		await process_frame


func _expect(ok: bool, name: String, detail: String) -> void:
	print("  %s %s (%s)" % ["ok  " if ok else "FAIL", name, detail])
	if not ok:
		failures.append(name)


func _ripple(character: Character) -> float:
	var image := character.passes[1].get_texture().get_image()
	var largest := 0.0
	for y in image.get_height():
		for x in character.sim_width:
			var c := image.get_pixel(x, y)
			largest = maxf(largest, Vector3(c.r, c.g, c.b).length())
	return largest


func _longest_frame(frames: int) -> float:
	var longest := 0.0
	var last := Time.get_ticks_usec()
	for i in frames:
		await process_frame
		var now := Time.get_ticks_usec()
		longest = maxf(longest, (now - last) / 1000.0)
		last = now
	return longest


func _check_warm(main: Main) -> void:
	var views: Array[String] = ["Back", "Face", "Hips", "Full"]
	var longest := 0.0
	for outfit: String in ["Warrior", "Underwear", "Nude"]:
		main.dress(outfit)
		main.set_camera(views.pop_front())
		longest = maxf(longest, await _longest_frame(5))
	_expect(longest < 50.0, "no shader hitch after warm-up", "longest frame %.1f ms" % longest)


func _check_flesh(character: Character) -> void:
	var calm := _ripple(character)
	var breast := character.bone_position("breast_l")
	character.poke(breast, Vector3(0.0, 0.0, -1.0), 1.6)
	await _frames(3)
	var poked := _ripple(character)
	_expect(poked > 1e-4 and poked > calm * 1.5, "flesh ripple reacts to a poke", "calm %.5f, poked %.5f" % [calm, poked])
	await _frames(240)
	var settled := _ripple(character)
	_expect(settled < poked, "flesh ripple settles", "settled %.5f" % settled)


func _swing(character: Character, bone_name: String, seconds: float, action: Callable) -> float:
	var skeleton := character.skeleton
	var bone := skeleton.find_bone(bone_name)
	var rest := skeleton.get_bone_rest(bone).basis.get_rotation_quaternion()
	var largest := [0.0]
	var watch := func() -> void: largest[0] = maxf(largest[0], skeleton.get_bone_pose_rotation(bone).angle_to(rest))
	skeleton.skeleton_updated.connect(watch)
	action.call()
	await create_timer(seconds).timeout
	skeleton.skeleton_updated.disconnect(watch)
	return largest[0]


func _check_springs(character: Character) -> void:
	var breast: float = await _swing(character, "breast_l", 0.3, func() -> void: character.springs.kick(Vector3(0.0, -1.6, 0.0)))
	_expect(breast > 0.02, "springs swing after a hop", "%.3f rad" % breast)
	var braid: float = await _swing(character, "braid_temple_l_02", 0.5, func() -> void: character.springs.kick(Vector3(1.5, 0.0, 0.0), "braid"))
	_expect(braid > 0.02, "braid chain swings", "%.3f rad" % braid)


func _check_face(character: Character) -> void:
	Lab.mood["joy"] = 1.0
	await _frames(120)
	var smile := character.body.get_blend_shape_value(character.body.find_blend_shape_by_name("Smile"))
	_expect(smile > 0.5, "joy drives the smile", "%.2f" % smile)
	Lab.mood["joy"] = 0.0
	var turned: float = await _swing(character, "lid_upper_l", 7.0, func() -> void: pass)
	_expect(turned > 0.2, "eyes blink", "%.2f rad" % turned)


func _check_outfits(main: Node, character: Character) -> void:
	main.dress("Warrior")
	await _frames(2)
	var skin: ShaderMaterial = character.body.mesh.surface_get_material(0)
	_expect(skin.get_shader_parameter("worn_hide") != 0 and character.garments["Helmet"].visible, "warrior outfit hides covered skin", str(skin.get_shader_parameter("worn_hide")))
	_expect(character.hair.mesh.surface_get_material(0).get_shader_parameter("helmet"), "helmet tucks the hair", "")
	main.dress("Nude")


func _key(code: Key, pressed: bool) -> void:
	var event := InputEventKey.new()
	event.keycode = code
	event.pressed = pressed
	Input.parse_input_event(event)


func _check_play(main: Node, character: Character) -> void:
	main.set_playing(true)
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	await _frames(5)
	var start := character.position
	_key(KEY_W, true)
	await create_timer(1.0).timeout
	var walked := character.position.distance_to(start)
	_expect(walked > 0.6 and character.clip == "Walk", "W walks", "%.2f m/s, %s" % [walked, character.clip])
	_key(KEY_SHIFT, true)
	var before := character.position
	await create_timer(1.0).timeout
	var ran := character.position.distance_to(before)
	_expect(ran > walked * 2.0 and character.clip == "Run", "Shift runs", "%.2f m/s, %s" % [ran, character.clip])
	_key(KEY_SHIFT, false)
	_key(KEY_W, false)
	_key(KEY_SPACE, true)
	await _frames(3)
	_key(KEY_SPACE, false)
	_expect(character.jumping(), "Space jumps", "")
	await _frames(120)
	_key(KEY_F, true)
	await _frames(3)
	_key(KEY_F, false)
	_expect(character.punching(), "F punches", "")
	await _frames(60)
	_key(KEY_CTRL, true)
	await _frames(20)
	_expect(character.clip == "Crouch", "Ctrl crouches", character.clip)
	_key(KEY_W, true)
	await _frames(20)
	_expect(character.clip == "Sneak", "Ctrl+W sneaks", character.clip)
	_key(KEY_W, false)
	_key(KEY_CTRL, false)
	var camera_before: Vector3 = main.camera.global_position - character.position
	_key(KEY_V, true)
	await _frames(2)
	_key(KEY_V, false)
	var camera_after: Vector3 = main.camera.global_position - character.position
	_expect(camera_before.dot(camera_after) < 0.0, "V flips the camera to the front", "")
	main.set_playing(false)
	await _frames(2)
	_expect(character.position == Vector3.ZERO, "leaving play mode resets the character", str(character.position))
