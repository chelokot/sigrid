class_name Terrain

const PLAZA := 3.4
const BOUNDS := 31.0
const PATH_CONTROLS := [Vector2(0.0, -3.1), Vector2(0.5, -6.2), Vector2(2.4, -9.3), Vector2(5.0, -12.1), Vector2(7.0, -14.2)]
const HALL := {"length": 9.0, "width": 5.2, "wall": 1.9, "ridge": 4.6}
const FIRE := Vector2(-5.2, 4.2)
const ARC_DIVISIONS := 200

static var _arc := PackedFloat32Array()
static var _spaced := PackedVector2Array()
static var _hall := {}
static var _flats := []


static func curve_point(t: float) -> Vector2:
	var points := PATH_CONTROLS
	var p := (points.size() - 1) * t
	var index := floori(p)
	var weight := p - index
	if weight == 0.0 and index == points.size() - 1:
		index = points.size() - 2
		weight = 1.0
	var p1: Vector2 = points[index]
	var p2: Vector2 = points[index + 1]
	var p0: Vector2 = points[index - 1] if index > 0 else points[0] * 2.0 - points[1]
	var p3: Vector2 = points[index + 2] if index + 2 < points.size() else points[-1] * 2.0 - points[-2]
	var dt0 := pow(p0.distance_squared_to(p1), 0.25)
	var dt1 := pow(p1.distance_squared_to(p2), 0.25)
	var dt2 := pow(p2.distance_squared_to(p3), 0.25)
	if dt1 < 1e-4:
		dt1 = 1.0
	if dt0 < 1e-4:
		dt0 = dt1
	if dt2 < 1e-4:
		dt2 = dt1
	var t1 := ((p1 - p0) / dt0 - (p2 - p0) / (dt0 + dt1) + (p2 - p1) / dt1) * dt1
	var t2 := ((p2 - p1) / dt1 - (p3 - p1) / (dt1 + dt2) + (p3 - p2) / dt2) * dt1
	var c2 := -3.0 * p1 + 3.0 * p2 - 2.0 * t1 - t2
	var c3 := 2.0 * p1 - 2.0 * p2 + t1 + t2
	return p1 + t1 * weight + c2 * weight * weight + c3 * weight * weight * weight


static func _lengths() -> PackedFloat32Array:
	if _arc.is_empty():
		var total := 0.0
		var last := curve_point(0.0)
		_arc.append(0.0)
		for i in range(1, ARC_DIVISIONS + 1):
			var point := curve_point(float(i) / ARC_DIVISIONS)
			total += point.distance_to(last)
			_arc.append(total)
			last = point
	return _arc


static func _u_to_t(u: float) -> float:
	var lengths := _lengths()
	var target := u * lengths[-1]
	var high := lengths.bsearch(target)
	if high == 0:
		return 0.0
	if high >= lengths.size():
		return 1.0
	var low := high - 1
	return (low + (target - lengths[low]) / (lengths[high] - lengths[low])) / ARC_DIVISIONS


static func point_at(u: float) -> Vector2:
	return curve_point(_u_to_t(u))


static func tangent_at(u: float) -> Vector2:
	var t := _u_to_t(u)
	var t0 := maxf(t - 0.0001, 0.0)
	var t1 := minf(t + 0.0001, 1.0)
	return (curve_point(t1) - curve_point(t0)).normalized()


static func spaced() -> PackedVector2Array:
	if _spaced.is_empty():
		for i in 81:
			_spaced.append(point_at(i / 80.0))
	return _spaced


static func path_distance(x: float, z: float) -> float:
	var points := spaced()
	var best := INF
	var p := Vector2(x, z)
	for i in points.size() - 1:
		var a := points[i]
		var b := points[i + 1]
		var t := clampf((p - a).dot(b - a) / a.distance_squared_to(b), 0.0, 1.0)
		best = minf(best, p.distance_to(a + (b - a) * t))
	return best


static func hall() -> Dictionary:
	if _hall.is_empty():
		var points := spaced()
		var end := points[-1]
		var axis := (end - points[-6]).normalized()
		var centre := end + axis * (HALL["length"] / 2.0 + 0.7)
		_hall = {"centre": centre, "axis": axis, "angle": atan2(axis.x, axis.y)}
	return _hall


static func raw_height(x: float, z: float) -> float:
	var r := Vector2(x, z).length()
	var hills := sin(x * 0.21) * cos(z * 0.17) * 0.9 + sin(x * 0.07 + z * 0.11) * 1.6
	return smoothstep(6.0, 18.0, r) * (hills + 0.8) + smoothstep(30.0, 44.0, r) * 9.0


static func height(x: float, z: float) -> float:
	if _flats.is_empty():
		var centre: Vector2 = hall()["centre"]
		for flat: Array in [[centre, 7.5], [FIRE, 2.5]]:
			_flats.append([flat[0], flat[1], raw_height(flat[0].x, flat[0].y)])
	var h := raw_height(x, z)
	for flat: Array in _flats:
		h = lerpf(flat[2], h, smoothstep(flat[1], flat[1] + 4.0, Vector2(x, z).distance_to(flat[0])))
	return h
