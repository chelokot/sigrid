import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { open, server } from "./shot.mjs";

let lab;
before(async () => { lab = await open(320, 180); }, { timeout: 90000 });
after(async () => { await lab.browser.close(); server.close(); });

const hold = (clip, earlier) => lab.page.evaluate(([clip, earlier]) => {
  const { sigrid, tick } = window.saga, { animator, arms } = sigrid, dt = 1 / 60;
  const play = (name, frames, seen) => { sigrid.teleport(-1, 4, 1.2); sigrid.gazeAt = null; animator.play(name, 0); for (let i = 0; i < frames; i++) { tick(dt); seen?.(); } };
  sigrid.outfit();
  if (earlier) play(earlier, 60);
  let moved = 0;
  play(clip, 120, () => { moved = Math.max(moved, ...arms.map((arm) => arm.offset.length())); });
  return { moved: moved * 1000, hands: ["hand_l", "hand_r"].flatMap((name) => sigrid.body.bone(name).matrixWorld.elements.slice(12, 15)) };
}, [clip, earlier]);

for (const [clip, limit] of [["Stand", 1], ["Idle", 1], ["Rest", 5], ["Walk", 45]]) test(`${clip}: contact leaves the arms where the clip put them`, async (t) => {
  const { moved } = await hold(clip);
  t.diagnostic(`largest correction ${moved.toFixed(1)} mm`);
  assert.ok(moved < limit, `arm pushed ${moved.toFixed(1)} mm`);
});

test("a pose does not depend on the fight before it", async (t) => {
  const [clean, tired] = [await hold("Rest"), await hold("Rest", "Combo")], apart = Math.max(...clean.hands.map((v, i) => Math.abs(v - tired.hands[i]))) * 1000;
  t.diagnostic(`hands differ by ${apart.toFixed(2)} mm`);
  assert.ok(apart < 2, `hands differ by ${apart.toFixed(1)} mm`);
});
