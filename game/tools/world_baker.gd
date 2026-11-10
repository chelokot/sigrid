class_name WorldBaker

const MIRROR := {"x": 2.5, "z": -2.3, "width": 1.1, "height": 2.0}
const RUNE := Vector2(-2.6, -2.2)
const COLORS := {
	"grass": Color("6b7038"), "moss": Color("7d7640"), "slope": Color("5d5a34"), "dirt": Color("7a6147"), "stone": Color("77726b"), "granite": Color("6b6660"),
	"lichen": Color("74784a"), "bark": Color("4a3326"), "birch": Color("d8d2c4"), "needles": [Color("3f5e33"), Color("4d6b3a"), Color("56733c")],
	"leaves": [Color("6f8a3a"), Color("8a9440"), Color("a39a3c")], "wood": Color("6b4a30"), "plank": Color("7d5a3a"), "thatch": Color("9c8452"),
	"door": Color("3e2a1c"), "iron": Color("3a3a3c"), "cloud": Color("f4efe4"), "blade": [Color("55632c"), Color("93a048")],
	"flowers": [Color("e8d27a"), Color("d98a8a"), Color("b7a3de"), Color("f2efe6")],
}
const GRASS_COUNT := 18000
const GRASS_WIDTH := 256
const GRASS_TINT_RANGE := 1.25

static var seed := 7


static func random() -> float:
	seed = (seed * 16807) % 2147483647
	return (seed - 1) / 2147483646.0


static func bake(out: String) -> void:
	seed = 7
	var rand := Callable(WorldBaker, "random")
	var root := Node3D.new()
	root.name = "World"
	root.set_script(load("res://scripts/world.gd"))
	var statics := Geo.new()
	var colliders := []
	root.add_child(_terrain(rand))
	_plaza(rand, statics)
	root.add_child(_path_ribbon(rand))
	_longhouse(rand, statics, colliders)
	_fence(rand, statics, colliders)
	_menhirs(rand, statics, colliders)
	_campfire(rand, statics, colliders, root)
	_mirror(rand, statics, colliders)
	var hall: Dictionary = Terrain.hall()
	var clear := func(x: float, z: float, margin: float) -> bool:
		return Vector2(x, z).length() > Terrain.PLAZA + margin and Terrain.path_distance(x, z) > 0.9 + margin \
			and hall["centre"].distance_to(Vector2(x, z)) > 6.0 + margin and Vector2(x, z).distance_to(Terrain.FIRE) > 1.3 + margin
	for i in 130:
		var a := random() * TAU
		var r := 12.5 + pow(random(), 0.7) * 26.0
		var x := cos(a) * r
		var z := sin(a) * r
		if not clear.call(x, z, 1.8) or absf(r - 9.5) < 1.5:
			continue
		var tree: Array = _pine(rand) if random() < 0.62 else _broadleaf(rand)
		statics.append(tree[0].place(Vector3(x, Terrain.height(x, z) - 0.05, z), Vector3(0.0, random() * TAU, 0.0)))
		colliders.append({"x": x, "z": z, "r": tree[1] + 0.1})
	for i in 70:
		var a := random() * TAU
		var r := Terrain.PLAZA + 1.5 + random() * 26.0
		var x := cos(a) * r
		var z := sin(a) * r
		if not clear.call(x, z, 0.6):
			continue
		var size := 0.12 + pow(random(), 2.2) * 0.8
		statics.append(_rock(rand, size, x, Terrain.height(x, z), z))
		if size > 0.4:
			for k in 2:
				statics.append(_rock(rand, size * 0.35, x + (random() - 0.5) * size * 3.0, Terrain.height(x, z), z + (random() - 0.5) * size * 3.0))
		if size > 0.3:
			colliders.append({"x": x, "z": z, "r": size * 1.1})
	for i in 40:
		var a := random() * TAU
		var r := Terrain.PLAZA + 2.0 + random() * 9.0
		var x := cos(a) * r
		var z := sin(a) * r
		if not clear.call(x, z, 0.5):
			continue
		for k in 3:
			statics.append(Geo.icosahedron(0.28 + random() * 0.18).roughen(rand, 0.1).place(Vector3(x + (random() - 0.5) * 0.5, Terrain.height(x, z) + 0.15, z + (random() - 0.5) * 0.5), Vector3.ZERO, Vector3(1.0, 0.75, 1.0)).paint(COLORS["needles"][floori(random() * 3)], rand, 0.12))
	var static_node := MeshInstance3D.new()
	static_node.name = "Statics"
	static_node.mesh = statics.mesh(_flat_material())
	root.add_child(static_node)
	_grass(rand, root, func(x: float, z: float) -> bool:
		if not clear.call(x, z, 0.1):
			return true
		for c: Dictionary in colliders:
			if c.has("r") and Vector2(x - c["x"], z - c["z"]).length() < c["r"] * 0.8:
				return true
		return false)
	root.add_child(_clouds(rand))
	root.set("colliders", colliders)
	root.set("bounds", Terrain.BOUNDS)
	root.set("mirror", MIRROR)
	CharacterBaker.own(root, root)
	var scene := PackedScene.new()
	scene.pack(root)
	ResourceSaver.save(scene, out, ResourceSaver.FLAG_COMPRESS)
	print("baked world: %d static triangles, %d colliders" % [statics.points.size() / 3, colliders.size()])
	root.free()


