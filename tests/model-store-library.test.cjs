"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");
const library = fs.readFileSync(path.join(root, "pages", "library.html"), "utf8");

assert.match(app, /MODEL_PULL_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/models\/pull"/);
assert.match(app, /function setupModelStore\(/);
assert.match(app, /MODEL_STORE_CATALOG/);
assert.match(app, /MODEL_FIT_LABELS/);
assert.match(app, /MODEL_BRAND_ICONS/);
assert.match(app, /MODEL_FAMILY_BRANDS/);
assert.match(app, /item\.brand\|\|MODEL_FAMILY_BRANDS\[item\.family\]/);
for (const family of ["Qwen", "Gemma", "Llama", "DeepSeek", "Nomic"]) {
  assert.match(app, new RegExp(family + ':"'));
}
assert.match(app, /model-brand-logo/);
assert.doesNotMatch(app, /MODEL_BRAND_LABELS/);
assert.match(h.result.content, /model-brand-0\.18\.0/);
assert.match(app, /fit:"green"/);
assert.match(app, /fit:"yellow"/);
assert.match(app, /fit:"red"/);
assert.match(app, /Roda com folga/);
assert.match(store, /model-fit-guide/);
assert.match(store, /RX 5700 XT 8 GB/);
assert.match(app, /function setupLibrary\(/);
assert.match(app, /indexedDB\.open\(GENERATED_LIBRARY_DB,1\)/);
assert.match(app, /await saveGeneratedFilesToLibrary\(files,activeConversation,assistant\.generatedAt\)/);
assert.match(app, /normalized\.generatedAt=Number\(item\.generatedAt\)/);
assert.match(agent, /def validate_ollama_model_name/);
assert.match(agent, /def ollama_pull_model/);
assert.match(agent, /"\/v1\/models\/pull"/);
for (const id of ["modelStoreList", "modelStoreCustomForm", "modelPullProgress"]) {
  assert.ok(store.includes('id="' + id + '"'), "store page must contain " + id);
}
for (const id of ["generatedLibraryList", "generatedLibrarySearch", "generatedLibraryFilter", "generatedLibraryClear"]) {
  assert.ok(library.includes('id="' + id + '"'), "library page must contain " + id);
}
for (const file of ["index.html", "pages/chat.html", "pages/models.html", "pages/setup.html"]) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  assert.match(html, /data-page-link="store"/, file + " must link to the model store");
  assert.match(html, /data-page-link="library"/, file + " must link to the generated library");
}

console.log("Model store and generated-file library tests passed.");
