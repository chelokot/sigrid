import { createWriteStream, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { open, server } from "../shot.mjs";

const OUT = new URL("../assets/mask/", import.meta.url);
mkdirSync(OUT, { recursive: true });
const { browser, page, problems } = await open(1280, 720, "?mask", (p) => p.addInitScript(`${readFileSync(new URL("capture.js", import.meta.url))};navigator.permissions.query = async () => ({ state: "denied" });`));
const { size, store } = await page.evaluate(async () => {
  const { sigrid, view, mask, output, renderer, world, THREE } = window.saga;
  window.requestAnimationFrame = () => 0;
  await new Promise((r) => setTimeout(r, 200));
  const tag = (o, name) => o.traverse((x) => { x.userData.tag = name; });
  tag(sigrid.skin, "skin"); tag(sigrid.gear, "gear"); sigrid.eyes.forEach((e, i) => tag(e.eye, `eye${i}`)); tag(sigrid.hair.mesh, "hair"); tag(sigrid.fur.mesh, "fur"); tag(sigrid.fine.mesh, "fine");
  sigrid.cloths[2].mesh.children.forEach((x, i) => tag(x, `cape${i}`)); tag(world.snow.mesh, "snow"); tag(world.puff.mesh, "puff"); tag(world.embers.mesh, "embers"); tag(view.backdrop, "backdrop");
  for (const [name, m] of [["add", view.add], ["down", view.down], ["up", view.up], ["finish", view.finish], ["plain", output.plain], ["pack", output.pack]]) m.name = name;
  const real = renderer.renderBufferDirect; renderer.renderBufferDirect = function (camera, scene, geometry, material, object, group) { window.drawing = object.userData.tag ?? material.name; return real.call(this, camera, scene, geometry, material, object, group); };
  for (const mood of ["gold", "night", "storm"]) {
    view.begin(); view.sample(false); view.gather(); output.show(false);
    window.recorder.begin(mood);
    view.begin(); view.sample(false); view.gather(); view.show(output.picture, 0); view.blit(output.pack, output.packed);
    window.recorder.end(renderer.getContext());
    window.recorder.gains = { ...window.recorder.gains, [mood]: view.gain * view.lift * world.exposure };
    mask.actions.KeyB();
  }
  const { size, store } = window.recorder.finish();
  return { size, store };
});
writeFileSync(new URL("scene.json", OUT), JSON.stringify(store));
const file = createWriteStream(new URL("scene.bin", OUT));
for (let a = 0; a < size; a += 12e6) file.write(Buffer.from(await page.evaluate(([a, b]) => window.recorder.slice(a, b), [a, a + 12e6]), "base64"));
await new Promise((r) => file.end(r));
console.log((size / 1e6).toFixed(0), "MB", store.textures.length, "textures", store.programs.length, "programs", store.scenes.map((s) => [s.name, s.ops.length]));
[...new Set(problems)].filter((p) => !/W1|XNNPACK/.test(p)).slice(0, 5).forEach((p) => console.log("!!", p.slice(0, 400)));
await page.close(); await browser.close(); server.close();
