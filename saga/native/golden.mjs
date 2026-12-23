import { mkdirSync, writeFileSync } from "node:fs";
import { open, server } from "../shot.mjs";

const OUT = new URL("../assets/mask/", import.meta.url), STEPS = 300;
mkdirSync(OUT, { recursive: true });
const { browser, page, problems } = await open(320, 180, "?mask", (p) => p.addInitScript('navigator.permissions.query = async () => ({ state: "denied" });'));
const { header, data } = await page.evaluate(async (STEPS) => {
  const { sigrid, puppet, THREE } = window.saga, { wind } = await import("/saga/web/physics.js");
  window.requestAnimationFrame = () => 0; Math.random = () => 0.5;
  await new Promise((r) => setTimeout(r, 200));
  const { body, actor, animator, cloths: [, , cape], chains } = sigrid, dt = 1 / 60, live = { ...puppet.blank }, out = [], put = (...lists) => { for (const list of lists) out.push(Float32Array.from(list)); };
  sigrid.teleport(1.5, -3, 0.62); animator.play("Stand", 0); actor.follow(live); actor.share = 1; actor.time = 0; wind.time = 0; sigrid.breath = 0; cape.phase = 0; cape.whip = 0; cape.travel.set(0, 0, 0); cape.heading = undefined; cape.geometry.attributes.fold.array.fill(0);
  sigrid.plant = sigrid.guard = sigrid.flesh.update = () => {}; sigrid.world.heightAt = () => sigrid.lift; const { hull, veil } = sigrid; veil.points = veil.points.filter((i) => i < hull.bodies); veil.sheets = []; sigrid.actor.face = { ...sigrid.actor.face, nod: 0, sway: 0, lean: 0 };
  const header = { steps: STEPS, dt, bones: body.bones.length, nodes: cape.count, points: cape.spots.length, hem: cape.hem.geometry.attributes.position.count, wind: [...wind.base.toArray(), wind.gust], lift: sigrid.lift };
  for (let n = 0; n < STEPS; n++) {
    const t = n * dt, turn = Math.min(Math.max((t - 1) / 2, 0), 1);
    sigrid.heading = 0.62 + 2 * Math.PI * turn * turn * (3 - 2 * turn);
    live.sway = 24 * Math.sin(t * 2.1); live.nod = 11 * Math.sin(t * 3.3); live.lean = 9 * Math.sin(t * 1.7); live.aside = 0.6 * Math.sin(t * 1.3); live.ahead = 0.5 * Math.sin(t * 0.9);
    sigrid.update(dt);
    put([sigrid.heading, live.sway, live.nod, live.lean, live.aside, live.ahead], body.bones.flatMap((b) => b.matrixWorld.elements), cape.P);
    if (n % 30 === 29) { const { position, normal, fold } = cape.geometry.attributes, hem = cape.hem.geometry.attributes; put(position.array, normal.array, fold.array, hem.position.array, hem.normal.array); }
  }
  const all = new Float32Array(out.reduce((sum, x) => sum + x.length, 0)); let at = 0; for (const x of out) { all.set(x, at); at += x.length; }
  const bytes = new Uint8Array(all.buffer); let text = ""; for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return { header, data: btoa(text) };
}, STEPS);
writeFileSync(new URL("golden.json", OUT), JSON.stringify(header)); writeFileSync(new URL("golden.bin", OUT), Buffer.from(data, "base64"));
console.log(header); [...new Set(problems)].filter((p) => !/W1|XNNPACK/.test(p)).slice(0, 5).forEach((p) => console.log("!!", p.slice(0, 400)));
await page.close(); await browser.close(); server.close();
