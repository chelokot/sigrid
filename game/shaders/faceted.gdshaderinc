uniform bool faceted = false;

vec3 facet(vec3 normal, vec3 vertex, vec3 view) {
	if (!faceted) {
		return normal;
	}
	vec3 flat_normal = normalize(cross(dFdx(vertex), dFdy(vertex)));
	return dot(flat_normal, view) < 0.0 ? -flat_normal : flat_normal;
}
