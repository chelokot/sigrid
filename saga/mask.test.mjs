import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { open, server } from "./shot.mjs";

const POSES = { calm: {}, smile: { smileL: 0.8, smileR: 0.8, cheek: 0.3 }, wink: { lidL: 1 }, turned: { sway: 25 } };
let mask, outside;

const portraits = (poses) => {
  const { sigrid, view, tick, renderer } = window.saga, { actor } = sigrid, { camera } = view;
  sigrid.outfit({ skirt: false, cloak: false, axe: false }); sigrid.teleport(1.5, -3, 0.62); sigrid.animator.play("Stand", 0); view.size(480, 360, 4);
  const live = Object.fromEntries([...actor.keys, "lidL", "lidR", "aside", "ahead"].map((key) => [key, 0])), blank = { ...live };
  actor.follow(live);
  for (let i = 0; i < 60; i++) tick(1 / 60);
  const eyes = sigrid.point("head");
  camera.fov = 17; camera.position.set(eyes.x + Math.sin(0.62) * 1.75, eyes.y, eyes.z + Math.cos(0.62) * 1.75); camera.lookAt(eyes.x, eyes.y - 0.06, eyes.z); camera.updateProjectionMatrix();
  return Object.fromEntries(Object.entries(poses).map(([name, pose]) => {
    Object.assign(live, blank, pose);
    for (let i = 0; i < 30; i++) tick(1 / 60);
    view.begin(); view.sample(false); view.gather(); view.show(null, 1);
    return [name, renderer.domElement.toDataURL("image/jpeg", 0.95)];
  }));
};

const camera = (pictures) => {
  const canvas = Object.assign(document.createElement("canvas"), { width: 480, height: 360 }), brush = canvas.getContext("2d");
  const images = Object.fromEntries(Object.entries(pictures).map(([name, src]) => [name, Object.assign(new Image(), { src })]));
  window.shown = "calm";
  setInterval(() => { brush.fillRect(0, 0, 480, 360); if (window.shown) brush.drawImage(images[window.shown], 0, 0); }, 33);
  navigator.mediaDevices.getUserMedia = async () => canvas.captureStream(30);
};

before(async () => {
  const studio = await open(480, 360), pictures = await studio.page.evaluate(portraits, POSES);
  await studio.page.close(); await studio.browser.close();
  outside = [];
  mask = await open(640, 360, "?mask", async (page) => { page.on("request", (r) => { if (!/^(http:\/\/127\.0\.0\.1|blob:|data:)/.test(r.url())) outside.push(r.url()); }); await page.addInitScript(camera, pictures); });
  await mask.page.waitForFunction(() => window.saga?.state);
  await mask.page.mouse.click(320, 180);
  await mask.page.waitForFunction(() => window.saga.state.met, undefined, { timeout: 20000 });
  await mask.page.waitForTimeout(2000);
}, { timeout: 90000 });
after(async () => { await mask.page.close(); await mask.browser.close(); server.close(); });

const show = (name) => mask.page.evaluate((name) => { window.shown = name; }, name);
const face = () => mask.page.evaluate(() => ({ ...window.saga.puppet.face, playing: window.saga.sigrid.actor.playing }));
const until = (check, what) => mask.page.waitForFunction(check, undefined, { timeout: 6000 }).catch(async () => assert.fail(`${what}: ${JSON.stringify(await face())}`));

test("a calm person gives a calm face with open eyes", async () => {
  const now = await face();
  for (const key of ["smileL", "smileR", "jaw", "lidL", "lidR", "browDownL"]) assert.ok(now[key] < 0.15, `${key} ${now[key]}`);
});

test("a smile passes to both sides of the mouth", async () => {
  await show("smile");
  await until(() => { const { smileL, smileR } = saga.puppet.face; return Math.min(smileL, smileR) > 0.4; }, "never smiled");
});

test("a wink closes the same eye", async () => {
  await show("calm"); await until(() => saga.puppet.face.smileL < 0.15, "smile stuck"); await show("wink");
  await until(() => saga.puppet.face.lidL > 0.6 && saga.puppet.face.lidR < 0.4, "never winked");
});

test("the head turns the same way", async () => {
  await show("turned");
  await until(() => saga.puppet.face.sway > 12, "never turned");
});

test("she lives on her own while nobody is in front of the camera", async () => {
  await show(null);
  await until(() => !saga.sigrid.actor.playing && saga.sigrid.actor.share === 0, "kept the last face");
  await show("calm");
  await until(() => saga.sigrid.actor.playing, "never came back");
});

test("the green background is one flat colour around her", async () => {
  await mask.page.keyboard.press("KeyG"); await mask.page.waitForTimeout(300);
  const colours = await mask.page.evaluate(() => { const c = document.createElement("canvas"), g = c.getContext("2d"), from = document.getElementById("view"); c.width = from.width; c.height = from.height; g.drawImage(from, 0, 0); return [[0.03, 0.05], [0.97, 0.05], [0.03, 0.5], [0.97, 0.5]].map(([x, y]) => [...g.getImageData(c.width * x, c.height * y, 1, 1).data].slice(0, 3)); });
  for (const [r, green, b] of colours) assert.ok(green - Math.max(r, b) > 90, `${r} ${green} ${b}`);
  await mask.page.keyboard.press("KeyG");
});

test("nothing leaves the computer", () => assert.deepEqual(outside, []));

test("reports live frame rate", async (t) => t.diagnostic(JSON.stringify(await mask.page.evaluate(() => ({ fps: saga.state.fps.toFixed(0), delay: saga.state.delay.toFixed(0) })))));
