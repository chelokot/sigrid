import { spawn } from "node:child_process";
import { once } from "node:events";
import { writeFile } from "node:fs/promises";
import { open, server } from "./shot.mjs";

const [out, size, samples, ...names] = process.argv.slice(2);
const [w, h] = size.split("x").map(Number);
const { browser, page, problems } = await open(w, h);
const shots = await page.evaluate(([w, h]) => { const { film, view } = window.saga; view.size(w, h, 0); return film.shots.map(({ name, length }) => ({ name, count: Math.round(length * film.fps) })); }, [w, h]);
for (const name of names) {
  const index = shots.findIndex((shot) => shot.name === name), { count } = shots[index], began = Date.now();
  const encoder = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-", "-c", "copy", `${out}_${name}.mkv`], { stdio: ["pipe", "inherit", "inherit"] });
  for (let f = 0; f < count; f++) {
    const data = await page.evaluate(([s, f, n]) => { const { film, renderer } = window.saga; film.frame(s, f, n); return renderer.domElement.toDataURL("image/jpeg", 0.97); }, [index, f, Number(samples)]);
    if (!encoder.stdin.write(Buffer.from(data.split(",")[1], "base64"))) await once(encoder.stdin, "drain");
  }
  encoder.stdin.end();
  await once(encoder, "close");
  console.log(name, count, "frames", ((Date.now() - began) / 1000).toFixed(1), "s");
}
[...new Set(problems)].slice(0, 8).forEach((p) => console.log("!!", p));
await writeFile(`${out}_${names[0]}.json`, JSON.stringify(await page.evaluate(() => window.saga.film.events)));
await browser.close();
server.close();
