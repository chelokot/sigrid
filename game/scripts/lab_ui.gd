class_name LabUI
extends CanvasLayer

signal play_requested
signal resume_requested
signal leave_requested

const TABS: Array[String] = ["Motion", "Jiggle", "Face", "Outfit", "View"]
const MOOD_PRESETS := {"Neutral": {}, "Happy": {"joy": 1.0}, "Shy joy": {"joy": 0.7, "doubt": 0.75}, "Rage": {"anger": 1.0, "surprise": 0.15},
	"Sad": {"sadness": 0.9}, "Surprised": {"surprise": 1.0, "joy": 0.2}, "Suspicious": {"anger": 0.35, "doubt": 0.65}}
const PANEL := Color(16.0 / 255.0, 17.0 / 255.0, 22.0 / 255.0, 0.78)
const LINE := Color(1.0, 1.0, 1.0, 0.08)
const TEXT := Color("eceef2")
const MUTED := Color("9aa0ad")
const ACCENT := Color("e8793e")
const INK := Color("1a0f08")
const SETTINGS_PATH := "user://lab.cfg"

var main: Main
var panel: PanelContainer
var pages := {}
var tab_buttons := {}
var clip_buttons := {}
var garment_buttons := {}
var mood_buttons := {}
var mood_sliders := {}
var hint: Label
var controls: Label
var pause: Control
var loading: ColorRect


