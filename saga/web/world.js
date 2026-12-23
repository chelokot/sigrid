import * as THREE from "three";
import { mergeGeometries, mergeVertices } from "three/addons/utils/BufferGeometryUtils.js";
import { Reflector } from "three/addons/objects/Reflector.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { bump, noise } from "./glsl.js";
import { carving } from "./runes.js";

export const WATER = -1.35;
export const BENCH = new THREE.Vector3(-3.35, 0, 3.0);
export const FIRE = new THREE.Vector3(-3.4, 0, 1.2);
const lerp = THREE.MathUtils.lerp, step = THREE.MathUtils.smoothstep;

const table = new Float32Array(65536);
{ let s = 91; for (let i = 0; i < 65536; i++) table[i] = (s = (Math.imul(1664525, s) + 1013904223) >>> 0) / 4294967296; }
function noise2(x, y) {
  const i = Math.floor(x), j = Math.floor(y), u = x - i, w = y - j, a = u * u * (3 - 2 * u), b = w * w * (3 - 2 * w);
  const at = (p, q) => table[((p & 255) << 8) | (q & 255)];
  return lerp(lerp(at(i, j), at(i + 1, j), a), lerp(at(i, j + 1), at(i + 1, j + 1), a), b);
}
function fbm(x, y, octaves = 5) { let s = 0, a = 0.5; for (let i = 0; i < octaves; i++) { s += a * noise2(x, y); [x, y, a] = [x * 1.62 - y * 1.18 + 5.2, x * 1.18 + y * 1.62 + 1.7, a * 0.5]; } return s; }
function ridge(x, y) { let s = 0, a = 0.55, w = 1; for (let i = 0; i < 7; i++) { const n = 1 - Math.abs(2 * noise2(x, y) - 1); const v = n * n * w; s += a * v; w = Math.min(1, v * 1.8); [x, y, a] = [x * 1.65 - y * 1.12 + 3.1, x * 1.12 + y * 1.65 + 8.9, a * 0.47]; } return s; }

const MAPS = ["boughs.webp", "sky.jpg", "snow_nor.jpg", "drift_nor.jpg", "rock_diffuse.jpg", "cliff_diffuse.jpg", "planks_diffuse.jpg", "bark_diffuse.jpg"];
export async function furnish(base) {
  const loader = new THREE.TextureLoader(), maps = {};
  const [props] = await Promise.all([new GLTFLoader().loadAsync(`${base}/world/props.glb`), ...MAPS.map(async (file) => {
    const map = (maps[file.split(".")[0]] = await loader.loadAsync(`${base}/world/${file}`));
    map.anisotropy = 8;
    if (file !== "boughs.webp") map.wrapS = map.wrapT = THREE.RepeatWrapping;
    if (file === "sky.jpg") Object.assign(map, { wrapT: THREE.ClampToEdgeWrapping, generateMipmaps: false, minFilter: THREE.LinearFilter });
  })]);
  const meshes = {};
  props.scene.updateMatrixWorld(true);
  props.scene.traverse((o) => { if (o.isMesh) (meshes[o.name.replace(/_\d$/, "")] ??= []).push({ geometry: o.geometry.clone().applyMatrix4(o.matrixWorld), material: o.material }); });
  return { maps, meshes };
}

export function height(x, z) {
  const shore = -17 + 4.5 * (fbm(x * 0.045 + 9, 3.1, 3) - 0.45) + 0.0025 * x * x;
  const near = step(z, shore - 9, shore + 7);
  const bank = lerp(-3.2, 0, near);
  const calm = step(Math.hypot(x, z - 1), 7, 30);
  const ripple = 0.10 * (fbm(x * 0.35, z * 0.35, 3) - 0.45) + 0.9 * calm * near * (fbm(x * 0.07 + 4, z * 0.07 + 8, 4) - 0.42);
  const back = 5.5 * step(z, 16, 75) + 9 * step(Math.abs(x), 28, 95) * near;
  return bank + ripple + back;
}

const MOODS = {
  gold: { sun: [0.62, 0.225, -0.75], sunColor: [3.30, 2.52, 1.90], softness: 0.075, sky: [-0.42, 0.72, 0.55], skyColor: [0.62, 0.65, 0.78], up: [0.33, 0.35, 0.47], side: [0.35, 0.325, 0.38], down: [0.50, 0.44, 0.43], fog: [0.36, 0.325, 0.415], glow: [0.80, 0.44, 0.22], density: 0.00165, aurora: 0, night: 0, fire: 1.0, exposure: 1.0, photo: 1 },
  night: { sun: [-0.42, 0.50, -0.75], sunColor: [0.50, 0.68, 1.05], softness: 0.02, sky: [0.1, 0.95, 0.3], skyColor: [0.060, 0.125, 0.155], up: [0.036, 0.074, 0.100], side: [0.034, 0.060, 0.100], down: [0.026, 0.046, 0.068], fog: [0.020, 0.045, 0.075], glow: [0.05, 0.09, 0.14], density: 0.0026, aurora: 1, night: 1, fire: 2.1, exposure: 1.35, photo: 0 },
  storm: { sun: [0.62, 0.40, 0.55], sunColor: [2.5, 2.35, 2.25], softness: 0.30, sky: [-0.2, 0.92, 0.2], skyColor: [0.75, 0.88, 1.10], up: [0.52, 0.62, 0.78], side: [0.44, 0.50, 0.60], down: [0.38, 0.42, 0.50], fog: [0.50, 0.565, 0.66], glow: [0.18, 0.15, 0.10], density: 0.013, aurora: 0, night: 0.25, fire: 3, exposure: 1.0, photo: 0 },
};

export const skyGlsl = /* glsl */ `
uniform vec3 sunDirection, sunColor, ambientUp, fogColor, glowColor; uniform float aurora, night, time, photo; uniform sampler2D skyImage;
vec3 pictured(vec3 d) {
  float turn = atan(d.x, -d.z) - atan(sunDirection.x, -sunDirection.z);
  vec2 at = vec2(fract(turn / 6.28318 + .6052), 1. - acos(clamp(d.y, -1., 1.)) / 3.14159 * 2048. / 1088.);
  vec3 c = pow(textureLod(skyImage, at, 0.).rgb, vec3(2.2)); c = min(c / (1. - min(c, vec3(.972))), vec3(34.));
  float l = dot(c, vec3(.3, .6, .1)); c = max(mix(vec3(l), c, 1.42), 0.);
  c = mix(c, c * vec3(1.16, .92, .86), exp(-max(d.y, 0.) * 5.));
  c *= mix(vec3(1.9, 1.75, 1.45), vec3(1.), smoothstep(-.6, .75, dot(d, sunDirection)));
  return c * vec3(.335, .315, .318);
}
vec3 skyColorAt(vec3 d, float disc) {
  if (photo > .5) { float h = max(d.y, 0.), s = max(dot(d, sunDirection), 0.); vec3 c = pictured(normalize(vec3(d.x, max(d.y, .012), d.z))); c = mix(c, fogColor * 1.1 + glowColor * .55 * pow(s, 6.), exp(-h * 17.) * .75); return c + disc * sunColor * pow(s, 900.) * 1.2; }
  float h = max(d.y, 0.), s = max(dot(d, sunDirection), 0.);
  vec3 zenith = mix(vec3(.085, .165, .40), vec3(.004, .010, .026), night), horizon = fogColor * mix(1.25, 1.0, night);
  vec3 c = mix(horizon, zenith, 1. - exp(-h * 4.2));
  float band = exp(-h * 7.);
  c += (1. - night) * glowColor * (.55 * pow(s, 3.) * band + .85 * pow(s, 24.) + .16 * band);
  c += (1. - night) * vec3(.17, .055, .10) * exp(-pow((h - .13) / .11, 2.)) * (.45 + .55 * s);
  vec2 p = d.xz / (h + .13); float cloud = fbm(p * vec2(.55, 1.5) + vec2(time * .004, 0.)); float wisps = fbm(p * vec2(1.6, 5.) + 7.);
  float cover = smoothstep(.47, .72, cloud + .18 * (wisps - .5)) * smoothstep(.0, .10, h);
  vec3 lit = mix(vec3(.27, .17, .27), glowColor * 1.55 + vec3(.10, .05, .08), pow(s, 2.) * .8 + .2 * smoothstep(.2, .9, wisps)); 
  c = mix(c, mix(lit, vec3(.012, .020, .034), night), cover * mix(.78, .55, night));
  if (disc > 0.) c += disc * sunColor * (smoothstep(.99955, .99982, s) * mix(9., 2., night) + pow(s, 700.) * mix(1.2, .22, night));
  if (night > .5) { vec3 g = d * 210.; vec3 cell = floor(g); float star = step(.9965, hash3(cell)); c += star * smoothstep(.45, .05, length(fract(g) - .5)) * (1. - cover) * smoothstep(.0, .2, h) * (.5 + 1.8 * hash3(cell + 3.)) * vec3(.8, .9, 1.1); }
  if (aurora > 0. && d.y > .02) { vec3 glow = vec3(0.);
    for (int i = 0; i < 26; i++) { float k = float(i) / 26.; float alt = .75 + k * 1.5; vec2 q = d.xz / (d.y + .16) * alt; float fold = q.y * .72 + .80 * sin(q.x * .62 + time * .05) + 1.15 * (fbm(q * .42 + vec2(time * .012, 0.)) - .5) * 2.;
      float curtain = exp(-pow(abs(fract(fold * .30 + .25) - .5) * 8.5, 1.35)); float rays = .45 + .85 * vnoise(vec2(q.x * 5.5 + fold * 2., time * .22));
      glow += curtain * rays * mix(vec3(.06, .95, .46), vec3(.40, .16, .85), smoothstep(.25, 1., k)) * exp(-k * 2.3) / 26.; }
    c += aurora * glow * 7.5 * smoothstep(.03, .30, d.y); }
  return c;
}`;

const FULL = "varying vec3 vWorldAt; varying vec3 vUpNormal;";
const WORLD_VERTEX = `#include <begin_vertex>
  #ifdef USE_INSTANCING
  mat4 placed = modelMatrix * instanceMatrix;
  #else
  mat4 placed = modelMatrix;
  #endif
  vWorldAt = (placed * vec4(transformed, 1.)).xyz; vUpNormal = normalize(mat3(placed) * objectNormal);`;

function fogged(shader, shared) {
  Object.assign(shader.uniforms, { sunDirection: shared.sunDirection, fogColorAt: shared.fogColor, glowColor: shared.glowColor, fogDensity: shared.fogDensity });
  shader.fragmentShader = `uniform vec3 sunDirection, fogColorAt, glowColor; uniform float fogDensity;\n${shader.fragmentShader}`.replace("#include <opaque_fragment>", `
    { vec3 away = vWorldAt - cameraPosition; float l = length(away); vec3 d = away / l; float f = 1. - exp(-l * fogDensity * mix(1., .45, smoothstep(0., 260., vWorldAt.y)));
    outgoingLight = mix(outgoingLight, fogColorAt + glowColor * pow(max(dot(d, sunDirection), 0.), 9.) * .8, f); }
    #include <opaque_fragment>`);
}

