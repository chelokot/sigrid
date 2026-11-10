extends SceneTree


func _init() -> void:
	var glb := ProjectSettings.globalize_path("res://").path_join("../output/sigrid/sigrid.glb").simplify_path()
	var only := OS.get_cmdline_user_args()
	if only.is_empty() or only.has("character"):
		CharacterBaker.bake(glb, "res://baked/sigrid.scn")
	if only.is_empty() or only.has("world"):
		WorldBaker.bake("res://baked/world.scn")
	quit()
