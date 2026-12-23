import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { open, server } from "./shot.mjs";

let game;
before(async () => { game = await open(1280, 720, ""); await game.page.mouse.click(640, 360); await game.page.waitForTimeout(1500); }, { timeout: 90000 });
after(async () => { await game.page.close(); await game.browser.close(); server.close(); });

const read = () => game.page.evaluate(() => { const { sigrid, player, world, state } = window.saga; return { x: sigrid.position.x, z: sigrid.position.z, speed: player.speed, clip: sigrid.animator.current.name, action: sigrid.animator.action?.name ?? null, front: player.front, mood: world.name, fps: state.fps, scale: state.scale, cloak: sigrid.cloths[2].mesh.visible, photo: state.photo }; });
const until = (check, what) => game.page.waitForFunction(check, undefined, { timeout: 9000, polling: 30 }).catch(() => assert.fail(what));

test("loads without shader or script errors", () => assert.deepEqual(game.problems.filter((p) => !p.includes("GPU stall")), []));

test("walks, runs, sneaks and stops on keyboard input", async () => {
  const keyboard = game.page.keyboard, start = await read();
  await keyboard.down("KeyW");
  await until(() => saga.sigrid.animator.current.name === "Walk" && saga.player.speed > 1.2, "never walked");
  await keyboard.down("ShiftLeft");
  await until(() => saga.sigrid.animator.current.name === "Run" && saga.player.speed > 3.5, "never ran");
  await keyboard.press("Space");
  await until(() => saga.sigrid.animator.current.name === "Leap", "never leapt");
  await until(() => saga.sigrid.animator.current.name === "Run", "never landed back into the run");
  await keyboard.up("ShiftLeft"); await keyboard.down("KeyC");
  await until(() => saga.sigrid.animator.current.name === "Sneak", "never sneaked");
  await keyboard.up("KeyC"); await keyboard.up("KeyW");
  await until(() => saga.sigrid.animator.current.name === "Stand" && saga.player.speed < 0.01, "never stopped");
  const end = await read();
  assert.ok(Math.hypot(end.x - start.x, end.z - start.z) > 2, "did not travel");
});

test("jumps, strikes, turns the camera and changes the weather", async () => {
  const keyboard = game.page.keyboard;
  await keyboard.press("Space");
  await until(() => saga.sigrid.animator.current.name === "Jump", "never jumped");
  await until(() => saga.sigrid.animator.current.name === "Stand", "never landed");
  await keyboard.press("KeyF");
  await until(() => saga.sigrid.animator.action?.name === "Swing", "never struck");
  await keyboard.press("KeyV"); await keyboard.press("KeyT"); await keyboard.press("KeyB");
  const now = await read();
  assert.deepEqual([now.front, now.mood, now.cloak], [true, "night", false]);
  await keyboard.press("KeyB"); await keyboard.press("KeyP");
  await until(() => saga.view.taken > 20, "photo mode does not accumulate");
  await keyboard.press("KeyP");
});

test("reports live frame rate", async (t) => {
  await game.page.evaluate(() => { saga.state.fps = 0; });
  await until(() => saga.state.fps > 0, "no frames");
  const { fps, scale } = await read();
  t.diagnostic(`fps ${fps.toFixed(1)} at quality step ${scale}`);
  assert.ok(fps > 0);
});
