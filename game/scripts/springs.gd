class_name Springs
extends SkeletonModifier3D

const GRAVITY := Vector3(0.0, -9.81, 0.0)
const STRAND_RADIUS := 0.024
const STEP := 1.0 / 240.0
const MAX_ACCELERATION := 60.0
const NORMAL_STIFFNESS := 10.0
const NORMAL_DAMPING := sqrt(NORMAL_STIFFNESS) - 1.0
const GLUTE_VERTICAL_INERTIA := 0.3
const TELEPORT_DISTANCE := 0.75
const COUPLING := [["breast_l", "breast_r", 0.18], ["glute_l", "glute_r", 0.15], ["belly", "breast_l", 0.06], ["belly", "breast_r", 0.06],
	["thigh_front_l", "thigh_back_l", 0.2], ["thigh_front_l", "thigh_inner_l", 0.15], ["hip_l", "glute_l", 0.12], ["belly", "hip_l", 0.1],
	["thigh_front_r", "thigh_back_r", 0.2], ["thigh_front_r", "thigh_inner_r", 0.15], ["hip_r", "glute_r", 0.12], ["belly", "hip_r", 0.1],
	["thigh_outer_l", "thigh_front_l", 0.15], ["thigh_outer_l", "thigh_back_l", 0.15], ["thigh_outer_r", "thigh_front_r", 0.15], ["thigh_outer_r", "thigh_back_r", 0.15]]

var springs: Array[Spring] = []
var roots: Array[Spring] = []
var chained: Array[Spring] = []
var capsules: Array[Capsule] = []
var pending := 0.0


class Capsule:
	var bone: int
	var length: float
	var radius: float
	var head := Vector3.ZERO
	var axis := Vector3.ZERO

	func gap(point: Vector3) -> Vector3:
		var t := clampf((point - head).dot(axis) / axis.length_squared(), 0.0, 1.0)
		return point - head - axis * t


