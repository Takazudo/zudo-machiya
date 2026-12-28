import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { pathToFileURL } from "node:url";

const root = new URL("../../", import.meta.url).pathname;
// The viewer is a dependency of the circuit runtime, not of this project.
const runtime = createRequire(realpathSync(`${root}node_modules/@takazudo/zudo-circuit-doc/package.json`));
const { parseStageDefinition } = await import(pathToFileURL(runtime.resolve("@takazudo/zudo-model-stage")));

const models = `${root}doc/public/models/`;
const raw = JSON.parse(readFileSync(`${models}machiya-r05.stage.json`, "utf8"));
const glb = readFileSync(`${models}${raw.sources[0].url}`);
const gltf = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)).toString());
const nodes = gltf.nodes.filter((node) => node.mesh !== undefined).map((node) => node.name);

const flat = (layers) => layers.flatMap((layer) => [layer, ...flat(layer.layers ?? [])]);
const pattern = (match) =>
  match.startsWith("/")
    ? new RegExp(match.slice(1, -1))
    : new RegExp(`^${match.replaceAll(".", "\\.").replaceAll("*", ".*")}$`);

test("the viewer accepts the definition", () => {
  assert.equal(parseStageDefinition(raw).sources.length, 1);
});

test("the definition names the published model", () => {
  assert.equal(createHash("sha256").update(glb).digest("hex"), raw.sources[0].sha256);
});

test("every node belongs to exactly one layer and every layer has a node", () => {
  const layers = flat(raw.layers).filter((layer) => layer.match);
  const used = new Set();
  for (const node of nodes) {
    const owners = layers.filter((layer) => [layer.match].flat().some((match) => pattern(match).test(node)));
    assert.equal(owners.length, 1, `${node}: ${owners.map((layer) => layer.id)}`);
    used.add(owners[0].id);
  }
  assert.deepEqual(layers.filter((layer) => !used.has(layer.id)), []);
});

test("scenes, notes and part links resolve", () => {
  const views = new Set(["iso", "front", "back", "left", "right", "top", "bottom", ...raw.views.map((view) => view.id)]);
  for (const scene of raw.scenes) assert.ok(views.has(scene.view), scene.id);
  for (const note of raw.notes) assert.ok(nodes.includes(note.part), note.label);
  assert.deepEqual(Object.keys(raw.parts).sort(), [...nodes].sort());
  for (const part of Object.values(raw.parts)) {
    if (part.href) assert.ok(existsSync(`${root}doc/src/content/docs${part.href.replace("/docs", "")}index.mdx`), part.href);
  }
});

test("the model carries no texture and no supplier data", () => {
  assert.equal(gltf.images, undefined);
  assert.equal(gltf.extensionsUsed, undefined);
});
