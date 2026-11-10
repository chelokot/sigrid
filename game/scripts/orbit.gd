class_name Orbit
extends Camera3D

const DAMPING := 12.0
const ROTATE_SPEED := 0.006
const ZOOM_STEP := 1.1
const DISTANCE := Vector2(0.3, 20.0)
const PITCH := Vector2(-1.45, 1.45)

var target := Vector3(0.0, 1.0, 0.0)
var yaw := 0.0
var pitch := 0.0
var distance := 4.0
var goal_yaw := 0.0
var goal_pitch := 0.0
var goal_distance := 4.0
var goal_target := Vector3(0.0, 1.0, 0.0)
var autorotate := false
var dragging := MOUSE_BUTTON_NONE


func look(from: Vector3, at: Vector3, field_of_view: float) -> void:
	var offset := from - at
	goal_target = at
	goal_distance = offset.length()
	goal_yaw = atan2(offset.x, offset.z)
	goal_pitch = asin(offset.y / goal_distance)
	target = goal_target
	distance = goal_distance
	yaw = goal_yaw
	pitch = goal_pitch
	fov = field_of_view
	_place()


func shift(delta: Vector3) -> void:
	goal_target += delta
	target += delta


func handle(event: InputEvent) -> bool:
	if event is InputEventMouseButton:
		var button := event as InputEventMouseButton
		if button.button_index == MOUSE_BUTTON_WHEEL_UP or button.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			goal_distance = clampf(goal_distance * (1.0 / ZOOM_STEP if button.button_index == MOUSE_BUTTON_WHEEL_UP else ZOOM_STEP), DISTANCE.x, DISTANCE.y)
			return true
		if button.button_index == MOUSE_BUTTON_LEFT or button.button_index == MOUSE_BUTTON_RIGHT:
			dragging = button.button_index if button.pressed else MOUSE_BUTTON_NONE
		return false
	if event is InputEventMouseMotion and dragging != MOUSE_BUTTON_NONE:
		var motion := (event as InputEventMouseMotion).relative
		if dragging == MOUSE_BUTTON_LEFT:
			goal_yaw -= motion.x * ROTATE_SPEED
			goal_pitch = clampf(goal_pitch + motion.y * ROTATE_SPEED, PITCH.x, PITCH.y)
		else:
			var pan := distance * tan(deg_to_rad(fov) / 2.0) * 2.0 / get_viewport().get_visible_rect().size.y
			goal_target += (-global_basis.x * motion.x + global_basis.y * motion.y) * pan
		return true
	return false


func update(delta: float) -> void:
	if autorotate:
		goal_yaw += delta * 0.21
	var blend := 1.0 - exp(-DAMPING * delta)
	yaw = lerpf(yaw, goal_yaw, blend)
	pitch = lerpf(pitch, goal_pitch, blend)
	distance = lerpf(distance, goal_distance, blend)
	target = target.lerp(goal_target, blend)
	_place()


func _place() -> void:
	global_position = target + Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)) * distance
	look_at(target)
