shader_type spatial;
render_mode unshaded, cull_back;

uniform sampler2D reflection : source_color, filter_linear, repeat_disable;
uniform vec3 tint : source_color = vec3(0.788, 0.812, 0.824);

void fragment() {
	ALBEDO = texture(reflection, vec2(1.0 - UV.x, UV.y)).rgb * tint;
}
