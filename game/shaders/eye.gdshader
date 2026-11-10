shader_type spatial;

uniform sampler2D albedo : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 eye_centre;
uniform vec3 eye_axis = vec3(0.0, 0.0, 1.0);
uniform float eye_pupil = 13.5;
uniform float dilation = 1.0;

varying vec3 local;

void vertex() {
	local = CUSTOM0.xyz;
}

void fragment() {
	float angle = degrees(acos(clamp(dot(normalize(local - eye_centre), eye_axis), -1.0, 1.0)));
	float pupil = eye_pupil * dilation;
	ALBEDO = mix(texture(albedo, UV).rgb, vec3(0.012, 0.01, 0.01), 1.0 - smoothstep(pupil - 0.5, pupil + 0.5, angle));
	ROUGHNESS = 0.25;
	CLEARCOAT = 1.0;
	CLEARCOAT_ROUGHNESS = 0.02;
}