function snowSurface(shared, { patch = false } = {}) {
  const material = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.75, specularIntensity: 0.4 });
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { tracks: shared.tracks, ground: shared.ground, patchCentre: shared.patchCentre, sunColorAt: shared.sunColor, snowRelief: shared.snowRelief, driftRelief: shared.driftRelief, rockImage: shared.rockImage });
    const lib = `uniform sampler2D tracks, ground; uniform vec2 patchCentre;
      float dent(vec2 p) { vec4 t = texture2D(tracks, p / 20.48); return (t.g - t.r) ; }`;
    shader.vertexShader = `${FULL}\n${lib}\n${shader.vertexShader}`.replace("#include <begin_vertex>", patch ? `
      vec2 at = position.xz + patchCentre; vec2 g = (at + 48.) / 96. * 768. ; vec2 base = floor(g - .5), f = g - .5 - base;
      #define H(o) texelFetch(ground, ivec2(base + o), 0).r
      float ground_ = mix(mix(H(vec2(0,0)), H(vec2(1,0)), f.x), mix(H(vec2(0,1)), H(vec2(1,1)), f.x), f.y);
      vec3 transformed = vec3(at.x, ground_ + dent(at) * .115, at.y); vWorldAt = transformed; vUpNormal = vec3(0., 1., 0.);` : WORLD_VERTEX);
    shader.fragmentShader = `${FULL}\n${noise}\n${bump}\n${lib}\nuniform vec3 sunColorAt; uniform sampler2D snowRelief, driftRelief, rockImage; float snowMask, sparkleAt;\n${shader.fragmentShader}`
      .replace("#include <clipping_planes_fragment>", patch ? "" : "{ vec2 d = abs(vWorldAt.xz - patchCentre); if (max(d.x, d.y) < 5.55) discard; }")
      .replace("#include <color_fragment>", `
        vec2 p = vWorldAt.xz; float far = length(vWorldAt - cameraPosition);
        float steep = 1. - vUpNormal.y; float rock = smoothstep(.16, .34, steep + .22 * (fbm(vWorldAt * .55) - .5)) + smoothstep(-.75, -1.25, vWorldAt.y + .5 * (fbm(p * .8) - .5));
        rock = clamp(rock, 0., 1.); snowMask = 1. - rock;
        float clear_ = resolved(vWorldAt, .30), sharp_ = resolved(vWorldAt, .03); float drift = mix(.48, fbm(p * vec2(1.3, 2.1)), resolved(vWorldAt, .8)); float fine = mix(.48, fbm(p * 11.), clear_);
        vec3 snow = mix(vec3(.62, .67, .75), vec3(.74, .755, .785), drift) * (.94 + .08 * fine);
        float track = -dent(p); snow *= mix(vec3(1.), vec3(.74, .80, .91), smoothstep(.12, .95, track));
        vec3 stone = mix(vec3(.050, .052, .058), vec3(.155, .145, .140), fbm(vWorldAt * 3.1)); { vec3 w = pow(abs(vUpNormal), vec3(4.)); w /= w.x + w.y + w.z; vec3 scan = texture2D(rockImage, vWorldAt.zy * .42).rgb * w.x + texture2D(rockImage, p * .42).rgb * w.y + texture2D(rockImage, vWorldAt.xy * .42).rgb * w.z; stone = mix(vec3(dot(scan, vec3(.33))), scan, .35) * .62; }
        float wet = smoothstep(-.95, -1.3, vWorldAt.y); stone *= mix(1., .45, wet);
        diffuseColor.rgb = mix(stone, snow, snowMask);`)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = mix(mix(.85, .28, wet), .70, snowMask);")
      .replace("#include <normal_fragment_maps>", `
        float near_ = exp(-far * .10); float e = .02;
        float h = snowMask * (.05 * drift + .008 * fine * near_ + .0012 * vnoise(p * 420.) * exp(-far * .5)) + rock * (.16 * fbm(vWorldAt * 2.3) * clear_ + .02 * fbm(vWorldAt * 14.) * sharp_);
        vec3 dents = normalize(vec3(-(dent(p + vec2(e, 0.)) - dent(p - vec2(e, 0.))), 2. * e / .115, -(dent(p + vec2(0., e)) - dent(p - vec2(0., e)))));
        normal = normalize(mat3(viewMatrix) * normalize(normalize(vUpNormal) + dents - vec3(0., 1., 0.)));
        { vec2 a = texture2D(snowRelief, p * .62).xy - .5, b = texture2D(snowRelief, mat2(.8, .6, -.6, .8) * p * .23 + .37).xy - .5, c = texture2D(driftRelief, mat2(.6, -.8, .8, .6) * p * .11).xy - .5; vec2 t = (a * .85 * resolved(vWorldAt, .05) + b * 1.05 + c * 1.5) * snowMask; normal = normalize(normal + mat3(viewMatrix) * vec3(t.x, 0., -t.y)); }
        normal = bumped(normal, -vViewPosition, h, 1.);`)
      .replace("#include <emissivemap_fragment>", `
        { vec2 g = p * 210.; vec2 cell = floor(g); vec3 tilt = normalize(hash33(vec3(cell, 3.)) * 2. - 1.); vec3 toEye = normalize(cameraPosition - vWorldAt); float hit = pow(max(dot(reflect(-sunDirection, normalize(tilt + vec3(0., 1.1, 0.))), toEye), 0.), 160.);
        totalEmissiveRadiance += snowMask * sunColorAt * hit * smoothstep(.5, .1, length(fract(g) - .5)) * exp(-far * .16) * 1.4; }`);
    fogged(shader, shared);
  };
  material.customProgramCacheKey = () => `snow${patch}`;
  return material;
}

const KINDS = { wood: 0, stone: 1, sail: 2, rope: 3, metal: 4, glow: 5, needle: 6, bark: 7, shieldA: 8, shieldB: 9, roof: 10, rune: 11, straw: 12, ice: 13, log: 14, fish: 15, tar: 16, carved: 17, hall: 18 };
function kinded(geometry, kind, transform) {
  const g = geometry.index ? geometry.toNonIndexed() : geometry;
  if (transform) g.applyMatrix4(transform);
  g.setAttribute("kind", new THREE.Float32BufferAttribute(new Float32Array(g.attributes.position.count).fill(KINDS[kind]), 1));
  g.setAttribute("rest", g.attributes.position.clone());
  for (const name of Object.keys(g.attributes)) if (!["position", "normal", "uv", "kind", "rest"].includes(name)) g.deleteAttribute(name);
  return g;
}
const place = (x, y, z, rx = 0, ry = 0, rz = 0, s = 1) => new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new THREE.Vector3(s, s, s));

export function propMaterial(shared, { sway = 0 } = {}) {
  const material = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.85 });
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { time: shared.time, night: shared.night, plankImage: shared.plankImage, barkImage: shared.barkImage, boughImage: shared.boughImage, rockImage: shared.rockImage, runeImage: shared.runeImage, sunAt: shared.sunColor });
    shader.vertexShader = `attribute float kind; attribute vec3 rest; varying float vKind; varying vec3 vRest; varying vec2 vAt; uniform float time;\n${FULL}\n${noise}\n${shader.vertexShader}`.replace("#include <begin_vertex>", `${WORLD_VERTEX}\nvKind = kind; vRest = rest; vAt = uv;
      ${sway ? `float bend = ${sway.toFixed(3)} * rest.y * rest.y; vec3 origin = (placed * vec4(0., 0., 0., 1.)).xyz; float g = sin(time * 1.1 + origin.x * .3) * .6 + sin(time * 2.7 + origin.z * .5 + rest.y) * .25; transformed.x += bend * g; transformed.y += .03 * sin(time * 3.3 + rest.x * 4. + rest.y) * length(rest.xz);` : ""}`);
    shader.fragmentShader = `varying float vKind; varying vec3 vRest; varying vec2 vAt; uniform float time, night; uniform sampler2D plankImage, barkImage, boughImage, rockImage, runeImage; uniform vec3 sunAt;\n${FULL}\n${noise}\n${bump}\n${shader.fragmentShader}`
      .replace("#include <color_fragment>", `
        float sharp_ = resolved(vRest, .06); int kind = int(vKind + .5); vec3 c; float rough = .85, metal = 0., h = 0., snowable = 1.; vec3 glow = vec3(0.); vec3 r = vRest;
        if (kind == 0 || kind == 10 || kind == 16) { float id = floor(vAt.y * 2.6 + 40.); vec2 g = vec2(vAt.y * .40 + hash1(id) * 3., vAt.x * .42 + hash1(id + 7.) * 5.); vec3 scan = texture2D(plankImage, g).rgb; float ring = dot(scan, vec3(.4)); float weather = fbm(vWorldAt * vec3(1.1, .45, 1.1));
          c = scan * mix(vec3(1.15, .92, .74), vec3(1.05, 1.02, 1.0), weather) * (.70 + .75 * hash1(id + 3.)) * 1.15; c *= mix(.55, 1., smoothstep(-.1, .9, vWorldAt.y + .3 * weather)); h = .030 * ring; rough = .78; if (kind == 16) { c = mix(c * vec3(.40, .29, .22), c * vec3(.62, .54, .48), smoothstep(.45, .8, weather)); rough = .58; } }
        else if (kind == 1 || kind == 11) { float n = fbm(r * 4.5), m = fbm(r * 19.); c = mix(vec3(.075, .080, .090), vec3(.235, .225, .215), n) * (.7 + .5 * m); c = mix(c, vec3(.12, .135, .055), smoothstep(.55, .72, fbm(r * 6. + 5.)) * .55); { vec3 w = pow(abs(normalize(vUpNormal)), vec3(4.)); w /= w.x + w.y + w.z; vec3 scan = texture2D(rockImage, vWorldAt.zy * .55).rgb * w.x + texture2D(rockImage, vWorldAt.xz * .55).rgb * w.y + texture2D(rockImage, vWorldAt.xy * .55).rgb * w.z; float l = dot(scan, vec3(.33)); c = mix(c * .4 + vec3(l) * vec3(.60, .63, .68), c, .25); h = .05 * n + .035 * l; } rough = .92;
          if (kind == 11) { float cut = vAt.x < -1. ? 0. : 1. - texture2D(runeImage, vAt).r; vec3 q = r * 2.3 + vWorldAt.xzx * .02; float crack = smoothstep(.035, .0, abs(fbm(q * 1.4) - .5)) * smoothstep(.45, .6, fbm(q * .8 + 3.)); float spots = smoothstep(.60, .66, fbm(r * 13. + 2.) + .12 * fbm(r * 60.));
            c *= .62 + .75 * fbm(r * 34.) ; c = mix(c, vec3(.33, .32, .24), spots * .60); c = mix(c, vec3(.36, .19, .045), smoothstep(.66, .70, fbm(r * 17. + 9.)) * .55); c = mix(c, vec3(.050, .070, .022), smoothstep(.50, .74, fbm(r * 5. + 5.) + .28 * (.6 - r.y)) * .85);
            h = h * 1.25 + .012 * fbm(r * 42.) - .024 * cut - .020 * crack; c *= 1. - .55 * crack; c = mix(c, vec3(.26, .030, .016) * (.55 + .8 * fbm(r * 26.)), cut * .86); glow += cut * cut * night * vec3(.035, .40, .30) * (.55 + .75 * fbm(vec2(r.x * 2.2 + time * .11, r.y * 2.2 - time * .16))); } }
        else if (kind == 2) { float stripe = smoothstep(.47, .5, abs(fract(vAt.x * 4.5) - .5) * 2. * .98 ); c = mix(vec3(.27, .026, .020), vec3(.60, .53, .42), stripe) * (.72 + .5 * fbm(vAt * 9.)); float weave = .5 + .5 * sin(vAt.x * 900.) * sin(vAt.y * 900.); c *= .92 + .1 * weave; rough = .95; snowable = .2; }
        else if (kind == 3) { c = vec3(.21, .155, .095) * (.6 + .5 * sin((vAt.x + vAt.y) * 300.) * .5 + .3); }
        else if (kind == 4) { c = vec3(.24, .22, .20) * (.6 + .6 * fbm(r * 40.)); metal = .9; rough = .45; }
        else if (kind == 5) { c = vec3(.02); glow = vec3(3.2, 1.25, .32) * (.85 + .15 * sin(time * 7. + r.x * 3.)) * mix(.75, 1.25, night); snowable = 0.; }
        else if (kind == 6) { bool top = gl_FrontFacing; vec2 at = top ? vAt : vAt - vec2(0., .5); vec4 leaf = texture2D(boughImage, at); vec2 texel = fwidth(vAt) * vec2(1536., 1280.); float lod = log2(max(max(texel.x, texel.y), 1.)); if (leaf.a * (1. + lod * .32) < .42) discard;
          float girth = 1.75 * pow(max(1. - (r.y - .75) / 6.6, .05), .72); float inner = smoothstep(.08, .95, length(r.xz) / girth); c = pow(leaf.rgb, vec3(2.2)); c *= mix(.22, 1., inner) * (top ? .86 : .42); if (!top) c = mix(c, vec3(.50, .54, .60) * mix(.35, 1., inner), .75 * smoothstep(.42, .66, fbm(vWorldAt * vec3(9., 22., 9.)))); snowable = 0.; rough = .85; }
        else if (kind == 7) { vec3 scan = texture2D(barkImage, vec2(atan(r.z, r.x) * .32, r.y * .55)).rgb; c = scan * vec3(.55, .50, .50); h = .035 * dot(scan, vec3(.4)); rough = .9; }
        else if (kind == 17) { vec3 scan = texture2D(plankImage, vAt.yx * vec2(1.1, .42)).rgb; float over = 0., cord = 0.; for (int i = 0; i < 3; i++) { float a = vAt.x * 8.5 + float(i) * 2.0944, z = .5 + .5 * cos(a * 2.), d = abs(vAt.y - .092 * sin(a)); float s = smoothstep(.034, .010, d); if (s * (.4 + z) > over) { over = s * (.4 + z); cord = s * (1. - .55 * smoothstep(.007, .002, d)); } }
          float edge_ = smoothstep(.118, .124, abs(vAt.y)); cord = max(cord, edge_); c = mix(vec3(.075, .018, .012), scan * vec3(.62, .44, .27) * 1.25, cord); h = .05 * cord + .012 * dot(scan, vec3(.4)); rough = .6; }
        else if (kind == 18) { c = vec3(.02); snowable = 0.; float tall = clamp(vRest.y / 2.1, 0., 1.); glow = vec3(1.9, .72, .20) * exp(-tall * 1.7) * (.55 + .6 * fbm(vec2(vRest.x * 5., tall * 3. - time * .5))) * (1. - .75 * smoothstep(.3, .65, abs(vRest.x))) * mix(.6, 1., night); }
        else if (kind == 12) { c = mix(vec3(.17, .115, .055), vec3(.46, .36, .19), vAt.y) * (.7 + .6 * hash1(floor(vAt.x * 97.))); snowable = 0.; }
        else if (kind == 13) { c = vec3(.50, .60, .68); rough = .12; snowable = 0.; glow = sunAt * pow(max(dot(normalize(vWorldAt - cameraPosition), sunDirection), 0.), 4.) * .05; }
        else if (kind == 14) { float q = length(vAt); float rings = sin(q * 46. + 2. * fbm(vAt * 5.)); c = mix(vec3(.30, .20, .11), vec3(.43, .31, .18), .5 + .5 * rings) * (1. - .5 * smoothstep(.02, .0, abs(fract(atan(vAt.y, vAt.x) * .8 + hash1(floor(r.z * 9.))) - .5)) ); snowable = 0.; }
        else if (kind == 15) { c = mix(vec3(.20, .17, .13), vec3(.44, .38, .29), fbm(r * vec3(14., 40., 14.))); rough = .5; snowable = .3; }
        else { float q = length(vAt - .5) * 2.; float ang = atan(vAt.y - .5, vAt.x - .5); vec3 paint_ = kind == 8 ? vec3(.30, .035, .022) : vec3(.030, .115, .125); float quarter = step(0., sin(ang * 2. + (1. - q) * 2.4)); c = mix(paint_, vec3(.55, .47, .34), quarter) * (.6 + .6 * fbm(vAt * 14.)); float planks = smoothstep(.93, .99, abs(fract(vAt.x * 6.) - .5) * 2.); c *= 1. - .5 * planks; if (q > .91 || q < .24) { c = vec3(.27, .24, .21) * (.6 + .5 * fbm(vAt * 30.)); metal = .85; rough = .42; } }
        float up = normalize(vUpNormal).y * (gl_FrontFacing ? 1. : (kind == 6 ? 1. : -1.)); 
        float snowOn = clamp(snowable, 0., 1.6) * smoothstep(.42, .72, up + .32 * (fbm(vWorldAt * 5.) - .5)); if (kind == 11) snowOn = max(snowOn, smoothstep(.10, -.10, r.y - .34 - .30 * fbm(vWorldAt * 2.3))); if (kind == 10) snowOn = smoothstep(.30, .42, up + .2 * (fbm(vWorldAt * 1.4) - .5)); snowOn = clamp(snowOn, 0., 1.) * (kind == 6 ? .62 : 1.);
        c = mix(c, vec3(.66, .70, .76) * (.93 + .1 * fbm(vWorldAt * 9.)), snowOn); rough = mix(rough, .72, snowOn); metal *= 1. - snowOn; h = mix(h, .03 * fbm(vWorldAt * 5.), snowOn);
        diffuseColor.rgb = c;`)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = rough;").replace("#include <metalnessmap_fragment>", "float metalnessFactor = metal;")
      .replace("#include <normal_fragment_maps>", "if (kind == 6) { vec3 out_ = normalize(vec3(r.x, .30 * length(r.xz) + .12, r.z)); normal = normalize(mat3(viewMatrix) * normalize(mix(normalize(vUpNormal) * (gl_FrontFacing ? 1. : -1.), out_, .62))); } else normal = bumped(normal, -vViewPosition, h * sharp_, faceDirection);")
      .replace("#include <emissivemap_fragment>", "totalEmissiveRadiance += glow * (1. - snowOn); if (kind == 6) { vec3 way = normalize(vWorldAt - cameraPosition); totalEmissiveRadiance += c * sunAt * pow(max(dot(way, sunDirection), 0.), 6.) * .10; }");
    fogged(shader, shared);
  };
  material.customProgramCacheKey = () => `prop${sway}`;
  return material;
}

