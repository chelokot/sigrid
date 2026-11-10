shader_type sky;

uniform vec3 horizon : source_color;
uniform vec3 zenith : source_color;
uniform vec3 ground : source_color;
uniform vec3 sun = vec3(0.0, 1.0, 0.0);

void sky() {
	float up = clamp(EYEDIR.y, 0.0, 1.0);
	vec3 color = mix(horizon, zenith, pow(up, 0.6));
	if (AT_CUBEMAP_PASS && EYEDIR.y < 0.0) {
		color = mix(horizon, ground, smoothstep(0.0, 0.25, -EYEDIR.y));
	}
	float glow = pow(max(dot(EYEDIR, sun), 0.0), 24.0);
	COLOR = color + vec3(1.0, 0.82, 0.6) * glow * 0.55;
}
