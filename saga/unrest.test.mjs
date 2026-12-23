import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { open, server } from "./shot.mjs";

let lab;
before(async () => { lab = await open(320, 180); }, { timeout: 90000 });
after(async () => { await lab.browser.close(); server.close(); });

const watch = (plan) => lab.page.evaluate(({ clip, next, warm, seconds, pace, cloth }) => {
  const { sigrid, tick } = window.saga, { animator, cloths, body, chains } = sigrid, rate = 60, dt = pace / rate, updates = cloths.map((c) => c.update);
  if (!cloth) for (const c of cloths) c.update = () => {};
  const move = (h) => { const { speed } = animator.clips[animator.current.name]; sigrid.position.x += Math.sin(1.2) * speed * h; sigrid.position.z += Math.cos(1.2) * speed * h; tick(h); };
  sigrid.outfit(); sigrid.teleport(-1, 4, 1.2); sigrid.gazeAt = null; animator.play(clip, 0);
  for (let i = 0; i < warm * rate; i++) move(1 / rate);
  const limbs = ["spine_03", "head", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "thigh_l", "thigh_r", "calf_l", "calf_r"].map((name) => body.bone(name)), braid = [], turns = [], waves = [];
  for (let i = 0; i < seconds * rate; i++) {
    if (next && i === Math.floor(seconds * rate / 3)) animator.play(next, 0.22, { loop: false });
    move(dt);
    braid.push(Float32Array.from(chains[0].P));
    turns.push(limbs.flatMap((bone, n) => { const now = bone.quaternion.toArray(), was = turns.at(-1)?.slice(n * 4, n * 4 + 4) ?? now, s = now.reduce((sum, v, k) => sum + v * was[k], 0) < 0 ? -1 : 1; return now.map((v) => v * s); }));
    if (cloth) waves.push(cloths.map((c) => Float32Array.from(c.geometry.attributes.position.array.filter((_, k) => k % 15 < 3), (v, k) => v - sigrid.position.getComponent(k % 3))));
  }
  cloths.forEach((c, n) => { c.update = updates[n]; });
  const second = (track, f, i, size) => Array.from({ length: size }, (_, k) => track[f - 1][i + k] - 2 * track[f][i + k] + track[f + 1][i + k]), length = (v) => Math.hypot(...v);
  let pull = 0, pop = 0, where = ""; const shiver = cloths.map(() => []);
  for (let f = 1; f < braid.length - 1; f++) for (let i = 0; i < braid[0].length; i += 3) pull = Math.max(pull, length(second(braid, f, i, 3)) / dt ** 2 / 9.81);
  for (let f = 3; f < turns.length - 3; f++) for (let i = 0; i < turns[0].length; i += 4) {
    const jolt = 2 * 57.3 * (length(second(turns, f, i, 4)) - 2 * Math.max(length(second(turns, f - 2, i, 4)), length(second(turns, f + 2, i, 4))));
    if (jolt > pop) { pop = jolt; where = `${limbs[i / 4].name} at frame ${f}`; }
  }
  if (cloth) for (let f = 1; f < waves.length - 2; f++) cloths.forEach((_, n) => {
    const track = waves.map((w) => w[n]), size = [];
    for (let i = 0; i < track[0].length; i += 3) { const a = second(track, f, i, 3), b = second(track, f + 1, i, 3); size.push(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] < 0 ? Math.min(length(a), length(b)) : 0); }
    shiver[n].push(size.sort((a, b) => a - b)[Math.floor(size.length * 0.97)] * 1000);
  });
  return { pull, pop, where, shiver: shiver.map((list) => list.sort((a, b) => a - b)[list.length >> 1] ?? 0) };
}, { warm: 1.5, seconds: 3, pace: 1, ...plan });

for (const clip of ["Rest", "Stand", "Crouch"]) test(`${clip}: the braid hangs still while the body does`, async (t) => {
  const { pull } = await watch({ clip });
  t.diagnostic(`strongest pull on the braid ${pull.toFixed(2)} g`);
  assert.ok(pull < 0.6, `braid accelerates at ${pull.toFixed(1)} g with nothing pulling it`);
});

for (const [clip, next, seconds] of [["Run", "Leap", 1.5], ["Walk", "Stand", 2], ["Ready", "Combo", 2], ["Stand", "Jump", 2]]) test(`${clip} to ${next}: no joint pops`, async (t) => {
  const { pop, where } = await watch({ clip, next, seconds });
  t.diagnostic(`largest lone jolt ${pop.toFixed(2)} degrees per frame, ${where}`);
  assert.ok(pop < 2.5, `joint jumped ${pop.toFixed(1)} degrees`);
});

test("slow motion: joints and cloth stay smooth between the keys of a clip", async (t) => {
  const { pop, where, shiver } = await watch({ clip: "Run", pace: 0.3, seconds: 2, cloth: true });
  t.diagnostic(`joints ${pop.toFixed(2)} degrees (${where}), skirt ${shiver[0].toFixed(1)}, strips ${shiver[1].toFixed(1)}, cape ${shiver[2].toFixed(1)} mm`);
  assert.ok(pop < 0.5, `joint jumped ${pop.toFixed(2)} degrees`);
  assert.ok(Math.max(...shiver) < 6, `cloth shivers by ${Math.max(...shiver).toFixed(1)} mm`);
});

for (const clip of ["Stand", "Rest"]) test(`${clip}: the head has no tic`, async (t) => {
  const swing = await lab.page.evaluate((clip) => {
    const { sigrid, tick, THREE } = window.saga, { animator, cloths, body, actor } = sigrid, updates = cloths.map((c) => c.update), head = body.bone("head"), compose = actor.compose, turns = [];
    for (const c of cloths) c.update = () => {};
    actor.compose = function () { for (const key of this.keys) this.face[key] = 0; };
    sigrid.teleport(-1, 4, 1.2); sigrid.gazeAt = null; animator.play(clip, 0);
    for (let i = 0; i < 90 + animator.clips[clip].duration * 60; i++) { tick(1 / 60); if (i >= 90) turns.push(head.getWorldQuaternion(new THREE.Quaternion())); }
    actor.compose = compose; cloths.forEach((c, n) => { c.update = updates[n]; });
    return 57.3 * Math.max(...turns.slice(12).map((q, i) => q.angleTo(turns[i])));
  }, clip);
  t.diagnostic(`turns at most ${swing.toFixed(2)} degrees within 0.2 s`);
  assert.ok(swing < 1.5, `head jerks by ${swing.toFixed(1)} degrees`);
});