function box(w, h, d, kind, m, repeat = 1) {
  const g = new THREE.BoxGeometry(w, h, d);
  const uv = g.attributes.uv, n = g.attributes.normal, long = Math.max(w, h, d);
  const p = g.attributes.position, axis = long === w ? 0 : long === h ? 1 : 2;
  for (let i = 0; i < uv.count; i++) {
    const c = [p.getX(i), p.getY(i), p.getZ(i)], face = [0, 1, 2].findIndex((k) => Math.abs(n.getComponent(i, k)) > 0.9);
    const other = [0, 1, 2].filter((k) => k !== face && k !== axis)[0] ?? (axis + 1) % 3;
    uv.setXY(i, face === axis ? c[(axis + 1) % 3] : c[axis], c[other] * repeat + (m && kind !== "carved" ? m.elements[12] * 1.7 + m.elements[13] * 2.3 + m.elements[14] * 0.9 : 0));
  }
  return kinded(g, kind, m);
}

function pine(seed, levels = 34, across = 2, down = 4) {
  let s = seed;
  const random = () => (s = (Math.imul(1664525, s) + 1013904223) >>> 0) / 4294967296;
  const stem = new THREE.CylinderGeometry(0.006, 0.15, 6.7, 8, 8).translate(0, 3.35, 0);
  stem.attributes.uv.array.fill(0).forEach((_, i, uv) => { uv[i] = i % 2 ? 0.997 : 0.003; });
  const parts = [kinded(stem, "bark")];
  for (let l = 0; l < levels; l++) {
    const k = l / (levels - 1), y = 0.62 + k * 6.25, size = lerp(1.95, 0.34, k ** 1.12) * (0.80 + 0.36 * random());
    const n = Math.round(lerp(9, 5, k) * (34 / levels) ** 0.3);
    for (let i = 0; i < n; i++) {
      const g = new THREE.PlaneGeometry(1, 1, across, down), p = g.attributes.position, uv = g.attributes.uv, cell = Math.floor(random() * 3), flip = random() > 0.5;
      const long = size * (0.82 + 0.36 * random()), width = long * 0.84, droop = 0.30 + 0.34 * random(), lift = lerp(-0.12, 0.62, k), roll = (random() - 0.5) * 0.5;
      for (let v = 0; v < p.count; v++) {
        const a = p.getX(v), t = p.getY(v) + 0.5;
        p.setXYZ(v, a * width, t * long * lift - droop * long * t * t - Math.abs(a) * Math.abs(a) * 0.55 * long * t + a * roll * long * t, t * long);
        uv.setXY(v, (cell + (flip ? 1 - uv.getX(v) : uv.getX(v)) * 0.98 + 0.01) / 3, 0.5 + 0.5 * uv.getY(v));
      }
      const index = g.index.array;
      for (let q = 0; q < index.length; q += 3) [index[q], index[q + 1]] = [index[q + 1], index[q]];
      g.computeVertexNormals();
      parts.push(kinded(g, "needle", place(0, y - 0.08 * (1 - k), 0, 0, (i / n + l * 0.381) * Math.PI * 2 + random() * 0.6, 0)));
    }
  }
  return mergeGeometries(parts);
}

function far(x, z) {
  const R = Math.hypot(x, z), inlet = Math.exp(-(((x + 0.06 * z - 60) / (90 + Math.max(0, -z) * 0.23)) ** 2)) * step(-z, 5, 60), rise = step(R, 70, 520);
  const near = height(Math.max(-140, Math.min(140, x)), Math.max(-90, Math.min(140, z)));
  const wx = x + 190 * (fbm(x * 0.0043 + 2, z * 0.0043) - 0.48), wz = z + 190 * (fbm(x * 0.0043, z * 0.0043 + 7) - 0.48);
  const broad = [[38, 0], [-38, 0], [0, 38], [0, -38]].reduce((sum, [a, b]) => sum + ridge((wx + a) * 0.0021 + 3.3, (wz + b) * 0.0021 + 1.9) / 4, 0);
  const peak = (0.8 * broad + 0.2 * ridge(wx * 0.0021 + 3.3, wz * 0.0021 + 1.9)) * 500 * step(R, 120, 900) + 90 * rise * fbm(x * 0.008, z * 0.008);
  return lerp(near + rise * peak * (0.35 + 0.65 * step(R, 200, 700)), -14, Math.min(1, inlet * 1.35));
}

function scanned(source, shared, { snow = 1 } = {}) {
  const material = source.clone();
  material.onBeforeCompile = (shader) => {
    shader.vertexShader = `${FULL}\n${shader.vertexShader}`.replace("#include <begin_vertex>", WORLD_VERTEX);
    shader.fragmentShader = `${FULL}\n${noise}\nfloat lying;\n${shader.fragmentShader}`
      .replace("#include <map_fragment>", `#include <map_fragment>
        { float l = dot(diffuseColor.rgb, vec3(.3, .6, .1)); diffuseColor.rgb = mix(vec3(l), diffuseColor.rgb, .72) * vec3(.94, .97, 1.06);
        float up = normalize(vUpNormal).y; lying = ${snow.toFixed(2)} * smoothstep(.30, .62, up + .50 * (fbm(vWorldAt * 2.6) - .5) + .22 * (fbm(vWorldAt * 11.) - .5) + .35 * (l - .18));
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.70, .735, .78) * (.93 + .12 * fbm(vWorldAt * 7.)), clamp(lying, 0., 1.)); }`)
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, .74, clamp(lying, 0., 1.));")
      .replace("#include <metalnessmap_fragment>", "#include <metalnessmap_fragment>\nmetalnessFactor *= 1. - clamp(lying, 0., 1.);")
      .replace("#include <normal_fragment_maps>", "vec3 smoothed = normal;\n#include <normal_fragment_maps>\nnormal = normalize(mix(normal, smoothed, clamp(lying, 0., 1.) * .75));");
    fogged(shader, shared);
  };
  material.customProgramCacheKey = () => `scan${snow}`;
  return material;
}

function tuft(seed) {
  const pos = [], uv = [], up = [];
  for (let i = 0; i < 22; i++) {
    const [a, b, c, d] = [0, 1, 2, 3].map((k) => table[seed * 211 + i * 5 + k]), turn = a * 6.28, lean = 0.12 + 0.55 * b, tall = 0.16 + 0.30 * c, wide = 0.0022 + 0.002 * d, ox = (d - 0.5) * 0.16, oz = (b - 0.5) * 0.16;
    const at = (t, side) => [ox + Math.cos(turn) * lean * tall * t * t + -Math.sin(turn) * wide * side * (1 - t), -0.03 + tall * (t - 0.28 * lean * t * t), oz + Math.sin(turn) * lean * tall * t * t + Math.cos(turn) * wide * side * (1 - t)];
    for (let k = 0; k < 4; k++) for (const [t, side] of [[k, -1], [k, 1], [k + 1, -1], [k + 1, -1], [k, 1], [k + 1, 1]]) { pos.push(...at(t / 4, side)); uv.push((i + 0.5) / 22, t / 4); up.push(0, 1, 0); }
  }
  const g = new THREE.BufferGeometry();
  for (const [name, data, n] of [["position", pos, 3], ["normal", up, 3], ["uv", uv, 2]]) g.setAttribute(name, new THREE.Float32BufferAttribute(data, n));
  return kinded(g, "straw");
}

