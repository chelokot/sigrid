import * as THREE from "three";
import { noise } from "./glsl.js";

const SIZE = 4096;

const paint = /* glsl */ `
uniform vec3 eyeL, eyeR, mouthAt; uniform float woad;
${noise}
float blob(vec3 p, vec3 c, vec3 s) { vec3 d = (p - c) / s; return exp(-dot(d, d)); }
void paintSkin(out vec4 outAlbedo, out vec4 outRelief) {
  float vScalp = vMask.x;
  vec3 middle = (eyeL + eyeR) * .5;
  vec3 q = (vRest - middle) * 1000.;
  float ax = abs(q.x);
  vec3 a = vec3(ax, q.yz);
  float headMask = smoothstep(-135., -105., q.y);
  float faceMask = headMask * smoothstep(-70., -30., q.z);
  vec3 base = vec3(.560, .355, .272);
  float mottle = fbm(vRest * 38.) - .5, patches = fbm(vRest * 9. + 4.) - .5;
  base *= 1. + .10 * mottle + .10 * patches;
  float grain = fbm(vRest * 620.) - .5, speckle = fbm(vRest * 210. + 7.) - .5, cloud = fbm(vRest * 75. + 3.) - .5;
  base *= 1. + .34 * grain + .30 * speckle + .24 * cloud;
  base = mix(base, base * vec3(1.10, .86, .80), clamp(.5 + 2.4 * (fbm(vRest * 120. + 21.) - .5), 0., 1.) * .45);
  base = mix(base, base * vec3(1.05, .90, .86), clamp(.5 + 1.6 * (fbm(vRest * 21. + 9.) - .5), 0., 1.) * .5);
  float blush = blob(a, vec3(47., -34., -8.), vec3(25., 17., 40.)) * .85 + blob(a, vec3(0., -43., 26.), vec3(13., 12., 18.)) * .26 + blob(a, vec3(0., -106., 10.), vec3(18., 12., 22.)) * .25
    + blob(a, vec3(80., -20., -52.), vec3(14., 34., 30.)) * .7;
  base = mix(base, vec3(.56, .190, .150), clamp(blush * .40, 0., 1.));
  float eyeDistance = min(distance(vRest, eyeL), distance(vRest, eyeR)) * 1000.;
  vec3 e = vRest.x > 0. ? vRest - eyeL : vRest - eyeR;
  e.x *= vRest.x > 0. ? 1. : -1.;
  e *= 1000.;
  float lidShade = smoothstep(27., 17.3, eyeDistance) * smoothstep(-6., 5., e.y) * smoothstep(-6., 8., e.z);
  base = mix(base, base * vec3(.80, .64, .58), lidShade * .22);
  float under = exp(-pow((e.y + 15.) / 6., 2.) - pow(e.x / 15., 2.)) * step(e.z, 40.) * faceMask;
  base = mix(base, base * vec3(1.06, 1.05, 1.04), under * .5);
  float rim = smoothstep(18.6, 17.0, eyeDistance) * smoothstep(3., 10., e.z);
  base = mix(base, vec3(.60, .27, .22), rim * .8 * smoothstep(3., -2., e.y));
  base = mix(base, vec3(.060, .030, .024), rim * .85 * smoothstep(-1., 4., e.y));
  float shade = mix(vMask.w, max(vMask.w, .84), smoothstep(40., 20., eyeDistance) * faceMask);
  shade = max(shade, .62 * smoothstep(58., 66., ax) * smoothstep(-104., -96., q.z) * smoothstep(-48., -58., q.z) * smoothstep(-64., -56., q.y) * smoothstep(12., 4., q.y));
  float mouth = mix(mouthAt.x, mouthAt.z, min(ax * ax / (mouthAt.y * mouthAt.y), 1.)); shade = max(shade, .62 * smoothstep(9., 5., abs(q.y - mouth)) * smoothstep(mouthAt.y + 5., mouthAt.y, ax) * faceMask);
  float seam = (vMask.y - .5) * 8. + .7 * (fbm(q.xy * .55) - .5);
  float below = smoothstep(.5, -1.5, q.y - mouth), lips = smoothstep(mix(-.7, -1.5, below), mix(.9, 1.9, below), seam) * mix(1., .72, smoothstep(.45, 1., ax / mouthAt.y)), roll = exp(-pow((seam + 1.5) / .9, 2.)) * step(ax, mouthAt.y) * faceMask, heart = smoothstep(4.6, .4, abs(q.y - mouth));
  vec2 nook = vec2(ax - mouthAt.y, q.y - mouthAt.z); float hollow = exp(-dot(nook * vec2(.28, .55), nook * vec2(.28, .55))) * faceMask, fold = exp(-nook.y * nook.y * 3.) * smoothstep(4.5, .5, nook.x) * step(-3., nook.x) * faceMask;
  float crease = fbm(vec2(q.x * 1.3 + .8 * sin(q.y * .5), q.y * .22)) - .5;
  vec3 lip = mix(vec3(.470, .205, .170), vec3(.400, .128, .118), heart) * (1. + .30 * crease) * (1. + .16 * mottle + .14 * speckle);
  lip = mix(lip, lip * vec3(.62, .5, .5), smoothstep(2.4, .2, abs(q.y - mouth)));
  base = mix(base, lip, lips * .78);
  base *= 1. + .07 * roll;
  base *= mix(vec3(1.), vec3(.40, .27, .25), clamp(hollow * .16 + fold * .12, 0., 1.));
  float field = blob(a, vec3(28., -30., 12.), vec3(48., 24., 60.)) + .25 * blob(a, vec3(0., 40., 20.), vec3(60., 30., 60.));
  float shoulders = smoothstep(.10, .16, abs(vRest.x)) * smoothstep(1.28, 1.42, vRest.y) * .55 + .10;
  float freckles = 0.;
  for (int i = 0; i < 3; i++) {
    float s = i == 0 ? 210. : i == 1 ? 330. : 520.;
    vec3 c = cells(vRest * s + float(i) * 11.3);
    float want = mix(shoulders * .42, field, faceMask);
    freckles += smoothstep(.30, .10, c.x) * step(1. - want * (i == 0 ? .30 : .48), c.z) * (i == 0 ? .75 : .55);
  }
  freckles *= (1. - lips) * (1. - rim);
  base = mix(base, base * vec3(.60, .42, .33), clamp(freckles, 0., 1.) * .48);
  float brush = fbm(vec2(q.x * .09, q.y * .55) + 3.) ;
  float stripe = smoothstep(9., 5., abs(q.y + 14. + 2.5 * sin(q.x * .05))) * smoothstep(63., 52., ax) + .9 * smoothstep(4., 2.4, abs(q.y + 31. + q.x * .02)) * smoothstep(56., 44., ax) * step(16., ax);
  float dye = clamp(stripe, 0., 1.) * faceMask * woad * smoothstep(.22, .50, brush + .12);
  base = mix(base, vec3(.018, .060, .125), dye * .86);
  base = mix(base, vec3(.16, .050, .020), smoothstep(.05, .6, vScalp) * .90);
  float fingers = smoothstep(.37, .40, abs(vRest.x)) * step(vRest.y, .92);
  base = mix(base, vec3(.62, .27, .20), fingers * .30);
  vec2 porous = cells(vRest.xy * 1150. + vRest.z * 600.);
  vec3 pore = cells(vRest * 900.);
  float nose = blob(a, vec3(10., -38., 24.), vec3(20., 20., 26.));
  float pores = smoothstep(.42, .05, pore.x);
  float relief = -.000050 * pores * (.55 + .9 * nose + .35 * blush) * (1. - lips) + .000050 * (fbm(vRest * 420.) - .5) + .000085 * (fbm(vRest * 130.) - .5) + (1. - lips) * (.00016 * speckle + .00030 * cloud) * faceMask;
  vec3 plates = cells(vRest * mix(620., 480., 1. - faceMask));
  relief += .000022 * smoothstep(.0, .25, plates.y - plates.x) * (1. - .6 * faceMask);
  relief += lips * (.00009 * (fbm(vec2(q.x * 1.7 + .8 * sin(q.y * .5), q.y * .30)) - .5) + .00005 * (fbm(vRest * 900.) - .5));
  float rough = .54 - .07 * nose - .05 * blob(a, vec3(0., 38., 20.), vec3(34., 24., 40.)) + .06 * mottle;
  rough = mix(rough, .52, 1. - headMask);
  rough = mix(rough, .31, lips);
  rough = mix(rough, .30, rim * .5);
  rough = mix(rough, .75, dye);
  rough = mix(rough, .8, vScalp);
  relief *= 1.05; outAlbedo = vec4(base, rough);
  outAlbedo.rgb *= mix(vec3(1.), pow(vec3(shade), vec3(.55, .85, 1.)), .55); outRelief = vec4(relief * 1000., shade, lips, 1.);
}`;

