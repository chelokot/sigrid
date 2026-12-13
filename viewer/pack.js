import { build } from "esbuild";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { views } from "./views.js";

const source = await readFile("viewer/index.html", "utf8");
const script = /<script type="module">([\s\S]*?)<\/script>/;
const { outputFiles } = await build({
  stdin: { contents: source.match(script)[1], resolveDir: new URL(".", import.meta.url).pathname },
  bundle: true,
  minify: true,
  write: false,
  format: "iife",
  legalComments: "inline",
});
const data = async (path, type) => "data:" + type + ";base64," + await readFile(path, "base64");
const model = process.argv[2] || "output/sigrid/sigrid.glb";
const assets = { model: await data(model, "model/gltf-binary") };
for (const [id, view] of Object.entries(views)) assets[id] = await data(new URL(view.image, import.meta.url), "image/png");
const page = source.replace(/<script type="importmap">[\s\S]*?<\/script>/, "")
  .replace(script, () => '<script>window.assets=' + JSON.stringify(assets) + ";\n" + outputFiles[0].text + "</script>");
await mkdir("release", { recursive: true });
await writeFile("release/Sigrid.html", page);