const post = (x, z, tall, thick = 0.06, lean = 0) => kinded(new THREE.CylinderGeometry(thick * 0.86, thick, tall + 0.4, 9, 6).translate(0, tall / 2 - 0.2, 0), "bark", place(x, 0, z, lean, x * 3 + z, lean * 0.6));
const beam = (from, to, thick, kind = "bark") => {
  const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to), way = b.clone().sub(a), long = way.length();
  return kinded(new THREE.CylinderGeometry(thick * 0.85, thick, long, 8, 4), kind, new THREE.Matrix4().compose(a.add(b).multiplyScalar(0.5), new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), way.normalize()), new THREE.Vector3(1, 1, 1)));
};

function fence(length) {
  const parts = [], n = Math.round(length / 1.7);
  for (let i = 0; i <= n; i++) parts.push(post(i * 1.7, 0, 1.02 + 0.14 * table[i * 9], 0.055, (table[i * 13] - 0.5) * 0.16));
  for (let i = 0; i < n; i++) for (const y of [0.42, 0.84]) parts.push(beam([i * 1.7 - 0.22, y + 0.10 * (table[i * 7 + 3] - 0.5), 0.06], [i * 1.7 + 1.92, y + 0.12 * (table[i * 11 + 5] - 0.5), 0.06], 0.036));
  return mergeGeometries(parts);
}

function rack() {
  const parts = [];
  for (const x of [-1.5, 1.5]) parts.push(beam([x, -0.2, -0.75], [x, 2.15, 0.10], 0.05), beam([x, -0.2, 0.75], [x, 2.15, -0.10], 0.05));
  for (const [y, z] of [[1.98, 0], [1.45, 0.24], [1.45, -0.24]]) parts.push(beam([-1.85, y, z], [1.85, y + 0.02, z], 0.032));
  for (let i = 0; i < 34; i++) {
    const row = i % 3, x = -1.36 + Math.floor(i / 3) * 0.245 + 0.05 * table[i], y = row ? 1.42 : 1.95, z = [0, 0.24, -0.24][row], g = new THREE.SphereGeometry(1, 8, 10), p = g.attributes.position;
    for (let v = 0; v < p.count; v++) { const t = p.getY(v), tail = t < -0.72 ? 1 + (-0.72 - t) * 7 : 1; p.setXYZ(v, p.getX(v) * 0.016 * tail, t * 0.20 - 0.21, p.getZ(v) * 0.052 * tail); }
    g.computeVertexNormals();
    parts.push(kinded(g, "fish", place(x, y, z, 0, table[i * 3] * 3, (table[i * 5] - 0.5) * 0.12)));
  }
  return mergeGeometries(parts);
}

function pebble(shape) {
  const g = mergeVertices(new THREE.IcosahedronGeometry(1, 5).deleteAttribute("normal").deleteAttribute("uv")), p = g.attributes.position, v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); v.multiplyScalar(0.62 + 0.75 * fbm(v.x * 1.3 + shape, v.y * 1.3 + v.z * 1.1 + shape * 2, 3)); p.setXYZ(i, v.x, v.y * 0.7, v.z); }
  g.computeVertexNormals();
  g.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(p.count * 2), 2));
  return kinded(g, "stone");
}

function bench() {
  const parts = [box(1.9, 0.09, 0.40, "wood", place(0, 0.355, 0), 1.4)];
  for (const x of [-0.68, 0.68]) parts.push(kinded(new THREE.CylinderGeometry(0.17, 0.19, 0.5, 14, 3).translate(0, 0.06, 0), "bark", place(x, 0, 0)));
  return mergeGeometries(parts);
}

function woodpile() {
  const parts = [];
  for (let row = 0; row < 6; row++) for (let i = 0; i < 13 - (row % 2); i++) {
    const n = row * 13 + i, girth = 0.085 + 0.02 * table[n * 3], long = 0.78 + 0.1 * table[n * 7], at = place((i + (row % 2) / 2) * 0.19 - 1.15, 0.08 + row * 0.158, (table[n * 5] - 0.5) * 0.09, 0, 0, table[n] * 6);
    parts.push(kinded(new THREE.CylinderGeometry(girth, girth, long, 9, 1, true).rotateX(Math.PI / 2), "bark", at));
    for (const s of [1, -1]) { const cap = new THREE.CircleGeometry(girth, 9); if (s < 0) cap.rotateY(Math.PI); cap.translate(0, 0, (s * long) / 2); const p = cap.attributes.position, uv = cap.attributes.uv; for (let v = 0; v < p.count; v++) uv.setXY(v, p.getX(v) / girth, p.getY(v) / girth); parts.push(kinded(cap, "log", at)); }
  }
  for (const x of [-1.32, 1.32]) parts.push(post(x, 0.25, 1.25), post(x, -0.25, 1.25));
  return mergeGeometries(parts);
}

function torch() {
  const parts = [post(0, 0, 1.75, 0.05)];
  for (let i = 0; i < 5; i++) parts.push(kinded(new THREE.TorusGeometry(0.075 + i * 0.012, 0.011, 6, 14).rotateX(Math.PI / 2), "metal", place(0, 1.70 + i * 0.055, 0)));
  for (let i = 0; i < 6; i++) parts.push(beam([Math.cos(i * 1.047) * 0.075, 1.68, Math.sin(i * 1.047) * 0.075], [Math.cos(i * 1.047) * 0.13, 1.98, Math.sin(i * 1.047) * 0.13], 0.009, "metal"));
  parts.push(kinded(new THREE.IcosahedronGeometry(0.085, 2), "glow", place(0, 1.86, 0)));
  return mergeGeometries(parts);
}

function banner() {
  const parts = [post(0, 0, 3.9, 0.055), beam([-0.08, 3.62, 0], [1.02, 3.62, 0], 0.028)];
  const cloth = new THREE.PlaneGeometry(0.86, 1.95, 14, 26), p = cloth.attributes.position, uv = cloth.attributes.uv;
  for (let i = 0; i < p.count; i++) { const u = p.getX(i), t = 0.5 - p.getY(i) / 1.95; p.setXYZ(i, 0.52 + u, 3.58 - t * 1.95 - (t > 0.99 ? 0.22 * (1 - Math.abs(u) / 0.43) : 0), (0.05 + 0.16 * t) * Math.sin(u * 7 + t * 5) * 0.6 + 0.12 * t * t); uv.setXY(i, uv.getX(i) * 0.67, uv.getY(i)); }
  cloth.computeVertexNormals();
  parts.push(kinded(cloth, "sail"));
  return mergeGeometries(parts);
}

function longship() {
  const parts = [], stations = 60, around = 18, L = 9.2;
  const profile = (t) => {
    const u = Math.abs(t), beam = 1.62 * (1 - u ** 2.6) ** 0.75, keel = -0.75 + 1.05 * u ** 3.4 + 3.0 * Math.max(0, u - 0.84) ** 1.35 * 6, rim = 0.72 + 1.15 * u ** 3.2 + 2.2 * Math.max(0, u - 0.84) ** 1.1 * 5;
    return { beam, keel, rim };
  };
  const rows = [];
  for (let i = 0; i <= stations; i++) {
    const t = -1 + (2 * i) / stations, { beam, keel, rim } = profile(t), row = [];
    for (let j = 0; j <= around; j++) {
      const a = -1 + (2 * j) / around, k = Math.abs(a), strake = Math.floor(k * 9) / 9;
      row.push([Math.sign(a) * (beam * Math.sin((k * Math.PI) / 2) ** 0.8 + 0.035 * (k * 9 - Math.floor(k * 9)) * (beam > 0.05)), lerp(keel, rim, k ** 1.7), t * L]);
      row.at(-1).push(t * L, k * 2.2 + strake * 0.0);
    }
    rows.push(row);
  }
  const pos = [], uv = [];
  for (let i = 0; i < stations; i++) for (let j = 0; j < around; j++) for (const [a, b] of [[0, 0], [1, 0], [0, 1], [0, 1], [1, 0], [1, 1]]) { const c = rows[i + a][j + b]; pos.push(c[0], c[1], c[2]); uv.push(c[3], c[4]); }
  const hull = new THREE.BufferGeometry();
  hull.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  hull.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  hull.computeVertexNormals();
  parts.push(kinded(hull, "wood"));
  for (const s of [1, -1]) {
    const rail = new THREE.CatmullRomCurve3(rows.map((r) => new THREE.Vector3(...r[s > 0 ? around : 0].slice(0, 3))));
    parts.push(kinded(new THREE.TubeGeometry(rail, 80, 0.055, 6), "wood"));
    for (let i = 0; i < 13; i++) { const t = -0.66 + i * 0.11, { beam, rim } = profile(t); parts.push(kinded(new THREE.CylinderGeometry(0.40, 0.43, 0.07, 22).rotateZ(-Math.PI / 2 * s), i % 2 ? "shieldA" : "shieldB", place(s * (beam + 0.09), rim - 0.10, t * L, 0, 0, s * 0.12)));
      const boss = new THREE.SphereGeometry(0.10, 10, 6); parts.push(kinded(boss, "metal", place(s * (beam + 0.13), rim - 0.10, t * L))); }
  }
  for (const s of [1, -1]) {
    const neck = new THREE.CatmullRomCurve3([[0, 0.6, 0.86], [0, 1.9, 0.985], [0, 3.0, 1.035], [0, 3.85, 1.0], [0, 4.25, 0.985], [0, 4.45, 1.03]].map(([x, y, z]) => new THREE.Vector3(x, y, z * L * s)));
    const g = new THREE.TubeGeometry(neck, 40, 0.2, 10), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) p.setX(i, p.getX(i) * 0.6);
    parts.push(kinded(g, "wood"));
    if (s < 0) { const curl = new THREE.TorusGeometry(0.34, 0.11, 8, 22, 5.2); parts.push(kinded(curl, "wood", place(0, 4.55, -1.0 * L - 0.05, 0, Math.PI / 2, 0))); continue; }
    const head = [[new THREE.ConeGeometry(0.21, 0.85, 8).rotateX(Math.PI / 2 + 0.16), 0, 4.52, 1.075], [new THREE.ConeGeometry(0.13, 0.62, 8).rotateX(Math.PI / 2 - 0.18), 0, 4.30, 1.062], [new THREE.SphereGeometry(0.25, 10, 8), 0, 4.55, 1.025]];
    for (const [geo, x, y, z] of head) parts.push(kinded(geo, "wood", place(x, y, z * L)));
    for (const e of [1, -1]) { parts.push(kinded(new THREE.ConeGeometry(0.055, 0.5, 6).rotateX(-1.05), "metal", place(e * 0.13, 4.86, 1.0 * L, 0, 0, e * -0.3))); parts.push(kinded(new THREE.SphereGeometry(0.05, 8, 6), "glow", place(e * 0.19, 4.63, 1.045 * L))); }
    for (let i = 0; i < 7; i++) parts.push(kinded(new THREE.ConeGeometry(0.07, 0.32, 5).rotateX(-1.4), "wood", place(0, 2.2 + i * 0.34, (0.992 + 0.02 * Math.sin(i * 0.5)) * L)));
  }
  parts.push(kinded(new THREE.CylinderGeometry(0.09, 0.14, 8.6, 10).translate(0, 4.2, 0), "wood"));
  parts.push(kinded(new THREE.CylinderGeometry(0.07, 0.07, 6.4, 8).rotateZ(Math.PI / 2), "wood", place(0, 7.6, 0.14)));
  const sail = new THREE.PlaneGeometry(6, 5, 40, 30), p = sail.attributes.position;
  for (let i = 0; i < p.count; i++) { const u = p.getX(i) / 3, v = (2.5 - p.getY(i)) / 5; p.setZ(i, 0.2 + 1.35 * Math.sin(Math.PI * Math.min(1, v * 0.92 + 0.02)) * (1 - 0.35 * u * u) + 0.05 * Math.sin(u * 14)); p.setX(i, p.getX(i) * (1 - 0.06 * v)); }
  sail.computeVertexNormals();
  parts.push(kinded(sail, "sail", place(0, 5.05, 0)));
  for (const [x, z] of [[1.6, 5.5], [-1.6, 5.5], [1.6, -5.5], [-1.6, -5.5], [0, 8.6], [0, -8.6]]) parts.push(kinded(new THREE.TubeGeometry(new THREE.LineCurve3(new THREE.Vector3(0, 8.2, 0), new THREE.Vector3(x, 1.0, z)), 1, 0.018, 4), "rope"));
  for (let i = 0; i < 6; i++) parts.push(box(2.6, 0.06, 0.32, "wood", place(0, 0.25, -4.5 + i * 1.8)));
  return mergeGeometries(parts);
}

