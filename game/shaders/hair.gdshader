shader_type spatial;
render_mode cull_back;

#include "res://shaders/faceted.gdshaderinc"

uniform sampler2D albedo : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform bool helmet = false;
uniform vec3 crown = vec3(0.0);

void vertex() {
	if (helmet && CUSTOM0.x < 1.0) {
		VERTEX = crown + (VERTEX - crown) * CUSTOM0.x;
	}
}

void fragment() {
	NORMAL = facet(NORMAL, VERTEX, VIEW);
	ALBEDO = texture(albedo, UV).rgb;
	ROUGHNESS = 0.55;
}
