shader_type spatial;
render_mode cull_back, depth_draw_opaque;

#include "res://shaders/push.gdshaderinc"
#include "res://shaders/faceted.gdshaderinc"

uniform sampler2D albedo : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float scatter = 0.45;
uniform sampler2D flesh_state : filter_nearest, repeat_disable;
uniform vec2 flesh_size = vec2(1.0);
uniform int flesh_width = 1;
uniform float flesh_amount = 1.0;
uniform int worn_hide = 0;
uniform int worn_cover = 0;
uniform vec2 tension = vec2(0.0);
uniform float tendon_depth = 0.0045;

const float RIPPLE_LIMIT = 0.012;

varying float hidden;

void vertex() {
	hidden = (int(CUSTOM0.y) & worn_hide) != 0 ? 1.0 : 0.0;
	int slot = int(CUSTOM0.x);
	if (slot >= 0) {
		vec2 cell = vec2(float(slot % flesh_width), float(slot / flesh_width));
		vec3 ripple = textureLod(flesh_state, (cell + 0.5) / flesh_size, 0.0).xyz;
		float size = length(ripple);
		float covered = (int(CUSTOM0.z) & worn_cover) != 0 ? 0.0 : 1.0;
		float scale = covered * flesh_amount * CUSTOM1.z * (size > 1e-9 ? RIPPLE_LIMIT * tanh(size / RIPPLE_LIMIT) / size : 0.0);
		vec3 pushed = contact(VERTEX, int(CUSTOM0.w));
		VERTEX += ripple * scale + pushed + NORMAL * tendon_depth * (tension.x * CUSTOM1.x + tension.y * CUSTOM1.y);
	}
}

void fragment() {
	if (hidden > 0.999) {
		discard;
	}
	vec3 color = texture(albedo, UV).rgb;
	NORMAL = facet(NORMAL, VERTEX, VIEW);
	ALBEDO = color * mix(vec3(1.0), vec3(1.04, 0.97, 0.94), scatter * 0.5);
	ROUGHNESS = 0.6;
	SPECULAR = 0.25;
	RIM = 0.35;
	RIM_TINT = 0.6;
	float facing = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
	EMISSION = color * vec3(1.0, 0.38, 0.24) * scatter * (0.55 * pow(1.0 - facing, 2.5) + 0.12 * (1.0 - facing));
}
