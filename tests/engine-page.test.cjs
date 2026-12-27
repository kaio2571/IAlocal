"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const page = fs.readFileSync(path.join(root, "pages/engine.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets/app.js"), "utf8");
const runtime = fs.readFileSync(path.join(root, "assets/engine.js"), "utf8");
const styles = fs.readFileSync(path.join(root, "assets/engine.css"), "utf8");

assert.match(page, /data-page="engine"/);
assert.match(page, /data-engine-tab="overview"/);
for (const tab of ["models", "runtimes", "resources", "context", "orchestration", "studio", "metrics"]) {
  assert.ok(page.includes('data-engine-tab="' + tab + '"'), "missing Engine tab: " + tab);
  assert.ok(page.includes('data-engine-panel="' + tab + '"'), "missing Engine panel: " + tab);
}
assert.match(page, /assets\/engine\.js/);
assert.match(app, /engine:\s*"cpu"/);
assert.match(app, /engine:\["IA Engine"/);
assert.match(app, /function setupEngineNavigation/);
assert.match(app, /if\(page==="engine"\)return/);
for (const endpoint of ["/health", "/v1/telemetry/resources", "/v1/hardware", "/v1/chat/models", "/v1/models/gguf/runtime", "/v1/experimental/models/status", "/v1/catalog/status"]) {
  assert.ok(runtime.includes(endpoint), "missing read-only endpoint: " + endpoint);
}
assert.match(runtime, /method:"GET"/);
assert.match(runtime, /value===null\|\|value===undefined/);
assert.doesNotMatch(runtime, /method:"POST"|method:"DELETE"|\/start|\/stop|\/apply/);
assert.match(runtime, /targetAddressSpace:"loopback"/);
assert.match(page, /Nenhum modelo será criado ou alterado/);
assert.match(page, /não inicia, interrompe ou troca runtimes/i);
assert.match(styles, /@media\(max-width:760px\)/);
assert.match(styles, /\.engine-tabs/);
console.log("IA Engine page contracts: PASS");
