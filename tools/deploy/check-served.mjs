// Compare a running copy of the site with the build it should be serving.
// usage: node tools/deploy/check-served.mjs <origin> [doc/dist] [--wait SECONDS]
// --wait repeats the whole check until it passes, while a server starts or a new version spreads.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { canonicalOf, listFiles, pagePath } from "./check-dist.mjs";

const ABSENT = [
  "/this-page-does-not-exist/",
  "/docs/this-page-does-not-exist/",
  "/.git/config",
  "/.env",
  "/wrangler.toml",
  "/package.json",
  "/circuit.config.ts",
  "/zudo-machiya-r01-inputs.zip",
  "/models/machiya-r05.step",
  "/mechanics/machiya-r04-chassis.step",
  "/baseline/source-audit.json",
];

const { values, positionals } = parseArgs({ options: { wait: { type: "string", default: "0" } }, allowPositionals: true });
const [origin, dist = "doc/dist"] = positionals;
const get = (path) => fetch(origin + path, { redirect: "manual", signal: AbortSignal.timeout(20_000) });

let found;
async function checkFile(name) {
  if (name === "404.html") return;
  const path = name.endsWith(".html") ? pagePath(name) : `/${name}`;
  const response = await get(path);
  if (response.status !== 200) return found.push(`${path} answered ${response.status}`);
  const [served, built] = [Buffer.from(await response.arrayBuffer()), readFileSync(join(dist, name))];
  // Cloudflare zone features may rewrite HTML, so pages are compared by their canonical URL.
  if (name.endsWith(".html")) {
    if (canonicalOf(served.toString()) !== canonicalOf(built.toString())) found.push(`${path} is a different page`);
  } else if (!served.equals(built)) found.push(`${path} differs from the build`);
}
async function checkAbsent(path) {
  const response = await get(path);
  if (response.status !== 404) return found.push(`${path} answered ${response.status}, expected 404`);
  const title = (html) => html.match(/<title>[^<]*/)?.[0];
  if (title(await response.text()) !== title(readFileSync(join(dist, "404.html"), "utf8"))) {
    found.push(`${path} does not show the site's 404 page`);
  }
}
async function checkRedirect() {
  const response = await get("/docs/project");
  const target = new URL(response.headers.get("location") ?? "", `${origin}/docs/project`).pathname;
  if (![301, 307, 308].includes(response.status) || target !== "/docs/project/") {
    found.push(`/docs/project answered ${response.status} to ${target}, expected a redirect to /docs/project/`);
  }
}

const files = listFiles(dist).map((file) => file.name);
async function checkAll() {
  found = [];
  const answer = await get("/").then((r) => r.status, (error) => error.cause?.code ?? error.name);
  if (answer !== 200) return found.push(`/ answered ${answer}`);
  const jobs = [...files.map((name) => () => checkFile(name)), ...ABSENT.map((path) => () => checkAbsent(path)), checkRedirect];
  await Promise.all(Array.from({ length: 8 }, async () => {
    for (let job; (job = jobs.pop());) await job().catch((error) => found.push(`request failed: ${error.cause?.code ?? error.name}`));
  }));
}

const deadline = Date.now() + Number(values.wait) * 1000;
for (;;) {
  await checkAll();
  if (!found.length || Date.now() >= deadline) break;
  await new Promise((resolve) => setTimeout(resolve, 5000));
}
for (const problem of found.sort()) console.error(`FAIL ${problem}`);
if (found.length) process.exit(1);
console.log(`PASS ${origin}: ${files.length} files served, all but the HTML byte for byte, ${ABSENT.length} other paths are 404`);
