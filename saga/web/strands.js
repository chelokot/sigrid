import * as THREE from "three";
import { noise } from "./glsl.js";
import { SEAM } from "./skin.js";

const ROW = 128;

function shuffled(count) {
  const order = Uint32Array.from({ length: count }, (_, i) => i);
  let seed = 7;
  for (let i = count - 1; i > 0; i--) {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    const j = Math.floor((seed / 4294967296) * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  return order;
}

const vertex = /* glsl */ `
precision highp float;
uniform highp sampler2D points, binding, boneTexture;
uniform float thickness, minimum, density, time, sway;
uniform vec2 screen; uniform mat4 shadowEye; uniform vec3 windDirection;
in vec4 strand;
#ifdef FACE
uniform highp sampler2D deltas; uniform float morphs[MORPHS]; uniform vec2 sides[MORPHS]; in float upper;
#endif
out vec3 vWorld, vTangent, vSide; out vec4 vData; out float vAlong, vAcross;
${noise}
mat4 bone(float i) { int s = textureSize(boneTexture, 0).x; int j = int(i + .5) * 4; int x = j % s, y = j / s;
  return mat4(texelFetch(boneTexture, ivec2(x, y), 0), texelFetch(boneTexture, ivec2(x + 1, y), 0), texelFetch(boneTexture, ivec2(x + 2, y), 0), texelFetch(boneTexture, ivec2(x + 3, y), 0)); }
vec3 place(int k, out float light) {
  ivec2 at = ivec2((gl_InstanceID % ${ROW}) * STRAND_POINTS + k, gl_InstanceID / ${ROW});
  vec3 p = texelFetch(points, at, 0).xyz; vec4 b = texelFetch(binding, at, 0);
  float t = float(k) / float(STRAND_POINTS - 1);
  #ifdef FACE
  vec3 move = vec3(0.); float left = smoothstep(-SEAM, SEAM, p.x), lid = mix(sides[0].y, sides[0].x, left);
  for (int i = 0; i < MORPHS; i++) if (morphs[i] != 0.) move += mix(sides[i].y, sides[i].x, left) * texelFetch(deltas, ivec2(i, gl_InstanceID), 0).xyz;
  p += move;
  if (strand.w < .5 && upper > .5) p += vec3(0., -1., .12) * lid * t * t * .0055;
  #endif
  light = b.w;
  vec4 w = bone(b.x) * vec4(p, 1.) * (1. - b.z);
  if (b.z > 0.) w += bone(b.y) * vec4(p, 1.) * b.z;
  float flutter = vnoise(w.xyz * 14. + vec3(time * 2.2, strand.x * 3., -time * 1.6)) - .45;
  w.xyz += windDirection * flutter * sway * t * t * (.35 + strand.x * .65);
  return w.xyz;
}
void main() {
  int k = int(position.x + .5); float light, other;
  vec3 p = place(k, light);
  vec3 t = k == 0 ? place(1, other) - p : k == STRAND_POINTS - 1 ? p - place(k - 1, other) : place(k + 1, other) - place(k - 1, other);
  t = normalize(t + vec3(1e-7));
  float along = float(k) / float(STRAND_POINTS - 1);
  #ifdef DEPTH
  vec3 toEye = normalize(vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]));
  #else
  vec3 toEye = normalize(cameraPosition - p);
  #endif
  vec3 side = normalize(cross(t, toEye));
  float width = thickness * strand.y * density * (.75 + .5 * strand.x) * mix(1., pow(1. - along, .65), strand.z) * mix(.30, 1., smoothstep(0., .16, along));
  #ifdef FACE
  width = (strand.w < .5 ? .000066 : strand.w < 1.5 ? .000044 : .000005) * pow(1. - along * .92, .8);
  #endif
  #ifndef DEPTH
  float pixel = 2. * distance(cameraPosition, p) / (projectionMatrix[1][1] * screen.y);
  #ifdef FACE
  width = max(width, pixel * (strand.w < .5 ? .11 : strand.w < 1.5 ? .15 : .035));
  #else
  width = max(width, pixel * minimum);
  #endif
  #endif
  p += side * position.y * width;
  vWorld = p; vTangent = t; vSide = side; vData = vec4(strand.x, light, strand.z, strand.w); vAlong = along; vAcross = position.y;
  gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.);
}`;

export const lighting = /* glsl */ `
#include <packing>
#define saturate(a) clamp(a, 0., 1.)
uniform vec3 sunDirection, sunColor, skyDirection, skyColor, ambientUp, ambientSide, ambientDown, fogColor, glowColor, firePosition, fireColor;
uniform sampler2D sunMap, skyMap; uniform mat4 sunMatrix, skyMatrix; uniform float fogDensity;
float gather(sampler2D map, mat4 m, vec3 p, float softness, float extinction) {
  vec4 c = m * vec4(p, 1.); c.xyz /= c.w;
  if (any(lessThan(c.xyz, vec3(0.))) || any(greaterThan(c.xyz, vec3(1.)))) return 1.;
  vec2 texel = softness / vec2(textureSize(map, 0)); float s = 0., metres = 1. / length(vec3(m[0][2], m[1][2], m[2][2]));
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { float gap = max(c.z - unpackRGBAToDepth(texture(map, c.xy + vec2(x, y) * texel)) , 0.) * metres; s += exp(-max(gap - .004, 0.) * extinction); }
  return s / 9.;
}
vec3 ambient(vec3 n) { return n.y > 0. ? mix(ambientSide, ambientUp, n.y) : mix(ambientSide, ambientDown, -n.y); }
vec3 fogged(vec3 color, vec3 p) { vec3 d = p - cameraPosition; float l = length(d); float f = 1. - exp(-l * fogDensity); float g = .8 * pow(max(dot(d / l, sunDirection), 0.), 9.); return mix(color, fogColor + glowColor * g, f); }
`;

const hair = /* glsl */ `
precision highp float;
in vec3 vWorld, vTangent, vSide; in vec4 vData; in float vAlong, vAcross;
out vec4 outColor;
uniform vec3 rootColor, midColor, tipColor; uniform float gloss, extinction, frost;
${lighting}
${noise}
float lobe(vec3 t, vec3 h, float e) { float d = dot(t, h); return pow(max(1. - d * d, 0.), e * .5); }
void main() {
  vec3 v = normalize(cameraPosition - vWorld), t = normalize(vTangent);
  vec3 n = normalize(cross(vSide, t)); n = dot(n, v) < 0. ? -n : n;
  n = normalize(n + vSide * vAcross * .85);
  float seed = vData.x, open = vData.y;
  vec3 color; float shine = gloss;
  #ifdef FUR
  float pale = smoothstep(.25, .95, vAlong + (seed - .5) * .5);
  color = mix(rootColor, midColor, smoothstep(0., .45, vAlong)); color = mix(color, tipColor, pale);
  color *= .72 + .5 * seed; if (seed > .86) color = mix(color, tipColor * 1.1, .6);
  float occluded = mix(.10, 1., smoothstep(0., .75, vAlong)) * mix(.45, 1., open);
  #elif defined(FACE)
  color = vData.w < .5 ? vec3(.012, .006, .004) : vData.w < 1.5 ? mix(vec3(.105, .044, .024), vec3(.19, .080, .042), seed) : vec3(.42, .27, .19);
  float occluded = 1.; shine *= vData.w < .5 ? .25 : vData.w < 1.5 ? .35 : .5;
  #else
  float melt = clamp(vAlong * .9 + (seed - .5) * .35, 0., 1.);
  color = mix(rootColor, midColor, smoothstep(.0, .30, melt)); color = mix(color, tipColor, smoothstep(.45, 1.05, melt) * .75);
  color *= 1. + .17 * clamp(vData.w, -1.6, 1.6); color *= .78 + .44 * hash1(seed * 91.7);
  if (seed > .972) color = mix(color, tipColor * 1.35, .55);
  float occluded = mix(.16, 1., smoothstep(.0, .62, open));
  #endif
  float snow = frost * smoothstep(.55, 1., vAlong) * step(.55, hash1(seed * 13.1 + floor(vAlong * 9.)));
  color = mix(color, vec3(.8), snow * .65);
  vec3 result = vec3(0.);
  for (int i = 0; i < 2; i++) {
    vec3 l = i == 0 ? sunDirection : skyDirection, c = i == 0 ? sunColor : skyColor;
    float shade = i == 0 ? gather(sunMap, sunMatrix, vWorld + n * .001, 1.4, extinction) : gather(skyMap, skyMatrix, vWorld + n * .001, 2., extinction * .6);
    vec3 h = normalize(l + v);
    float tl = dot(t, l), wrap = sqrt(max(1. - tl * tl, 0.));
    float diffuse = wrap * mix(1., saturate(dot(n, l) * .6 + .4), .55) * .34;
    vec3 shifted1 = normalize(t + n * (.10 + .08 * (seed - .5))), shifted2 = normalize(t - n * (.12 + .10 * (seed - .5)));
    float facing = saturate(dot(n, l) * .8 + .35);
    float primary = lobe(shifted1, h, 150.) * facing, secondary = lobe(shifted2, h, 34.) * facing;
    float sparkle = .55 + .9 * hash1(seed * 57.);
    float back = pow(saturate(dot(-v, l)), 5.) * wrap;
    vec3 lit = color * diffuse + shine * (vec3(.115) * primary + color * .85 * secondary * sparkle);
    #ifndef FACE
    lit += color * back * TRANSMIT;
    #else
    lit += vData.w > 1.5 ? vec3(.55, .36, .26) * back * .8 : vec3(0.);
    #endif
    result += lit * c * pow(vec3(shade), vec3(.75, 1., 1.2)) * mix(occluded, 1., i == 0 ? .35 : 0.);
  }
  vec3 fire = firePosition - vWorld; float reach = dot(fire, fire); fire = normalize(fire);
  result += color * fireColor / (1. + reach) * (.35 + .65 * saturate(dot(n, fire))) * occluded;
  vec3 around = mix(ambient(n), ambient(vec3(0., .4, 0.)), .35);
  result += color * around * occluded * .85;
  vec3 bounce = reflect(-v, normalize(mix(n, vec3(0., 1., 0.), .15)));
  result += shine * color * ambient(bounce) * .22 * occluded * pow(1. - abs(dot(t, bounce)), 1.5);
  outColor = vec4(fogged(result, vWorld), 1.);
}`;

const depth = /* glsl */ `
precision highp float;
#include <packing>
out vec4 outColor;
in vec3 vWorld;
void main() { outColor = packDepthToRGBA(gl_FragCoord.z); }`;

export class Strands {
  constructor(asset, name, skeleton, shared, options) {
    const { data, shape } = asset.array(`${name}.position`), bind = asset.array(`${name}.bind`).data, info = asset.array(`${name}.strand`).data;
    const [count, points] = shape, order = shuffled(count), height = Math.ceil(count / ROW), width = ROW * points;
    const a = new Float32Array(width * height * 4), b = new Float32Array(width * height * 4), strand = new Float32Array(count * 4), upper = new Float32Array(count);
    order.forEach((from, to) => {
      for (let k = 0; k < points; k++) {
        const s = from * points + k, d = (Math.floor(to / ROW) * width + (to % ROW) * points + k) * 4;
        a.set(data.subarray(s * 3, s * 3 + 3), d);
        b.set(bind.subarray(s * 4, s * 4 + 4), d);
      }
      strand.set(info.subarray(from * 4, from * 4 + 4), to * 4);
    });
    const texture = (array, w, h) => Object.assign(new THREE.DataTexture(array, w, h, THREE.RGBAFormat, THREE.FloatType), { needsUpdate: true });
    const geometry = new THREE.InstancedBufferGeometry();
    const base = [], index = [];
    for (let k = 0; k < points; k++) base.push(k, -1, 0, k, 1, 0);
    for (let k = 0; k < points - 1; k++) index.push(k * 2, k * 2 + 1, k * 2 + 2, k * 2 + 2, k * 2 + 1, k * 2 + 3);
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(base, 3));
    geometry.setAttribute("strand", new THREE.InstancedBufferAttribute(strand, 4));
    geometry.setIndex(index);
    geometry.instanceCount = this.count = count;
    const defines = { MORPHS: asset.shapes.length, SEAM, STRAND_POINTS: points, [options.kind]: 1, TRANSMIT: options.kind === "FUR" ? "0.10" : "0.62" };
    this.uniforms = { ...shared, points: { value: texture(a, width, height) }, binding: { value: texture(b, width, height) }, density: { value: 1 }, thickness: { value: options.thickness }, minimum: { value: 0.42 }, sway: { value: options.sway },
      gloss: { value: options.gloss ?? 1 }, extinction: { value: options.extinction ?? 60 }, frost: { value: 0 },
      ...Object.fromEntries(["rootColor", "midColor", "tipColor"].map((key, i) => [key, { value: new THREE.Color(...(options.colors?.[i] ?? [0.1, 0.1, 0.1])) }])) };
    if (options.kind === "FACE") {
      const morph = asset.array("face.morph").data, rows = asset.shapes.length, map = new Float32Array(count * rows * 4), lids = asset.array("face.upper").data;
      order.forEach((from, to) => { upper[to] = lids[from]; for (let i = 0; i < rows; i++) map.set(morph.subarray((from * rows + i) * 3, (from * rows + i) * 3 + 3), (to * rows + i) * 4); });
      geometry.setAttribute("upper", new THREE.InstancedBufferAttribute(upper, 1));
      this.uniforms.deltas = { value: texture(map, rows, count) };
    }
    const make = (fragmentShader, extra) => new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, side: THREE.DoubleSide, uniforms: this.uniforms, defines: { ...defines, ...extra }, vertexShader: vertex, fragmentShader });
    this.mesh = new THREE.Mesh(geometry, make(hair, {}));
    this.mesh.customDepthMaterial = make(depth, { DEPTH: 1 });
    this.mesh.frustumCulled = false;
    this.mesh.castShadow = options.kind !== "FACE";
    this.geometry = geometry;
    this.mesh.onBeforeShadow = () => this.draw(this.cast);
    this.mesh.onAfterShadow = () => this.draw(this.shown);
    this.detail(1);
  }

  draw(share) {
    this.geometry.instanceCount = Math.floor(this.count * share);
    this.uniforms.density.value = share ** -0.6;
  }

  detail(shown, cast = shown) {
    Object.assign(this, { shown, cast });
    this.draw(shown);
  }
}