function longhouse() {
  const parts = [], W = 7, D = 15, H = 2.4, peak = 6.4;
  for (const s of [1, -1]) for (let i = 0; i < 74; i++) { const long = 0.10 + 0.42 * table[i * 37 + (s > 0 ? 9 : 400)] ** 2; parts.push(kinded(new THREE.ConeGeometry(0.012 + long * 0.035, long, 6).rotateX(Math.PI).translate(0, -long / 2, 0), "ice", place(s * (W / 2 + 0.93), H - 1.13, -D / 2 - 0.7 + i * 0.222))); }
  for (let i = 0; i < 38; i++) for (const s of [1, -1]) parts.push(box(0.16, H, 0.38, "tar", place(s * W / 2 + 0.03 * Math.sin(i * 9.1), H / 2, -D / 2 + 0.2 + i * 0.395)));
  for (const s of [1, -1]) for (let i = 0; i < 18; i++) { const x = -W / 2 + 0.2 + i * 0.39, h = H + (peak - H) * (1 - Math.abs(x) / (W / 2)) - 0.12; if (s > 0 && Math.abs(x) < 0.75) { parts.push(box(0.38, h - 2.15, 0.16, "tar", place(x, 2.15 + (h - 2.15) / 2, s * D / 2))); continue; } parts.push(box(0.38, h, 0.16, "tar", place(x, h / 2, s * D / 2 + 0.02 * Math.sin(i * 5)))); }
  const slope = Math.atan2(peak - H, W / 2), run = Math.hypot(peak - H, W / 2) + 0.95;
  for (const s of [1, -1]) {
    const roof = new THREE.BoxGeometry(run, 0.22, D + 1.7, 24, 1, 40), p = roof.attributes.position;
    for (let i = 0; i < p.count; i++) p.setY(i, p.getY(i) + 0.10 * noise2(p.getX(i) * 1.3 + 9, p.getZ(i) * 0.9 + s * 4) - 0.16 * Math.sin(((p.getZ(i) / D) + 0.5) * Math.PI));
    roof.computeVertexNormals();
    parts.push(kinded(roof, "roof", new THREE.Matrix4().makeTranslation(s * (W / 4 + 0.28), (peak + H) / 2 - 0.28, 0).multiply(new THREE.Matrix4().makeRotationZ(-s * slope))));
    for (const e of [1, -1]) parts.push(box(run + 1.5, 0.30, 0.10, "carved", new THREE.Matrix4().makeTranslation(s * (W / 4 - 0.18), (peak + H) / 2 + 0.24, e * (D / 2 + 0.88)).multiply(new THREE.Matrix4().makeRotationZ(-s * slope))));
  }
  for (const s of [1, -1]) parts.push(box(0.28, 2.3, 0.26, "carved", place(s * 0.75, 1.15, D / 2 + 0.05)));
  parts.push(box(1.9, 0.28, 0.30, "carved", place(0, 2.3, D / 2 + 0.05)));
  for (const e of [1, -1]) {
    parts.push(box(W + 0.5, 0.28, 0.20, "carved", place(0, H + 0.02, e * (D / 2 + 0.10))));
    for (const s of [1, -1]) {
      parts.push(box(0.30, H + 0.1, 0.30, "tar", place(s * W / 2, H / 2, e * (D / 2 + 0.03))));
      const neck = new THREE.CatmullRomCurve3([[0, 0, 0], [0.42, 0.42, 0], [0.62, 0.95, 0], [0.98, 1.22, 0], [1.42, 1.05, 0]].map(([x, y, z]) => new THREE.Vector3(x * s, y, z)));
      const g = new THREE.TubeGeometry(neck, 26, 0.12, 8), p = g.attributes.position, uv = g.attributes.uv;
      for (let i = 0; i < p.count; i++) { const t = uv.getX(i), c = neck.getPointAt(t), k = 1.15 - 0.55 * t + 0.75 * Math.exp(-(((t - 0.80) / 0.09) ** 2)); p.setXYZ(i, c.x + (p.getX(i) - c.x) * k, c.y + (p.getY(i) - c.y) * k, p.getZ(i) * 0.55); uv.setXY(i, t * 1.8, uv.getY(i) * 0.4); }
      g.computeVertexNormals();
      const crown = new THREE.Matrix4().makeTranslation(s * 0.62, peak + 0.62, e * (D / 2 + 0.88));
      parts.push(kinded(g, "tar", crown));
      for (let k = 0; k < 4; k++) { const at = neck.getPointAt(0.35 + k * 0.13); parts.push(kinded(new THREE.ConeGeometry(0.035, 0.22, 5).rotateZ(s * (0.9 - k * 0.35)), "tar", crown.clone().multiply(place(at.x - s * 0.08, at.y + 0.13, 0)))); }
    }
  }
  parts.push(box(1.3, 2.1, 0.05, "hall", place(0, 1.05, D / 2 - 0.1)));
  const leaf = new THREE.Matrix4().makeTranslation(-0.62, 1.05, D / 2 + 0.10).multiply(new THREE.Matrix4().makeRotationY(-0.62));
  for (let i = 0; i < 4; i++) parts.push(box(0.31, 2.05, 0.07, "tar", leaf.clone().multiply(place(0.16 + i * 0.315, 0, 0))));
  for (const y of [-0.62, 0.62]) parts.push(box(1.1, 0.07, 0.095, "metal", leaf.clone().multiply(place(0.58, y, 0))));
  parts.push(kinded(new THREE.TorusGeometry(0.075, 0.012, 6, 18), "metal", leaf.clone().multiply(place(1.08, -0.04, 0.05))));
  for (const s of [1, -1]) { parts.push(box(0.45, 0.45, 0.05, "glow", place(s * 2.0, 1.55, D / 2 + 0.05))); for (const k of [0, 1]) parts.push(box(k ? 0.05 : 0.5, k ? 0.5 : 0.05, 0.06, "tar", place(s * 2.0, 1.55, D / 2 + 0.09))); }
  for (const [x, kind] of [[-1.35, "shieldA"], [1.35, "shieldB"], [0, "shieldA"]]) parts.push(kinded(new THREE.CylinderGeometry(0.42, 0.45, 0.07, 24).rotateX(Math.PI / 2), kind, place(x, x ? 2.75 : 3.7, D / 2 + 0.16)));
  return mergeGeometries(parts);
}

function runestone(seed) {
  const g = new THREE.BoxGeometry(1, 1, 1, 56, 96, 16), p = g.attributes.position, uv = g.attributes.uv, face = g.attributes.normal.array.slice();
  for (let i = 0; i < p.count; i++) {
    const u = p.getX(i) * 2, y = p.getY(i) + 0.5, d = p.getZ(i) * 2, chip = fbm(y * 5 + seed, u * 2 + d + seed, 4) - 0.5, side = Math.abs(u) ** 7;
    const half = 0.64 * (1 - 0.62 * step(y, 0.60, 1.06) ** 1.5) * (0.93 + 0.10 * Math.sin(y * 4 + seed)) + 0.10 * chip * (0.35 + 0.65 * side);
    const deep = 0.21 * (1 - 0.55 * side) * (1 - 0.40 * step(y, 0.80, 1.0)) * (1.15 - 0.3 * y);
    const rough = 0.055 * (fbm(u * 2.2 + seed, y * 4.5 + d * 3, 4) - 0.5) + 0.016 * (fbm(u * 9 + seed, y * 19 + d, 3) - 0.5);
    p.setXYZ(i, u * half + 0.05 * Math.sin(y * 3 + seed), y * 2.42 + 0.17 * (fbm(u * 1.6 + seed, seed, 3) - 0.5) * y - 0.10 * u * u * y, d * deep + d * rough);
    if (Math.abs(face[i * 3 + 2]) < 0.9) uv.setXY(i, -9, -9);
  }
  g.computeVertexNormals();
  return kinded(g, "rune");
}


class Points {
  constructor(count, shared, texture, { additive = false }) {
    this.count = count;
    this.geometry = new THREE.InstancedBufferGeometry();
    this.geometry.setAttribute("position", new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0], 3));
    this.geometry.setIndex([0, 1, 2, 0, 2, 3]);
    this.at = new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4).setUsage(THREE.DynamicDrawUsage);
    this.look = new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4).setUsage(THREE.DynamicDrawUsage);
    this.geometry.setAttribute("at", this.at);
    this.geometry.setAttribute("look", this.look);
    this.speed = new Float32Array(count * 3);
    this.life = new Float32Array(count * 2);
    this.mesh = new THREE.Mesh(this.geometry, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending, uniforms: { ambientUp: shared.ambientUp, sunColor: shared.sunColor, sunDirection: shared.sunDirection },
      vertexShader: `attribute vec4 at, look; varying vec2 vAt; varying vec4 vLook; varying vec3 vWay; void main() { vAt = position.xy; vLook = look; vec4 p = viewMatrix * vec4(at.xyz, 1.); vWay = normalize(at.xyz - cameraPosition); p.xy += position.xy * at.w; gl_Position = at.w > 0. ? projectionMatrix * p : vec4(2., 2., 2., 1.); }`,
      fragmentShader: `varying vec2 vAt; varying vec4 vLook; varying vec3 vWay; uniform vec3 ambientUp, sunColor, sunDirection; void main() { float r = length(vAt); ${texture} }` }));
    this.mesh.frustumCulled = false;
    this.mesh.layers.set(1);
    this.next = 0;
  }
  emit(p, v, life, size, color) {
    const i = this.next; this.next = (i + 1) % this.count;
    this.at.array.set([p.x, p.y, p.z, size], i * 4); this.speed.set([v.x, v.y, v.z], i * 3); this.life.set([life, life], i * 2); this.look.array.set([...color, 0], i * 4);
  }
}

