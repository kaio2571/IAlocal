"use strict";
// IA Engine: contratos da página, regras de estimativa e leitura de arquitetura.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { readModule } = require("./helpers/frontend-source.cjs");

const root = path.resolve(__dirname, "..");
const read = file => fs.readFileSync(path.join(root, file), "utf8");
const page = read("pages/engine.html");
const styles = read("assets/styles/engine.css");
const agent = ["agent/ialocal_agent.py","agent/backend/api/routes/hardware.py"].map(read).join("\n");
const load = file => import(pathToFileURL(path.join(root, "assets/js/engine", file)).href);
const modules = ["api.js","architecture.js","computer-view.js","datasets-view.js","elements.js","engine-page.js","model-view.js","resources.js"]
  .map(file => readModule("js/engine/" + file)).join("\n");

(async () => {
  assert.match(page, /<body data-page="engine">/);
  assert.match(page, /data-page-link="engine"[^>]*aria-current="page"/);
  assert.match(readModule("app.js"), /engine:\(\)=>import\("\.\/js\/pages\/engine\.js"\)/);
  assert.ok(page.includes("../assets/app.js?v=modular-1.0.0"));
  for (const name of ["modelos","dados","computador"]) {
    assert.match(page, new RegExp('id="engineTab-' + name + '"[^>]*role="tab"[^>]*aria-controls="enginePanel-' + name + '"'));
    assert.match(page, new RegExp('id="enginePanel-' + name + '"[^>]*role="tabpanel"[^>]*aria-labelledby="engineTab-' + name + '"'));
  }
  assert.equal((page.match(/role="tab"/g) || []).length, 3, "the Engine must keep three areas");
  const ids = [...page.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
  assert.equal(new Set(ids).size, ids.length, "ids must be unique");
  for (const id of ids.filter(id => /^engineDataset(File|Name|Format|Source|License)$/.test(id))) assert.ok(page.includes('for="' + id + '"'), id + " needs a label");

  assert.doesNotMatch(modules, /innerHTML|insertAdjacentHTML/, "external values must only enter the page as text");
  assert.doesNotMatch(modules, /\/(start|stop|apply|train)\b/, "the Engine must not change runtimes");
  for (const route of ["/v1/telemetry/resources","/v1/chat/models","/v1/engine/model-studio/datasets","/v1/engine/model-studio/datasets/delete"]) {
    assert.ok(modules.includes('"' + route) && agent.includes(route), "route must exist on both sides: " + route);
  }
  assert.match(page, /ainda não treina modelos/, "the page must not suggest training is available");
  assert.doesNotMatch(styles, /#[0-9a-f]{3,8}\b/i, "the Engine must use the shared tokens instead of literal colors");

  const { normalizeResources, estimateFit } = await load("resources.js");
  const GIB = 1024 ** 3;
  const host = normalizeResources({
    cpu: { name: "CPU", usage_percent: 9.4 }, memory: { total_bytes: 16 * GIB, used_bytes: 4 * GIB },
    gpu: [{ name: "iGPU", vram_total_bytes: GIB }, { name: "RX 5700 XT", vram_total_bytes: 8 * GIB, vram_free_bytes: 6 * GIB, gpu_busy_percent: 2 }]
  });
  assert.equal(host.gpu.name, "RX 5700 XT", "the GPU with most memory must be used");
  assert.equal(host.gpu.used, 2 * GIB);
  assert.deepEqual([host.gpu.percent, host.ram.percent, host.cpu.busy], [25, 25, 9]);
  assert.equal(estimateFit(6 * GIB, host).level, "good");
  assert.equal(estimateFit(9 * GIB, host).level, "limited");
  assert.equal(estimateFit(40 * GIB, host).level, "blocked");
  assert.equal(estimateFit(0, host).level, "unknown");
  assert.equal(estimateFit(6 * GIB, null).level, "unknown");
  const empty = normalizeResources({ cpu: null, memory: null, gpu: null });
  assert.equal(empty.gpu, null);
  assert.equal(empty.ram.percent, null, "missing telemetry must not become zero");
  assert.equal(normalizeResources({ gpu: { vram_total_bytes: GIB, gpu_busy_percent: null } }).gpu.busy, null);

  const { describeArchitecture, formatParameters, readProfile } = await load("architecture.js");
  assert.equal(formatParameters(9653104368), "9,7 bilhões");
  assert.equal(formatParameters(450899968), "450,9 milhões");
  assert.equal(formatParameters(null), "");
  const hybrid = describeArchitecture({
    architecture_id: "qwen35", architecture_family: "hybrid_mamba_transformer", confidence: "high",
    dimensions: { block_count: 4, embedding_length: 4096, attention_heads: 16, layer_types: ["linear","linear","linear","full_attention"] },
    traits: { state_space_or_mamba: true }
  }, { quantization: "Q4_K_M" });
  assert.equal(hybrid.known, true);
  assert.deepEqual([hybrid.layers.full, hybrid.layers.linear, hybrid.layers.ordered], [1, 3, true]);
  assert.equal(hybrid.steps.find(step => step.id === "attention").title, "Memória e atenção");
  const dense = describeArchitecture({ architecture_family: "dense_transformer", dimensions: { block_count: 28 }, traits: {} });
  assert.deepEqual([dense.layers.full, dense.layers.linear], [28, 0]);
  assert.equal(dense.steps.find(step => step.id === "feedforward").facts.length, 0, "unknown values must stay out");
  assert.ok(describeArchitecture({ dimensions: { block_count: 2 }, traits: { mixture_of_experts: true } }).steps.some(step => step.title === "Especialistas"));
  assert.equal(describeArchitecture(null, { name: "x" }).known, false);
  assert.equal(readProfile(null, { dimensions: null }, { dimensions: {} }) !== null, true);
  console.log("IA Engine page tests passed.");
})().catch(error => { console.error(error); process.exit(1); });
