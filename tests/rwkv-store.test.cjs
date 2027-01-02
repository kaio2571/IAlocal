"use strict";
// Catálogo RWKV: todo identificador precisa ser aceito pelo Agent e apontar para um arquivo publicado.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { readModule } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
(async () => {
  const data = await import(pathToFileURL(path.join(root, "assets/js/store/rwkv-data.js")).href);
  const { RWKV_RELEASES: releases, RWKV_GENERATIONS: generations, RWKV_SIZES: sizes, rwkvRequirements } = data;
  const files = releases.flatMap(release => release.files);

  assert.equal(releases.length, 71, "every published RWKV-7 GGUF repository must be listed");
  assert.equal(files.length, 354, "every release has five files, except G1a2 1.5B, published without FP16");
  assert.equal(new Set(files.map(file => file.model)).size, files.length, "model identifiers must be unique");
  assert.deepEqual(generations, ["G1o","G1n","G1m","G1l","G1k","G1j","G1i","G1h","G1g","G1f","G1e","G1d","G1c","G1b","G1a4","G1a3","G1a2","G1a","G0b","G0a4","G0a3","G0a2"]);
  assert.deepEqual(sizes, ["0.1B","0.4B","1.5B","2.9B","7.2B","13.3B"]);

  const accepted = /^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}(?::[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$/;
  for (const file of files) {
    assert.match(file.model, accepted, "the Agent must accept " + file.model);
    assert.ok(file.model.length <= 192 && !file.model.includes(".."), file.model);
    assert.ok(file.sizeGib > 0, file.model + " must disclose its size");
  }
  const find = (generation, size, quantization) => releases.find(item => item.generation === generation && item.size === size)
    ?.files.find(item => item.quantization === quantization)?.model;
  assert.equal(find("G1o","2.9B","Q4_K_M"), "hf.co/shoumenchougou/RWKV7-G1o-2.9B-GGUF:Q4_K_M");
  assert.equal(find("G1o","2.9B","FP16"), "hf.co/shoumenchougou/RWKV7-G1o-2.9B-GGUF:rwkv7-g1o-2.9b-20261231-ctx65536-FP16.gguf");
  assert.equal(find("G1e","13.3B","Q4_K_M"), "hf.co/shoumenchougou/RWKV7-G1e-13.3b-GGUF:rwkv7-g1e-13.3b-Q4_K_M-better_quantization-20260319.gguf");
  assert.equal(find("G1e","7.2B","Q6_K"), "hf.co/shoumenchougou/RWKV7-G1e-7.2B-GGUF:Q6_K");
  assert.equal(find("G1a2","1.5B","FP16"), undefined);
  for (const release of releases) {
    assert.ok(release.files.some(file => file.quantization === release.recommended), release.repository);
    for (const file of release.files) {
      const need = rwkvRequirements(release, file);
      assert.ok(need.vramGb > file.sizeGib && need.ramGb > file.sizeGib, "memory needs must exceed the file size");
    }
  }

  const store = fs.readFileSync(path.join(root, "pages/store.html"), "utf8");
  for (const id of ["rwkvCatalog","rwkvGeneration","rwkvSize","rwkvCatalogList","rwkvCatalogCount"]) assert.ok(store.includes('id="' + id + '"'), id);
  assert.match(readModule("js/pages/store.js"), /setupRwkvCatalog\(setupModelStore\(\)\)/, "RWKV downloads must share the Ollama queue");
  assert.doesNotMatch(readModule("js/store/rwkv-catalog.js"), /innerHTML|fetch\(/, "the section must not build HTML strings or open its own downloads");
  console.log("RWKV store tests passed.");
})().catch(error => { console.error(error); process.exit(1); });
