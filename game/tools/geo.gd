class_name Geo
extends RefCounted

var points := PackedVector3Array()
var colors := PackedColorArray()


static func from(triangles: PackedVector3Array) -> Geo:
	var geo := Geo.new()
	geo.points = triangles
	return geo


static func cylinder(top: float, bottom: float, height: float, radial: int, rows := 1, open := false) -> Geo:
	var ring := func(row: int) -> PackedVector3Array:
		var v := float(row) / rows
		var radius := lerpf(bottom, top, v)
		var result := PackedVector3Array()
		for i in radial + 1:
			var theta := float(i) / radial * TAU
			result.append(Vector3(radius * sin(theta), -height / 2.0 + v * height, radius * cos(theta)))
		return result
	var tris := PackedVector3Array()
	var rings := []
	for row in rows + 1:
		rings.append(ring.call(row))
	for row in rows:
		var a: PackedVector3Array = rings[row]
		var b: PackedVector3Array = rings[row + 1]
		for i in radial:
			if bottom > 0.0 or row > 0:
				tris.append_array([a[i], a[i + 1], b[i + 1]])
			if top > 0.0 or row < rows - 1:
				tris.append_array([a[i], b[i + 1], b[i]])
	if not open:
		for i in radial:
			if top > 0.0:
				tris.append_array([Vector3(0.0, height / 2.0, 0.0), rings[rows][i], rings[rows][i + 1]])
			if bottom > 0.0:
				tris.append_array([Vector3(0.0, -height / 2.0, 0.0), rings[0][i + 1], rings[0][i]])
	return from(tris)


static func cone(radius: float, height: float, radial: int) -> Geo:
	return cylinder(0.0, radius, height, radial)


static func box(width: float, height: float, depth: float, segments := Vector3i.ONE) -> Geo:
	var tris := PackedVector3Array()
	var half := Vector3(width, height, depth) / 2.0
	var faces := [[Vector3.RIGHT, Vector3.BACK, Vector3.UP, segments.z, segments.y], [Vector3.LEFT, Vector3.FORWARD, Vector3.UP, segments.z, segments.y],
		[Vector3.UP, Vector3.RIGHT, Vector3.BACK, segments.x, segments.z], [Vector3.DOWN, Vector3.RIGHT, Vector3.FORWARD, segments.x, segments.z],
		[Vector3.BACK, Vector3.RIGHT, Vector3.UP, segments.x, segments.y], [Vector3.FORWARD, Vector3.LEFT, Vector3.UP, segments.x, segments.y]]
	for face: Array in faces:
		var normal: Vector3 = face[0]
		var u: Vector3 = face[1]
		var v: Vector3 = face[2]
		var nu: int = face[3]
		var nv: int = face[4]
		var corner := func(i: int, j: int) -> Vector3:
			return (normal + u * (2.0 * i / nu - 1.0) + v * (2.0 * j / nv - 1.0)) * half
		for i in nu:
			for j in nv:
				var a: Vector3 = corner.call(i, j)
				var b: Vector3 = corner.call(i + 1, j)
				var c: Vector3 = corner.call(i + 1, j + 1)
				var d: Vector3 = corner.call(i, j + 1)
				tris.append_array([a, b, c, a, c, d])
	return from(tris)