class Spring:
	var owner: Springs
	var skeleton: Skeleton3D
	var bone: int
	var parent: int
	var name: String
	var params: Dictionary
	var region: String
	var stages: int
	var leaf: bool
	var rest: Transform3D
	var tail: Vector3
	var head := Vector3.ZERO
	var goal := Vector3.ZERO
	var normal := Vector3.ZERO
	var inertia := Vector3.ONE
	var rest_basis := Basis.IDENTITY
	var world_rotation := Quaternion.IDENTITY
	var bind_inverse := Quaternion.IDENTITY
	var offset := Vector3.ZERO
	var velocity := Vector3.ZERO
	var lag_offset := Vector3.ZERO
	var lag_velocity := Vector3.ZERO
	var display := Vector3.ZERO
	var shown := Vector3.ZERO
	var acceleration := Vector3.ZERO
	var previous_goal := Vector3.ZERO
	var goal_velocity := Vector3.ZERO
	var goal_acceleration := Vector3.ZERO
	var coupled: Array = []
	var obstacles: Array[Capsule] = []
	var leader: Spring
	var omega := 0.0
	var zeta := 0.0
	var marker: MeshInstance3D

	func reach() -> float:
		return params["length"] * tan(deg_to_rad(params["limit"]))

	func aim() -> void:
		skeleton.set_bone_pose(bone, rest)
		var world := owner.world(bone)
		head = world.origin
		goal = world * tail
		normal = (goal - head).normalized()
		rest_basis = world.basis
		world_rotation = world.basis.get_rotation_quaternion()

	func track(dt: float) -> void:
		if goal.distance_to(previous_goal) > TELEPORT_DISTANCE:
			reset()
		elif dt > 0.0:
			var moving := (goal - previous_goal) / dt
			var raw := ((moving - goal_velocity) / dt).limit_length(MAX_ACCELERATION)
			goal_acceleration = goal_acceleration.lerp(raw, 1.0 - exp(-dt / 0.03))
			goal_velocity = moving
		previous_goal = goal

	func reset() -> void:
		aim()
		offset = Vector3.ZERO
		velocity = Vector3.ZERO
		lag_offset = Vector3.ZERO
		lag_velocity = Vector3.ZERO
		goal_velocity = Vector3.ZERO
		goal_acceleration = Vector3.ZERO
		previous_goal = goal

	func force() -> void:
		omega = TAU * params["frequency"] / Lab.softness
		zeta = params["damping"] / Lab.bounce
		var k := omega * omega
		var drift: Vector3 = world_rotation * (bind_inverse * GRAVITY)
		var along := normal * offset.dot(normal)
		var closing := normal * velocity.dot(normal)
		acceleration = (-k * (offset + along * (NORMAL_STIFFNESS - 1.0)) - 2.0 * zeta * omega * (velocity + closing * NORMAL_DAMPING)
			- inertia * goal_acceleration + GRAVITY * params["gravity"] * Lab.gravity - drift * params["gravity"])
		var excess := offset.length() - reach() * maxf(Lab.strength, 1.0)
		if excess > 0.0:
			acceleration += offset * (-40.0 * k * excess / offset.length()) - velocity * 4.0 * omega
		for pair: Array in coupled:
			acceleration += (pair[0].offset - offset) * pair[1] * k

	func integrate(h: float) -> void:
		velocity += acceleration * h
		offset += velocity * h
		if not obstacles.is_empty():
			collide()
		if stages == 2:
			var fast := omega * 2.0
			lag_velocity += ((offset - lag_offset) * fast * fast - lag_velocity * 2.0 * 0.7 * fast) * h
			lag_offset += lag_velocity * h
		else:
			lag_offset = offset

	func collide() -> void:
		var point := goal + offset
		for shape in obstacles:
			var away := shape.gap(point)
			var distance := away.length()
			var gap := distance - shape.radius - STRAND_RADIUS
			if gap >= 0.0 or distance < 1e-6:
				continue
			away /= distance
			var push := minf(-gap, 0.004)
			offset += away * push
			point += away * push
			var inward := velocity.dot(away)
			if inward < 0.0:
				velocity -= away * inward

	func kick(impulse: Vector3) -> void:
		velocity += impulse
		lag_velocity += impulse

	func apply() -> void:
		var amount := Lab.strength if Lab.regions[region] else 0.0
		if leader:
			display = leader.display
		else:
			display = Springs.saturate(lag_offset * amount, reach() * maxf(amount, 1.0))
		shown = goal + display
		var rest_direction := (goal - head).normalized()
		var reaching := shown - head
		var length := reaching.length()
		var swing := Quaternion(rest_direction, reaching / length)
		var target := Transform3D(Basis(swing) * rest_basis, head + display * params["translate"])
		var local := owner.world(parent).affine_inverse() * target
		skeleton.set_bone_pose_position(bone, local.origin)
		skeleton.set_bone_pose_rotation(bone, local.basis.get_rotation_quaternion())
		if leaf:
			var squash: float = params["squash"]
			var stretch := 1.0 + squash * tanh((length / params["length"] - 1.0) / maxf(squash, 1e-3))
			skeleton.set_bone_pose_scale(bone, rest.basis.get_scale() * Vector3(1.0 / sqrt(stretch), stretch, 1.0 / sqrt(stretch)))
		marker.global_position = shown


static func saturate(vector: Vector3, limit: float) -> Vector3:
	var length := vector.length()
	return vector * (limit * tanh(length / limit) / length) if length > 1e-9 else vector


func world(bone: int) -> Transform3D:
	return get_skeleton().global_transform * get_skeleton().get_bone_global_pose(bone)