func build(owner_main: Main, clips: PackedStringArray, garments: Array) -> void:
	main = owner_main
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.theme = _theme()
	add_child(root)
	panel = PanelContainer.new()
	panel.position = Vector2(12, 12)
	panel.custom_minimum_size = Vector2(272, 0)
	panel.add_theme_stylebox_override("panel", _box(PANEL, 12, 12))
	root.add_child(panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 6)
	panel.add_child(column)
	var title := Label.new()
	title.text = "Jiggle Lab"
	title.add_theme_font_size_override("font_size", 16)
	column.add_child(title)
	var play := _button("▶ Play as Sigrid", func() -> void: play_requested.emit())
	play.add_theme_stylebox_override("normal", _box(ACCENT, 7, 6))
	play.add_theme_color_override("font_color", INK)
	column.add_child(play)
	var tabs := HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 2)
	column.add_child(tabs)
	for tab in TABS:
		var button := _chip(tab, false, func(_on: bool) -> void: show_tab(tab))
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tabs.add_child(button)
		tab_buttons[tab] = button
		var page := VBoxContainer.new()
		page.add_theme_constant_override("separation", 4)
		column.add_child(page)
		pages[tab] = page

	var motion: VBoxContainer = pages["Motion"]
	_header(motion, "Animation")
	var clip_flow := _flow(motion)
	for clip in clips:
		var button := _chip(clip, false, func(_on: bool) -> void: main.play_clip(clip))
		clip_flow.add_child(button)
		clip_buttons[clip] = button
	_slider(motion, "Speed", 0.1, 2.0, 0.05, 1.0, func(v: float) -> void: main.character.set_speed(v))
	_slider(motion, "Time", 0.05, 1.0, 0.05, 1.0, func(v: float) -> void: Engine.time_scale = v)
	_header(motion, "Kick it")
	var kicks := _flow(motion)
	kicks.add_child(_button("Hop", func() -> void: main.character.springs.kick(Vector3(0.0, -1.6, 0.0))))
	kicks.add_child(_button("Slap", func() -> void: main.character.springs.kick(main.character.global_basis * Vector3(0.0, 0.5, 2.4), "glute")))
	kicks.add_child(_button("Shake", func() -> void: main.shake()))
	kicks.add_child(_button("Reset springs", func() -> void: main.character.reset()))
	_note(motion, "Click the body to poke it.")

	var jiggle: VBoxContainer = pages["Jiggle"]
	_header(jiggle, "Springs")
	_slider(jiggle, "Amount", 0.0, 2.0, 0.05, Lab.strength, func(v: float) -> void: Lab.strength = v)
	_slider(jiggle, "Softness", 0.4, 2.0, 0.05, Lab.softness, func(v: float) -> void: Lab.softness = v)
	_slider(jiggle, "Bounciness", 0.2, 2.0, 0.05, Lab.bounce, func(v: float) -> void: Lab.bounce = v)
	_slider(jiggle, "Gravity", 0.0, 2.0, 0.05, Lab.gravity, func(v: float) -> void: Lab.gravity = v)
	_header(jiggle, "Skin ripple")
	_slider(jiggle, "Amount", 0.0, 2.0, 0.05, Lab.flesh, func(v: float) -> void: Lab.flesh = v)
	_slider(jiggle, "Rate", 2.0, 9.0, 0.1, Lab.flesh_frequency, func(v: float) -> void: Lab.flesh_frequency = v)
	_slider(jiggle, "Flow", 0.0, 1.5, 0.05, Lab.flesh_coupling, func(v: float) -> void: Lab.flesh_coupling = v)
	_header(jiggle, "Regions")
	var regions := _flow(jiggle)
	for region: String in Lab.REGIONS:
		regions.add_child(_chip(Lab.REGIONS[region], true, func(on: bool) -> void: Lab.regions[region] = on))

	var face: VBoxContainer = pages["Face"]
	_header(face, "Mood")
	var moods := _flow(face)
	for preset: String in MOOD_PRESETS:
		var button := _chip(preset, false, func(_on: bool) -> void: set_mood(MOOD_PRESETS[preset], preset))
		moods.add_child(button)
		mood_buttons[preset] = button
	for mood in Lab.MOODS:
		mood_sliders[mood] = _slider(face, mood.capitalize(), 0.0, 1.0, 0.05, 0.0, func(v: float) -> void:
			Lab.mood[mood] = v
			for button: Button in mood_buttons.values():
				button.set_pressed_no_signal(false))
	_header(face, "Eyes")
	face.add_child(_check("Eye contact", Lab.eye_contact, func(on: bool) -> void: Lab.eye_contact = on))
	_note(face, "Mood shapes the face, breathing, gaze, blinking and micro-expressions. Effort from the animation adds on top.")

	var outfit: VBoxContainer = pages["Outfit"]
	_header(outfit, "Outfits")
	var outfits := _flow(outfit)
	for name: String in Character.OUTFITS:
		outfits.add_child(_button(name, func() -> void: main.dress(name)))
	_header(outfit, "Pieces")
	var pieces := _flow(outfit)
	for garment: String in garments:
		var button := _chip(garment, false, func(on: bool) -> void: main.wear(garment, on))
		pieces.add_child(button)
		garment_buttons[garment] = button

	var view: VBoxContainer = pages["View"]
	_header(view, "Camera")
	var cameras := _flow(view)
	for preset: String in main.CAMERAS:
		cameras.add_child(_button(preset, func() -> void: main.set_camera(preset)))
	var camera_row := HBoxContainer.new()
	camera_row.add_child(_check("Turntable", false, func(on: bool) -> void: main.camera.autorotate = on))
	camera_row.add_child(_check("Follow body", false, func(on: bool) -> void: main.set_follow(on)))
	view.add_child(camera_row)
	_header(view, "Rendering")
	_slider(view, "Skin scatter", 0.0, 1.5, 0.05, Lab.scatter, func(v: float) -> void: Lab.scatter = v)
	var render_row := HBoxContainer.new()
	render_row.add_child(_check("AO", true, func(on: bool) -> void: main.environment.ssao_enabled = on))
	render_row.add_child(_check("DOF", false, func(on: bool) -> void: main.set_depth_of_field(on)))
	render_row.add_child(_check("Faceted", false, func(on: bool) -> void: main.character.set_faceted(on)))
	view.add_child(render_row)
	var extra_row := HBoxContainer.new()
	extra_row.add_child(_check("Hair", true, func(on: bool) -> void: main.character.hair.visible = on))
	extra_row.add_child(_check("Springs", false, func(on: bool) -> void: main.character.springs.show_markers(on)))
	view.add_child(extra_row)

	hint = _badge(root, "drag: orbit · wheel: zoom · click: poke")
	hint.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT, Control.PRESET_MODE_MINSIZE, 12)
	controls = _badge(root, "WASD move · Shift run · Ctrl/C crouch · Space jump · F punch · V/F5 camera · wheel zoom · Esc free mouse")
	controls.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM, Control.PRESET_MODE_MINSIZE, 14)
	controls.visible = false
	pause = ColorRect.new()
	(pause as ColorRect).color = Color(10.0 / 255.0, 11.0 / 255.0, 14.0 / 255.0, 0.35)
	pause.set_anchors_preset(Control.PRESET_FULL_RECT)
	pause.visible = false
	pause.gui_input.connect(func(event: InputEvent) -> void:
		if event is InputEventMouseButton and event.pressed:
			resume_requested.emit())
	root.add_child(pause)
	var card := PanelContainer.new()
	card.add_theme_stylebox_override("panel", _box(PANEL, 12, 16))
	card.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	card.grow_horizontal = Control.GROW_DIRECTION_BOTH
	card.grow_vertical = Control.GROW_DIRECTION_BOTH
	pause.add_child(card)
	var card_column := VBoxContainer.new()
	card_column.alignment = BoxContainer.ALIGNMENT_CENTER
	card.add_child(card_column)
	var paused := Label.new()
	paused.text = "Paused"
	paused.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	paused.add_theme_font_size_override("font_size", 18)
	card_column.add_child(paused)
	var buttons := HBoxContainer.new()
	buttons.alignment = BoxContainer.ALIGNMENT_CENTER
	var resume := _button("Resume", func() -> void: resume_requested.emit())
	resume.add_theme_stylebox_override("normal", _box(ACCENT, 7, 6))
	resume.add_theme_color_override("font_color", INK)
	buttons.add_child(resume)
	buttons.add_child(_button("Back to lab", func() -> void: leave_requested.emit()))
	card_column.add_child(buttons)
	var tip := Label.new()
	tip.text = "Click the scene to capture the mouse again."
	tip.add_theme_color_override("font_color", MUTED)
	card_column.add_child(tip)

	loading = ColorRect.new()
	loading.color = Color("2a2d35")
	loading.set_anchors_preset(Control.PRESET_FULL_RECT)
	var loading_label := Label.new()
	loading_label.text = "Loading character…"
	loading_label.add_theme_color_override("font_color", MUTED)
	loading_label.add_theme_font_size_override("font_size", 16)
	loading_label.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	loading_label.grow_horizontal = Control.GROW_DIRECTION_BOTH
	loading_label.grow_vertical = Control.GROW_DIRECTION_BOTH
	loading.add_child(loading_label)
	root.add_child(loading)
	var config := ConfigFile.new()
	config.load(SETTINGS_PATH)
	show_tab(config.get_value("lab", "tab", "Motion"))


