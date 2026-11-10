shader_type spatial;
render_mode cull_back;

#include "res://shaders/push.gdshaderinc"
#include "res://shaders/faceted.gdshaderinc"

uniform sampler2D albedo : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform bool pushing = false;

void vertex() {
	if (pushing) {
		VERTEX += contact(VERTEX, int(CUSTOM0.x));
	}
}

void fragment() {
	NORMAL = facet(NORMAL, VERTEX, VIEW);
	ALBEDO = texture(albedo, UV).rgb;
	ROUGHNESS = 0.7;
}
