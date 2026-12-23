import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { open, server } from "./shot.mjs";

const asset = (name) => fileURLToPath(new URL(`assets/${name}`, import.meta.url));
const manifest = JSON.parse(await readFile(asset("sigrid.json"), "utf8")), binary = await readFile(asset("sigrid.bin"));
const lanes = Number(process.argv[2] ?? 4), loops = ["Walk", "Run", "Stand", "Idle", "Sneak", "Crouch", "Ready", "Rest"];
const names = Object.keys(manifest.clips).sort((a, b) => manifest.clips[b].frames - manifest.clips[a].frames), queue = [...names];

const clear = async ([name, loop]) => {
  const { sigrid } = window.saga, { fold } = await import("/saga/web/contact.js"), { animator, arms, weapon, hull, body } = sigrid, { frames, duration, speed } = animator.clips[name], margin = speed ? 0.022 : 0.0145, held = name === "Rest" ? 0.0145 : 0.061;
  const PASSES = 5, REACH = 6, SOFT = 4, paths = [3, 3, 3].map((size) => new Float32Array(frames * size));
  sigrid.teleport(0, 0, 0); body.root.position.set(0, 0, 0); body.root.rotation.set(0, 0, 0);
  const at = (f) => (loop ? ((f % (frames - 1)) + frames - 1) % (frames - 1) : Math.max(0, Math.min(frames - 1, f)));
  const ahead = (path) => {
    const size = (f) => Math.hypot(path[f * 3], path[f * 3 + 1], path[f * 3 + 2]), wide = path.slice(), out = path.slice().fill(0);
    for (let f = 0; f < frames; f++) { let top = at(f); for (let k = -REACH; k <= REACH; k++) if (size(at(f + k)) > size(top)) top = at(f + k); wide.set(path.subarray(top * 3, top * 3 + 3), f * 3); }
    for (let f = 0; f < frames; f++) { let sum = 0; for (let k = -3 * SOFT; k <= 3 * SOFT; k++) { const share = Math.exp(-0.5 * (k / SOFT) ** 2); sum += share; for (let c = 0; c < 3; c++) out[f * 3 + c] += share * wide[at(f + k) * 3 + c]; } for (let c = 0; c < 3; c++) out[f * 3 + c] /= sum; }
    return out;
  };
  const V = sigrid.position.constructor, Q = body.root.quaternion.constructor, bones = arms.flatMap((arm) => arm.bones), slots = bones.map((bone) => animator.slots.indexOf(body.index[bone.name]));
  const turned = (path, f) => { const v = new V().fromArray(path, f * 3), angle = v.length(); return new Q().setFromAxisAngle(v.divideScalar(Math.max(angle, 1e-9)), angle); };
  const result = [], report = [];
  for (let pass = 0; pass <= PASSES; pass++) {
    const left = paths.map((path) => path.slice().fill(0)); let worst = [0, 0, 0];
    for (let f = 0; f < frames; f++) {
      animator.play(name, 0, { time: Math.min(f / (frames - 1), 0.999999) * duration, loop }); animator.update(0); body.root.updateMatrixWorld(true);
      sigrid.guard(); body.root.updateMatrixWorld(true); hull.update();
      arms.forEach((arm, k) => { fold(arm.bones, arm.hinge, new V().setFromMatrixPosition(arm.bones[2].matrixWorld).add(new V().fromArray(paths[k], f * 3))); });
      weapon.hand.quaternion.multiply(turned(paths[2], f)); body.root.updateMatrixWorld(true); hull.update();
      if (pass === PASSES) result.push(bones.map((bone) => bone.quaternion.toArray()));
      arms.forEach((arm, k) => { arm.offset.set(0, 0, 0); arm.free(0, 0, margin); hull.sort(); arm.offset.toArray(left[k], f * 3); worst[k] = Math.max(worst[k], arm.offset.length() * 1000); });
      weapon.swing.identity(); weapon.free(0, held);
      const { x, y, z, w } = weapon.swing, size = Math.hypot(x, y, z), angle = 2 * Math.atan2(size, Math.abs(w)) * Math.sign(w || 1);
      if (size > 1e-6) left[2].set([x, y, z].map((c) => c / size * angle), f * 3);
      worst[2] = Math.max(worst[2], Math.abs(angle) * 57.3);
    }
    report.push(worst.map((v) => v.toFixed(1)).join("/"));
    if (pass < PASSES) paths.forEach((path, k) => ahead(left[k]).forEach((v, i) => { path[i] += v; }));
  }
  const even = (poses) => poses.map((_, f) => bones.map((_, k) => {
    const sum = [0, 0, 0, 0], own = poses[f][k];
    [1, 4, 6, 4, 1].forEach((share, n) => { const q = poses[at(f + n - 2)][k], s = q.reduce((dot, v, c) => dot + v * own[c], 0) < 0 ? -share : share; q.forEach((v, c) => { sum[c] += v * s; }); });
    const size = Math.hypot(...sum);
    return sum.map((v) => v / size);
  }));
  return { slots, result: even(even(result)), report: report.join("  ") };
};

await Promise.all(Array.from({ length: lanes }, async () => {
  const { browser, page } = await open(320, 180);
  for (let name; (name = queue.shift()); ) {
    const { slots, result, report } = await page.evaluate(clear, [name, loops.includes(name)]), { offset, shape: [, joints] } = manifest.arrays[`clip.${name}.q`];
    result.forEach((pose, f) => pose.forEach((q, k) => q.forEach((v, c) => binary.writeFloatLE(v, offset + ((f * joints + slots[k]) * 4 + c) * 4))));
    console.log(`${name.padEnd(7)} right mm / left mm / axe degrees still in the way after each pass: ${report}`);
  }
  await page.close(); await browser.close();
}));
await writeFile(asset("sigrid.bin"), binary);
server.close();
