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
const fitStateTokens = {
  green: ["--ui-status-success", "--ui-status-success-border", "--ui-status-success-soft"],
  yellow: ["--ui-status-warning", "--ui-status-warning-border", "--ui-status-warning-soft"],
  red: ["--ui-status-danger", "--ui-status-danger-border", "--ui-status-danger-soft"],
  unknown: ["--ui-status-neutral", "--ui-status-neutral-border", "--ui-status-neutral-soft"]
};
for (const [state, tokens] of Object.entries(fitStateTokens)) {
  const selector = `.model-store-card-horizontal.fit-${state}{`;
  assert.equal((css.match(new RegExp(selector.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\\\assert.ok(css.includes("prefers-reduced-motion:reduce"), "shared cards must respect reduced motion");"), "g")) || []).length, 1,
    `horizontal ${state} compatibility state must have exactly one rule`);
  const rule = css.slice(css.indexOf(selector), css.indexOf("}", css.indexOf(selector)) + 1);
  assert.ok(tokens.every(token => rule.includes(`var(${token})`)),
    `horizontal ${state} state must use its matching semantic status tokens`);
}
assert.ok(css.includes("@media(max-width:1050px){.model-store-card-horizontal{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:13px}"),
  "legacy horizontal cards must retain the 1050px two-column layout");
assert.ok(css.includes("@media (max-width:640px)"), "mobile cards must have a viewport fallback");


assert.equal((app.match(/createModelGuidanceBox\(/g) || []).length, 0,
  "long compatibility explanations must not be reinserted into every card");

console.log("Unified Store card layout: OK");
