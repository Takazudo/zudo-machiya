import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { ORIGIN, pagePath, problems } from "./check-dist.mjs";

function site(t, change = () => {}) {
  const root = mkdtempSync(join(tmpdir(), "dist-"));
  t.after(() => rmSync(root, { recursive: true }));
  const put = (name, text = "x") => {
    mkdirSync(dirname(join(root, name)), { recursive: true });
    writeFileSync(join(root, name), text);
  };
  const page = (name, origin = ORIGIN) => put(name, `<link href=${origin}${pagePath(name)} rel=canonical>`);
  page("index.html");
  for (const section of ["project", "architecture", "research", "decisions", "verification", "components"]) {
    page(`docs/${section}/index.html`);
  }
  for (let i = 0; i < 60; i += 1) page(`docs/components/records/${i}/index.html`);
  for (const name of ["404.html", "robots.txt", "search-index.json", "models/machiya-r05.glb", "models/machiya-r05.stage.json"]) {
    put(name);
  }
  change({ root, put, page });
  return problems(root);
}

test("a complete build passes", (t) => assert.deepEqual(site(t), []));

for (const name of [
  "models/machiya-r05.step", "models/N2-review.stl", "models/other.glb", "models/part.wrl", "board-l.kicad_pcb",
  "gerbers.zip", "inputs.ZIP", "datasheet.pdf", "assets/islands.js.map", "models/machiya-r05.glb.bak", "LICENSE",
]) {
  test(`${name} is refused`, (t) => {
    assert.deepEqual(site(t, ({ put }) => put(name)), [`file type not allowed: ${name}`]);
  });
}

test("hidden files are refused", (t) => {
  const found = site(t, ({ put }) => {
    put(".env");
    put(".git/config.txt");
  });
  assert.deepEqual(found, ["hidden file: .env", "hidden file: .git/config.txt"]);
});

test("a link out of the build is refused", (t) => {
  const found = site(t, ({ root }) => symlinkSync("/etc/hostname", join(root, "a.txt")));
  assert.deepEqual(found, ["not a regular file: a.txt"]);
});

test("a missing section is refused", (t) => {
  const found = site(t, ({ root }) => rmSync(join(root, "docs/project"), { recursive: true }));
  assert.deepEqual(found, ["missing: docs/project/index.html"]);
});

test("an empty scaffold is refused", (t) => {
  const found = site(t, ({ root }) => rmSync(join(root, "docs/components/records"), { recursive: true }));
  assert.deepEqual(found, ["only 8 pages, expected at least 60"]);
});

test("a page of another site is refused", (t) => {
  const found = site(t, ({ page }) => page("docs/project/index.html", "https://example.com"));
  assert.deepEqual(found, ["wrong canonical URL in docs/project/index.html: https://example.com/docs/project/"]);
});

test("a page without a canonical URL is refused", (t) => {
  assert.deepEqual(site(t, ({ put }) => put("index.html")), ["wrong canonical URL in index.html: undefined"]);
});
