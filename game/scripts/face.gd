class_name Face
extends SkeletonModifier3D

const GAZE := {"yaw": 30.0, "pitch": 18.0, "camera": 65.0, "speed": 22.0, "saccade": Vector2(0.35, 2.4), "wander": Vector2(7.0, 4.0), "blink": Vector2(2.2, 5.5), "close": 0.06, "open": 0.15}
const TWITCHES: Array[String] = ["BrowUpL", "BrowUpR", "Smile", "Press", "BrowDown", "Squint"]

var meshes: Array[MeshInstance3D] = []
var eyes: Array[MeshInstance3D] = []
var animated := {}
var head: int
var chest: int
var clavicles: Array[int] = []
var eye_bones: Array[int] = []
var lids: Array[Dictionary] = []
var mood := {"joy": 0.0, "anger": 0.0, "sadness": 0.0, "surprise": 0.0, "doubt": 0.0}
var time := 0.0
var blink_at := 1.2
var blink_start := -1.0
var saccade_at := 0.0
var averted := 0.0
var twitch := {"at": 3.0, "start": -1.0, "target": "Smile", "amount": 0.0}
var breath := 0.0
var wander := Vector2.ZERO
var direction := Vector3(0.0, 0.0, 1.0)


static func wave(t: float, seed: float) -> float:
	return 0.6 * sin(t + seed) + 0.4 * sin(2.31 * t + 1.7 * seed)


func setup(face_meshes: Array[MeshInstance3D], eye_meshes: Array[MeshInstance3D], animated_shapes: Dictionary) -> void:
	var skeleton := get_skeleton()
	meshes = face_meshes
	eyes = eye_meshes
	animated = animated_shapes
	head = skeleton.find_bone("head")
	chest = skeleton.find_bone("spine_03")
	clavicles.assign([skeleton.find_bone("clavicle_l"), skeleton.find_bone("clavicle_r")])
	eye_bones.assign([skeleton.find_bone("eye_l"), skeleton.find_bone("eye_r")])
	for eye in eyes:
		var side := "l" if String(eye.name).ends_with("L") else "r"
		var upper := skeleton.find_bone("lid_upper_" + side)
		var lower := skeleton.find_bone("lid_lower_" + side)
		lids.append({"upper": upper, "lower": lower, "rest": [skeleton.get_bone_rest(upper).basis.get_rotation_quaternion(), skeleton.get_bone_rest(lower).basis.get_rotation_quaternion()], "angles": eye.get_meta("lids")})


func world(bone: int) -> Transform3D:
	return get_skeleton().global_transform * get_skeleton().get_bone_global_pose(bone)


func turn(bone: int, axis: Vector3, angle: float) -> void:
	var skeleton := get_skeleton()
	var parent := world(skeleton.get_bone_parent(bone)).basis.get_rotation_quaternion()
	skeleton.set_bone_pose_rotation(bone, (parent.inverse() * Quaternion(axis, angle) * parent) * skeleton.get_bone_pose_rotation(bone))


func weight(shape: String) -> float:
	return meshes[0].get_blend_shape_value(meshes[0].find_blend_shape_by_name(shape))


func add(values: Dictionary) -> void:
	for mesh in meshes:
		for shape: String in values:
			var index := mesh.find_blend_shape_by_name(shape)
			var base := mesh.get_blend_shape_value(index) if animated.has(shape) else 0.0
			mesh.set_blend_shape_value(index, clampf(base + values[shape], 0.0, 1.0))


func breathe(dt: float) -> float:
	var m := mood
	var rate: float = 0.22 + 0.32 * m["anger"] + 0.15 * m["surprise"] - 0.05 * m["sadness"]
	breath += dt * rate * TAU
	var sigh: float = m["sadness"] * pow(maxf(0.0, sin(time * 0.35)), 8.0)
	var depth := deg_to_rad(2.4 * m["anger"] + 1.2 * m["surprise"] + 0.8 * m["sadness"] + 5.0 * sigh)
	var inhale := sin(breath)
	var lateral := (world(clavicles[0]).origin - world(clavicles[1]).origin).normalized()
	turn(chest, lateral, -depth * inhale)
	return maxf(0.0, inhale) * (0.3 + 0.7 * minf(1.0, depth / 0.04))


