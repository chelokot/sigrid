import * as THREE from "three";
import { bump, knot, noise } from "./glsl.js";

const surface = /* glsl */ `
varying float vKind, vEdge; varying vec2 vCloth, vFold; varying vec3 vRestPosition; varying float vPile;
uniform float snowed;
${noise}${knot}${bump}
struct Surface { vec3 color; float rough, metal, height, sheen, coat; };
float grain(vec2 p) { vec2 c = cells(p * 520.); vec2 d = cells(p * 1150. + 4.); return smoothstep(0., .22, c.y - c.x) * .65 + smoothstep(0., .25, d.y - d.x) * .35; }
float stitches(float along, float across, float at) { float dash = abs(fract(along / .0062) - .5) * .0062; return smoothstep(.00085, .0004, length(vec2(max(dash - .0019, 0.), across - at))); }
Surface gold(vec2 p, float cavity) {
  Surface s; float n = fbm(vRestPosition * 160.);
  s.color = mix(vec3(.86, .52, .20), vec3(.70, .38, .13), n); s.color = mix(vec3(.10, .055, .025), s.color, smoothstep(.05, .5, cavity));
  s.rough = mix(.62, .25, smoothstep(.1, .7, cavity)) + .16 * (n - .5); s.metal = mix(.6, 1., smoothstep(.1, .4, cavity)); s.height = .00006 * n; s.sheen = 0.; s.coat = 0.; return s; }
Surface leather(vec2 p, float edge, vec3 tint, float tooled) {
  Surface s; float g = grain(p), big = fbm(vRestPosition * 26.), wear = smoothstep(.006, .0005, edge) * .6 + smoothstep(.56, .75, fbm(vRestPosition * 60. + 3.)) * .35;
  s.color = tint * (.62 + .75 * big) * (.80 + .20 * g); s.color = mix(s.color, tint * 2.3 + .015, wear * .6);
  s.rough = .50 + .16 * big - .12 * g * .5; s.metal = 0.; s.height = .00012 * g + .0006 * (fbm(vRestPosition * 75.) - .5) - .0007 * smoothstep(.0025, .0, edge); s.sheen = 0.; s.coat = .18;
  float stitch = stitches(p.x, edge, .0062); s.height += .00045 * stitch - .0004 * smoothstep(.0016, .0, abs(edge - .0062)) * (1. - stitch);
  s.color = mix(s.color, vec3(.42, .29, .16), stitch * .9);
  if (tooled > 0.) s.height += tooled; return s; }
vec3 tuft(vec2 p) { vec2 i = floor(p); vec3 r = fract(sin(vec3(dot(i, vec2(127.1, 311.7)), dot(i, vec2(269.5, 183.3)), dot(i, vec2(419.2, 371.9)))) * 43758.5453); return vec3(length(fract(p) - .28 - .44 * r.xy), r.z, r.x); }
float combed(vec2 p, float level) {
  vec2 lean = vec2(fbm(p * 140.) - .5, .55 + .7 * (fbm(p * 90. + 7.) - .5)) * .0026 * level * level;
  vec2 q = (p - lean) * 1500.; 
  vec3 c = tuft(q); float tall = c.y * c.y * .75 + .30 * smoothstep(.35, .7, fbm(p * 260.));
  if (c.x > mix(.42, .16, level) || level > tall) discard;
  return mix(.62, 1.30, level) * (.8 + .4 * c.z); }
float rumple(vec2 p) {
  vec2 press = smoothstep(vec2(.015), vec2(.16), vFold); vec2 bent = p + .010 * (vec2(fbm(p * 14.), fbm(p * 14. + 5.)) - .5);
  float across = 1. - abs(2. * vnoise(vec2(bent.x * 95., bent.y * 16.)) - 1.), down = 1. - abs(2. * vnoise(vec2(bent.x * 13. + 3., bent.y * 80.)) - 1.);
  return .0022 * press.x * across + .0022 * press.y * down + .0011 * (fbm(p * 24.) - .5); }
Surface wool(vec2 p, vec3 tint, float scale) {
  Surface s; vec2 q = p / scale; float diagonal = q.x + q.y; float twill = .5 + .5 * sin(diagonal * 6.28318); float thread = .5 + .5 * sin((q.x - q.y) * 6.28318 * 2.);
  float fuzz = fbm(p * 900.), fold = fbm(vRestPosition * 18.);
  float fade = clamp(1. - fwidth(diagonal) * 1.3, 0., 1.); twill = mix(.5, twill, fade); thread = mix(.5, thread, fade);
  float felt = fbm(p * 210.) - .5, heather = fbm(p * vec2(1300., 420.)) - .5;
  s.color = tint * (.70 + .30 * twill) * (.85 + .3 * fuzz) * (.80 + .42 * fold) * (1. + .55 * felt); s.color = mix(s.color, s.color * 1.9 + .006, smoothstep(.10, .30, heather) * .5); s.rough = .92; s.metal = 0.; s.height = .00032 * scale / .0016 * (twill * .7 + thread * .3) + .00016 * fuzz + .00034 * felt + rumple(p); s.sheen = .8; s.coat = 0.; return s; }
Surface embroidered(Surface s, vec2 along, float edge, float width) {
  float t = (edge / width - .5) * 2.;
  float inside = smoothstep(1., .94, abs(t));
  vec3 k = plait(vec2(along.x / width * 3.0, t * 1.55), 3.);
  float cord = smoothstep(.11, .04, abs(abs(t) - .88));
  float silk = .5 + .5 * sin((along.x + edge * (k.z - 1.)) * 5200.); silk = mix(.5, silk, clamp(1. - fwidth(along.x) * 1600., 0., 1.));
  float gilt = max(k.y, cord);
  vec3 ground = vec3(.085, .020, .018) * (.8 + .4 * vnoise(along * 1500.));
  vec3 thread = mix(vec3(.80, .50, .19), vec3(.88, .64, .32), k.x) * (.72 + .36 * silk) * mix(.55, 1., smoothstep(.0, .6, max(k.x, cord)));
  s.color = mix(s.color, mix(ground, thread, gilt), inside); s.rough = mix(s.rough, mix(.9, .44, gilt), inside); s.metal = mix(s.metal, .42 * gilt, inside);
  s.height += inside * .0009 * max(k.x, cord * .8) + inside * gilt * silk * .00010; s.sheen *= 1. - inside * .8; return s; }
Surface material() {
  Surface s; int kind = int(vKind + .5); vec2 p = vCloth; float edge = vEdge;
  if (kind == 0) { s = wool(p, vec3(.018, .078, .105), .0017); s = embroidered(s, p, edge - .002, .021); }
  else if (kind == 1) {
    float band = 0.; vec2 at = p;
    vec3 k = plait(vec2(p.x * 95., (edge - .024) * 105.), 3.);
    float frame = smoothstep(.0014, .0006, abs(edge - .0135)) + smoothstep(.0014, .0006, abs(edge - .0345));
    band = edge < .5 ? .0011 * k.x * smoothstep(.0345, .0325, edge) * smoothstep(.0135, .0155, edge) - .0006 * frame : 0.;
    s = leather(p, edge, vec3(.150, .062, .026), band); s.color *= 1. - .45 * clamp(frame, 0., 1.);
    s.color = mix(s.color * (edge > .0145 && edge < .034 ? .62 : 1.), s.color * 1.3, k.x * step(.0145, edge) * step(edge, .034)); }
  else if (kind == 2) s = leather(p, edge, vec3(.060, .026, .014), 0.);
  else if (kind == 3) {
    float r = length(p), a = atan(p.y, p.x);
    float ring = smoothstep(.0009, .0003, abs(r - .0135)) + smoothstep(.0009, .0003, abs(r - .0215));
    float petals = smoothstep(.0085, .0095, r) * smoothstep(.0195, .0185, r) * smoothstep(-.1, .5, sin(a * 8. + r * 260.));
    float beads = smoothstep(.0235, .0243, r) * smoothstep(.55, .25, length(vec2(fract(a * 28. / 6.28318) - .5, (r - .0262) * 420.)));
    float cavity = r < .06 ? clamp(.75 - .7 * ring + .3 * petals + .3 * beads - .4 * smoothstep(.0085, .0095, r) * smoothstep(.0195, .0185, r) * (1. - petals), 0., 1.) : .8;
    s = gold(p, cavity); s.height += .0009 * cavity; }
  else if (kind == 4) { s = wool(p, vec3(.022, .070, .095), .0013); s = embroidered(s, p, edge - .001, .013); }
  else if (kind == 5) {
    vec2 q = p / vec2(.0062, .0050); float column = fract(q.x) - .5; float row = fract(q.y + abs(column) * 1.4) - .5;
    float loop = (1. - smoothstep(.12, .50, abs(abs(column) - .25) * 2.)) * (1. - smoothstep(.2, .5, abs(row)));
    float rib = .5 + .5 * cos(q.x * 3.14159); float fade = clamp(1. - fwidth(q.x) * .8, 0., 1.);
    s.color = vec3(.50, .435, .35) * (.45 + .60 * mix(.5, loop, fade)) * (.85 + .3 * fbm(vRestPosition * 30.)) * (.9 + .2 * vnoise(p * 2200.)); s.rough = .95; s.metal = 0.; s.height = .0017 * loop * fade + .0013 * rib + .0002 * fbm(p * 1400.); s.sheen = .5; s.coat = 0.; }
  else if (kind == 6) { s = leather(p, 1., vec3(.085, .037, .018), 0.); float sole = smoothstep(.004, .001, vRestPosition.y); s.color = mix(s.color, vec3(.02, .013, .010), sole); s.rough = mix(s.rough, .85, sole); s.height += .0014 * (fbm(vRestPosition * vec3(45., 100., 45.)) - .5) * smoothstep(.02, .1, vRestPosition.y);
    float wet = smoothstep(.085, .0, vRestPosition.y); s.color = mix(s.color, s.color * .55, wet); s.rough = mix(s.rough, .34, wet * .6); }
  else if (kind == 7) {
    float edgeBright = smoothstep(.020, .013, edge); float flow = fbm(p * vec2(60., 60.)) * 5. + fbm(p * 210.) * 1.1 + p.x * 55.;
    float layers = mix(.5, .5 + .5 * sin(flow * 6.28318), resolved(vRestPosition, .012)); s.color = mix(vec3(.23, .235, .25), vec3(.50, .51, .53), smoothstep(.35, .65, layers)); s.color = mix(s.color, vec3(.80, .81, .83), edgeBright);
    s.rough = mix(.36, .24, layers) + .1 * (fbm(p * 300.) - .5); s.rough = mix(s.rough, .16 + .1 * mix(.5, vnoise(vec2(p.x * 200., p.y * 5000.)), resolved(vRestPosition, .0008)), edgeBright); s.metal = 1.; s.height = .00008 * layers; s.sheen = 0.; s.coat = 0.;
    vec2 e = vec2((p.x - .052) / .034, p.y / .030); vec3 k = plait(vec2(p.y * 160., (p.x - .042) * 95.), 3.); float inlay = k.y * smoothstep(1., .92, abs((p.x - .042) / .0155)) * smoothstep(.034, .031, abs(p.y)) * step(edge, .15);
    s.color = mix(s.color, vec3(.88, .56, .21) * (.4 + .6 * k.x), inlay); s.rough = mix(s.rough, .27, inlay); s.height += .0004 * k.x * inlay; }
  else if (kind == 8) { float ring = fbm(vec2(p.x * 180., p.y * 9.)); s.color = mix(vec3(.11, .047, .020), vec3(.25, .120, .052), ring); s.rough = .42 + .25 * ring; s.metal = 0.; s.height = .0005 * ring; s.sheen = 0.; s.coat = .35; }
  else if (kind == 9) { float n = fbm(vRestPosition * 330.); s.color = mix(vec3(.85, .30, .030), vec3(.60, .10, .010), n); s.rough = .10; s.metal = 0.; s.height = 0.; s.sheen = 0.; s.coat = 1.; }
  else if (kind == 10) s = wool(p, vec3(.022, .020, .022), .0014);
  else if (kind == 11) { s = wool(p, vec3(.020, .015, .012), .002); s.sheen = 0.; }
  else if (kind == 12) { s = wool(p, vec3(.050, .078, .112), .0024); s = embroidered(s, p, edge - .010, .042); float hem = smoothstep(.30, .0, edge) * snowed; s.color = mix(s.color, vec3(.72, .77, .85), smoothstep(.07, .0, edge) * smoothstep(.50, .70, fbm(p * 45.)) * snowed * .7); }
  else { s = leather(p, edge, vec3(.085, .035, .017), 0.); vec2 q = vec2(fract(p.y / .036) - .5, 0.); float stud = smoothstep(.0062, .0055, length(vec2(edge - .0135, (fract(p.y / .036) - .5) * .036)));
    float turned = dFdx(p.x) * dFdy(p.y) - dFdy(p.x) * dFdx(p.y), aside = abs(dFdx(edge) * dFdy(p.y) - dFdy(edge) * dFdx(p.y)); if (edge > .0085 && stud > 0. && aside > .5 * abs(turned)) { Surface g = gold(p, .8); g.height = .0016 * stud; g.metal = .55; g.rough = .42; s = g; } }
  return s;
}
`;

