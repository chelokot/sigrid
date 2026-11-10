extends SceneTree


func _init() -> void:
	var main: Node = load("res://main.tscn").instantiate()
	root.add_child(main)
	for i in 30:
		await process_frame
	var character: Character = main.character
	for item: Array in [["springs", character.springs], ["face", character.face]]:
		var start := Time.get_ticks_usec()
		for i in 200:
			item[1]._process_modification_with_delta(1.0 / 60.0)
		print("PROFILE %s %.3f ms" % [item[0], (Time.get_ticks_usec() - start) / 200000.0])
	var start := Time.get_ticks_usec()
	for i in 200:
		character._on_pose()
	print("PROFILE deform upload %.3f ms" % ((Time.get_ticks_usec() - start) / 200000.0))
	quit()
