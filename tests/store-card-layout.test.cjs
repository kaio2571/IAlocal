"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");

assert.equal((app.match(/function createStoreModelCard\(/g) || []).length, 1,
  "the Store must have exactly one shared card constructor");
assert.equal((app.match(/createStoreModelCard\(\{/g) || []).length, 3,
  "Ollama, universal and specialized catalogs must use the shared card constructor");

const helperStart = app.indexOf("function createStoreModelCard(options={})");
const helperEnd = app.indexOf("function getModelRuntimeGuidance(", helperStart);
assert.ok(helperStart >= 0 && helperEnd > helperStart, "shared card constructor must be complete");
const helper = app.slice(helperStart, helperEnd);
for (const required of [
  "model-store-horizontal-identity",
  "model-store-card-specs",
  "model-store-card-compatibility",
  "model-store-card-actions",
  "card.append(identity,specs,status,actions)",
  "makeModelCardNavigable"
]) {
  assert.ok(helper.includes(required), "shared card contract must include " + required);
}

for (const [name, start, end] of [
  ["Ollama", "function setupModelStore()", "const MEDIA_MODEL_CATALOG="],
  ["universal", "function setupUniversalCatalog()", "function sortMediaModelsByCompatibility("],
  ["specialized TTS/image", "function setupMediaModelCatalog()", "function setupModelDetail()"]
]) {
  const from = app.indexOf(start);
  const to = app.indexOf(end, from);
  assert.ok(from >= 0 && to > from, name + " renderer region must exist");
  const region = app.slice(from, to);
  assert.ok(region.includes("createStoreModelCard({"), name + " cards must use the shared layout");
}

for (const className of [
  ".model-store-card-horizontal.store-model-card",
  ".store-model-card .model-store-card-specs",
  ".store-model-card .model-store-card-compatibility",
  ".store-model-card .model-store-card-actions",
  "@container store-cards (max-width:900px)",
  "@container store-cards (max-width:590px)",
  ".model-store-card-horizontal.store-model-card {",
  "@media (max-width:640px)"
]) {
  assert.ok(css.includes(className), "shared responsive CSS must define " + className);
}
assert.ok(css.includes("container-type:inline-size"), "card grids must use available container width");
assert.ok(css.includes("prefers-reduced-motion:reduce"), "shared cards must respect reduced motion");

assert.equal((app.match(/createModelGuidanceBox\(/g) || []).length, 0,
  "long compatibility explanations must not be reinserted into every card");

console.log("Unified Store card layout: OK");