func _process_modification_with_delta(dt: float) -> void:
	var skeleton := get_skeleton()
	time += dt
	for name: String in Lab.MOODS:
		mood[name] += (Lab.mood[name] - mood[name]) * (1.0 - exp(-2.5 * dt))
	var m := mood
	var inhale := breathe(dt)
	var head_rotation := world(head).basis.get_rotation_quaternion()
	var eyes_at := (world(eye_bones[0]).origin + world(eye_bones[1]).origin) * 0.5
	var to_camera := (head_rotation.inverse() * (get_viewport().get_camera_3d().global_position - eyes_at)).normalized()
	var facing := Lab.eye_contact and rad_to_deg(acos(clampf(to_camera.z, -1.0, 1.0))) < GAZE["camera"]
	var nerves: float = 1.0 + 1.5 * m["anger"] + 1.2 * m["doubt"] + 0.6 * m["surprise"]
	if time > saccade_at:
		saccade_at = time + randf_range(GAZE["saccade"].x, GAZE["saccade"].y) / nerves
		wander = Vector2(randf_range(-1.0, 1.0) * GAZE["wander"].x, randf_range(-1.0, 1.0) * GAZE["wander"].y) * sqrt(nerves)
		if randf() < 0.35 * m["doubt"] + 0.15 * m["sadness"]:
			averted = time + randf_range(0.7, 1.8)
	var away := time < averted
	var aim := to_camera if facing and not away else Vector3(0.35 * (signf(wander.x) if wander.x != 0.0 else 1.0) if away else 0.0, -0.08 - 0.2 * m["sadness"] - (0.15 if away else 0.0), 1.0).normalized()
	var jitter := 0.35 if facing and not away else 1.0
	var yaw := clampf(rad_to_deg(atan2(aim.x, aim.z)) + wander.x * jitter, -GAZE["yaw"], GAZE["yaw"])
	var pitch := clampf(rad_to_deg(asin(clampf(aim.y, -1.0, 1.0))) + wander.y * jitter, -GAZE["pitch"], GAZE["pitch"])
	var target := Vector3(sin(deg_to_rad(yaw)) * cos(deg_to_rad(pitch)), sin(deg_to_rad(pitch)), cos(deg_to_rad(yaw)) * cos(deg_to_rad(pitch)))
	direction = direction.lerp(target, 1.0 - exp(-GAZE["speed"] * dt)).normalized()
	var looking := head_rotation * direction
	for bone in eye_bones:
		var parent := world(skeleton.get_bone_parent(bone)).basis.get_rotation_quaternion()
		skeleton.set_bone_pose_rotation(bone, Quaternion.IDENTITY)
		var rest := world(bone).basis.get_rotation_quaternion()
		var turned := Quaternion(rest * Vector3.UP, looking) * rest
		skeleton.set_bone_pose_rotation(bone, parent.inverse() * turned)
	var pace: float = 1.0 + 0.5 * m["sadness"]
	if time > blink_at and blink_start < 0.0:
		blink_start = time
	var blink := 0.0
	if blink_start >= 0.0:
		var t := time - blink_start
		var close: float = GAZE["close"] * pace
		var open: float = GAZE["open"] * pace
		blink = t / close if t < close else maxf(0.0, 1.0 - (t - close) / open)
		if t > close + open:
			blink_start = -1.0
			var interval: float = randf_range(GAZE["blink"].x, GAZE["blink"].y) * (1.0 + 0.8 * m["anger"]) / (1.0 + 1.2 * m["doubt"])
			blink_at = time + (0.25 if randf() < 0.15 + 0.2 * m["doubt"] else interval)
	if time > twitch["at"] and twitch["start"] < 0.0:
		twitch["start"] = time
		twitch["target"] = TWITCHES.pick_random()
		twitch["amount"] = 0.15 + 0.25 * m["doubt"] + 0.15 * m["anger"]
	var twitching := 0.0
	if twitch["start"] >= 0.0:
		var t: float = (time - twitch["start"]) / 0.4
		twitching = sin(PI * t) * twitch["amount"] if t < 1.0 else 0.0
		if t >= 1.0:
			twitch["start"] = -1.0
			twitch["at"] = time + randf_range(3.0, 8.0) / (0.4 + m["doubt"] + m["anger"])
	var flicker: float = maxf(0.0, wave(time * 3.1, 1.3)) * m["doubt"]
	var lid := clampf(blink + 0.22 * m["sadness"] + 0.2 * maxf(0.0, -pitch / GAZE["pitch"]) - 0.12 * maxf(0.0, pitch / GAZE["pitch"]) - 0.08 * m["surprise"], -0.15, 1.0)
	var lateral := (world(eye_bones[0]).origin - world(eye_bones[1]).origin).normalized()
	for entry in lids:
		skeleton.set_bone_pose_rotation(entry["upper"], entry["rest"][0])
		skeleton.set_bone_pose_rotation(entry["lower"], entry["rest"][1])
		turn(entry["upper"], lateral, lid * entry["angles"][0])
		turn(entry["lower"], lateral, -maxf(0.0, lid) * entry["angles"][1])
	var expression := {
		"Smile": 0.85 * m["joy"] * (1.0 - 0.4 * m["doubt"]) + 0.35 * m["joy"] * flicker,
		"Crinkle": 0.7 * m["joy"],
		"Frown": maxf(0.0, 0.6 * m["sadness"] + 0.25 * m["anger"] - 0.7 * m["joy"]),
		"BrowDown": 0.95 * m["anger"],
		"BrowSad": 0.9 * m["sadness"] + 0.25 * m["doubt"],
		"BrowUpL": 0.12 * m["joy"] + 0.9 * m["surprise"] + m["doubt"] * (0.35 + 0.15 * wave(time * 0.6, 3.0)),
		"BrowUpR": 0.12 * m["joy"] + 0.9 * m["surprise"] + 0.08 * m["doubt"],
		"Press": 0.25 * m["anger"] + 0.18 * m["doubt"] * maxf(0.0, wave(time * 1.7, 5.0)),
		"Squint": 0.3 * m["anger"] + 0.1 * m["joy"],
		"Flare": (0.2 + 0.6 * m["anger"] + 0.25 * m["surprise"]) * inhale,
	}
	expression[twitch["target"]] += twitching
	add(expression)
	var dilation: float = 1.0 + 0.3 * weight("Press") + 0.25 * m["surprise"] + 0.12 * m["anger"] + 0.06 * m["joy"] + 0.04 * sin(time * 0.7) + 0.025 * sin(time * 1.9 + 1.3)
	for eye in eyes:
		eye.mesh.surface_get_material(0).set_shader_parameter("dilation", dilation)