static func _flat_material() -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.vertex_color_use_as_albedo = true
	material.roughness = 0.9
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	return material


static func _terrain(rand: Callable) -> MeshInstance3D:
	var geo := Geo.new()
	var tints: Array = [COLORS["grass"], COLORS["moss"], COLORS["lichen"]]
	var cells := 96
	var size := 96.0
	var vertex := func(ix: int, iz: int) -> Vector3:
		var x := -size / 2.0 + size * ix / cells
		var z := -size / 2.0 + size * iz / cells
		return Vector3(x, Terrain.height(x, z) - 0.02, z)
	for iz in cells:
		for ix in cells:
			var a: Vector3 = vertex.call(ix, iz)
			var b: Vector3 = vertex.call(ix, iz + 1)
			var c: Vector3 = vertex.call(ix + 1, iz + 1)
			var d: Vector3 = vertex.call(ix + 1, iz)
			for tri: Array in [[a, b, d], [b, c, d]]:
				var centre: Vector3 = (tri[0] + tri[1] + tri[2]) / 3.0
				var up := absf((tri[1] - tri[0]).cross(tri[2] - tri[0]).normalized().y)
				var patch := 0.5 + 0.5 * sin(centre.x * 0.35 + sin(centre.z * 0.23) * 2.0) * cos(centre.z * 0.31)
				var color: Color = tints[mini(2, floori(patch * 2.2 + random() * 0.8))]
				if up < 0.85:
					color = COLORS["slope"]
				color = color.lerp(COLORS["dirt"], 0.7 * (1.0 - smoothstep(0.6, 1.8, Terrain.path_distance(centre.x, centre.z))))
				var face := Geo.from(PackedVector3Array(tri)).paint(color, rand, 0.1)
				geo.append(face)
	var node := MeshInstance3D.new()
	node.name = "Terrain"
	var material := _flat_material()
	material.roughness = 0.95
	node.mesh = geo.mesh(material)
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return node