func setup(jiggle: Dictionary, colliders: Array) -> void:
	var skeleton := get_skeleton()
	for collider: Dictionary in colliders:
		var capsule := Capsule.new()
		capsule.bone = skeleton.find_bone(collider["bone"])
		capsule.length = collider["length"]
		capsule.radius = collider["radius"]
		capsules.append(capsule)
	var by_name := {}
	var sphere := SphereMesh.new()
	sphere.radius = 0.012
	sphere.height = 0.024
	var glow := StandardMaterial3D.new()
	glow.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	glow.albedo_color = Color("ffb070")
	glow.no_depth_test = true
	sphere.material = glow
	for bone_name: String in jiggle:
		var spring := Spring.new()
		spring.owner = self
		spring.skeleton = skeleton
		spring.name = bone_name
		spring.bone = skeleton.find_bone(bone_name)
		spring.parent = skeleton.get_bone_parent(spring.bone)
		spring.params = jiggle[bone_name]
		for region: String in Lab.REGIONS:
			if bone_name.begins_with(region):
				spring.region = region
				break
		spring.inertia = Vector3(1.0, GLUTE_VERTICAL_INERTIA if spring.region == "glute" else 1.0, 1.0) * spring.params["inertia"]
		spring.stages = 2 if ["breast", "glute", "belly"].has(spring.region) and not bone_name.contains("tip") else 1
		spring.leaf = skeleton.get_bone_children(spring.bone).is_empty()
		spring.rest = skeleton.get_bone_rest(spring.bone)
		spring.tail = Vector3(0.0, spring.params["length"], 0.0)
		spring.marker = MeshInstance3D.new()
		spring.marker.mesh = sphere
		spring.marker.visible = false
		spring.marker.top_level = true
		add_child(spring.marker)
		springs.append(spring)
		by_name[bone_name] = spring
	var depth := func(bone: int) -> int:
		var levels := 0
		while bone >= 0:
			bone = skeleton.get_bone_parent(bone)
			levels += 1
		return levels
	springs.sort_custom(func(a: Spring, b: Spring) -> bool: return depth.call(a.bone) < depth.call(b.bone))
	var origin := skeleton.global_transform
	for capsule in capsules:
		var rest := origin * skeleton.get_bone_global_rest(capsule.bone)
		capsule.head = rest.origin
		capsule.axis = rest.basis * Vector3(0.0, capsule.length, 0.0)
	for spring in springs:
		var rest := origin * skeleton.get_bone_global_rest(spring.bone)
		spring.bind_inverse = rest.basis.get_rotation_quaternion().inverse()
		var parent_name := skeleton.get_bone_name(spring.parent)
		if by_name.has(parent_name):
			chained.append(spring)
		else:
			roots.append(spring)
		if spring.region == "braid":
			var tip := rest * spring.tail
			for capsule in capsules:
				if not skeleton.get_bone_name(capsule.bone).contains("arm") and capsule.gap(tip).length() - capsule.radius - STRAND_RADIUS > 0.0:
					spring.obstacles.append(capsule)
		if spring.params.has("follow"):
			spring.leader = by_name[spring.params["follow"]]
	for pair: Array in COUPLING:
		if by_name.has(pair[0]) and by_name.has(pair[1]):
			by_name[pair[0]].coupled.append([by_name[pair[1]], pair[2]])
			by_name[pair[1]].coupled.append([by_name[pair[0]], pair[2]])


func reset() -> void:
	for spring in springs:
		spring.reset()


func kick(impulse: Vector3, region := "") -> void:
	for spring in springs:
		if region.is_empty() or spring.region == region:
			spring.kick(impulse)


func poke(point: Vector3, impulse: Vector3) -> void:
	for spring in springs:
		var falloff := exp(-spring.goal.distance_squared_to(point) / (0.11 * 0.11))
		if falloff > 0.02:
			spring.kick(impulse * falloff)


func show_markers(on: bool) -> void:
	for spring in springs:
		spring.marker.visible = on


func _process_modification_with_delta(delta: float) -> void:
	for capsule in capsules:
		var pose := world(capsule.bone)
		capsule.head = pose.origin
		capsule.axis = pose.basis * Vector3(0.0, capsule.length, 0.0)
	pending = minf(pending + delta, 0.1)
	var steps := floori(pending / STEP)
	pending -= steps * STEP
	for spring in roots:
		spring.aim()
		spring.track(delta)
	for i in steps:
		for spring in roots:
			if not spring.leader:
				spring.force()
		for spring in roots:
			if not spring.leader:
				spring.integrate(STEP)
	for spring in roots:
		if not spring.leader:
			spring.apply()
	for spring in roots:
		if spring.leader:
			spring.apply()
	for spring in chained:
		spring.aim()
		spring.track(delta)
		for i in steps:
			spring.force()
			spring.integrate(STEP)
		spring.apply()