export function gearMaterial(shared, { kind = null, side = THREE.FrontSide, sink = 0, pile = 0, shells = 1 } = {}) {
  const material = new THREE.MeshPhysicalMaterial({ side, sheen: 1, sheenColor: 0xffffff, sheenRoughness: 0.55, clearcoat: 1, clearcoatRoughness: 0.35 });
  material.onBeforeCompile = (shader) => {
    shader.uniforms.snowed = shared.snowed;
    shader.vertexShader = `attribute float edge; ${kind === null ? "attribute float material;" : "attribute vec2 fold;"} varying vec2 vFold; varying float vPile; varying float vKind, vEdge; varying vec2 vCloth; varying vec3 vRestPosition;\n${shader.vertexShader}`
      .replace("#include <begin_vertex>", `#include <begin_vertex>\nvKind = ${kind === null ? "material" : kind.toFixed(1)}; vEdge = edge; vCloth = uv; vRestPosition = ${kind === null ? "position" : "vec3(uv, 0.)"}; vFold = ${kind === null ? "vec2(0.)" : "fold"}; vPile = ${pile ? `(float(gl_InstanceID) + 1.) / ${shells.toFixed(1)}` : "0."};
${kind === null ? "" : `transformed += normal * (${sink.toFixed(5)} + ${pile.toFixed(5)} * vPile);`}`);
    shader.fragmentShader = `${surface}\n${shader.fragmentShader}`
      .replace("#include <color_fragment>", "Surface made = material(); diffuseColor.rgb = made.color; if (vPile > 0.) diffuseColor.rgb *= combed(vCloth, vPile);")
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = clamp(made.rough, .06, 1.);")
      .replace("#include <metalnessmap_fragment>", "float metalnessFactor = made.metal;")
      .replace("#include <normal_fragment_maps>", "normal = bumped(normal, -vViewPosition, made.height * resolved(-vViewPosition, .0035), faceDirection);")
      .replace("#include <lights_physical_fragment>", `#include <lights_physical_fragment>
        material.sheenColor = made.color * 2.2 * made.sheen + made.sheen * .010; material.clearcoat = made.coat;`);
  };
  material.customProgramCacheKey = () => `gear${kind} ${sink} ${pile}`;
  return material;
}

