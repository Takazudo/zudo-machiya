// Refuse to publish a build that is empty, incomplete, or holds a kind of file the site does not use.
// usage: node tools/deploy/check-dist.mjs [doc/dist]
import { readFileSync, readdirSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { pathToFileURL } from "node:url";

export const ORIGIN = "https://zudo-machiya.zudolab.dev";
const EXTENSIONS = new Set(["css", "html", "ico", "js", "json", "mjs", "png", "svg", "txt", "wasm", "webp"]);
// CAD is publishable only file by file, matching circuit/publication/assets.json.
const EXACT = new Set(["models/machiya-r05.glb"]);
const REQUIRED = [
  "index.html",
  "404.html",
  "robots.txt",
  "search-index.json",
  "models/machiya-r05.glb",
  "models/machiya-r05.stage.json",
  ...["project", "architecture", "research", "decisions", "verification", "components"].map((s) => `docs/${s}/index.html`),
];
const MINIMUM_PAGES = 60;

export function listFiles(root) {
  return readdirSync(root, { recursive: true, withFileTypes: true })
    .filter((entry) => !entry.isDirectory())
    .map((entry) => ({
      name: relative(root, join(entry.parentPath, entry.name)).split(sep).join("/"),
      regular: entry.isFile(),
    }))
    .sort((a, b) => (a.name < b.name ? -1 : 1));
}

/** The URL path that Cloudflare serves a page at. */
export function pagePath(name) {
  return `/${name.replace(/(^|\/)index\.html$/, "$1")}`;
}

export function canonicalOf(html) {
  const link = html.match(/<link\b[^>]*\brel=["']?canonical\b[^>]*>/i)?.[0];
  return link?.match(/\bhref=["']?([^"'\s>]+)/i)?.[1];
}

export function problems(root) {
  const files = listFiles(root);
  const names = new Set(files.map((file) => file.name));
  const found = REQUIRED.filter((name) => !names.has(name)).map((name) => `missing: ${name}`);
  const pages = files.filter((file) => file.name.endsWith(".html"));
  if (pages.length < MINIMUM_PAGES) found.push(`only ${pages.length} pages, expected at least ${MINIMUM_PAGES}`);
  for (const { name, regular } of files) {
    if (!regular) found.push(`not a regular file: ${name}`);
    else if (name.split("/").some((part) => part.startsWith("."))) found.push(`hidden file: ${name}`);
    else if (!EXACT.has(name) && !EXTENSIONS.has(name.split(".").at(-1).toLowerCase())) {
      found.push(`file type not allowed: ${name}`);
    } else if (name.endsWith(".html") && name !== "404.html") {
      const canonical = canonicalOf(readFileSync(join(root, name), "utf8"));
      if (canonical !== ORIGIN + pagePath(name)) found.push(`wrong canonical URL in ${name}: ${canonical}`);
    }
  }
  return found;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = process.argv[2] ?? "doc/dist";
  const found = problems(root);
  for (const problem of found) console.error(`FAIL ${problem}`);
  if (found.length) process.exit(1);
  console.log(`PASS ${listFiles(root).length} files may be published`);
}
