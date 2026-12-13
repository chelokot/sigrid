import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";
import { views } from "./views.js";

const dir = process.argv[2] || "release/review";
await mkdir(dir, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM,
  args: ["--use-gl=angle", "--use-angle=gl-egl", "--ignore-gpu-blocklist"],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on("pageerror", error => errors.push(error.message));
page.on("console", message => {
  if (message.type() === "error") errors.push(message.text().slice(0, 400));
});
const capture = async name => {
  const data = await page.evaluate(() => {
    const lab = window.jiggleLab;
    lab.render();
    return lab.renderer.domElement.toDataURL("image/png");
  });
  await writeFile(dir + "/" + name + ".png", Buffer.from(data.split(",")[1], "base64"));
};
try {
  await page.goto(pathToFileURL("release/Sigrid.html").href);
  await page.waitForFunction(() => window.jiggleLab?.player, undefined, { timeout: 60000 });
  await page.click("#hold");
  const pose = () => page.evaluate(() => {
    const lab = window.jiggleLab;
    return {
      bones: lab.model.getObjectByName("Body").skeleton.bones.map(b => b.matrixWorld.toArray()),
      time: lab.mixer.time,
      garments: lab.model.children.flatMap(group => group.children.filter(item => item.visible && item.isMesh).map(item => item.name)),
    };
  });
  const paused = await pose();
  await page.screenshot({ path: dir + "/studio.jpg", quality: 94 });
  await page.click('#tabs [data-tab="face"]');
  for (const [preset, lean, round] of [["lean", 1, 0], ["round", 0, 1], ["natural", 0, 0]]) {
    await page.click("#" + preset);
    const weights = await page.evaluate(() => ["Lean", "Round"].map(name => window.jiggleLab.face.weight(name)));
    assert.deepEqual(weights, [lean, round]);
  }
  await page.click("#tabs [data-tab=motion]");
  await page.click('#angles [data-camera="Full"]');
  assert.deepEqual(await pose(), paused);
  await page.click("#compare");
  await page.waitForFunction(() => document.getElementById("art").naturalWidth > 0);
  await page.screenshot({ path: dir + "/split.jpg", quality: 94 });
  await page.setViewportSize({ width: 1086, height: 1448 });
  for (const id of Object.keys(views)) {
    await page.click("[data-view=" + id + "]");
    await page.locator("#art").evaluate(img => img.decode());
    await capture(id);
  }
  await page.click("#return");
  assert.deepEqual(await pose(), paused);
  await page.setViewportSize({ width: 1280, height: 960 });
  for (const name of ["Front", "Face", "Hips", "Back"]) {
    await page.click("[data-camera=" + name + "]");
    await capture(name);
  }
  await page.click('[data-camera="Full"]');
  await page.click("#change");
  for (const name of ["Full", "Front", "Side", "Back"]) {
    await page.click("[data-camera=" + name + "]");
    await capture("dress-" + name);
  }
  await page.click("#change");
  await page.click('[data-camera="Full"]');
  assert.deepEqual(await pose(), paused);
  await page.click("#fjord");
  await capture("fjord");
  await page.click("#studio");
  await page.click('[data-tab="motion"]');
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await page.click("#slow");
  await page.click("#hop");
  await page.waitForFunction(() => window.jiggleLab.actions.Run.getEffectiveWeight() > 0.95);
  await page.locator("#fullness").evaluate(input => {
    input.value = 80;
    input.dispatchEvent(new Event("input"));
  });
  await page.waitForFunction(() => window.jiggleLab.actions.Run.time > 0.15);
  assert.equal(await page.evaluate(() => window.jiggleLab.face.weight("Round")), 0.5);
  await page.locator("#natural").evaluate(button => button.click());
  const [expression, frozen] = await page.evaluate(() => {
    const lab = window.jiggleLab;
    const weights = () => lab.model.getObjectByName("Body").morphTargetInfluences.slice();
    const active = weights();
    for (let frame = 0; frame < 40; frame++) lab.simulate(0);
    return [active, weights()];
  });
  assert.deepEqual(frozen, expression);
  assert.equal(await page.evaluate(() => window.jiggleLab.settings.timeScale), 0.25);
  await capture("run");
  await page.keyboard.press("j");
  await page.waitForFunction(() => window.jiggleLab.springs.every(s => s.display.length() === 0));
  await page.click("#physics");
  await page.waitForFunction(() => window.jiggleLab.springs.some(s => s.display.length() > 0.001));
  await page.click("#slow");
  await page.click("#hint");
  await page.getByText("Show controls", { exact: true }).click();
  await page.click('[data-tab="outfit"]');
  for (const [outfit, layers] of [
    ["Classic", ["ClassicBelt", "ClassicMantle", "ClassicSkirt", "Bottom", "Boots", "Bracers"]],
    ["Bikini", ["Top", "Bottom"]],
    ["Underwear", ["Breastband", "Panties"]],
  ]) {
    await page.locator("#outfits").getByRole("button", { name: outfit, exact: true }).click();
    const active = await page.evaluate(() => Array.from(document.querySelectorAll("[data-garment]"))
      .filter(el => window.jiggleLab.model.getObjectByName(el.dataset.garment).visible)
      .map(el => el.dataset.garment));
    assert.deepEqual(active.sort(), layers.sort());
    await capture(outfit);
  }
  await page.getByRole("button", { name: "Dressed", exact: true }).click();
  await page.click("#compare");
  await page.keyboard.press("Escape");
  assert.equal(await page.evaluate(() => window.jiggleLab.model.getObjectByName("Mantle").visible), true);
  await page.click("#play");
  await page.waitForFunction(() => window.jiggleLab.player.locked);
  await page.keyboard.down("w");
  await page.waitForFunction(() => window.jiggleLab.model.position.length() > 0.5);
  await page.keyboard.down("Shift");
  await page.waitForFunction(() => window.jiggleLab.player.velocity.length() > 3.8);
  await page.keyboard.press("Space");
  await page.waitForFunction(() => window.jiggleLab.player.current.getClip().name === "Leap");
  await page.waitForFunction(() => window.jiggleLab.player.current.getClip().name === "Run");
  await page.keyboard.up("Shift");
  await page.keyboard.up("w");
  await page.waitForFunction(() => window.jiggleLab.player.velocity.length() < 0.1);
  await page.keyboard.press("Space");
  await page.waitForFunction(() => window.jiggleLab.player.current.getClip().name === "Jump");
  await page.waitForFunction(() => window.jiggleLab.player.current.getClip().name === "Idle");
  await page.keyboard.press("Escape");
  await page.click("#leave");
  await page.waitForFunction(() => !document.body.classList.contains("playing"));
  assert.deepEqual(errors, []);
  console.log("Studio, references, poses, slow motion and play mode passed.");
} finally {
  if (errors.length) console.error(errors.slice(0, 4));
  await browser.close();
}