static func _plaza(rand: Callable, parts: Geo) -> void:
	var rings := [[0.0, 0.55, 1], [0.6, 1.35, 7], [1.42, 2.3, 12], [2.38, Terrain.PLAZA, 17]]
	for ring: Array in rings:
		var inner: float = ring[0]
		var outer: float = ring[1]
		var count: int = ring[2]
		var turn := random() * PI
		for i in count:
			var a0 := turn + float(i) / count * TAU + 0.035
			var a1 := turn + float(i + 1) / count * TAU - 0.035
			var outline := PackedVector2Array()
			if inner == 0.0:
				for k in 7:
					outline.append(Vector2(cos(k / 7.0 * TAU), sin(k / 7.0 * TAU)) * outer)
			else:
				for k in 4:
					var a := a0 + (a1 - a0) * k / 3.0
					outline.append(Vector2(cos(a), sin(a)) * (outer - 0.04))
				for k in range(3, -1, -1):
					var a := a0 + (a1 - a0) * k / 3.0
					outline.append(Vector2(cos(a), sin(a)) * (inner + 0.04))
			var depth := 0.1 + 0.03 * random()
			var slab := Geo.extrude(outline, depth, 0.025, 0.02).warp(func(p: Vector3) -> Vector3: return Vector3(p.x, -p.z, p.y))
			slab.place(Vector3(0.0, -0.012 + 0.008 * random(), 0.0), Vector3((random() - 0.5) * 0.02, 0.0, (random() - 0.5) * 0.02))
			parts.append(slab.paint(COLORS["stone"], rand, 0.14))
	var s := 0.02
	while s < 0.99:
		var point := Terrain.point_at(s)
		var tangent := Terrain.tangent_at(s)
		var offset := (random() - 0.5) * 0.7
		var x := point.x - tangent.y * offset
		var z := point.y + tangent.x * offset
		s += 0.028
		if Vector2(x, z).length() < Terrain.PLAZA + 0.3:
			continue
		var stone := Geo.cylinder(0.22 + 0.1 * random(), 0.26, 0.08, 6).roughen(rand, 0.05)
		parts.append(stone.place(Vector3(x, Terrain.height(x, z) + 0.01, z), Vector3(0.0, random() * 3.0, 0.0)).paint(COLORS["stone"], rand, 0.15))


static func _path_ribbon(rand: Callable) -> MeshInstance3D:
	var geo := Geo.new()
	var steps := 120
	var edge := func(s: float, side: float) -> Vector3:
		var point := Terrain.point_at(s)
		var tangent := Terrain.tangent_at(s)
		var width := 0.7 + 0.15 * sin(s * 37.0) + 0.08 * sin(s * 91.0)
		var x := point.x - tangent.y * width * side
		var z := point.y + tangent.x * width * side
		return Vector3(x, Terrain.height(x, z) + 0.015, z)
	for i in steps:
		var s0 := float(i) / steps
		var s1 := float(i + 1) / steps
		var a: Vector3 = edge.call(s0, -1.0)
		var b: Vector3 = edge.call(s0, 1.0)
		var c: Vector3 = edge.call(s1, -1.0)
		var d: Vector3 = edge.call(s1, 1.0)
		for tri: Array in [[a, b, c], [b, d, c]]:
			geo.append(Geo.from(PackedVector3Array(tri)).paint(COLORS["dirt"], rand, 0.125))
	var node := MeshInstance3D.new()
	node.name = "Path"
	var material := _flat_material()
	material.roughness = 1.0
	node.mesh = geo.mesh(material)
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	node.sorting_offset = 1.0
	return node


static func _pine(rand: Callable) -> Array:
	var size := 1.3 + random() * 1.1
	var tree := Geo.cylinder(0.07, 0.13, 1.4, 6).place(Vector3(0.0, 0.7, 0.0)).paint(COLORS["bark"], rand)
	var tiers := 4 + floori(random() * 2)
	for k in tiers:
		var f := float(k) / tiers
		var cone := Geo.cone(1.05 - f * 0.75, 1.25 - f * 0.3, 7 + floori(random() * 2)).roughen(rand, 0.14)
		tree.append(cone.place(Vector3(0.0, 1.15 + k * 0.62, 0.0), Vector3((random() - 0.5) * 0.1, random() * 3.0, 0.0)).paint(COLORS["needles"][floori(random() * 3)], rand, 0.1))
	tree.place(Vector3.ZERO, Vector3.ZERO, Vector3(size, size * (0.9 + random() * 0.3), size))
	return [tree, 0.16 * size]