const spread = /* glsl */ `
precision highp float;
uniform sampler2D albedo, relief; in vec2 vUv;
layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
void main() {
  a = texture(albedo, vUv); b = texture(relief, vUv);
  if (b.a < .5) for (int r = 1; r <= 6; r++) for (int i = 0; i < 8; i++) {
    float t = float(i) * .7854;
    vec2 at = vUv + vec2(cos(t), sin(t)) * float(r) * 1.6 / ${SIZE}.;
    vec4 c = texture(relief, at);
    if (c.a > .5) { b = c; a = texture(albedo, at); r = 7; break; }
  }
}`;

export function bakeSkin(renderer, geometry, asset) {
  const { eyes } = asset;
  const target = () => new THREE.WebGLRenderTarget(SIZE, SIZE, { count: 2, type: THREE.HalfFloatType, depthBuffer: false });
  const first = target(), second = target();
  const material = new THREE.ShaderMaterial({
    glslVersion: THREE.GLSL3, side: THREE.DoubleSide, depthTest: false,
    uniforms: { eyeL: { value: new THREE.Vector3(...eyes[0]) }, eyeR: { value: new THREE.Vector3(...eyes[1]) }, mouthAt: { value: new THREE.Vector3(...asset.mouth) }, woad: { value: 0 } },
    vertexShader: `in vec4 scalp; out vec3 vRest; out vec4 vMask; void main() { vRest = position; vMask = scalp; gl_Position = vec4(uv * 2. - 1., 0., 1.); }`,
    fragmentShader: `precision highp float; in vec3 vRest; in vec4 vMask; layout(location = 0) out vec4 albedo; layout(location = 1) out vec4 relief;\n${paint}\nvoid main() { paintSkin(albedo, relief); }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.frustumCulled = false;
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, depthTest: false, uniforms: { albedo: { value: first.textures[0] }, relief: { value: first.textures[1] } },
    vertexShader: "out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }", fragmentShader: spread }));
  quad.frustumCulled = false;
  const camera = new THREE.Camera();
  const pass = (object, to) => {
    const scene = new THREE.Scene();
    scene.add(object);
    renderer.setRenderTarget(to);
    renderer.setClearColor(0, 0);
    renderer.clear();
    renderer.render(scene, camera);
    scene.remove(object);
  };
  for (const t of second.textures) { t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 8; }
  const draw = (woad) => {
    material.uniforms.woad.value = woad;
    pass(mesh, first);
    pass(quad, second);
    renderer.setRenderTarget(null);
  };
  draw(0);
  return { albedo: second.textures[0], relief: second.textures[1], draw };
}

export const SEAM = "0.012";

export function morphing(asset, uniforms) {
  const { data, shape: [layers, texels] } = asset.array("skin.morph");
  const map = new THREE.DataArrayTexture(data, 2048, texels / 2048, layers);
  Object.assign(map, { type: THREE.HalfFloatType, format: THREE.RGBAFormat, needsUpdate: true });
  uniforms.morphMap = { value: map };
  uniforms.morphs = { value: new Float32Array(asset.shapes.length) };
  uniforms.sides = { value: new Float32Array(asset.shapes.length * 2) };
  return asset.shapes;
}

const deform = (shader, uniforms, count) => {
  Object.assign(shader.uniforms, uniforms);
  shader.vertexShader = `#define SEAM ${SEAM}
uniform highp sampler2DArray morphMap; uniform float morphs[${count}]; uniform vec3 eyeRest[2]; uniform float eyeSize; uniform vec2 sides[${count}]; varying vec3 vRest; varying vec4 vMask; attribute vec4 scalp; vec3 bentNormal;\n${shader.vertexShader}`
    .replace("#include <begin_vertex>", `#include <begin_vertex>
      vRest = position; vMask = scalp;
      ivec2 spot = ivec2(gl_VertexID % 2048, gl_VertexID / 2048); float left = smoothstep(-SEAM, SEAM, position.x);
      for (int i = 0; i < ${count}; i++) if (morphs[i] != 0.) transformed += mix(sides[i].y, sides[i].x, left) * texelFetch(morphMap, ivec3(spot, i * 2), 0).xyz;
      if (morphs[0] > 0.) for (int i = 0; i < 2; i++) { vec3 d = transformed - eyeRest[i]; float l = length(d); float keep = eyeSize + .0009; if (l < keep && d.z > 0. && distance(position, eyeRest[i]) > eyeSize * .93) transformed = eyeRest[i] + d / l * keep; }`)
    .replace("#include <beginnormal_vertex>", `#include <beginnormal_vertex>
      for (int i = 0; i < ${count}; i++) if (morphs[i] != 0.) objectNormal += mix(sides[i].y, sides[i].x, smoothstep(-SEAM, SEAM, position.x)) * texelFetch(morphMap, ivec3(gl_VertexID % 2048, gl_VertexID / 2048, i * 2 + 1), 0).xyz;
      objectNormal = normalize(objectNormal);`);
};

const mouthPaint = /* glsl */ `
void paintMouth(float open, float lick, out vec4 outAlbedo, out vec4 outRelief) {
  vec3 q = (vRest - (eyeL + eyeR) * .5) * 1000.;
  float cheek_ = smoothstep(13., 20., abs(q.x)); float inside = mix(mix(.30, 1., open) * mix(.10, 1., smoothstep(2., 30., q.z)), 1., vMask.x > -1.5 ? cheek_ : 0.);
  vec3 tooth = mix(vec3(.60, .56, .50), vec3(.70, .60, .47), smoothstep(-66., -57., q.y)) * (1. + .10 * (fbm(vRest * 260.) - .5)) * (.90 + .20 * fbm(vec3(floor(q.x / 7.6 + 100.), 3., 1.) * 1.7));
  if (vMask.x < -1.5) inside = mix(.62, 1., open) * mix(.30, 1., smoothstep(2., 26., q.z));
  vec3 gum = mix(vec3(.50, .235, .215), vec3(.45, .195, .18), fbm(vRest * 300.));
  outAlbedo = vMask.x < -2.5 ? vec4(tooth, .22) : vMask.x < -1.5 ? vec4(gum, .32) : vec4(mix(vec3(.20, .055, .050), vec3(.46, .190, .160), cheek_), .5);
  float buds = fbm(vRest * 1400.), top = smoothstep(.02, .10, vMask.y), groove = exp(-q.x * q.x / 3.) * smoothstep(.3, .5, vMask.y) * smoothstep(.98, .8, vMask.y);
  inside = mix(inside, 1., lick * smoothstep(.35, .75, vMask.y));
  outAlbedo = mix(outAlbedo, vec4(mix(vec3(.60, .250, .235), vec3(.66, .335, .315), buds) * (1. - .22 * groove), .30 + .16 * buds), top);
  outAlbedo.rgb *= mix(vec3(inside), vec3(1.), .25);
  outRelief = vec4(top * (.10 * buds - .35 * groove), inside, 0., 1.);
}
float wrinkles(vec4 folds) {
  vec3 q = (vRest - (eyeL + eyeR) * .5) * 1000.; float ax = abs(q.x);
  float brow = pow(.5 + .5 * sin(q.y * 1.02 - ax * ax * .0035 + 2.2 * fbm(q.xy * vec2(.035, .05))), 5.) * smoothstep(27., 36., q.y) * smoothstep(66., 54., q.y) * smoothstep(48., 30., ax);
  float frown = exp(-pow((ax - 6. - .12 * (q.y - 12.)) / 1.3, 2.)) * smoothstep(2., 9., q.y) * smoothstep(27., 18., q.y);
  vec2 d = vec2(ax - 40., q.y + 3.); float a = atan(d.y, d.x), r = length(d);
  float crow = pow(.5 + .5 * cos(a * 11. + 1.5 * fbm(q.xy * .12)), 4.) * smoothstep(10., 14., r) * smoothstep(29., 18., r) * smoothstep(1.1, .5, abs(a)) * step(0., d.x);
  vec2 n = vec2(ax - 12., q.y + 22.); float nose = pow(.5 + .5 * cos((n.x + n.y) * 1.5), 4.) * exp(-dot(n, n) / 60.);
  return -(.00034 * folds.x * brow + .00040 * folds.y * frown + .00022 * folds.z * crow + .00020 * folds.w * nose);
}
`;

export function skinDepth(uniforms, asset) {
  const material = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
  material.onBeforeCompile = (shader) => deform(shader, uniforms, asset.shapes.length);
  return material;
}

export function skinMaterial(maps, uniforms, asset, eyes) {
  const material = new THREE.MeshPhysicalMaterial({ color: 0xffffff, map: maps.albedo, roughness: 1, metalness: 0, specularIntensity: 0.55, clearcoat: 0.04, clearcoatRoughness: 0.34 });
  material.envMapIntensity = 1;
  const at = (name) => `morphs[${asset.shapes.indexOf(name)}]`;
  material.onBeforeCompile = (shader) => {
    deform(shader, uniforms, asset.shapes.length);
    Object.assign(shader.uniforms, { relief: { value: maps.relief }, eyeL: { value: new THREE.Vector3(...eyes[0]) }, eyeR: { value: new THREE.Vector3(...eyes[1]) }, mouthAt: { value: new THREE.Vector3(...asset.mouth) }, woad: { value: 0 } });
    shader.fragmentShader = `uniform sampler2D relief; uniform float morphs[${asset.shapes.length}]; varying vec3 vRest; varying vec4 vMask; vec3 flatNormal; vec4 skinAlbedo, skinRelief;\n${paint}\n${mouthPaint}\n${shader.fragmentShader}`
      .replace("#include <map_fragment>", `
        skinAlbedo = texture2D(map, vMapUv); skinRelief = texture2D(relief, vMapUv);
        float near = max(smoothstep(.00046, .00034, length(fwidth(vRest))), smoothstep(6., 3., abs(vRest.x) / fwidth(vRest.x)));
        if (vMask.x < -.5) paintMouth(clamp(${at("jaw")} * 3. + ${at("upperUp")} + ${at("lowerDown")}, 0., 1.), clamp(${at("tongue")} * 2., 0., 1.), skinAlbedo, skinRelief);
        else if (near > 0.) { vec4 sharpAlbedo, sharpRelief; paintSkin(sharpAlbedo, sharpRelief); skinAlbedo = mix(skinAlbedo, sharpAlbedo, near); skinRelief = mix(skinRelief, sharpRelief, near); }
        diffuseColor.rgb *= skinAlbedo.rgb;`)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = clamp(skinAlbedo.a, .05, 1.);")
      .replace("#include <normal_fragment_maps>", `
        flatNormal = nonPerturbedNormal;
        float h0 = skinRelief.r * .001 + (vMask.x < -.5 ? 0. : wrinkles(vec4(${at("browInner")} + .5 * (${at("browOuterL")} + ${at("browOuterR")}), .5 * (${at("browDownL")} + ${at("browDownR")}), .6 * ${at("cheek")} + .3 * (${at("smileL")} + ${at("smileR")}), ${at("sneer")})));
        vec2 slope = vec2(dFdx(h0), dFdy(h0));
        vec3 sx = dFdx(-vViewPosition), sy = dFdy(-vViewPosition), r1 = cross(sy, normal), r2 = cross(normal, sx);
        float det = dot(sx, r1) * faceDirection;
        normal = normalize(abs(det) * normal - sign(det) * (slope.x * r1 + slope.y * r2));`)
      .replace("#include <aomap_fragment>", "#include <aomap_fragment>\nfloat hollow = skinRelief.g; reflectedLight.indirectDiffuse *= vec3(1.10, 1.0, .94) * mix(.25, 1., hollow * hollow); reflectedLight.indirectSpecular *= hollow * hollow; float reached = smoothstep(.30, .60, hollow); reflectedLight.directDiffuse *= reached; reflectedLight.directSpecular *= reached;")
      .replace("#include <lights_physical_pars_fragment>", THREE.ShaderChunk.lights_physical_pars_fragment
        .replace("reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );", `
          float raw = dot(flatNormal, directLight.direction);
          float fine = dot(geometryNormal, directLight.direction);
          vec3 spreadWrap = vec3(.165, .105, .080);
          vec3 soft = mix(vec3(fine), vec3(raw), vec3(.80, .45, .30));
          vec3 lit = clamp((soft + spreadWrap) / (1. + spreadWrap), 0., 1.);
          lit = lit * lit * (3. - 2. * lit) * .35 + lit * .65;
          reflectedLight.directDiffuse += lit * directLight.color * BRDF_Lambert(material.diffuseColor);
          float edge = pow(1. - saturate(dot(geometryNormal, geometryViewDir)), 3.);
          float through = pow(saturate(dot(-geometryViewDir, directLight.direction)), 3.) * edge;
          reflectedLight.directDiffuse += through * directLight.color * vec3(.42, .10, .045) * .40;`));
  };
  return material;
}
