export const noise = /* glsl */ `
float hash1(float n) { return fract(sin(n) * 43758.5453); }
float hash2(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec2 hash22(vec2 p) { vec3 q = fract(vec3(p.xyx) * vec3(.1031, .1030, .0973)); q += dot(q, q.yzx + 33.33); return fract((q.xx + q.yz) * q.zy); }
float hash3(vec3 p) { p = fract(p * .1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
vec3 hash33(vec3 p) { p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.xxy + p.yxx) * p.zyx); }
float vnoise(vec3 p) {
  vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash3(i), hash3(i + vec3(1,0,0)), f.x), mix(hash3(i + vec3(0,1,0)), hash3(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(hash3(i + vec3(0,0,1)), hash3(i + vec3(1,0,1)), f.x), mix(hash3(i + vec3(0,1,1)), hash3(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float vnoise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash2(i), hash2(i + vec2(1,0)), f.x), mix(hash2(i + vec2(0,1)), hash2(i + vec2(1,1)), f.x), f.y); }
float fbm(vec3 p) { float a = .5, s = 0.; for (int i = 0; i < 5; i++) { s += a * vnoise(p); p = p * 2.03 + 17.1; a *= .5; } return s; }
float fbm(vec2 p) { float a = .5, s = 0.; for (int i = 0; i < 5; i++) { s += a * vnoise(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p + 7.3; a *= .5; } return s; }
vec2 cells(vec2 p) { vec2 i = floor(p), f = fract(p); float a = 9., b = 9.;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 g = vec2(x, y); float d = length(g + hash22(i + g) - f); if (d < a) { b = a; a = d; } else if (d < b) b = d; }
  return vec2(a, b); }
vec3 cells(vec3 p) { vec3 i = floor(p), f = fract(p); float a = 9., b = 9., id = 0.;
  for (int z = -1; z <= 1; z++) for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec3 g = vec3(x, y, z); float d = length(g + hash33(i + g) - f); if (d < a) { b = a; a = d; id = hash3(i + g + 3.7); } else if (d < b) b = d; }
  return vec3(a, b, id); }
`;

export const bump = /* glsl */ `
float resolved(vec3 at, float wave) { return clamp(1.6 - 4. * max(length(dFdx(at)), length(dFdy(at))) / wave, 0., 1.); }
vec3 bumped(vec3 n, vec3 viewPosition, float h, float facing) {
  vec3 sx = dFdx(viewPosition), sy = dFdy(viewPosition);
  vec3 r1 = cross(sy, n), r2 = cross(n, sx);
  float det = dot(sx, r1) * facing;
  vec3 g = sign(det) * (dFdx(h) * r1 + dFdy(h) * r2);
  return normalize(abs(det) * n - g);
}
`;

export const knot = /* glsl */ `
vec3 plait(vec2 p, float strands) {
  float height = 0., mask = 0., id = 0.;
  for (float k = 0.; k < 3.; k++) {
    if (k >= strands) break;
    float phase = p.x + k * 6.28318 / strands;
    float y = .62 * sin(phase);
    float slope = .62 * cos(phase);
    float d = abs(p.y - y) / sqrt(1. + slope * slope);
    float over = .5 + .5 * sin(2. * phase + .4);
    float body = smoothstep(.27, .20, d);
    float h = body * (.45 + .55 * over) * (1. - .55 * smoothstep(.0, .24, d) * smoothstep(.0, .24, d)) - .16 * body * smoothstep(.035, .0, abs(d - .10));
    if (h > height) { height = h; id = k; }
    mask = max(mask, body);
  }
  return vec3(height, mask, id);
}
`;