export function eyeMaterial(shared) {
  const material = new THREE.MeshPhysicalMaterial({ roughness: 0.06, metalness: 0, specularIntensity: 0.5, clearcoat: 0.6, clearcoatRoughness: 0.02, envMapIntensity: 0.14 });
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { pupil: shared.pupil, ambientUp: shared.ambientUp });
    shader.vertexShader = `varying vec3 vBall; varying vec3 vToEye;\n${shader.vertexShader}`.replace("#include <project_vertex>", "#include <project_vertex>\nvBall = normalize(position); vToEye = (inverse(modelMatrix) * vec4(cameraPosition, 1.)).xyz - position;");
    shader.fragmentShader = `varying vec3 vBall; varying vec3 vToEye; uniform float pupil; uniform vec3 ambientUp;\n${noise}\n${shader.fragmentShader}`.replace("#include <color_fragment>", `
      vec3 b = normalize(vBall), look = normalize(vToEye);
      vec3 inward = refract(-look, normalize(mix(b, vec3(0., 0., 1.), .0)), 1. / 1.336);
      float front = b.z; vec3 hit = b; float travel = (.875 - b.z) / min(inward.z, -.2); vec2 iris = b.xy + inward.xy * max(travel, 0.) * step(.80, front) * .0 ;
      float depth = max(front - .885, 0.); iris = b.xy + inward.xy / max(-inward.z, .3) * depth;
      float r = length(iris) / .435, a = atan(iris.y, iris.x);
      float strands = fbm(vec2(a * 9., r * 2.2)) * .6 + fbm(vec2(a * 26., r * 1.2 + 5.)) * .5;
      vec3 outer = vec3(.052, .104, .112), inner = vec3(.120, .200, .175), amber = vec3(.30, .175, .062);
      vec3 color = mix(inner, outer, smoothstep(.45, .95, r)) * (.35 + 1.35 * strands); color = mix(color, amber * (.5 + strands), smoothstep(.56, .30, r + .14 * (strands - .5)) * .8);
      color *= .35; color *= 1. + 1.1 * smoothstep(.25, -.6, iris.y / .435) * smoothstep(.25, .7, r);
      color = mix(color, vec3(.008, .014, .018), smoothstep(.80, .97, r)); color = mix(vec3(.0), color, smoothstep(pupil - .02, pupil + .03, r));
      vec2 w = b.xy * 9.; float vein = smoothstep(.075, .0, abs(fbm(w * 1.5 + 3.) - .5)) * smoothstep(.42, .80, length(b.xy));
      vec3 white = mix(vec3(.40, .385, .37), vec3(.40, .285, .26), smoothstep(.55, .90, abs(b.x)) * .7); white = mix(white, vec3(.55, .20, .17), vein * .14);
      float ball = smoothstep(1.0, 1.10, r); color = mix(color, white, ball);
      float shade = mix(.12, 1., smoothstep(.40, .02, b.y)) * mix(.75, 1., smoothstep(-.42, -.20, b.y)); 
      diffuseColor.rgb = color * shade;`)
      .replace("#include <emissivemap_fragment>", `vec3 seen = reflect(-normalize(vViewPosition), normal), lamp = normalize(normalize(vViewPosition) + vec3(-.42, .50, 0.));
        totalEmissiveRadiance += ambientUp * 2.6 * smoothstep(.976, .990, dot(seen, lamp));`);
  };
  return material;
}
