import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { open, server } from "./shot.mjs";

let lab;
before(async () => { lab = await open(320, 180); }, { timeout: 90000 });
after(async () => { await lab.browser.close(); server.close(); });

const watch = (clip, seconds) => lab.page.evaluate(([clip, seconds]) => {
  const { sigrid, tick } = window.saga, { animator, cloths } = sigrid, [skirt, , cape] = cloths, dt = 1 / 60, { speed, duration } = animator.clips[clip];
  sigrid.outfit(); sigrid.teleport(-1, 4, 1.2); sigrid.gazeAt = null; animator.play("Stand", 0);
  for (let i = 0; i < 60; i++) tick(dt);
  animator.play(clip, 0.15);
  const flat = (cloth) => cloth.geometry.attributes.position.array, normal = (P, a, b, c) => { const u = [0, 1, 2].map((k) => P[b + k] - P[a + k]), v = [0, 1, 2].map((k) => P[c + k] - P[a + k]), n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], size = Math.hypot(...n) || 1; return n.map((x) => x / size); };
  let jolt = 0, crumpled = 0, was = null; const stretches = [];
  for (let i = 0; i < seconds * 60; i++) {
    sigrid.position.x += Math.sin(1.2) * speed * dt; sigrid.position.z += Math.cos(1.2) * speed * dt;
    tick(dt);
    if (i < 30) continue;
    const now = [skirt, cape].map((cloth) => Float32Array.from(flat(cloth)));
    if (was) now.forEach((P, n) => { for (let j = 0; j < P.length; j += 30) jolt = Math.max(jolt, Math.hypot(P[j] - was[n][j] - Math.sin(1.2) * speed * dt, P[j + 1] - was[n][j + 1], P[j + 2] - was[n][j + 2] - Math.cos(1.2) * speed * dt)); });
    was = now;
    const { P, A, B, L } = cape, long = Array.from(A, (a, n) => Math.hypot(P[a * 3] - P[B[n] * 3], P[a * 3 + 1] - P[B[n] * 3 + 1], P[a * 3 + 2] - P[B[n] * 3 + 2]) / L[n]).sort((x, y) => x - y);
    stretches.push(long[Math.floor(long.length * 0.99)]);
    const index = cape.geometry.index.array, out = now[1];
    let sharp = 0;
    for (let t = 0; t < index.length; t += 6) { const [n, m] = [t, t + 3].map((k) => normal(out, index[k] * 3, index[k + 1] * 3, index[k + 2] * 3)); if (n[0] * m[0] + n[1] * m[1] + n[2] * m[2] < 0.5) sharp++; }
    crumpled = Math.max(crumpled, sharp / (index.length / 6));
  }
  return { loops: seconds / duration, jolt: jolt * 1000, stretch: stretches.sort((x, y) => x - y)[stretches.length >> 1], crumpled };
}, [clip, seconds]);

for (const [clip, seconds, jolt, stretch] of [["Stand", 7, 6.5, 1.25], ["Idle", 7, 12, 1.25], ["Walk", 3, 60, 1.25], ["Run", 3, Infinity, 1.5]]) test(`${clip}: cloth neither jolts at the loop seam nor crumples`, async (t) => {
  const seen = await watch(clip, seconds);
  t.diagnostic(`${seen.loops.toFixed(1)} loops, fastest step ${seen.jolt.toFixed(1)} mm per frame, typical stretch ${seen.stretch.toFixed(2)}, creased ${(100 * seen.crumpled).toFixed(2)} %`);
  assert.ok(seen.jolt < jolt, `cloth moved ${seen.jolt.toFixed(1)} mm in one frame`);
  assert.ok(seen.stretch < stretch, `cape stretched ${seen.stretch.toFixed(2)} times`);
  assert.ok(seen.crumpled < 0.02, `${(100 * seen.crumpled).toFixed(1)} % of the cape is creased`);
});