func show_tab(tab: String) -> void:
	for name: String in pages:
		pages[name].visible = name == tab
		tab_buttons[name].set_pressed_no_signal(name == tab)
	var config := ConfigFile.new()
	config.set_value("lab", "tab", tab)
	config.save(SETTINGS_PATH)


func mark_clip(clip: String) -> void:
	for name: String in clip_buttons:
		clip_buttons[name].set_pressed_no_signal(name == clip)


func mark_garment(garment: String, on: bool) -> void:
	garment_buttons[garment].set_pressed_no_signal(on)


func set_mood(values: Dictionary, preset := "") -> void:
	for mood in Lab.MOODS:
		Lab.mood[mood] = values.get(mood, 0.0)
		mood_sliders[mood].value = Lab.mood[mood]
	for name: String in mood_buttons:
		mood_buttons[name].set_pressed_no_signal(name == preset)


func set_playing(on: bool) -> void:
	panel.visible = not on
	hint.visible = not on
	controls.visible = on
	pause.visible = false


func set_loading(on: bool) -> void:
	loading.visible = on


func set_paused(on: bool) -> void:
	pause.visible = on


func _theme() -> Theme:
	var theme := Theme.new()
	theme.default_font_size = 13
	theme.set_color("font_color", "Label", TEXT)
	theme.set_color("font_color", "Button", TEXT)
	theme.set_color("font_hover_color", "Button", TEXT)
	theme.set_color("font_pressed_color", "Button", INK)
	theme.set_color("font_hover_pressed_color", "Button", INK)
	theme.set_color("font_focus_color", "Button", TEXT)
	theme.set_stylebox("normal", "Button", _box(Color(1, 1, 1, 0.07), 7, 5, LINE))
	theme.set_stylebox("hover", "Button", _box(Color(1, 1, 1, 0.14), 7, 5, LINE))
	theme.set_stylebox("pressed", "Button", _box(ACCENT, 7, 5, ACCENT))
	theme.set_stylebox("hover_pressed", "Button", _box(ACCENT.lightened(0.1), 7, 5, ACCENT))
	theme.set_stylebox("focus", "Button", StyleBoxEmpty.new())
	theme.set_color("font_color", "CheckBox", TEXT)
	theme.set_color("font_hover_color", "CheckBox", TEXT)
	theme.set_color("font_pressed_color", "CheckBox", TEXT)
	theme.set_color("font_hover_pressed_color", "CheckBox", TEXT)
	for state in ["normal", "hover", "pressed", "hover_pressed", "focus"]:
		theme.set_stylebox(state, "CheckBox", StyleBoxEmpty.new())
	var groove := _box(Color(1, 1, 1, 0.12), 3, 0)
	groove.content_margin_top = 2
	groove.content_margin_bottom = 2
	theme.set_stylebox("slider", "HSlider", groove)
	theme.set_stylebox("grabber_area", "HSlider", _box(ACCENT, 3, 0))
	theme.set_stylebox("grabber_area_highlight", "HSlider", _box(ACCENT, 3, 0))
	return theme


