class_name Player
extends RefCounted

const KEYS := {
	"forward": [KEY_W, KEY_UP], "back": [KEY_S, KEY_DOWN], "left": [KEY_A, KEY_LEFT], "right": [KEY_D, KEY_RIGHT],
	"run": [KEY_SHIFT], "crouch": [KEY_CTRL, KEY_C], "jump": [KEY_SPACE], "punch": [KEY_F], "view": [KEY_V, KEY_F5], "release": [KEY_ESCAPE],
}
const LOOK := {"sensitivity": 0.0022, "pitch": Vector2(-0.3, 1.25), "distance": Vector2(1.4, 7.0), "stand": 1.4, "crouch": 0.95, "fov": 55.0, "ground": 0.25}
const MOTION := {"accel": 10.0, "turn": 11.0, "radius": 0.3, "fade": 0.22}

var character: Character
var world: World
var camera: Camera3D
var velocity := Vector3.ZERO
var yaw := 0.0
var pitch := 0.3
var distance := 3.4
var facing_camera := false
var eye: float = LOOK["stand"]
var held := {}
var lens := 35.0


func _init(owner_character: Character, owner_world: World, owner_camera: Camera3D) -> void:
	character = owner_character
	world = owner_world
	camera = owner_camera


func enter() -> void:
	yaw = character.rotation.y
	velocity = Vector3.ZERO
	held.clear()
	lens = camera.fov
	camera.fov = LOOK["fov"]
	character.play("Idle", MOTION["fade"])


func exit() -> void:
	held.clear()
	character.position = Vector3.ZERO
	character.rotation = Vector3.ZERO
	camera.fov = lens


func holding(action: String) -> bool:
	for key: Key in KEYS[action]:
		if held.get(key, false):
			return true
	return false


func handle(event: InputEvent) -> bool:
	if event is InputEventKey:
		var key_event := event as InputEventKey
		var key := key_event.keycode
		held[key] = key_event.pressed
		if key_event.pressed and not key_event.echo:
			if KEYS["jump"].has(key):
				jump()
			if KEYS["punch"].has(key):
				punch()
			if KEYS["view"].has(key):
				facing_camera = not facing_camera
			if KEYS["release"].has(key):
				Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		return true
	if event is InputEventMouseMotion:
		var motion := (event as InputEventMouseMotion).relative
		yaw -= motion.x * LOOK["sensitivity"]
		pitch = clampf(pitch + motion.y * LOOK["sensitivity"], LOOK["pitch"].x, LOOK["pitch"].y)
		return true
	if event is InputEventMouseButton:
		var button := event as InputEventMouseButton
		if button.button_index == MOUSE_BUTTON_WHEEL_UP or button.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			distance = clampf(distance * (0.9 if button.button_index == MOUSE_BUTTON_WHEEL_UP else 1.1), LOOK["distance"].x, LOOK["distance"].y)
		return true
	return false


func jump() -> void:
	if not character.jumping() and not holding("crouch"):
		character.jump()


func punch() -> void:
	if not character.punching():
		character.punch()


func update(delta: float) -> void:
	var heading := Vector3(sin(yaw), 0.0, cos(yaw))
	var side := Vector3(-heading.z, 0.0, heading.x)
	var input := heading * (float(holding("forward")) - float(holding("back"))) + side * (float(holding("right")) - float(holding("left")))
	var moving := input.length_squared() > 0.0
	var crouching := holding("crouch")
	var gait := ("Sneak" if moving else "Crouch") if crouching else (("Run" if holding("run") else "Walk") if moving else "Idle")
	var jumping := character.jumping()
	character.play(gait, MOTION["fade"])
	if not jumping:
		velocity = velocity.lerp(input.normalized() * float(character.travel[gait]), 1.0 - exp(-MOTION["accel"] * delta))
	var position := character.position + velocity * delta
	position = collide(position)
	position.y = world.height(position.x, position.z)
	character.position = position
	if moving and not jumping:
		var turn := atan2(input.x, input.z) - character.rotation.y
		character.rotation.y += atan2(sin(turn), cos(turn)) * (1.0 - exp(-MOTION["turn"] * delta))
	eye += ((LOOK["crouch"] if crouching else LOOK["stand"]) - eye) * (1.0 - exp(-8.0 * delta))
	var target := character.position + Vector3.UP * eye
	var away := heading * (1.0 if facing_camera else -1.0)
	var from := target + away * distance * cos(pitch) + Vector3.UP * distance * sin(pitch)
	from.y = maxf(from.y, world.height(from.x, from.z) + LOOK["ground"])
	camera.look_at_from_position(from, target)


func collide(position: Vector3) -> Vector3:
	var radius: float = MOTION["radius"]
	for c: Dictionary in world.colliders:
		if c.has("r"):
			var offset := Vector2(position.x - c["x"], position.z - c["z"])
			var reach: float = c["r"] + radius
			if offset.length() < reach and offset.length() > 1e-6:
				offset = offset.normalized() * reach
				position = Vector3(c["x"] + offset.x, position.y, c["z"] + offset.y)
			continue
		var angle: float = c["angle"]
		var cosine := cos(angle)
		var sine := sin(angle)
		var dx: float = position.x - c["x"]
		var dz: float = position.z - c["z"]
		var local := Vector2(dx * cosine - dz * sine, dx * sine + dz * cosine)
		var closest := Vector2(clampf(local.x, -c["hx"], c["hx"]), clampf(local.y, -c["hz"], c["hz"]))
		var out := local - closest
		var gap := out.length()
		if gap >= radius:
			continue
		if gap < 1e-6:
			var escape := Vector2(c["hx"] - absf(local.x), c["hz"] - absf(local.y))
			out = Vector2(signf(local.x) * (escape.x + radius), 0.0) if escape.x < escape.y else Vector2(0.0, signf(local.y) * (escape.y + radius))
		else:
			out = out / gap * (radius - gap)
		position.x += out.x * cosine + out.y * sine
		position.z += -out.x * sine + out.y * cosine
	var reach := Vector2(position.x, position.z).length()
	if reach > world.bounds:
		var scale := world.bounds / reach
		position = Vector3(position.x * scale, position.y, position.z * scale)
	return position
