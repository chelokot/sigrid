import { chromium } from "playwright";
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import { mkdir, writeFile } from "node:fs/promises";

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM,
  args: ["--use-gl=angle", "--use-angle=gl-egl", "--ignore-gpu-blocklist"],
});
const draft = process.argv[2] === "draft";
const dir = draft ? "story" : "frames";
await mkdir(dir, { recursive: true });
const page = await browser.newPage({ viewport: draft ? { width: 640, height: 480 } : { width: 1440, height: 1080 } });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => {
  if (m.type() === "error") errors.push(m.text().slice(0, 200));
});
try {
  await page.addInitScript(() => {
    window.requestAnimationFrame = () => 0;
    let seed = 12;
    Math.random = () => (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
  });
  await page.goto(pathToFileURL("release/Sigrid.html").href);
  await page.waitForFunction(() => window.jiggleLab?.player, undefined, { polling: 100, timeout: 60000 });
  await page.evaluate(() => {
    const lab = window.jiggleLab;
    const { camera, controls, player, settings } = lab;
    const frame = (a, y, pitch, height, dist) => {
      controls.target.set(0, y, 0);
      camera.position.set(dist * Math.sin(a), y + pitch, dist * Math.cos(a));
      camera.fov = (2 * Math.atan((0.5 * height) / Math.hypot(dist, pitch)) * 180) / Math.PI;
      camera.updateProjectionMatrix();
      controls.update();
    };
    const smooth = (x) => x * x * (3 - 2 * x);
    lab.play("Idle");
    frame(0.93, 1.66, 0.018, 0.49, 1.65);
    for (let i = 0; i < 33; i++) lab.simulate(1 / 60);
    for (let i = 0; i < 3; i++) lab.render();
    window.shoot = (i, save) => {
      if (i < 78) {
        const k = smooth(i / 78);
        frame(0.93 - 1.1 * k, 1.66 - 0.13 * k, 0.018 + 0.035 * k, 0.49 + 0.38 * k, 1.65 + 0.5 * k);
        settings.mood.joy = i > 22 && i < 65 ? 0.46 : 0.02;
      } else if (i < 222) {
        if (i === 78) lab.play("Sway");
        const t = (i - 78) / 144,
          k = smooth(t);
        frame(-0.24 + 3.75 * (0.27 * t + 0.73 * k), 0.93, 0.34 - 0.14 * k, 2.12 - 0.065 * Math.sin(Math.PI * t), 4.6);
      } else if (i < 300) {
        if (i === 222) lab.play("Walk");
        const k = smooth((i - 222) / 78);
        frame(2.42 - 1.6 * k, 0.94, 0.18, 2.18, 4.2);
      } else if (i < 408) {
        if (i === 300) lab.play("Jump");
        const k = smooth((i - 300) / 108);
        const rise = Math.exp(-(((i - 345) / 21) ** 2));
        frame(0.82 - 0.96 * k, 1.02 + 0.31 * rise, 0.25 - 0.22 * k, 2.48 + 0.25 * rise, 4.0);
      } else if (i < 504) {
        if (i === 408) {
          lab.dress("Underwear");
          lab.play("Squat");
        }
        const k = smooth((i - 408) / 96);
        const low = Math.sin(k * Math.PI);
        frame(-0.49 - 1.8 * k, 0.94 - 0.24 * low, 0.28, 2.12 - 0.43 * low, 4.1);
      } else if (i < 588) {
        if (i === 504) {
          lab.dress("Classic");
          lab.play("Idle");
          for (let n = 0; n < 44; n++) lab.simulate(1 / 60);
        }
        const k = smooth((i - 504) / 84);
        frame(1.42 - 1.69 * k, 1.7 - 0.085 * k, 0.02, 0.41 + 0.24 * k, 1.55);
        settings.mood.joy = 0.04 + 0.58 * smooth(Math.min(1, k * 1.65));
      } else if (i < 732) {
        if (i === 660) lab.dress("Dressed");
        const k = smooth((i - 588) / 144);
        settings.mood.joy = 0.62 * (1 - smooth(Math.min(1, k * 3)));
        frame(-0.88 + 1.76 * k, 0.94 + 0.35 * Math.sin(k * Math.PI), 0.16, 2.12 - 0.86 * Math.sin(k * Math.PI), 3.8);
      } else if (i < 892) {
        if (i === 732) {
          lab.play("Run");
          for (let n = 0; n < 64; n++) lab.simulate(1 / 60);
        }
        if (i === 804) lab.play("Leap");
        const k = smooth((i - 732) / 160);
        const rise = Math.exp(-(((i - 844) / 18) ** 2));
        frame(0.93 + 1.22 * k, 0.95 + 0.19 * rise, 0.09, 2.1 + 0.23 * rise, 4.0);
      } else {
        const t = i - 892;
        if (t === 0) {
          document.getElementById("fjord").click();
          player.enter();
          player.locked = true;
          player.keys.add("KeyW");
          player.distance = 2.84;
          player.pitch = 0.06;
        }
        if (t === 30) player.keys.add("ShiftLeft");
        if (t === 71) player.jump();
        if (t === 117) player.keys.delete("ShiftLeft");
        if (t === 150) player.keys.clear();
        if (t === 178) player.keys.add("KeyD");
        if (t === 186) player.keys.add("KeyS");
        if (t === 193) player.keys.delete("KeyD");
        if (t === 208) player.keys.clear();
        player.yaw = 0.02 + 0.06 * Math.sin(Math.min(t / 175, 1) * Math.PI);
        if (t > 216) settings.mood.joy = 0.58 * smooth(Math.min(1, (t - 216) / 42));
        player.world.update(i / 30);
      }
      for (let step = 0; step < 2; step++) {
        if (i >= 892) player.update(1 / 60);
        if (i >= 1067) {
          const k = smooth(Math.min(1, (i - 1067) / 99));
          const target = lab.model.position.clone();
          target.y += 1.15 + 0.47 * k;
          controls.target.copy(target);
          const angle = 0.02 - 0.17 * k;
          const distance = 2.84 - 1.47 * k;
          camera.position.set(-Math.sin(angle), 0.06 - 0.045 * k, -Math.cos(angle)).multiplyScalar(distance).add(target);
          camera.lookAt(target);
          camera.fov = 50 - 24 * k;
          camera.updateProjectionMatrix();
          settings.depth = k > 0.4;
        }
        lab.simulate((i >= 300 && i < 408) || (i >= 732 && i < 892) ? 1 / 120 : 1 / 60);
      }
      if (save) {
        lab.render();
        return lab.renderer.domElement.toDataURL("image/jpeg", 0.96).split(",")[1];
      }
    };
  });
  for (let i = 0; i < 1200; i++) {
    const jpg = await page.evaluate(([i, save]) => window.shoot(i, save), [i, !draft || i % 15 === 0]);
    assert.deepEqual(errors, []);
    if (jpg) await writeFile(dir + "/" + String(i).padStart(4, "0") + ".jpg", Buffer.from(jpg, "base64"));
    if (i % 60 === 0) console.log(i);
  }
} finally {
  await browser.close();
}