func _box(color: Color, radius: int, padding: int, border := Color(0, 0, 0, 0)) -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = color
	box.set_corner_radius_all(radius)
	box.set_content_margin_all(padding)
	if border.a > 0.0:
		box.border_color = border
		box.set_border_width_all(1)
	return box


func _header(parent: Control, text: String) -> void:
	var label := Label.new()
	label.text = text.to_upper()
	label.add_theme_font_size_override("font_size", 11)
	label.add_theme_color_override("font_color", MUTED)
	parent.add_child(label)


func _note(parent: Control, text: String) -> void:
	var label := Label.new()
	label.text = text
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.custom_minimum_size = Vector2(248, 0)
	label.add_theme_font_size_override("font_size", 11)
	label.add_theme_color_override("font_color", MUTED)
	parent.add_child(label)


func _flow(parent: Control) -> HFlowContainer:
	var flow := HFlowContainer.new()
	flow.add_theme_constant_override("h_separation", 5)
	flow.add_theme_constant_override("v_separation", 5)
	parent.add_child(flow)
	return flow


func _button(text: String, action: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.focus_mode = Control.FOCUS_NONE
	button.pressed.connect(action)
	return button


func _chip(text: String, on: bool, action: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.toggle_mode = true
	button.button_pressed = on
	button.focus_mode = Control.FOCUS_NONE
	button.toggled.connect(action)
	return button


func _check(text: String, on: bool, action: Callable) -> CheckBox:
	var box := CheckBox.new()
	box.text = text
	box.button_pressed = on
	box.focus_mode = Control.FOCUS_NONE
	box.toggled.connect(action)
	return box


func _slider(parent: Control, text: String, low: float, high: float, step: float, value: float, action: Callable) -> HSlider:
	var row := HBoxContainer.new()
	var label := Label.new()
	label.text = text
	label.custom_minimum_size = Vector2(84, 0)
	row.add_child(label)
	var slider := HSlider.new()
	slider.min_value = low
	slider.max_value = high
	slider.step = step
	slider.value = value
	slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	slider.focus_mode = Control.FOCUS_NONE
	row.add_child(slider)
	var shown := Label.new()
	shown.text = str(value)
	shown.custom_minimum_size = Vector2(32, 0)
	shown.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	shown.add_theme_color_override("font_color", MUTED)
	row.add_child(shown)
	slider.value_changed.connect(func(v: float) -> void:
		shown.text = str(snappedf(v, step))
		action.call(v))
	parent.add_child(row)
	return slider


func _badge(parent: Control, text: String) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_stylebox_override("normal", _box(PANEL, 8, 7, LINE))
	label.add_theme_color_override("font_color", MUTED)
	parent.add_child(label)
	return label