export class World {
  constructor(scene, shared, renderer, pack) {
    this.scene = scene; this.shared = shared; this.renderer = renderer;
    const N = 768, data = new Float32Array(N * N);
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) data[j * N + i] = height(((i + 0.5) / N) * 96 - 48, ((j + 0.5) / N) * 96 - 48);
    this.ground = data; this.N = N;
    shared.ground = { value: Object.assign(new THREE.DataTexture(data, N, N, THREE.RedFormat, THREE.FloatType), { needsUpdate: true }) };
    this.track = new Uint8Array(1024 * 1024 * 2);
    this.trackTexture = Object.assign(new THREE.DataTexture(this.track, 1024, 1024, THREE.RGFormat, THREE.UnsignedByteType), { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, magFilter: THREE.LinearFilter, minFilter: THREE.LinearFilter, needsUpdate: true });
    shared.tracks = { value: this.trackTexture };
    shared.patchCentre = { value: new THREE.Vector2() };
    const terrain = new THREE.PlaneGeometry(96, 96, 384, 384).rotateX(-Math.PI / 2), tp = terrain.attributes.position;
    for (let i = 0; i < tp.count; i++) tp.setY(i, this.heightAt(tp.getX(i), tp.getZ(i)));
    terrain.computeVertexNormals();
    const land = new THREE.Mesh(terrain, snowSurface(shared));
    const patch = new THREE.Mesh(new THREE.PlaneGeometry(11.2, 11.2, 420, 420).rotateX(-Math.PI / 2), snowSurface(shared, { patch: true }));
    patch.frustumCulled = false;
    land.receiveShadow = patch.receiveShadow = true;
    patch.layers.set(1);
    scene.add(land, patch);
    const outer = new THREE.RingGeometry(46, 1900, 720, 170), op = outer.attributes.position;
    for (let i = 0; i < op.count; i++) {
      let x = op.getX(i), z = op.getY(i), r = Math.hypot(x, z);
      const k = Math.max(0, (r - 46) / 1854) ** 2.1, R = 46 + 1854 * k;
      x *= R / r; z *= R / r;
      const y = far(x, z);
      op.setXYZ(i, x, y - 0.25, z);
    }
    outer.computeVertexNormals();
    const index = outer.index.array;
    for (let i = 0; i < index.length; i += 3) [index[i], index[i + 1]] = [index[i + 1], index[i]];
    outer.computeVertexNormals();
    this.distant = (x, z) => {
      const row = ((Math.hypot(x, z) - 46) / 1854) ** (1 / 2.1) * 170, col = ((Math.atan2(z, x) / (2 * Math.PI) + 1) % 1) * 720, j = Math.floor(row), i = Math.floor(col), at = (a, b) => op.getY(b * 721 + a);
      return lerp(lerp(at(i, j), at(i + 1, j), col - i), lerp(at(i, j + 1), at(i + 1, j + 1), col - i), row - j);
    };
    const range = new THREE.Mesh(outer, this.mountain());
    range.frustumCulled = false;
    scene.add(range);
    const dome = new THREE.Mesh(new THREE.SphereGeometry(3000, 64, 40), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: shared, vertexShader: "varying vec3 vWay; void main() { vWay = position; gl_Position = (projectionMatrix * vec4(mat3(viewMatrix) * position, 1.)).xyww; }", fragmentShader: `precision highp float; varying vec3 vWay; ${noise}${skyGlsl} void main() { gl_FragColor = vec4(skyColorAt(normalize(vWay), 1.), 1.); }` }));
    dome.frustumCulled = false; dome.renderOrder = -1;
    scene.add(dome);
    this.water();
    shared.runeImage = { value: carving() };
    const prop = propMaterial(shared), props = [];
    const add = (g, x, z, ry, s = 1, sink = 0) => { const m = new THREE.Mesh(g, prop); m.position.set(x, this.heightAt(x, z) - sink, z); m.rotation.y = ry; m.scale.setScalar(s); m.castShadow = m.receiveShadow = true; scene.add(m); props.push(m); return m; };
    this.house = add(longhouse(), -13.5, 7.5, 1.9, 1, 0.25);
    this.house.layers.set(1);
    this.ship = add(longship(), 9.0, -25.5, 2.05);
    this.ship.position.y = WATER + 0.35;
    const stones = [[5.2, -6.2, -0.5, 1.12], [-4.6, -7.4, 0.42, 1.0], [8.4, 1.6, -1.35, 0.85], [-8.0, -2.0, 1.1, 0.9]];
    stones.forEach(([x, z, r, s], i) => add(runestone(i * 3.7 + 1), x, z, r, s, 0.2));
    this.solids = [...stones.map(([x, z, , s]) => [x, z, 0.75 * s]), [FIRE.x, FIRE.z, 0.95]];
    const jetty = [];
    for (let i = 0; i < 46; i++) jetty.push(box(1.9, 0.07, 0.24, "wood", place(0.02 * Math.sin(i * 7), 0.02 * Math.sin(i * 3.1), -i * 0.27, 0, 0.02 * Math.sin(i * 5.3), 0)));
    for (let i = 0; i < 6; i++) for (const s of [1, -1]) jetty.push(kinded(new THREE.CylinderGeometry(0.10, 0.12, 3.6, 9).translate(0, -1.0, 0), "bark", place(s * 1.02, 0, -i * 2.4)));
    const pier = add(mergeGeometries(jetty), 3.2, -12.8, -0.12);
    pier.position.y = WATER + 0.95;
    const { meshes } = pack, coats = new Map();
    const coat = (material, snow) => { const key = `${material.uuid}${snow}`; if (!coats.has(key)) coats.set(key, scanned(material, shared, { snow })); return coats.get(key); };
    const spread = (geometry, material, spots, shadow = true) => {
      const mesh = new THREE.InstancedMesh(geometry, material, spots.length);
      spots.forEach((m, i) => mesh.setMatrixAt(i, m));
      mesh.castShadow = shadow; mesh.receiveShadow = true;
      mesh.layers.set(1);
      scene.add(mesh);
      return mesh;
    };
    const seat = (names) => { const box = new THREE.Box3(); for (const { geometry } of names.flatMap((n) => meshes[n])) { geometry.computeBoundingBox(); box.union(geometry.boundingBox); } const c = box.getCenter(new THREE.Vector3()); return new THREE.Matrix4().makeTranslation(-c.x, -box.min.y, -c.z); };
    const strew = (names, spots, snow = 1) => { const base = seat(names); for (const { geometry, material } of names.flatMap((n) => meshes[n])) spread(geometry, coat(material, snow), spots.map((m) => m.clone().multiply(base))); };
    const on = (x, z, ry = 0, s = 1, sink = 0, rx = 0, rz = 0) => place(x, this.heightAt(x, z) - sink, z, rx, ry, rz, s);
    let seed = 5;
    const random = () => (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
    const homestead = (x, z, margin = 0) => Math.hypot(x + 13.5, z - 7.5) < 9.5 + margin || (Math.abs(x - 3) < 2 && z < -9);
    strew(["stone_fire_pit"], [on(FIRE.x, FIRE.z, 0.6, 1.02, 0.10)], 0.35);
    const embers = [];
    for (let i = 0; i < 7; i++) { const a = (i / 7) * Math.PI * 2 + 0.2; embers.push(kinded(new THREE.CylinderGeometry(0.045, 0.06, 0.82, 8).rotateZ(0.95), "bark", place(Math.cos(a) * 0.18, 0.30, Math.sin(a) * 0.18, 0, -a, 0))); }
    add(mergeGeometries(embers), FIRE.x, FIRE.z, 0);
    const stoneNames = ["boulder_04", "boulder_02", ...[1, 2, 3, 4, 5, 6].map((i) => `rock_moss_set_01_rock0${i}`)], stonesAt = stoneNames.map(() => []);
    for (let i = 0; i < 70; i++) {
      const a = random() * 6.28, r = 6.5 + random() * 32, x = Math.cos(a) * r, z = Math.sin(a) * r - 2, s = 0.28 + random() ** 2.4 * 1.15;
      if (homestead(x, z) || Math.hypot(x - FIRE.x, z - FIRE.z) < 3 || Math.hypot(x - 6.5, z - 2.5) < 3.2) continue;
      stonesAt[i % stoneNames.length].push(on(x, z, a * 5, s, s * 0.30, (random() - 0.5) * 0.3));
      if (s > 0.35 && r < 24) this.solids.push([x, z, s * 1.05]);
    }
    for (let i = 0; i < 90; i++) { const x = -34 + i * 0.78 + random(), z = -15.5 + 0.0025 * x * x - random() * 5.5; if (homestead(x, z)) continue; stonesAt[i % stoneNames.length].push(on(x, z, random() * 6, 0.25 + random() ** 2 * 1.1, 0.12)); }
    stoneNames.forEach((name, i) => strew([name], stonesAt[i]));
    const pebbles = [];
    for (let i = 0; i < 520; i++) { const a = random() * 6.28, r = 2.5 + random() * 26, x = Math.cos(a) * r, z = Math.sin(a) * r; if (fbm(x * 0.22 + 7, z * 0.22, 3) > 0.46) pebbles.push(on(x, z, a * 9, 0.05 + 0.11 * random() ** 2, 0.02, random(), random())); }
    [2.3, 7.9, 4.1].forEach((shape, t) => spread(pebble(shape), prop, pebbles.filter((_, i) => i % 3 === t)));
    for (const kind of ["a", "b", "c"]) strew([`dry_branches_medium_01_${kind}`], Array.from({ length: 26 }, () => { const a = random() * 6.28, r = 3 + random() * 24; return on(Math.cos(a) * r, Math.sin(a) * r, random() * 6, 0.6 + random() * 0.8, 0.02, 0, random() * 0.3); }), 0.45);
    strew(["tree_stump_01"], [on(-6.2, 3.6, 0.7, 0.62, 0.02), on(5.4, 10.8, 2, 1.1, 0.1), on(-3, 14.5, 1, 1.2, 0.1), on(14, -4, 4, 0.9, 0.1)], 0.6);
    strew(["wooden_axe_03"], [on(-6.15, 3.55, 0.4, 1.35, -0.12, 0.55, Math.PI - 0.25)], 0);
    strew(["dead_tree_trunk"], [on(-5.6, 0.0, 1.25, 0.85, 0.02), on(8.5, 6.5, 0.6, 1.5, 0.05)], 0.55);
    this.solids.push([-6.2, 3.6, 0.55], [5.4, 10.8, 0.8], [-3, 14.5, 0.9], [14, -4, 0.7], [-5.6, 0, 0.5], [-3.35, 3.0, 0.6]);
    const yard = (dx, dz, ry = 0, s = 1, lift = 0) => { const m = this.house.matrix.compose(this.house.position, this.house.quaternion, this.house.scale), p = new THREE.Vector3(dx, 0, dz).applyMatrix4(m); return place(p.x, this.heightAt(p.x, p.z) + lift, p.z, 0, this.house.rotation.y + ry, 0, s); };
    strew(["wooden_barrels_01_barrel01"], [yard(2.75, 8.35), yard(3.45, 8.05, 1), yard(-3.6, 8.5, 2), on(1.4, -13.9, 1)], 0.8);
    strew(["wooden_barrels_01_barrel02"], [yard(3.1, 8.95, 2), yard(-4.6, 6.9, 0.4), on(4.75, -13.4, 2)], 0.8);
    strew(["wooden_crate_01", "wooden_crate_01_lid", "wooden_crate_01_latch"], [yard(-3.0, 8.95, 0.3, 1.2), yard(-2.9, 8.95, 0.7, 1.05, 0.41), on(1.6, -12.9, 0.5, 1.2), on(-2.0, 0.0, 2.2, 0.95)], 0.7);
    strew(["wooden_bucket_01", "wooden_bucket_01_handle"], [yard(2.2, 9.1), on(-4.7, 2.2, 1)], 0.3);
    strew(["wooden_lantern_01", "wooden_lantern_01_door", "wooden_lantern_01_handle"], [yard(-2.9, 8.95, 0.2, 1, 0.80), on(-1.95, 0.05, 2, 1, -0.33)], 0.2);
    const extras = new THREE.Group();
    const stay = (geometry, m) => { const mesh = new THREE.Mesh(geometry, prop); m.decompose(mesh.position, mesh.quaternion, mesh.scale); mesh.castShadow = mesh.receiveShadow = true; mesh.layers.set(1); extras.add(mesh); };
    stay(woodpile(), yard(4.2, 2.2, Math.PI / 2)); stay(woodpile(), yard(4.2, 5.1, Math.PI / 2));
    stay(rack(), on(-9.6, -6.6, 0.5)); stay(rack(), on(-13.6, -5.0, 0.35));
    stay(fence(12), on(-24, 17.5, -0.12)); stay(fence(13.6), on(-10.5, 19.4, 0.10)); stay(fence(10.2), on(4.5, 17.0, 0.42)); stay(fence(8.5), on(12.5, 6.8, 1.25));
    const lamps = [[0.9, -11.6], [5.4, -11.3], [-7.4, 5.2], [1.6, 7.6], [-9.8, 0.4]];
    for (const [x, z] of lamps) stay(torch(), on(x, z));
    this.lamps = lamps.map(([x, z]) => new THREE.Vector3(x, this.heightAt(x, z) + 1.86, z));
    stay(banner(), on(-7.6, 1.6, 2.2)); stay(banner(), on(6.6, -8.6, -0.3)); stay(banner(), on(-1.4, -9.6, -0.2));
    for (const [x, z, ry] of [[-31, 21, 2.3], [-37, 3, 1.35], [-21, 34, 2.75]]) { stay(longhouse(), on(x, z, ry, 0.92, 0.3)); }
    stay(bench(), on(BENCH.x, BENCH.z, -0.04));
    scene.add(extras);
    this.solids.push([-9.6, -6.6, 1.5], [-13.6, -5, 1.5], [-7.6, 1.6, 0.3], [6.6, -8.6, 0.3], [-1.4, -9.6, 0.3], ...lamps.map(([x, z]) => [x, z, 0.3]));
    const seeds = [11, 29, 53], trees = [...seeds.map((s) => pine(s)), ...seeds.map((s) => pine(s, 20, 1, 2))], spots = trees.map(() => []);
    for (let i = 0; i < 2300; i++) {
      const x = (random() - 0.5) * 150, z = (random() - 0.5) * 140 + 22, y = height(x, z), r = Math.hypot(x, z - 1);
      if (r < 15.5 || r > 72 || y < -0.35 || homestead(x, z, 1.5) || Math.hypot(x + 31, z - 21) < 9 || Math.hypot(x + 37, z - 3) < 9 || Math.hypot(x + 21, z - 34) < 9 || (z < 2 && Math.abs(x) < 13 - z * 0.25) || fbm(x * 0.05 + 30, z * 0.05, 3) < 0.33 + (r < 30 ? 0.05 : 0)) continue;
      spots[i % 3 + (r > 34 ? 3 : 0)].push([x, y - 0.1, z, random() * 6.28, (0.75 + random() * 0.95) * (r < 34 ? 1.1 : 1.35)]);
      if (r < 24) this.solids.push([x, z, 0.35]);
    }
    const treeMaterial = propMaterial(shared, { sway: 0.0009 });
    const SECTORS = 10, sector = ([x, , z]) => Math.floor((Math.atan2(z, x) / (2 * Math.PI) + 0.5) * SECTORS) % SECTORS;
    trees.forEach((g, t) => {
      for (let s = 0; s < SECTORS; s++) {
        const grove = spots[t].filter((spot) => sector(spot) === s);
        if (grove.length) spread(g, treeMaterial, grove.map(([x, y, z, ry, size]) => place(x, y, z, 0, ry, 0, size)), t < 3);
      }
    });
    const strawMaterial = propMaterial(shared, { sway: 0.35 });
    for (let t = 0; t < 3; t++) spread(tuft(t + 1), strawMaterial, Array.from({ length: 900 }, () => { const a = random() * 6.28, r = 3 + random() ** 0.7 * 34; return [Math.cos(a) * r, Math.sin(a) * r]; }).filter(([x, z]) => fbm(x * 0.16 + 3, z * 0.16 + 8, 3) > 0.47 && height(x, z) > -0.7 && !homestead(x, z)).map(([x, z]) => on(x, z, random() * 6, 0.7 + random() * 0.9)), false);
    this.forest(seeds.map((s) => pine(s, 26, 2, 3)), random);
    this.fireLight = new THREE.PointLight(0xffbe8c, 0, 16, 2);
    this.fireLight.position.copy(FIRE).setY(this.heightAt(FIRE.x, FIRE.z) + 0.75);
    scene.add(this.fireLight);
    this.flame = this.fire();
    const soft = "float a = smoothstep(1., .0, r); a *= a;";
    this.snow = new Points(5200, shared, `${soft} vec3 c = ambientUp * .9 + .28 + sunColor * (.035 + .22 * pow(max(dot(vWay, sunDirection), 0.), 8.)); gl_FragColor = vec4(c, a * vLook.a);`, {});
    this.puff = new Points(700, shared, `${soft} vec3 c = ambientUp * .75 + .12 + sunColor * (.05 + .16 * pow(max(dot(vWay, sunDirection), 0.), 4.)); gl_FragColor = vec4(c * vLook.r, a * vLook.a);`, {});
    this.embers = new Points(260, shared, `${soft} gl_FragColor = vec4(vLook.rgb * a * vLook.a, 1.);`, { additive: true });
    for (const p of [this.snow, this.puff, this.embers]) scene.add(p.mesh);
    this.flakes = Float32Array.from({ length: this.snow.count * 4 }, () => Math.random());
    this.fall = 1;
  }

  forest(models, random) {
    const { shared, renderer } = this, W = 256, H = 640, target = new THREE.WebGLRenderTarget(W * 3, H, { generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, samples: 4, anisotropy: 4 });
    const plain = new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: { boughImage: shared.boughImage }, vertexShader: "attribute float kind; varying vec2 vAt; varying vec3 vRest; varying float vKind; void main() { vAt = uv; vRest = position; vKind = kind; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
      fragmentShader: `uniform sampler2D boughImage; varying vec2 vAt; varying vec3 vRest; varying float vKind; void main() { if (vKind > 6.5) { gl_FragColor = vec4(.22, .17, .15, 1.); return; } vec4 leaf = textureLod(boughImage, gl_FrontFacing ? vAt : vAt - vec2(0., .5), 1.); if (leaf.a < .4) discard; float girth = 1.75 * pow(max(1. - (vRest.y - .75) / 6.6, .05), .72); gl_FragColor = vec4(leaf.rgb * mix(.45, 1., smoothstep(.08, .95, length(vRest.xz) / girth)), 1.); }` });
    const studio = new THREE.Scene(), camera = new THREE.OrthographicCamera(-1.4, 1.4, 7, 0, 0.1, 20);
    camera.position.z = 8;
    renderer.setRenderTarget(target); renderer.setClearColor(0x1c2620, 0); renderer.clear(); renderer.autoClear = false;
    models.forEach((g, i) => { const mesh = new THREE.Mesh(g, plain); studio.add(mesh); target.viewport.set(i * W, 0, W, H); renderer.setRenderTarget(target); renderer.render(studio, camera); studio.remove(mesh); });
    renderer.autoClear = true; renderer.setRenderTarget(null); renderer.setClearColor(0x000000, 1);
    const material = new THREE.MeshStandardMaterial({ roughness: 0.9 });
    material.onBeforeCompile = (shader) => {
      shader.uniforms.treeImage = { value: target.texture };
      shader.vertexShader = `${FULL} varying vec2 vAt; varying float vTone;\n${shader.vertexShader}`.replace("#include <begin_vertex>", `mat4 placed = modelMatrix * instanceMatrix; vec3 root = placed[3].xyz; float size = length(placed[1].xyz); vec3 side = normalize(cross(vec3(0., 1., 0.), cameraPosition - root)); vec3 transformed = position;
        vWorldAt = root + (side * position.x + vec3(0., position.y, 0.)) * size; vUpNormal = normalize(side * position.x * .9 + normalize(cross(side, vec3(0., 1., 0.))) * .8 + vec3(0., .55, 0.)); vNormal = normalize(mat3(viewMatrix) * vUpNormal); float pick = float(gl_InstanceID % 3); vAt = vec2((pick + position.x / 2.8 + .5) / 3., position.y / 7.); vTone = fract(sin(root.x * 12.9 + root.z * 78.2) * 43758.5);`)
        .replace("#include <project_vertex>", "vec4 mvPosition = viewMatrix * vec4(vWorldAt, 1.); gl_Position = projectionMatrix * mvPosition;").replace("#include <worldpos_vertex>", "vec4 worldPosition = vec4(vWorldAt, 1.);");
      shader.fragmentShader = `${FULL} varying vec2 vAt; varying float vTone; uniform sampler2D treeImage;\n${shader.fragmentShader}`.replace("#include <color_fragment>", `vec4 tree = texture2D(treeImage, vAt); vec2 texel = fwidth(vAt) * vec2(768., 640.); float lod = log2(max(max(texel.x, texel.y), 1.)); if (tree.a * (1. + lod * .22) < .5) discard; diffuseColor.rgb = pow(tree.rgb / max(tree.a, .3), vec3(2.2)) * mix(vec3(.42, .50, .44), vec3(1.05, 1.02, 1.), vTone * vTone);`);
      fogged(shader, shared);
    };
    const spots = [];
    for (let i = 0; i < 90000 && spots.length < 34000; i++) {
      const a = random() * Math.PI * 2, r = 66 + 640 * random() ** 1.5, x = Math.cos(a) * r, z = Math.sin(a) * r, inner = Math.abs(x) < 47.5 && Math.abs(z) < 47.5, y = inner ? this.heightAt(x, z) : this.distant(x, z);
      if (y < -0.3 || y > 150 + 60 * random() || fbm(x * 0.016 + 11, z * 0.016 + 5, 4) + 0.12 * random() < 0.36) continue;
      const rise = Math.hypot(this.distant(x + 6, z) - y, this.distant(x, z + 6) - y) / 6;
      if (rise > 1.35) continue;
      spots.push([x, y - 0.5, z, 0.9 + random() ** 1.6 * 2.1]);
    }
    const card = new THREE.PlaneGeometry(2.8, 7).translate(0, 3.5, 0), mesh = new THREE.InstancedMesh(card, material, spots.length);
    spots.forEach(([x, y, z, s], i) => mesh.setMatrixAt(i, place(x, y, z, 0, 0, 0, s)));
    mesh.frustumCulled = false;
    this.scene.add(mesh);
  }

  heightAt(x, z) {
    const { N, ground } = this, gx = ((x + 48) / 96) * N - 0.5, gz = ((z + 48) / 96) * N - 0.5;
    if (gx < 0 || gz < 0 || gx >= N - 1 || gz >= N - 1) return height(x, z);
    const i = gx | 0, j = gz | 0, u = gx - i, w = gz - j;
    return lerp(lerp(ground[j * N + i], ground[j * N + i + 1], u), lerp(ground[(j + 1) * N + i], ground[(j + 1) * N + i + 1], u), w);
  }

  stamp(x, z, angle, long = 0.150, wide = 0.062, depth = 1) {
    const S = 1024, scale = S / 20.48, cx = x * scale, cz = z * scale, R = Math.ceil((long + 0.12) * scale), c = Math.cos(angle), s = Math.sin(angle);
    for (let j = -R; j <= R; j++) for (let i = -R; i <= R; i++) {
      const px = (Math.round(cx) + i - cx) / scale, pz = (Math.round(cz) + j - cz) / scale, a = (px * s + pz * c) / long, b = (px * c - pz * s) / (wide * (1 + 0.18 * Math.min(1, Math.max(-1, a)) - 0.25 * (Math.abs(a + 0.25) < 0.22)));
      const d = Math.sqrt(a * a * (Math.abs(a) > 0.6 ? 1 : 0.8) + b * b) + 0.10 * (noise2(px * 60 + x * 9, pz * 60 + z * 9) - 0.5);
      const at = (((Math.round(cz) + j) & (S - 1)) * S + ((Math.round(cx) + i) & (S - 1))) * 2;
      this.track[at] = Math.max(this.track[at], 255 * depth * (1 - step(d, 0.80, 1.12)));
      this.track[at + 1] = Math.max(this.track[at + 1] * (d < 1 ? 0.4 : 1), 95 * depth * Math.exp(-(((d - 1.32) / 0.22) ** 2)));
    }
    this.trackTexture.needsUpdate = true;
  }

  clearTracks() { this.track.fill(0); this.trackTexture.needsUpdate = true; }

  mountain() {
    const material = new THREE.MeshStandardMaterial({ roughness: 0.9 }), { shared } = this;
    material.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, { rockImage: shared.rockImage, cliffImage: shared.cliffImage });
      shader.vertexShader = `${FULL}\n${shader.vertexShader}`.replace("#include <begin_vertex>", WORLD_VERTEX);
      shader.fragmentShader = `${FULL}\nuniform sampler2D rockImage, cliffImage;\n${noise}\n${bump}\n${shader.fragmentShader}`.replace("#include <color_fragment>", `
        vec3 q = vWorldAt; float strata = fbm(vec3(q.x * .012, q.y * .07 + 3. * fbm(q * .01), q.z * .012)); float detail = fbm(q * .055);
        float up = normalize(vUpNormal).y; float hold = up + .42 * (detail - .5) + .20 * (strata - .5); float snowOn = smoothstep(.58, .74, hold);
        float forest = smoothstep(95., 25., q.y + 60. * (detail - .5)) * smoothstep(.45, .62, fbm(q.xz * .035) + .22) * smoothstep(.55, .75, up);
        vec3 w = pow(abs(normalize(vUpNormal)), vec3(4.)); w /= w.x + w.y + w.z; vec3 bed = vec3(q.x, q.y + 9. * fbm(q * .012), q.z);
        #define TRI(t, s) (texture2D(t, bed.zy * s).rgb * w.x + texture2D(t, bed.xz * s).rgb * w.y + texture2D(t, bed.xy * s).rgb * w.z)
        vec3 broad = TRI(cliffImage, .0085), close = TRI(cliffImage, .041), grit = TRI(rockImage, .13); float relief = dot(broad, vec3(.45)) + .6 * dot(close, vec3(.45)); snowOn = smoothstep(.40, .56, hold - .60 * (relief - .55));
        vec3 stone = broad * (.55 + 1.3 * close) * (.6 + .9 * grit); stone = mix(vec3(dot(stone, vec3(.33))), stone, .12) * mix(vec3(.56, .64, .80), vec3(.72, .74, .80), strata);
        vec3 c = mix(stone, vec3(.64, .69, .77), snowOn); float crowns = mix(.5, vnoise(q.xz * .55) * .6 + vnoise(q.xz * 1.3) * .4, resolved(vWorldAt, 1.6)); c = mix(c, mix(vec3(.018, .032, .030), vec3(.24, .28, .34), smoothstep(.55, .85, crowns)), forest * .55); diffuseColor.rgb = c;`)
        .replace("#include <normal_fragment_maps>", "normal = bumped(normal, -vViewPosition, 5. * fbm(q * .03) + 2.6 * relief * (1. - snowOn * .75) + 1.1 * fbm(q * .13) * (1. - snowOn * .6) + forest * .5 * crowns * resolved(vWorldAt, 2.), 1.);");
      fogged(shader, shared);
    };
    return material;
  }

  water() {
    const { shared } = this;
    const mirror = new Reflector(new THREE.PlaneGeometry(2600, 2600), { textureWidth: 1024, textureHeight: 576, clipBias: 0.02, multisample: 0, shader: {
      name: "Fjord", uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null } },
      vertexShader: "uniform mat4 textureMatrix; varying vec4 vMirror; varying vec3 vAt; void main() { vMirror = textureMatrix * vec4(position, 1.); vec4 w = modelMatrix * vec4(position, 1.); vAt = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }",
      fragmentShader: `precision highp float; uniform sampler2D tDiffuse, ground; uniform float time, fogDensity; varying vec4 vMirror; varying vec3 vAt; uniform vec3 sunDirection, sunColor, fogColor, glowColor, ambientUp; ${noise}
        float wave(vec2 p) { return fbm(p * .55 + vec2(time * .11, time * .17)) * .55 + fbm(p * 1.9 - vec2(time * .23, -time * .13)) * .20 + vnoise(p * 7. + time * .7) * .035; }
        void main() { vec3 way = vAt - cameraPosition; float l = length(way); way /= l; vec2 p = vAt.xz; float e = .06 + l * .0012; float h = wave(p); float soft = 1. / (1. + l * .010);
          vec3 n = normalize(vec3(-(wave(p + vec2(e, 0.)) - h) / e * .42 * soft, 1., -(wave(p + vec2(0., e)) - h) / e * .42 * soft));
          vec4 m = vMirror; m.xy += n.xz * m.w * vec2(.10, .16); vec3 seen = texture2DProj(tDiffuse, m).rgb;
          float f = .025 + .975 * pow(1. - max(dot(-way, n), 0.), 5.); vec3 deep = ambientUp * vec3(.035, .115, .130) + .004;
          vec2 g = (p + 48.) / 96.; float bed = max(abs(g.x - .5), abs(g.y - .5)) < .497 ? texture2D(ground, g).r : -9.; float depth_ = ${WATER.toFixed(2)} - bed;
          deep = mix(vec3(.09, .11, .11) * ambientUp * 1.6, deep, smoothstep(0., 1.4, depth_)); vec3 c = mix(deep, seen, f);
          vec3 half_ = normalize(sunDirection - way); c += sunColor * pow(max(dot(n, half_), 0.), 420.) * 1.6;
          float foam = smoothstep(.34, .02, depth_ + .10 * sin(time * .8 + p.x * .7) + .22 * (fbm(p * 2.6 + time * .06) - .5)) * smoothstep(.36, .62, fbm(p * 7. + time * .1)); c = mix(c, ambientUp * .9 + sunColor * .05, foam * .75);
          float haze = 1. - exp(-l * fogDensity); c = mix(c, fogColor + glowColor * pow(max(dot(way, sunDirection), 0.), 9.) * .8, haze); gl_FragColor = vec4(c, 1.); }` } });
    Object.assign(mirror.material.uniforms, { time: shared.time, fogDensity: shared.fogDensity, sunDirection: shared.sunDirection, sunColor: shared.sunColor, fogColor: shared.fogColor, glowColor: shared.glowColor, ambientUp: shared.ambientUp, ground: shared.ground });
    mirror.getRenderTarget().texture.type = THREE.HalfFloatType;
    mirror.rotation.x = -Math.PI / 2;
    mirror.position.y = WATER;
    this.mirror = mirror;
    this.scene.add(mirror);
  }

  fire() {
    const group = new THREE.Group(), { shared } = this;
    const material = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { time: shared.time },
      vertexShader: "varying vec2 vAt; varying float vId; void main() { vAt = uv; vId = float(gl_InstanceID); vec3 c = (modelMatrix * instanceMatrix * vec4(0., 0., 0., 1.)).xyz; vec3 side = normalize(vec3(viewMatrix[0][0], 0., viewMatrix[2][0])); vec3 p = c + side * position.x * 1.0 + vec3(0., position.y, 0.); gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.); }",
      fragmentShader: `precision highp float; uniform float time; varying vec2 vAt; varying float vId; ${noise} void main() { vec2 p = vec2((vAt.x - .5) * 1.7, vAt.y); float t = time * 1.9 + vId * 7.3; p.x += (fbm(vec2(p.x * 3. + vId, p.y * 2.6 - t)) - .47) * .42 * p.y; float w = .26 * pow(1. - p.y, .7) * smoothstep(-.03, .16, p.y); float f = smoothstep(w, w * .15, abs(p.x)); f *= smoothstep(.10, .62, fbm(vec2(p.x * 6. + vId * 3., p.y * 3.4 - t * 1.5)) + .52 * (1. - p.y)); f *= smoothstep(1., .55, p.y);
        vec3 c = mix(vec3(2.6, .42, .045), vec3(5.2, 2.6, .75), smoothstep(.25, .95, f * (1.15 - p.y))); gl_FragColor = vec4(c * f * .72, 1.); }` });
    const mesh = new THREE.InstancedMesh(new THREE.PlaneGeometry(1.95, 1.35).translate(0, 0.62, 0), material, 6);
    for (let i = 0; i < 6; i++) mesh.setMatrixAt(i, place(0.18 * Math.cos(i * 2.4), 0.10, 0.18 * Math.sin(i * 2.4)));
    mesh.frustumCulled = false;
    group.add(mesh);
    group.position.copy(FIRE).setY(this.heightAt(FIRE.x, FIRE.z));
    this.scene.add(group);
    return group;
  }

  mood(name) {
    const m = MOODS[name], { shared } = this;
    this.name = name;
    shared.sunDirection.value.set(...m.sun).normalize(); shared.sunColor.value.set(...m.sunColor); shared.skyDirection.value.set(...m.sky).normalize(); shared.skyColor.value.set(...m.skyColor);
    shared.ambientUp.value.set(...m.up); shared.ambientSide.value.set(...m.side); shared.ambientDown.value.set(...m.down); shared.fogColor.value.set(...m.fog); shared.glowColor.value.set(...m.glow);
    shared.fogDensity.value = m.density; shared.photo.value = m.photo; shared.aurora.value = m.aurora; shared.night.value = m.night;
    this.power = m.fire;
    this.exposure = m.exposure;
    this.softness = m.softness;
    this.fall = name === "storm" ? 1 : name === "gold" ? 0.42 : 0.22;
    const probe = new THREE.Scene();
    const dome = new THREE.Mesh(new THREE.SphereGeometry(50, 48, 32), new THREE.ShaderMaterial({ side: THREE.BackSide, uniforms: shared, vertexShader: "varying vec3 vWay; void main() { vWay = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
      fragmentShader: `precision highp float; varying vec3 vWay; uniform vec3 ambientDown; ${noise}${skyGlsl} void main() { vec3 d = normalize(vWay); vec3 c = d.y > -.02 ? skyColorAt(normalize(vec3(d.x, max(d.y, .004), d.z)), 0.) : vec3(0.); c = mix(c, dot(c, vec3(.3, .55, .15)) * vec3(.62, .92, 1.42), night * .82); vec3 snow = ambientDown * 1.05; float land = smoothstep(.09 + .06 * vnoise(d.xz * 5.), .02, d.y); c = mix(c, fogColor * .8, land * step(0., d.y) * .7); gl_FragColor = vec4(mix(snow, c, smoothstep(-.06, .02, d.y)), 1.); }` }));
    probe.add(dome);
    const maker = new THREE.PMREMGenerator(this.renderer);
    this.environment?.dispose();
    this.environment = maker.fromScene(probe, 0, 0.1, 100);
    this.scene.environment = this.environment.texture;
    maker.dispose();
  }

  update(dt, focus, camera, wind) {
    const { shared } = this, t = (shared.time.value += dt);
    shared.patchCentre.value.set(Math.round(focus.x / 0.08) * 0.08, Math.round(focus.z / 0.08) * 0.08);
    this.ship.position.y = WATER + 0.35 + 0.05 * Math.sin(t * 0.8); this.ship.rotation.z = 0.018 * Math.sin(t * 0.63); this.ship.rotation.x = 0.010 * Math.sin(t * 0.51);
    const flicker = 0.82 + 0.18 * Math.sin(t * 11.3) * Math.sin(t * 7.1) + 0.12 * Math.sin(t * 23);
    this.fireLight.intensity = this.power * 5.2 * flicker;
    shared.firePosition.value.copy(this.fireLight.position); shared.fireColor.value.set(1, 0.64, 0.36).multiplyScalar(this.power * 1.5 * flicker);
    const at = this.snow.at.array, look = this.snow.look.array, span = 13, active = this.snow.count * this.fall;
    for (let i = 0; i < this.snow.count; i++) {
      const s = this.flakes, k = i * 4, speed = 0.65 + 0.5 * s[k + 3];
      const wrap = (v, c) => c + ((((v - c) / span + 0.5) % 1) + 1) % 1 * span - span / 2;
      at[k] = wrap(s[k] * span + wind.x * t * 0.8 + 0.28 * Math.sin(t * 1.3 + i), camera.position.x); at[k + 1] = wrap(s[k + 1] * span - speed * t, camera.position.y); at[k + 2] = wrap(s[k + 2] * span + wind.z * t * 0.8 + 0.28 * Math.cos(t * 1.1 + i * 1.7), camera.position.z);
      const d = Math.hypot(at[k] - camera.position.x, at[k + 1] - camera.position.y, at[k + 2] - camera.position.z);
      at[k + 3] = i < active ? 0.0030 + 0.0042 * s[k + 3] : 0; look[k + 3] = 0.9 * step(d, 0.55, 1.4) * (1 - step(d, 5.2, 6.5));
    }
    this.snow.at.needsUpdate = this.snow.look.needsUpdate = true;
    if (Math.random() < dt * 34) this.embers.emit(new THREE.Vector3(FIRE.x + (Math.random() - 0.5) * 0.4, this.fireLight.position.y - 0.3, FIRE.z + (Math.random() - 0.5) * 0.4), new THREE.Vector3((Math.random() - 0.5) * 0.5, 1.2 + Math.random(), (Math.random() - 0.5) * 0.5), 1.8 + Math.random() * 1.6, 0.0055, [9, 2.8, 0.5]);
    for (const p of [this.puff, this.embers]) {
      const hot = p === this.embers;
      for (let i = 0; i < p.count; i++) {
        const l = p.life[i * 2];
        if (l <= 0) { p.at.array[i * 4 + 3] = 0; continue; }
        p.life[i * 2] = l - dt; const k = 1 - (l - dt) / p.life[i * 2 + 1];
        const v = p.speed, j = i * 3, drag = Math.exp(-dt * (hot ? 0.6 : 2.4));
        for (let c = 0; c < 3; c++) { const push = [wind.x, hot ? 0.5 : 0, wind.z][c]; v[j + c] = push * 0.45 + (v[j + c] - push * 0.45) * drag; if (hot) v[j + c] += Math.sin(t * 5 + i * 3 + c * 2) * dt * 1.6; p.at.array[i * 4 + c] += v[j + c] * dt; }
        if (!hot) p.at.array[i * 4 + 3] *= 1 + dt * 1.9 * (1 - k);
        p.look.array[i * 4 + 3] = hot ? (1 - k) * (0.6 + 0.4 * Math.sin(t * 19 + i)) * step(Math.hypot(p.at.array[i * 4] - camera.position.x, p.at.array[i * 4 + 1] - camera.position.y, p.at.array[i * 4 + 2] - camera.position.z), 0.7, 1.5) : Math.sin(Math.PI * Math.min(1, k * 1.05) ** 0.5) * p.look.array[i * 4 + 2] * 0.34;
      }
      p.at.needsUpdate = p.look.needsUpdate = true;
    }
  }
}
