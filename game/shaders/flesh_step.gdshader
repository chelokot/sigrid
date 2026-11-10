shader_type canvas_item;
render_mode unshaded, blend_disabled;

uniform sampler2D state : filter_nearest, repeat_disable;
uniform sampler2D bind : filter_nearest, repeat_disable;
uniform sampler2D bones : filter_nearest, repeat_disable;
uniform sampler2D weights : filter_nearest, repeat_disable;
uniform sampler2D links : filter_nearest, repeat_disable;
uniform sampler2D neighbors : filter_nearest, repeat_disable;
uniform sampler2D skin : filter_nearest, repeat_disable;
uniform int width = 1;
uniform int count = 0;
uniform vec2 size = vec2(1.0);
uniform float step_time = 0.0083;
uniform float frequency = 4.5;
uniform float damping = 0.22;
uniform float coupling = 0.9;
uniform float frame_time = 0.016;
uniform float previous_time = 0.016;
uniform vec4 poke = vec4(0.0);
uniform vec3 poke_direction = vec3(0.0);
uniform bool reset = false;

const float MAX_ACCELERATION = 60.0;

vec3 read(ivec2 cell) {
	return textureLod(state, (vec2(cell) + 0.5) / size, 0.0).xyz;
}

vec3 skinned(vec3 rest, vec4 bone, vec4 weight, int frame) {
	vec3 result = vec3(0.0);
	for (int k = 0; k < 4; k++) {
		int row = int(bone[k]);
		vec4 x = texelFetch(skin, ivec2(frame * 3, row), 0);
		vec4 y = texelFetch(skin, ivec2(frame * 3 + 1, row), 0);
		vec4 z = texelFetch(skin, ivec2(frame * 3 + 2, row), 0);
		vec4 p = vec4(rest, 1.0);
		result += weight[k] * vec3(dot(x, p), dot(y, p), dot(z, p));
	}
	return result;
}

void fragment() {
	ivec2 pixel = ivec2(floor(UV * size));
	bool velocity_half = pixel.x >= width;
	ivec2 cell = ivec2(pixel.x - (velocity_half ? width : 0), pixel.y);
	int index = cell.y * width + cell.x;
	if (reset || index >= count) {
		COLOR = vec4(0.0, 0.0, 0.0, 1.0);
	} else {
		vec3 offset = read(cell);
		vec3 velocity = read(cell + ivec2(width, 0));
		vec4 rest = texelFetch(bind, cell, 0);
		vec4 bone = texelFetch(bones, cell, 0);
		vec4 weight = texelFetch(weights, cell, 0);
		vec3 now = skinned(rest.xyz, bone, weight, 0);
		vec3 before = skinned(rest.xyz, bone, weight, 1);
		vec3 earlier = skinned(rest.xyz, bone, weight, 2);
		vec3 acceleration = clamp(((now - before) / frame_time - (before - earlier) / previous_time) / frame_time, -MAX_ACCELERATION, MAX_ACCELERATION);
		vec4 link = texelFetch(links, cell, 0);
		int first = int(link.x);
		int total = int(link.y);
		vec3 sum = vec3(0.0);
		for (int e = 0; e < total; e++) {
			int neighbor = int(texelFetch(neighbors, ivec2((first + e) % width, (first + e) / width), 0).r);
			sum += read(ivec2(neighbor % width, neighbor / width));
		}
		vec3 spread = total > 0 ? sum / float(total) - offset : vec3(0.0);
		float omega = 2.0 * PI * frequency * (1.35 - 0.45 * rest.w);
		float k = omega * omega;
		if (poke.w > 0.0) {
			vec3 delta = now - poke.xyz;
			velocity += poke_direction * exp(-dot(delta, delta) / (0.06 * 0.06)) * poke.w;
		}
		velocity += (-k * offset + coupling * k * spread - 2.0 * damping * omega * velocity - 0.5 * acceleration) * step_time;
		offset += velocity * step_time;
		COLOR = vec4(velocity_half ? velocity : offset, 1.0);
	}
}
