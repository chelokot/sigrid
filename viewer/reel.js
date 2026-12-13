import { chromium } from "playwright";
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
page.on("pageerror", (e) => console.error(e.message));
page.on("console", (m) => {
  if (m.type() === "error") console.error(m.text().slice(0, 200));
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
      } else if (i < 520) {
        if (i === 408) {
          lab.dress("Dressed");
          lab.play("Idle");
          for (let n = 0; n < 36; n++) lab.simulate(1 / 60);
        }
        const k = smooth((i - 408) / 112);
        frame(-0.47 + 1.33 * k, 1.45 - 0.53 * k, 0.065 + 0.095 * k, 1.01 + 1.08 * k, 3.8);
      } else if (i < 640) {
        if (i === 520) {
          lab.play("Run");
          for (let n = 0; n < 64; n++) lab.simulate(1 / 60);
        }
        if (i === 552) lab.play("Leap");
        const k = smooth((i - 520) / 120);
        const rise = Math.exp(-(((i - 592) / 18) ** 2));
        frame(0.93 + 1.22 * k, 0.95 + 0.19 * rise, 0.09, 2.1 + 0.23 * rise, 4.0);
      } else {
        if (i === 640) {
          document.getElementById("fjord").click();
          player.enter();
          player.locked = true;
          player.keys.add("KeyW");
          player.distance = 2.84;
          player.pitch = 0.06;
        }
        if (i === 670) player.keys.add("ShiftLeft");
        if (i === 711) player.jump();
        if (i === 757) player.keys.delete("ShiftLeft");
        if (i === 790) player.keys.clear();
        player.yaw = 0.045 + 0.1 * Math.sin(((i - 640) / 150) * Math.PI);
        player.world.update(i / 30);
      }
      for (let step = 0; step < 2; step++) {
        if (i >= 640) player.update(1 / 60);
        lab.simulate((i >= 300 && i < 408) || (i >= 552 && i < 640) ? 1 / 120 : 1 / 60);
      }
      if (save) {
        lab.render();
        return lab.renderer.domElement.toDataURL("image/jpeg", 0.96).split(",")[1];
      }
    };
  });
  for (let i = 0; i < 815; i++) {
    const jpg = await page.evaluate(([i, save]) => window.shoot(i, save), [i, !draft || i % 15 === 0]);
    if (jpg) await writeFile(dir + "/" + String(i).padStart(4, "0") + ".jpg", Buffer.from(jpg, "base64"));
    if (i % 60 === 0) console.log(i);
  }
} finally {
  await browser.close();
}