static func _broadleaf(rand: Callable) -> Array:
	var size := 1.1 + random() * 0.8
	var birch := random() < 0.45
	var tree := Geo.cylinder(0.06, 0.11, 2.2, 6, 3).place(Vector3(0.0, 1.1, 0.0)).roughen(rand, 0.05).paint(COLORS["birch"] if birch else COLORS["bark"], rand, 0.12)
	var leaves: Color = COLORS["leaves"][floori(random() * 3)]
	for k in 5:
		var a := random() * TAU
		var r := 0.45 + random() * 0.25 if k else 0.0
		var blob := Geo.icosahedron(0.62 + random() * 0.3, 1).roughen(rand, 0.16)
		tree.append(blob.place(Vector3(cos(a) * r, 2.3 + (random() * 0.7 if k else 0.6), sin(a) * r), Vector3.ZERO, Vector3(1.0, 0.8, 1.0)).paint(leaves, rand, 0.12))
	tree.place(Vector3.ZERO, Vector3.ZERO, Vector3.ONE * size)
	return [tree, 0.13 * size]


static func _rock(rand: Callable, size: float, x: float, y: float, z: float) -> Geo:
	var rock := Geo.dodecahedron(size).roughen(rand, size * 0.35)
	rock.place(Vector3(x, y + size * 0.15, z), Vector3(random(), random() * 3.0, 0.0), Vector3(1.0 + random() * 0.4, 0.55 + random() * 0.35, 1.0 + random() * 0.4))
	rock.paint(COLORS["granite"], rand, 0.12)
	var moss: Color = COLORS["lichen"].srgb_to_linear()
	var centre := Vector3(x, y + size * 0.15, z)
	for i in range(0, rock.points.size(), 3):
		var normal := (rock.points[i + 1] - rock.points[i]).cross(rock.points[i + 2] - rock.points[i]).normalized()
		if normal.dot((rock.points[i] + rock.points[i + 1] + rock.points[i + 2]) / 3.0 - centre) < 0.0:
			normal = -normal
		if normal.y > 0.7 and random() < 0.7:
			rock.colors[i] = moss
			rock.colors[i + 1] = moss
			rock.colors[i + 2] = moss
	return rock


