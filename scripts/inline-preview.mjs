import { readFileSync, writeFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const dist = "/workspace/artifacts/standalone-build";
const htmlPath = join(dist, "preview-html/index.html");
let html = readFileSync(htmlPath, "utf8");

function readAsset(src) {
  const clean = src.replace(/^\.\//, "");
  return readFileSync(join(dist, "preview-html", clean), "utf8");
}

const cssHrefs = [...html.matchAll(/<link[^>]*href="(\.\.[^"]+\.css)"[^>]*>/g)].map((m) => m[1]);
const jsSrcs = [...html.matchAll(/<script[^>]+src="([^"]+\.js)"[^>]*>\s*<\/script>/g)].map(
  (m) => m[1],
);

if (cssHrefs.length !== 1 || jsSrcs.length !== 1) {
  throw new Error(`Expected 1 css and 1 js, got css=${cssHrefs} js=${jsSrcs}`);
}

let css = readAsset(cssHrefs[0]);
let js = readAsset(jsSrcs[0]);

const picDir = "/workspace/public/kids/pictures";
let embedded = 0;
for (const name of readdirSync(picDir)) {
  if (!/\.(jpe?g|png|webp)$/i.test(name)) continue;
  const raw = readFileSync(join(picDir, name));
  const mime = name.endsWith(".png") ? "image/png" : name.endsWith(".webp") ? "image/webp" : "image/jpeg";
  const data = `data:${mime};base64,${raw.toString("base64")}`;
  const needle = `/kids/pictures/${name}`;
  if (!js.includes(needle)) {
    console.warn("picture not referenced", name);
    continue;
  }
  js = js.split(needle).join(data);
  embedded += 1;
}

js = js.replace(/<\/script/gi, "<\\/script");
css = css.replace(/<\/style/gi, "<\\/style");

html = html.replace(/<link[^>]*href="\.\.[^"]+\.css"[^>]*>/g, "");
html = html.replace(/<link[^>]+rel="modulepreload"[^>]*>/g, "");
html = html.replace(/<script[^>]+src="[^"]+\.js"[^>]*>\s*<\/script>/g, "");
html = html.replace("</head>", () => `<style>\n${css}\n</style>\n</head>`);
html = html.replace("</body>", () => `<script type="module">\n${js}\n</script>\n</body>`);

if (html.includes("/kids/pictures/")) {
  throw new Error("picture paths still absolute");
}

const out = "/workspace/artifacts/meridian-preview.html";
writeFileSync(out, html);
console.log("wrote", out, "bytes", html.length, "pictures", embedded);
