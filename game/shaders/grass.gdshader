shader_type spatial;
render_mode cull_disabled;

uniform sampler2D tints : filter_nearest, repeat_disable;
uniform float tint_range = 1.25;

varying vec3 blade;

void vertex() {
	vec2 root = MODEL_MATRIX[3].xz;
	float gust = sin(TIME * 1.6 + root.x * 0.45 + root.y * 0.3) + 0.5 * sin(TIME * 2.9 + root.x * 1.3);
	VERTEX.xz += vec2(0.7, 0.4) * gust * 0.06 * VERTEX.y / 0.3;
	int width = textureSize(tints, 0).x;
	blade = COLOR.rgb * texelFetch(tints, ivec2(INSTANCE_ID % width, INSTANCE_ID / width), 0).rgb * tint_range;
}

void fragment() {
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	ALBEDO = blade;
	ROUGHNESS = 0.9;
}
