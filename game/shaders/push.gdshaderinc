uniform vec3 pusher_head[8];
uniform vec3 pusher_axis[8];
uniform float pusher_from[8];
uniform float pusher_radius[8];

vec3 contact(vec3 point, int exempt) {
	vec3 out_offset = vec3(0.0);
	for (int i = 0; i < 8; i++) {
		if (((exempt >> i) & 1) != 0) {
			continue;
		}
		vec3 axis = pusher_axis[i];
		vec3 q = point + out_offset - pusher_head[i];
		float t = clamp(dot(q, axis) / dot(axis, axis), pusher_from[i], 1.0);
		vec3 away = q - axis * t;
		float d2 = dot(away, away);
		float r = pusher_radius[i];
		if (d2 < r * r && d2 > 1e-12) {
			float d = sqrt(d2);
			out_offset += away * (r - d) / d;
		}
	}
	return out_offset;
}