static func _longhouse(rand: Callable, parts: Geo, colliders: Array) -> void:
	var hall: Dictionary = Terrain.hall()
	var centre: Vector2 = hall["centre"]
	var angle: float = hall["angle"]
	var y := Terrain.height(centre.x, centre.y)
	var length: float = Terrain.HALL["length"]
	var width: float = Terrain.HALL["width"]
	var wall: float = Terrain.HALL["wall"]
	var ridge: float = Terrain.HALL["ridge"]
	var house := Geo.new()
	house.append(Geo.box(width + 0.4, 0.35, length + 0.4, Vector3i(4, 1, 6)).place(Vector3(0.0, 0.1, 0.0)).roughen(rand, 0.08).paint(COLORS["stone"], rand, 0.15))
	for side in [-1.0, 1.0]:
		for k in 6:
			var log := Geo.cylinder(0.17, 0.17, length, 7).place(Vector3.ZERO, Vector3(PI / 2.0, 0.0, 0.0))
			house.append(log.place(Vector3(side * (width / 2.0 - 0.17), 0.45 + k * 0.29, 0.0)).paint(COLORS["wood"], rand, 0.12))
		house.append(Geo.box(width - 0.2, wall - 0.25, 0.16).place(Vector3(0.0, 0.3 + (wall - 0.25) / 2.0, side * (length / 2.0 - 0.08))).paint(COLORS["plank"], rand, 0.1))
		var gable := Geo.extrude(PackedVector2Array([Vector2(-width / 2.0, 0.0), Vector2(width / 2.0, 0.0), Vector2(0.0, ridge - wall - 0.2)]), 0.14)
		house.append(gable.place(Vector3(0.0, wall + 0.05, side * (length / 2.0 - 0.08) - 0.07)).paint(COLORS["plank"], rand, 0.1))
		var slope := atan2(ridge - wall, width / 2.0)
		var span := Vector2(ridge - wall, width / 2.0).length() + 0.7
		house.append(Geo.box(span, 0.28, length + 1.1, Vector3i(5, 1, 8)).place(Vector3(side * (width / 4.0 + 0.12), (wall + ridge) / 2.0 + 0.05, 0.0), Vector3(0.0, 0.0, -side * slope)).roughen(rand, 0.06).paint(COLORS["thatch"], rand, 0.12))
		for end in [-1.0, 1.0]:
			house.append(Geo.box(0.12, 1.3, 0.06).place(Vector3(side * 0.38, ridge + 0.35, end * (length / 2.0 + 0.52)), Vector3(0.0, 0.0, side * 0.55)).paint(COLORS["wood"], rand, 0.1))
	house.append(Geo.box(1.0, 1.6, 0.1).place(Vector3(0.0, 1.05, -length / 2.0 - 0.02)).paint(COLORS["door"], rand, 0.05))
	house.append(Geo.box(1.2, 0.12, 0.2).place(Vector3(0.0, 1.9, -length / 2.0 - 0.05)).paint(COLORS["wood"], rand, 0.05))
	parts.append(house.place(Vector3(centre.x, y, centre.y), Vector3(0.0, angle, 0.0)))
	colliders.append({"x": centre.x, "z": centre.y, "hx": width / 2.0 + 0.25, "hz": length / 2.0 + 0.25, "angle": angle})
	var side := Vector2(cos(angle), -sin(angle))
	var front := Vector2(sin(angle), cos(angle))
	var spot := func(across: float, along: float) -> Vector2: return centre + side * across + front * along
	for place: Array in [[1.1, -length / 2.0 - 0.5], [1.55, -length / 2.0 - 0.2], [-1.3, -length / 2.0 - 0.6]]:
		var p: Vector2 = spot.call(place[0], place[1])
		var h := Terrain.height(p.x, p.y)
		var barrel := Geo.lathe(PackedVector2Array([Vector2(0.24, 0.0), Vector2(0.3, 0.2), Vector2(0.32, 0.4), Vector2(0.3, 0.6), Vector2(0.24, 0.8)]), 9)
		parts.append(barrel.place(Vector3(p.x, h, p.y), Vector3(0.0, random(), 0.0)).paint(COLORS["plank"], rand, 0.1))
		for band in [0.18, 0.62]:
			parts.append(Geo.cylinder(0.315, 0.315, 0.05, 9, 1, true).place(Vector3(p.x, h + band, p.y)).paint(COLORS["iron"], rand, 0.05))
		colliders.append({"x": p.x, "z": p.y, "r": 0.35})
	for row in 3:
		for k in 4 - row:
			var p: Vector2 = spot.call(width / 2.0 + 0.45 + (k + row / 2.0) * 0.25, 1.0)
			var log := Geo.cylinder(0.12, 0.12, 1.8, 7).place(Vector3.ZERO, Vector3(PI / 2.0, 0.0, 0.0))
			parts.append(log.place(Vector3(p.x, Terrain.height(p.x, p.y) + 0.12 + row * 0.21, p.y), Vector3(0.0, angle, 0.0)).paint(COLORS["wood"], rand, 0.15))
	var pile: Vector2 = spot.call(width / 2.0 + 0.8, 1.0)
	colliders.append({"x": pile.x, "z": pile.y, "hx": 0.55, "hz": 0.95, "angle": angle})


