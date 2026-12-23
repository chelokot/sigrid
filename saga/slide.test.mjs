import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { open, server } from "./shot.mjs";

let lab;
before(async () => { lab = await open(320, 180); }, { timeout: 90000 });
after(async () => { await lab.browser.close(); server.close(); });

const walk = (gait) => lab.page.evaluate((gait) => {
  const { sigrid, world, tick } = window.saga, { animator } = sigrid, dt = 1 / 60, speed = animator.clips[gait].speed;
  sigrid.teleport(0, 0, 1.2); animator.play(gait, 0);
  const slides = [], last = {};
  for (let i = 0; i < 150; i++) {
    sigrid.position.x += Math.sin(1.2) * speed * dt; sigrid.position.z += Math.cos(1.2) * speed * dt;
    tick(dt);
    for (const { side, ball } of sigrid.feet) {
      const at = ball.getWorldPosition(sigrid.position.clone()), low = at.y - world.heightAt(at.x, at.z), was = last[side];
      if (i > 30 && was && low < 0.0 && was.low < 0.0) slides.push(Math.hypot(at.x - was.at.x, at.z - was.at.z) / dt);
      last[side] = { at, low };
    }
  }
  slides.sort((a, b) => a - b);
  return { speed, contacts: slides.length, median: slides[slides.length >> 1], high: slides[Math.floor(slides.length * 0.9)] };
}, gait);

for (const gait of ["Walk", "Run", "Sneak"]) test(`${gait}: planted feet do not slide`, async (t) => {
  const { speed, contacts, median, high } = await walk(gait);
  t.diagnostic(`speed ${speed.toFixed(2)} m/s, ${contacts} contact frames, slide median ${(median * 100).toFixed(1)} cm/s, p90 ${(high * 100).toFixed(1)} cm/s`);
  assert.ok(contacts > 20);
  assert.ok(median < Math.max(0.12, speed * 0.06), `median slide ${median.toFixed(2)} m/s at ${speed.toFixed(2)} m/s`);
});
