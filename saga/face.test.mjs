import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { open, server } from "./shot.mjs";

let lab;
before(async () => { lab = await open(320, 180); }, { timeout: 90000 });
after(async () => { await lab.browser.close(); server.close(); });

const watch = (plan) => lab.page.evaluate(({ take, mood, seconds }) => {
  const { sigrid, tick, asset, THREE } = window.saga, { actor, shapes, morphs, cloths } = sigrid, updates = cloths.map((c) => c.update);
  for (const c of cloths) c.update = () => {};
  sigrid.outfit(); sigrid.teleport(-1, 4, 1.2); sigrid.animator.play("Stand", 0); actor.release(); actor.feel(...(mood ?? ["calm"])); if (take) actor.perform(take); actor.settle();
  const rest = sigrid.skin.geometry.attributes.position, mask = sigrid.skin.geometry.attributes.scalp, { data } = asset.array("skin.morph"), layer = data.length / (2 * shapes.length), half = THREE.DataUtils.fromHalfFloat;
  const [middle] = asset.mouth, eye = asset.eyes[0], lips = { upper: [], lower: [] };
  for (let i = 0; i < rest.count; i++) { const y = (rest.getY(i) - eye[1]) * 1000 - middle; if (Math.abs(rest.getX(i)) < 0.0025 && mask.getX(i) > -0.5 && mask.getY(i) > 0.75 && rest.getZ(i) > eye[2] + 0.008) lips[y > 0 ? "upper" : "lower"].push(i); }
  const height = (i) => rest.getY(i) + morphs.reduce((sum, share, k) => sum + share * half(data[2 * k * layer + i * 4 + 1]), 0);
  const frames = [];
  for (let f = 0; f < seconds * 30; f++) {
    const p = sigrid.point("head"); sigrid.gazeAt = new THREE.Vector3(p.x + Math.sin(1.2) * 1.5, p.y, p.z + Math.cos(1.2) * 1.5);
    tick(1 / 60); tick(1 / 60);
    frames.push({ ...actor.face, lid: morphs[shapes.indexOf("blink")], apart: (Math.min(...lips.upper.map(height)) - Math.max(...lips.lower.map(height))) * 1000 });
  }
  cloths.forEach((c, n) => { c.update = updates[n]; });
  return frames;
}, plan);

const REAL = { crooked: 0.052, raised: 0.07, cheek: 0.10 };
const SMILES = [["meet", { take: "meet", seconds: 3.6 }], ["thaw", { take: "thaw", seconds: 5.5 }], ["soft", { take: "soft", seconds: 3.6 }], ["warm", { mood: ["warm"], seconds: 6 }], ["joy", { mood: ["joy"], seconds: 6 }]];

for (const [name, plan] of SMILES) test(`${name}: smiles like the people in the recordings`, async (t) => {
  const broad = (await watch(plan)).filter((f) => (f.smileL + f.smileR) / 2 > 0.4), usual = (key) => broad.map(key).sort((a, b) => a - b)[broad.length >> 1];
  const crooked = usual((f) => Math.abs(f.smileL - f.smileR)), raised = usual((f) => (f.browOuterL + f.browOuterR) / 2), cheek = usual((f) => f.cheek);
  t.diagnostic(`${broad.length} frames of smile, crooked by ${crooked.toFixed(3)}, outer brows up ${raised.toFixed(3)}, cheeks ${cheek.toFixed(2)}`);
  assert.ok(broad.length > 5, "never smiles");
  assert.ok(crooked < REAL.crooked, "smile is crooked");
  assert.ok(raised < REAL.raised, "brows rise with the smile");
  assert.ok(cheek > REAL.cheek, "cheeks do not take part");
});

test("a calm face keeps its lips together and its eyes open", async (t) => {
  const frames = await watch({ mood: ["calm"], seconds: 8 }), apart = Math.max(...frames.map((f) => f.apart)), lids = frames.map((f) => f.lid).sort((a, b) => a - b);
  t.diagnostic(`lips at most ${apart.toFixed(2)} mm apart, lids ${lids[lids.length >> 1].toFixed(2)} closed`);
  assert.ok(apart < 0.4, `lips ${apart.toFixed(1)} mm apart`);
  assert.ok(lids[lids.length >> 1] < 0.12, "eyes half closed");
  assert.ok(frames.filter((f, i) => i && f.lid > 0.5 && frames[i - 1].lid <= 0.5).length > 0, "never blinks");
});