static func _fence(rand: Callable, parts: Geo, colliders: Array) -> void:
	var previous := Vector3.INF
	var s := 0.2
	while s <= 0.93:
		var point := Terrain.point_at(s)
		var tangent := Terrain.tangent_at(s)
		var x := point.x + tangent.y * 1.35
		var z := point.y - tangent.x * 1.35
		var y := Terrain.height(x, z)
		parts.append(Geo.cylinder(0.06, 0.07, 1.1, 5).roughen(rand, 0.02).place(Vector3(x, y + 0.5, z), Vector3((random() - 0.5) * 0.08, 0.0, 0.0)).paint(COLORS["wood"], rand, 0.12))
		if previous != Vector3.INF:
			var span := Vector2(x - previous.x, z - previous.z).length()
			var yaw := atan2(x - previous.x, z - previous.z)
			for h in [0.45, 0.85]:
				parts.append(Geo.box(0.05, 0.09, span + 0.1).place(Vector3((x + previous.x) / 2.0, (y + previous.y) / 2.0 + h, (z + previous.z) / 2.0), Vector3(-atan2(y - previous.y, span), yaw, 0.0)).paint(COLORS["plank"], rand, 0.12))
			colliders.append({"x": (x + previous.x) / 2.0, "z": (z + previous.z) / 2.0, "hx": 0.08, "hz": span / 2.0, "angle": yaw})
		previous = Vector3(x, y, z)
		s += 0.06


static func _menhirs(rand: Callable, parts: Geo, colliders: Array) -> void:
	for i in 12:
		var a := float(i) / 12.0 * TAU + 0.2
		var x := cos(a) * 9.5
		var z := sin(a) * 9.5
		if Terrain.path_distance(x, z) < 2.2:
			continue
		var tall := 1.6 + random() * 1.1
		var stone := Geo.box(0.7, tall, 0.4, Vector3i(1, 3, 1)).roughen(rand, 0.12)
		stone.warp(func(p: Vector3) -> Vector3:
			var taper := 1.0 - 0.3 * maxf(0.0, p.y / tall + 0.2)
			return Vector3(p.x * taper, p.y, p.z * taper))
		parts.append(stone.place(Vector3(x, Terrain.height(x, z) + tall / 2.0 - 0.1, z), Vector3(0.0, -a + PI / 2.0, (random() - 0.5) * 0.1)).paint(COLORS["granite"], rand, 0.1))
		colliders.append({"x": x, "z": z, "r": 0.45})
	var rune := Geo.box(0.55, 1.9, 0.28, Vector3i(1, 3, 1)).warp(func(p: Vector3) -> Vector3:
		var taper := 1.0 - 0.18 * maxf(0.0, p.y)
		return Vector3(p.x * taper, p.y, p.z * taper))
	parts.append(rune.place(Vector3(RUNE.x, 0.9, RUNE.y), Vector3(0.04, 0.6, -0.05)).paint(COLORS["granite"], rand, 0.06))
	colliders.append({"x": RUNE.x, "z": RUNE.y, "r": 0.4})


