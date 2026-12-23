import { chromium } from "playwright";
import { createServer } from "node:http";
import { readFile, writeFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const root = normalize(join(fileURLToPath(import.meta.url), "../.."));
const types = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".mjs": "text/javascript", ".wasm": "application/wasm" };
export const server = createServer(async (request, response) => {
  try {
    const path = join(root, normalize(decodeURIComponent(new URL(request.url, "http://x").pathname)));
    const body = await readFile(path);
    response.writeHead(200, { "content-type": types[extname(path)] ?? "application/octet-stream" });
    response.end(body);
  } catch { response.writeHead(404); response.end(); }
});
await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
server.unref();
export const origin = `http://127.0.0.1:${server.address().port}`;
export async function open(width = 1280, height = 720, query = "?capture", prepare = async () => {}) {
  const browser = process.env.CDP ? await chromium.connectOverCDP(process.env.CDP) : await chromium.launch({ executablePath: process.env.CHROMIUM, args: ["--use-angle=gl-egl", "--use-gl=angle", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({ viewport: { width, height } });
  const problems = [];
  page.on("pageerror", (e) => problems.push("PAGE " + e.message));
  page.on("console", (m) => { if (["error", "warning"].includes(m.type())) problems.push(m.text().slice(0, 1500)); });
  const failed = new Promise((_, reject) => page.once("pageerror", reject));
  failed.catch(() => {});
  await prepare(page);
  await page.goto(`${origin}/saga/web/index.html${query}`);
  await Promise.race([failed, page.waitForFunction(() => window.saga, undefined, { timeout: 50000 })]).catch((e) => problems.push("LOAD " + (e.stack ?? e.message).slice(0, 700)));
  return { browser, page, problems };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [out, script, size = "1280x720"] = process.argv.slice(2);
  const [w, h] = size.split("x").map(Number);
  const { browser, page, problems } = await open(w, h);
  try {
    console.log(await page.evaluate(() => { const g = window.saga.renderer.getContext(); return g.getParameter(g.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL); }));
    const shots = await import(script.startsWith("/") ? script : join(process.cwd(), script));
    for (const [name, make] of Object.entries(shots.default)) {
      const t = Date.now();
      const data = await page.evaluate(make, { w, h });
      if (data) await writeFile(`${out}_${name}.jpg`, Buffer.from(data.split(",")[1], "base64"));
      console.log(name, Date.now() - t, "ms");
    }
  } catch (e) { console.log("FAILED", e.message.slice(0, 1500)); }
  [...new Set(problems)].slice(0, 8).forEach((p) => console.log("!!", p));
  await browser.close();
  server.close();
}
