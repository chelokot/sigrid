import { mkdir, writeFile } from "node:fs/promises";
import { open, origin, server } from "./shot.mjs";

const [folder] = process.argv.slice(2);
await mkdir(folder, { recursive: true });
const { browser, page, problems } = await open(1280, 720);

const files = await page.evaluate(async ([atlasAt, SIZE]) => {
  const { THREE, sigrid, asset, renderer } = window.saga;
  const { bakeSkin, skinMaterial } = await import("/saga/web/skin.js"), { gearMaterial, eyeMaterial } = await import("/saga/web/gear.js"), { geometry } = await import("/saga/web/asset.js");
  const files = {}, camera = new THREE.Camera(), kinds = { float32: Float32Array, uint32: Uint32Array };
  const bytes = (data) => { const view = new Uint8Array(data.buffer, data.byteOffset, data.byteLength); let text = ""; for (let i = 0; i < view.length; i += 32768) text += String.fromCharCode(...view.subarray(i, i + 32768)); return btoa(text); };
  const [table, blob] = await Promise.all([fetch(`${atlasAt}/atlas.json`).then((r) => r.json()), fetch(`${atlasAt}/atlas.bin`).then((r) => r.arrayBuffer())]);
  const atlas = (name) => { const { offset, type, shape } = table[name]; return new kinds[type](blob, offset, shape.reduce((a, b) => a * b, 1)); };

  const parts = (material, chunks) => {
    const shader = { uniforms: {}, vertexShader: "", fragmentShader: chunks.map((c) => `#include <${c}>`).join("\n//CUT\n") };
    material.onBeforeCompile(shader);
    return { uniforms: shader.uniforms, code: shader.fragmentShader };
  };
  const FINISH = `
vec4 toned(vec3 c) { c = clamp(c, 0., 1.); return vec4(mix(c * 12.92, 1.055 * pow(c, vec3(1. / 2.4)) - .055, step(.0031308, c)), 1.); }
vec4 bent(float h, vec3 at) { return vec4(normalize(vec3(-dFdx(h) / max(length(dFdx(at)), 1e-7), -dFdy(h) / max(length(dFdy(at)), 1e-7), 1.)) * .5 + .5, 1.); }
layout(location = 0) out vec4 tint; layout(location = 1) out vec4 bump; layout(location = 2) out vec4 surface_;`;
  const FULL = "out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }";
  const NEAREST = `precision highp float; uniform sampler2D mask, seeds; uniform int leap; layout(location = 0) out vec4 seed;
void main() { ivec2 p = ivec2(gl_FragCoord.xy), size = textureSize(mask, 0);
  if (leap == 0) { seed = vec4(texelFetch(mask, p, 0).a > .5 ? vec2(p) : vec2(-1.), 0., 1.); return; }
  vec2 best = vec2(-1.); float least = 1e12;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { ivec2 q = p + ivec2(x, y) * leap; if (any(lessThan(q, ivec2(0))) || any(greaterThanEqual(q, size))) continue; vec2 s = texelFetch(seeds, q, 0).xy; vec2 d = s - vec2(p); if (s.x >= 0. && dot(d, d) < least) { least = dot(d, d); best = s; } }
  seed = vec4(best, 0., 1.); }`;
  const SPREAD = `precision highp float; uniform sampler2D seeds, map; layout(location = 0) out vec4 shown; void main() { shown = texelFetch(map, ivec2(texelFetch(seeds, ivec2(gl_FragCoord.xy), 0).xy), 0); }`;
  const target = (size, count, type = THREE.UnsignedByteType) => new THREE.WebGLRenderTarget(size, size, { count, type, depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
  const pass = (g, m, to) => { const mesh = new THREE.Mesh(g, m), scene = new THREE.Scene(); mesh.frustumCulled = false; scene.add(mesh); renderer.setRenderTarget(to); renderer.setClearColor(0, 0); renderer.clear(); renderer.render(scene, camera); };
  const picture = async (to, size, quality) => {
    const data = new Uint8Array(size * size * 4), flipped = new Uint8ClampedArray(size * size * 4);
    renderer.readRenderTargetPixels(to, 0, 0, size, size, data);
    for (let r = 0; r < size; r++) flipped.set(data.subarray((size - 1 - r) * size * 4, (size - r) * size * 4), r * size * 4);
    for (let i = 3; i < flipped.length; i += 4) flipped[i] = 255;
    const canvas = new OffscreenCanvas(size, size); canvas.getContext("2d").putImageData(new ImageData(flipped, size, size), 0, 0);
    const blob = await canvas.convertToBlob({ type: "image/jpeg", quality });
    return bytes(new Uint8Array(await blob.arrayBuffer()));
  };
  const bake = async (name, size, g, vertexShader, uniforms, fragmentShader) => {
    const first = target(size, 3), second = target(size, 1);
    pass(g, new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, side: THREE.DoubleSide, depthTest: false, uniforms, vertexShader, fragmentShader: `precision highp float;\n${FINISH}\n${fragmentShader}` }), first);
    const screen = (uniforms, fragmentShader, to) => pass(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, depthTest: false, uniforms: Object.fromEntries(Object.entries(uniforms).map(([key, value]) => [key, { value }])), vertexShader: FULL, fragmentShader }), to);
    let [seeds, spare] = [target(size, 1, THREE.FloatType), target(size, 1, THREE.FloatType)];
    screen({ mask: first.textures[0], seeds: null, leap: 0 }, NEAREST, seeds);
    for (let leap = size / 2; leap >= 1; leap /= 2) { screen({ mask: first.textures[0], seeds: seeds.texture, leap }, NEAREST, spare); [seeds, spare] = [spare, seeds]; }
    for (const [layer, kind] of ["color", "normal", "surface"].entries()) {
      screen({ seeds: seeds.texture, map: first.textures[layer] }, SPREAD, second);
      files[`${name}.${kind}.jpg`] = await picture(second, size, kind === "color" ? 0.93 : 0.95);
    }
    seeds.dispose(); spare.dispose();
    first.dispose(); second.dispose();
  };

  const picked = (from, name, extras) => {
    const source = atlas(`${name}.source`), g = new THREE.BufferGeometry();
    for (const key of ["position", "uv", ...extras]) { const { array, itemSize } = from.attributes[key], out = new Float32Array(source.length * itemSize); source.forEach((s, i) => { for (let c = 0; c < itemSize; c++) out[i * itemSize + c] = array[s * itemSize + c]; }); g.setAttribute(key === "uv" ? "cloth" : key, new THREE.BufferAttribute(out, itemSize)); }
    g.setAttribute("uv", new THREE.BufferAttribute(atlas(`${name}.uv`), 2)); g.setIndex(new THREE.BufferAttribute(atlas(`${name}.index`), 1));
    return g;
  };
  const GEAR = (kind) => `out float vKind, vEdge, vPile; out vec2 vCloth, vFold; out vec3 vRestPosition; ${kind === null ? "in float material; in vec2 cloth;" : ""} in float edge;
void main() { vKind = ${kind === null ? "material" : kind.toFixed(1)}; vEdge = edge; vPile = 0.; vFold = vec2(0.); vCloth = ${kind === null ? "cloth" : "uv"}; vRestPosition = ${kind === null ? "position" : "vec3(uv, 0.)"}; gl_Position = vec4(${kind === null ? "uv" : "sheet"} * 2. - 1., 0., 1.); }`;
  const cut = (code) => code.replaceAll("varying", "in");
  const gearPaint = (kind) => `${cut(parts(gearMaterial(sigrid.shared, { kind }), []).code).replace("fwidth(diagonal) * 1.3", "fwidth(diagonal) * 4.")}\nvoid main() { Surface s = material(); tint = toned(s.color * (1. + .35 * s.sheen)); bump = bent(s.height, vRestPosition); surface_ = vec4(1., clamp(s.rough, .06, 1.), s.metal, 1.); }`;
  await bake("gear", SIZE, picked(geometry(asset, "gear", { edge: "edge", material: "material" }), "gear", ["edge", "material"]), GEAR(null), { snowed: { value: 0 } }, gearPaint(null));

  const skin = geometry(asset, "skin", { scalp: "scalp" }), whole = parts(skinMaterial(sigrid.maps, {}, asset, asset.eyes), []);
  const SKIN = "in vec4 scalp; out vec3 vRest; out vec4 vMask; void main() { vRest = position; vMask = scalp; gl_Position = vec4(uv * 2. - 1., 0., 1.); }";
  const paint = cut(whole.code).replace("in vec4 vMask; vec3 flatNormal;", "in vec4 vMask; vec3 flatNormal;");
  const rest = `bump = bent(b.r * .001, vRest); surface_ = vec4(b.g, clamp(a.a, .05, 1.), 0., 1.); }`;
  const uniforms = { ...whole.uniforms, morphs: { value: new Float32Array(asset.shapes.length) } };
  await bake("skin", SIZE, skin, SKIN, uniforms, `${paint}\nvoid main() { if (vMask.x < -.5) discard; vec4 a, b; paintSkin(a, b); tint = toned(a.rgb); ${rest}`);
  await bake("mouth", 1024, picked(skin, "mouth", ["scalp"]), SKIN, uniforms, `${paint}\nvoid main() { vec4 a, b; if (vMask.x < -.5) { paintMouth(.7, .8, a, b); a.rgb *= mix(.12, 1., smoothstep(.30, .75, b.g)); } else paintSkin(a, b); tint = toned(a.rgb); ${rest}`);

  const eye = parts(eyeMaterial({ ...sigrid.shared, pupil: { value: 0.30 } }), ["color_fragment"]);
  await bake("eye", 1024, new THREE.PlaneGeometry(2, 2, 256, 256), "out vec3 vBall, vToEye; void main() { vec2 p = position.xy; vBall = vec3(p, sqrt(max(1. - dot(p, p), 0.))); vToEye = vec3(0., 0., 1.); gl_Position = vec4(position.xy, 0., 1.); }", { pupil: { value: 0.30 }, ambientUp: { value: new THREE.Vector3() } },
    `${cut(eye.code.split("void main")[0]).replace("vec3 b = normalize(vBall)", "void main() { vec4 diffuseColor; vec3 b = normalize(vBall)")}\n tint = toned(diffuseColor.rgb); bump = vec4(.5, .5, 1., 1.); surface_ = vec4(1., .08, 0., 1.); }`);

  const { body, world } = sigrid;
  const pose = () => { for (const bone of body.bones) { bone.position.copy(bone.rest.position); bone.quaternion.copy(bone.rest.quaternion); } };
  sigrid.animator.update = pose; sigrid.animator.step = [0, 0]; sigrid.plant = sigrid.look = sigrid.guard = sigrid.express = sigrid.tread = () => {};
  world.heightAt = () => 0; window.saga.wind.base.set(0, 0, 0);
  sigrid.teleport(0, 0, 0);
  for (let i = 0; i < 360; i++) sigrid.update(1 / 60);
  const back = body.root.matrixWorld.clone().invert(), turn = new THREE.Matrix3().getNormalMatrix(back), v = new THREE.Vector3(), sheets = {};
  const add = (name, data) => { sheets[name] = { type: data.constructor.name, data: bytes(data) }; };
  add("settled", Float32Array.from(body.bones.flatMap((bone) => back.clone().multiply(bone.matrixWorld).elements)));
  for (const [cloth, name, kind, size] of [[sigrid.cloths[0], "skirt", 0, 2048], [sigrid.cloths[1], "strips", 13, 1024], [sigrid.cloths[2], "cloak", 12, 2048]]) {
    cloth.hem?.update();
    const { position, normal, uv, edge } = cloth.geometry.attributes, count = position.count, sheet = new Float32Array(count * 2), low = [Infinity, Infinity], high = [-Infinity, -Infinity];
    for (let i = 0; i < count; i++) [uv.getX(i), uv.getY(i)].forEach((x, k) => { low[k] = Math.min(low[k], x); high[k] = Math.max(high[k], x); });
    for (let i = 0; i < count; i++) { sheet[i * 2] = 0.004 + 0.992 * (uv.getX(i) - low[0]) / (high[0] - low[0]); sheet[i * 2 + 1] = 0.004 + 0.992 * (uv.getY(i) - low[1]) / (high[1] - low[1]); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", position); g.setAttribute("uv", uv); g.setAttribute("edge", edge); g.setAttribute("sheet", new THREE.BufferAttribute(sheet, 2)); g.setIndex(cloth.geometry.index);
    await bake(name, size, g, `in vec2 sheet; ${GEAR(kind)}`, { snowed: { value: 0 } }, gearPaint(kind));
    const at = new Float32Array(count * 3), way = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) { v.fromBufferAttribute(position, i).applyMatrix4(back).toArray(at, i * 3); v.fromBufferAttribute(normal, i).applyMatrix3(turn).normalize().multiplyScalar(cloth.facing).toArray(way, i * 3); }
    add(`${name}.position`, at); add(`${name}.normal`, way); add(`${name}.sheet`, sheet); add(`${name}.index`, Uint32Array.from(cloth.geometry.index.array)); add(`${name}.table`, Uint32Array.from(cloth.table)); add(`${name}.share`, Float32Array.from(cloth.share)); add(`${name}.facing`, new Float32Array([cloth.facing]));
    add(`${name}.rims`, Uint32Array.from(cloth.rims.flatMap((rim) => [rim.length, ...rim.flat()])));
  }
  return { files, sheets };
}, [`${origin}/${folder.replace(/^.*?(saga\/)/, "$1")}`, 4096]).catch((e) => { console.log("FAILED", e.message.slice(0, 3000)); });
[...new Set(problems)].slice(0, 8).forEach((p) => console.log("!!", p));
if (files) {
  for (const [name, data] of Object.entries(files.files)) await writeFile(`${folder}/${name}`, Buffer.from(data, "base64"));
  await writeFile(`${folder}/sheets.json`, JSON.stringify(files.sheets));
  console.log(Object.keys(files.files).join(" "), Object.keys(files.sheets).length, "arrays");
}
await browser.close();
server.close();