static func _campfire(rand: Callable, parts: Geo, colliders: Array, root: Node3D) -> void:
	var fire := Terrain.FIRE
	var y := Terrain.height(fire.x, fire.y)
	for i in 9:
		var a := float(i) / 9.0 * TAU
		parts.append(_rock(rand, 0.14, fire.x + cos(a) * 0.55, y, fire.y + sin(a) * 0.55))
	for i in 4:
		var log := Geo.cylinder(0.06, 0.07, 0.8, 6).place(Vector3.ZERO, Vector3(PI / 2.0 - 0.45, 0.0, 0.0))
		parts.append(log.place(Vector3(fire.x, y + 0.2, fire.y), Vector3(0.0, float(i) / 4.0 * TAU, 0.0)).paint(COLORS["bark"], rand, 0.15))
	for seat: Array in [[-1.5, 0.6, 0.4], [1.2, 1.3, -0.8]]:
		var log := Geo.cylinder(0.2, 0.22, 1.4, 8).place(Vector3.ZERO, Vector3(0.0, 0.0, PI / 2.0))
		parts.append(log.place(Vector3(fire.x + seat[0], y + 0.18, fire.y + seat[1]), Vector3(0.0, seat[2], 0.0)).paint(COLORS["wood"], rand, 0.1))
		colliders.append({"x": fire.x + seat[0], "z": fire.y + seat[1], "hx": 0.7, "hz": 0.22, "angle": seat[2]})
	colliders.append({"x": fire.x, "z": fire.y, "r": 0.75})
	var flame := Node3D.new()
	flame.name = "Flame"
	var glow := StandardMaterial3D.new()
	glow.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	glow.albedo_color = Color("ffa040")
	for cone: Array in [[0.2, 0.62, 0.0], [0.13, 0.42, 0.1], [0.12, 0.38, -0.09]]:
		var part := MeshInstance3D.new()
		var mesh := CylinderMesh.new()
		mesh.top_radius = 0.0
		mesh.bottom_radius = cone[0]
		mesh.height = cone[1]
		mesh.radial_segments = 5
		mesh.rings = 1
		mesh.material = glow
		part.mesh = mesh
		part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		part.position = Vector3(cone[2], cone[1] / 2.0, cone[2] * 0.5)
		flame.add_child(part)
	flame.position = Vector3(fire.x, y + 0.12, fire.y)
	root.add_child(flame)
	var light := OmniLight3D.new()
	light.name = "FireLight"
	light.light_color = Color("ff8a3a")
	light.light_energy = 2.0
	light.omni_range = 7.0
	light.omni_attenuation = 1.6
	light.position = Vector3(fire.x, y + 0.7, fire.y)
	root.add_child(light)


static func _mirror(rand: Callable, parts: Geo, colliders: Array) -> void:
	var x: float = MIRROR["x"]
	var z: float = MIRROR["z"]
	var width: float = MIRROR["width"]
	var tall: float = MIRROR["height"]
	var yaw := atan2(-x, -z)
	var frame := [Geo.box(width + 0.24, 0.14, 0.12).place(Vector3(0.0, tall + 0.42, 0.0)), Geo.box(width + 0.34, 0.2, 0.2).place(Vector3(0.0, 0.28, 0.0)),
		Geo.box(0.12, tall + 0.25, 0.12).place(Vector3(-(width / 2.0 + 0.06), tall / 2.0 + 0.3, 0.0)), Geo.box(0.12, tall + 0.25, 0.12).place(Vector3(width / 2.0 + 0.06, tall / 2.0 + 0.3, 0.0)),
		Geo.box(width, tall, 0.04).place(Vector3(0.0, tall / 2.0 + 0.38, -0.05)), Geo.cone(0.1, 0.22, 4).place(Vector3(0.0, tall + 0.6, 0.0))]
	for g: Geo in frame:
		parts.append(g.place(Vector3(x, 0.0, z), Vector3(0.0, yaw, 0.0)).paint(COLORS["wood"], rand, 0.08))
	for side in [-1.0, 1.0]:
		parts.append(Geo.box(0.16, 0.08, 0.6).place(Vector3(x + cos(yaw) * side * (width / 2.0 + 0.06), 0.04, z - sin(yaw) * side * (width / 2.0 + 0.06)), Vector3(0.0, yaw, 0.0)).paint(COLORS["wood"], rand, 0.08))
	colliders.append({"x": x, "z": z, "hx": width / 2.0 + 0.2, "hz": 0.35, "angle": yaw})