static func icosahedron(radius: float, detail := 0) -> Geo:
	var t := (1.0 + sqrt(5.0)) / 2.0
	var v := [Vector3(-1, t, 0), Vector3(1, t, 0), Vector3(-1, -t, 0), Vector3(1, -t, 0), Vector3(0, -1, t), Vector3(0, 1, t),
		Vector3(0, -1, -t), Vector3(0, 1, -t), Vector3(t, 0, -1), Vector3(t, 0, 1), Vector3(-t, 0, -1), Vector3(-t, 0, 1)]
	var faces := [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
		[3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
	var tris := PackedVector3Array()
	var steps := detail + 1
	for f: Array in faces:
		var a: Vector3 = v[f[0]]
		var b: Vector3 = v[f[1]]
		var c: Vector3 = v[f[2]]
		var grid := func(i: int, j: int) -> Vector3:
			return (a + (b - a) * float(i) / steps + (c - a) * float(j) / steps).normalized() * radius
		for i in steps:
			for j in steps - i:
				tris.append_array([grid.call(i, j), grid.call(i + 1, j), grid.call(i, j + 1)])
				if i + j < steps - 1:
					tris.append_array([grid.call(i + 1, j), grid.call(i + 1, j + 1), grid.call(i, j + 1)])
	return from(tris)


static func dodecahedron(radius: float) -> Geo:
	var t := (1.0 + sqrt(5.0)) / 2.0
	var r := 1.0 / t
	var v := [Vector3(-1, -1, -1), Vector3(-1, -1, 1), Vector3(-1, 1, -1), Vector3(-1, 1, 1), Vector3(1, -1, -1), Vector3(1, -1, 1), Vector3(1, 1, -1), Vector3(1, 1, 1),
		Vector3(0, -r, -t), Vector3(0, -r, t), Vector3(0, r, -t), Vector3(0, r, t), Vector3(-r, -t, 0), Vector3(-r, t, 0), Vector3(r, -t, 0), Vector3(r, t, 0),
		Vector3(-t, 0, -r), Vector3(t, 0, -r), Vector3(-t, 0, r), Vector3(t, 0, r)]
	var faces := [[3, 11, 7, 15, 13], [7, 19, 17, 6, 15], [17, 4, 8, 10, 6], [8, 0, 16, 2, 10], [0, 12, 1, 18, 16], [6, 10, 2, 13, 15],
		[2, 16, 18, 3, 13], [18, 1, 9, 11, 3], [4, 14, 12, 0, 8], [11, 9, 5, 19, 7], [19, 5, 14, 4, 17], [1, 12, 14, 5, 9]]
	var tris := PackedVector3Array()
	for f: Array in faces:
		for k in range(1, 4):
			tris.append_array([v[f[0]].normalized() * radius, v[f[k + 1]].normalized() * radius, v[f[k]].normalized() * radius])
	return from(tris)


static func lathe(profile: PackedVector2Array, segments: int) -> Geo:
	var tris := PackedVector3Array()
	for s in segments:
		var a0 := float(s) / segments * TAU
		var a1 := float(s + 1) / segments * TAU
		for k in profile.size() - 1:
			var p := profile[k]
			var q := profile[k + 1]
			var v00 := Vector3(p.x * sin(a0), p.y, p.x * cos(a0))
			var v01 := Vector3(p.x * sin(a1), p.y, p.x * cos(a1))
			var v10 := Vector3(q.x * sin(a0), q.y, q.x * cos(a0))
			var v11 := Vector3(q.x * sin(a1), q.y, q.x * cos(a1))
			tris.append_array([v00, v01, v11, v00, v11, v10])
	return from(tris)


static func extrude(outline: PackedVector2Array, depth: float, bevel := 0.0, lift := 0.0) -> Geo:
	var centre := Vector2.ZERO
	for p in outline:
		centre += p / outline.size()
	var grown := PackedVector2Array()
	for p in outline:
		grown.append(p + (p - centre).normalized() * bevel)
	var tris := PackedVector3Array()
	var layers := [[outline, -lift], [grown, 0.0], [grown, depth], [outline, depth + lift]] if bevel > 0.0 else [[outline, 0.0], [outline, depth]]
	for layer in layers.size() - 1:
		var a: PackedVector2Array = layers[layer][0]
		var b: PackedVector2Array = layers[layer + 1][0]
		var za: float = layers[layer][1]
		var zb: float = layers[layer + 1][1]
		for i in a.size():
			var j := (i + 1) % a.size()
			tris.append_array([Vector3(a[i].x, a[i].y, za), Vector3(a[j].x, a[j].y, za), Vector3(b[j].x, b[j].y, zb),
				Vector3(a[i].x, a[i].y, za), Vector3(b[j].x, b[j].y, zb), Vector3(b[i].x, b[i].y, zb)])
	var bottom: float = layers[0][1]
	var top: float = layers[-1][1]
	for i in outline.size():
		var j := (i + 1) % outline.size()
		tris.append_array([Vector3(centre.x, centre.y, top), Vector3(outline[i].x, outline[i].y, top), Vector3(outline[j].x, outline[j].y, top)])
		tris.append_array([Vector3(centre.x, centre.y, bottom), Vector3(outline[j].x, outline[j].y, bottom), Vector3(outline[i].x, outline[i].y, bottom)])
	return from(tris)


func roughen(random: Callable, amount: float) -> Geo:
	var moved := {}
	for i in points.size():
		var p := points[i]
		var key := Vector3i((p * 1000.0).round())
		if not moved.has(key):
			moved[key] = Vector3(random.call() - 0.5, random.call() - 0.5, random.call() - 0.5) * amount
		points[i] = p + moved[key]
	return self


func paint(color: Color, random: Callable, jitter := 0.08) -> Geo:
	var linear := color.srgb_to_linear()
	colors.resize(points.size())
	for i in range(0, points.size(), 3):
		var shade: float = 1.0 - jitter + 2.0 * jitter * random.call()
		var face := Color(linear.r * shade, linear.g * shade, linear.b * shade)
		colors[i] = face
		colors[i + 1] = face
		colors[i + 2] = face
	return self


func place(position := Vector3.ZERO, rotation := Vector3.ZERO, scale := Vector3.ONE) -> Geo:
	var transform := Transform3D(Basis.from_euler(rotation, EULER_ORDER_YXZ) * Basis.from_scale(scale), position)
	for i in points.size():
		points[i] = transform * points[i]
	return self


func warp(change: Callable) -> Geo:
	for i in points.size():
		points[i] = change.call(points[i])
	return self


func append(other: Geo) -> Geo:
	points.append_array(other.points)
	colors.append_array(other.colors)
	return self


func mesh(material: Material) -> ArrayMesh:
	var normals := PackedVector3Array()
	normals.resize(points.size())
	for i in range(0, points.size(), 3):
		var normal := (points[i + 2] - points[i]).cross(points[i + 1] - points[i]).normalized()
		normals[i] = normal
		normals[i + 1] = normal
		normals[i + 2] = normal
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = points
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_COLOR] = colors
	var result := ArrayMesh.new()
	result.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	result.surface_set_material(0, material)
	return result
