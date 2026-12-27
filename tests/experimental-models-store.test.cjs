"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const manager = fs.readFileSync(path.join(root, "agent", "experimental_runtime_manager.py"), "utf8");
const manifest = fs.readFileSync(path.join(root, "agent", "environment-manifest.json"), "utf8");

assert.match(store, /<details id="experimentalModelsAccordion"/);
assert.match(store, /Qwen3-30B-A3B-Instruct-2507/);
assert.match(store, /3,3B ativos por token/);
assert.match(store, /11,8 GB/);
const ornithCardStart = store.indexOf('<article class="experimental-model-card" id="ornithModelCatalogCard">');
assert.notEqual(ornithCardStart, -1, "Ornith must be listed in the experimental model catalog");
const ornithCardEnd = store.indexOf("</article>", ornithCardStart);
assert.notEqual(ornithCardEnd, -1, "Ornith catalog card must be closed");
const ornithCard = store.slice(ornithCardStart, ornithCardEnd);
assert.match(ornithCard, /Ornith-1\.5-9B-Q6_K\.gguf/);
assert.match(ornithCard, /Q6_K · 7,56 GB/);
assert.match(ornithCard, /ornith-ai\/Ornith-1\.5-9B-GGUF/);
assert.match(ornithCard, /ornith-ai\/Ornith-1\.5-9B/);
assert.match(ornithCard, /quantização publicada pela equipe Ornith/i);
assert.match(ornithCard, /licença declarada: MIT/);
assert.match(ornithCard, /mmproj-Ornith-1\.5-9B-BF16\.gguf/);
assert.match(ornithCard, /execução local ainda não integrados/);
assert.doesNotMatch(ornithCard, /<button\b/, "catalog-only entry must not expose unimplemented download or runtime actions");
assert.match(store, /id="experimentalRuntimeInstall"/);
assert.match(store, /id="experimentalModelDownload"/);
assert.match(store, /id="experimentalModelStart"/);
assert.match(store, /id="experimentalModelStop"/);
assert.match(store, /id="experimentalModelOpen"/);
assert.match(store, /id="experimentalModelHardwareNote"/);
assert.match(store, /RX 5700 XT/);
assert.match(store, /Iniciar teste/);
assert.match(store, /Abrir chat experimental/);
assert.doesNotMatch(
  store.slice(store.indexOf('<details id="experimentalModelsAccordion"'), store.indexOf('<details id="universalCatalogAccordion"')),
  /<details id="experimentalModelsAccordion"[^>]*\bopen\b/,
  "experimental panel must start collapsed"
);

assert.match(app, /function setupExperimentalModels\(\)/);
assert.match(app, /setupExperimentalModels\(\);startAutomaticInventoryScan/);
assert.match(app, /speed_bytes_per_second/);
assert.match(app, /MB\/s/);
assert.match(manager, /def _record_download_progress\(/);
assert.match(manager, /time\.monotonic\(\)/);
assert.match(store, /experimentalModels=0\.2\.0/);
assert.match(store, /rustingStrataChat=0\.1\.6/, "the Store must load the shared app.js revision that includes the current Chat runtime selector");
for (const route of ["/status", "/runtime/install", "/qwen3/download", "/cancel", "/start", "/stop"]) {
  assert.ok(app.includes('"'+route+'"'), "front end must use " + route);
}
assert.match(app, /X-IAlocal-Client/);
assert.match(css, /\.experimental-models-grid/);
assert.match(css, /@media\(prefers-reduced-motion:reduce\)/);

for (const route of [
  "/v1/experimental/models/runtime/install",
  "/v1/experimental/models/qwen3/download",
  "/v1/experimental/models/cancel",
  "/v1/experimental/models/start",
  "/v1/experimental/models/stop",
  "/v1/experimental/models/status",
]) assert.ok(agent.includes(route), "Agent route must be registered: " + route);

assert.match(manager, /RUNTIME_VERSION = "1\.8\.5"/);
assert.match(manager, /MODEL_SIZE_BYTES = 11_787_538_848/);
assert.match(manager, /MODEL_SHA256 = "762f4cb8/);
assert.match(manager, /RUNTIME_SHA256 = "e540a200/);
assert.match(manager, /os\.replace\(partial, destination\)/);
assert.match(manager, /experimental_download_in_progress/);
assert.match(manager, /--backend", "vulkan"/);
assert.equal(JSON.parse(manifest).agent_version, (agent.match(/^VERSION = "([^"]+)"/m) || [])[1]);
assert.match(manifest, /"experimental_runtime_manager\.py"/);

console.log("Experimental RustingStrata store integration: OK");