static func _grass(rand: Callable, root: Node3D, blocked: Callable) -> void:
	var root_color: Color = COLORS["blade"][0].srgb_to_linear()
	var tip_color: Color = COLORS["blade"][1].srgb_to_linear()
	var points := PackedVector3Array()
	var colors := PackedColorArray()
	for k in 5:
		var a := k / 5.0 * TAU + random()
		var lean := 0.05 + random() * 0.08
		var tall := 0.22 + random() * 0.2
		var w := 0.035
		var c := Vector2(cos(a), sin(a)) * 0.05
		var t := Vector2(cos(a), sin(a)) * lean
		points.append_array([Vector3(c.x - sin(a) * w, 0.0, c.y + cos(a) * w), Vector3(c.x + sin(a) * w, 0.0, c.y - cos(a) * w), Vector3(c.x + t.x, tall, c.y + t.y)])
		colors.append_array([root_color, root_color, tip_color])
	var normals := PackedVector3Array()
	normals.resize(points.size())
	normals.fill(Vector3.UP)
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = points
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_COLOR] = colors
	var tuft := ArrayMesh.new()
	tuft.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var material := ShaderMaterial.new()
	material.shader = load("res://shaders/grass.gdshader")
	tuft.surface_set_material(0, material)
	var buffer := PackedFloat32Array()
	var tints := PackedByteArray()
	var flowers: Array = COLORS["flowers"].map(func(c: Color) -> Color: return c.srgb_to_linear())
	var placed := 0
	while placed < GRASS_COUNT:
		var a := random() * TAU
		var r := Terrain.PLAZA + 0.25 + sqrt(random()) * (Terrain.BOUNDS + 3.0 - Terrain.PLAZA)
		var x := cos(a) * r
		var z := sin(a) * r
		if blocked.call(x, z) or random() > smoothstep(Terrain.PLAZA, Terrain.PLAZA + 3.0, r):
			continue
		var size := 0.7 + random() * 0.7
		var b := Basis(Vector3.UP, random() * TAU) * Basis.from_scale(Vector3(size, size * (0.8 + random() * 0.5), size))
		var o := Vector3(x, Terrain.height(x, z) - 0.02, z)
		var shade := 0.8 + random() * 0.4
		var tint: Color = flowers[floori(random() * flowers.size())] if random() < 0.025 else Color(shade, shade, shade)
		buffer.append_array([b.x.x, b.y.x, b.z.x, o.x, b.x.y, b.y.y, b.z.y, o.y, b.x.z, b.y.z, b.z.z, o.z])
		var packed := tint / GRASS_TINT_RANGE
		tints.append_array([packed.r8, packed.g8, packed.b8, 255])
		placed += 1
	root.set("grass_mesh", tuft)
	root.set("grass_buffer", buffer)
	tints.resize(GRASS_WIDTH * ceili(float(GRASS_COUNT) / GRASS_WIDTH) * 4)
	root.set("grass_tints", ImageTexture.create_from_image(Image.create_from_data(GRASS_WIDTH, ceili(float(GRASS_COUNT) / GRASS_WIDTH), false, Image.FORMAT_RGBA8, tints)))


static func _clouds(rand: Callable) -> MeshInstance3D:
	var geo := Geo.new()
	for i in 14:
		var a := random() * TAU
		var r := 22.0 + random() * 16.0
		var x := cos(a) * r
		var z := sin(a) * r
		var y := 20.0 + random() * 8.0
		for k in 5:
			geo.append(Geo.icosahedron(1.6 + random() * 1.4).place(Vector3(x + (random() - 0.5) * 6.0, y + random(), z + (random() - 0.5) * 3.0), Vector3.ZERO, Vector3(1.0, 0.5, 1.0)).paint(COLORS["cloud"], rand, 0.04))
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.vertex_color_use_as_albedo = true
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.albedo_color = Color(1.0, 1.0, 1.0, 0.9)
	material.disable_fog = true
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	var node := MeshInstance3D.new()
	node.name = "Clouds"
	node.mesh = geo.mesh(material)
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return node
