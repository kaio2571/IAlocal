"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const app = readAppSource();
const manager = fs.readFileSync(path.join(root, "agent", "media_model_manager.py"), "utf8");
const voice = fs.readFileSync(path.join(root, "agent", "voice_install_manager.py"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");

const catalogStart = app.indexOf("const MEDIA_MODEL_CATALOG={");
const catalogEnd = app.indexOf("\nfunction setupUniversalCatalog(){", catalogStart);
assert.ok(catalogStart >= 0 && catalogEnd > catalogStart, "media model catalog must exist");
const catalog = app.slice(catalogStart, catalogEnd);
const ttsStart = catalog.indexOf("tts:[");
const ttsEnd = catalog.indexOf("image:[", ttsStart);
assert.ok(ttsStart >= 0 && ttsEnd > ttsStart, "TTS catalog must be a distinct category");
const tts = catalog.slice(ttsStart, catalog.lastIndexOf("]", ttsEnd));

const expected = [
  ["Piper TTS · Cadu pt-BR", "piper-cadu-medium", "piper"],
  ["Piper TTS · Edresson pt-BR", "piper-edresson-low", "piper"],
  ["Piper TTS · Faber pt-BR", "piper-faber-medium", "piper"],
  ["Kokoro TTS · pf_dora", "kokoro-82m", "kokoro.cpp"],
  ["Kokoro TTS · pm_alex", "kokoro-82m-pm-alex", "kokoro.cpp"],
  ["Kokoro TTS · pm_santa", "kokoro-82m-pm-santa", "kokoro.cpp"],
];

const rows = tts.split(/\r?\n/).filter(line => line.trim().startsWith("{name:"));
assert.equal(rows.length, expected.length + 1, "the visible TTS catalog must include six managed voices and Qwen3-TTS");
assert.equal(rows.length, 7);
const qwenRow = rows.find(line => line.includes('name:"Qwen3-TTS 0.6B Base"'));
assert.ok(qwenRow, "Qwen3-TTS 0.6B Base must appear in the TTS catalog");
assert.ok(qwenRow.includes('brand:"qwen-tts"'));
assert.ok(qwenRow.includes('downloadId:"qwen3-tts-0-6b"'), "Qwen3-TTS must use the Agent-managed download action");
assert.ok(qwenRow.includes('downloadSizeLabel:"≈2,34 GiB · modelo + tokenizer de fala"'));
assert.ok(!qwenRow.includes("downloadDisabledReason:"), "Qwen3-TTS must not render a disabled download");
assert.ok(manager.includes('"qwen3-tts-0-6b": {'), "Qwen3-TTS must have a fixed Agent download manifest");
assert.ok(manager.includes('"download_only": True'), "Qwen3-TTS download permission must not imply runtime permission");
for (const artifact of [
  "model.safetensors", "speech_tokenizer/model.safetensors",
  "speech_tokenizer/config.json", "tokenizer_config.json", "vocab.json",
]) assert.ok(manager.includes('"' + artifact + '"'), "Qwen3-TTS manifest must include " + artifact);
assert.ok(qwenRow.includes('license:"Apache-2.0"'));
assert.ok(qwenRow.includes('parameters:"600 milhões"'));
assert.ok(qwenRow.includes('architecture:"Qwen3-TTS · 12 Hz"'));
assert.ok(qwenRow.includes("ramGb:8"), "the catalog must publish the tested RAM estimate");
assert.ok(!voice.slice(voice.indexOf("SUPPORTED_ADAPTERS = {"), voice.indexOf("\n}", voice.indexOf("SUPPORTED_ADAPTERS = {"))).includes('"qwen3-tts-0-6b"'),
  "Qwen3-TTS must not be allowlisted for automatic runtime preparation");
assert.doesNotMatch(voice.slice(voice.indexOf("SUPPORTED_ADAPTERS = {"), voice.indexOf("\n}", voice.indexOf("SUPPORTED_ADAPTERS = {"))), /qwen3-tts/, "Qwen3-TTS must not be added to the validated runtime adapter allowlist yet");
for (const row of rows) {
  assert.ok(row.includes("downloadId:"), "every displayed TTS model must expose its supported download action");
}

const adapterStart = voice.indexOf("SUPPORTED_ADAPTERS = {");
const adapterEnd = voice.indexOf("\n}", adapterStart);
assert.ok(adapterStart >= 0 && adapterEnd > adapterStart, "validated voice runtime adapter allowlist must exist");
const adapters = voice.slice(adapterStart, adapterEnd);

for (const [name, id, adapter] of expected) {
  const row = rows.find(line => line.includes('name:"' + name + '"'));
  assert.ok(row, "visible TTS model exists: " + name);
  assert.ok(row.includes('downloadId:"' + id + '"'), name + " must use the managed download button");
  assert.ok(row.includes("downloadSizeLabel:"), name + " must disclose its selected package size");
  assert.ok(manager.includes('"' + id + '": {'), name + " must have a backend allowlisted manifest");
  assert.ok(adapters.includes('"' + id + '": "' + adapter + '"'),
    name + " must have a validated runtime preparation adapter");
}

for (const removed of [
  "eSpeak NG", "XTTS-v2", "F5-TTS", "GPT-SoVITS",
  "CosyVoice 3", "Fish Speech S2 Pro",
]) {
  assert.ok(!tts.includes('name:"' + removed + '"'), removed + " must no longer appear as a disabled TTS option");
}

assert.match(app, /if\(item\.downloadId\)/, "validated TTS models must keep the shared managed download action");
assert.ok(app.includes('const downloadUrl="http://127.0.0.1:47653/v1/models/media/download"'));
assert.match(app, /function mediaDownloadProgressModel\(data=\{\}\)/,
  "downloads and voice preparation must keep the shared lifecycle progress model");
assert.match(app, /const stage=number\(data\.stage_progress\)/,
  "voice preparation progress must use the current stage percentage");
assert.match(store, /7 modelos de voz: 6 com preparação automática e 1 \(Qwen3-TTS\) com download gerenciado dos pesos, sem runtime\/ativação/,
  "the store heading must distinguish runtime-ready voices from the Qwen download-only model");
assert.match(store, /7 opções/, "the visible TTS count must match the catalog");
const visionStart = catalog.indexOf("vision:[");
assert.ok(visionStart >= 0, "Qwen3-VL vision models must have a dedicated catalog category");
const visionEnd = catalog.indexOf("\n};", visionStart);
assert.ok(visionEnd > visionStart, "the vision catalog must be closed independently");
const vision = catalog.slice(visionStart, visionEnd);
for (const [id, quant, size] of [
  ["qwen3-vl-4b-q4-k-m", "Q4_K_M", "2,50 GB"],
  ["qwen3-vl-4b-q5-k-m", "Q5_K_M", "2,89 GB"],
  ["qwen3-vl-4b-q8-0", "Q8_0", "4,28 GB"],
  ["qwen3-vl-4b-bf16", "BF16", "8,05 GB"],
]) {
  assert.ok(vision.includes('downloadId:"' + id + '"'), "vision store variant exists: " + id);
  assert.ok(vision.includes(quant) && vision.includes(size), id + " must disclose its quantization and weight size");
  assert.ok(manager.includes('"' + id + '": {'), id + " must have an allowlisted Agent manifest");
}
assert.match(vision, /mmproj-BF16\.gguf/, "all vision packages must include the BF16 visual projector");
assert.match(store, /id="visionModelList"/, "the Store must render a dedicated multimodal catalog section");
assert.match(store, /app\.js\?v=modular-1\.0\.0/, "the Store must bust cache for the shared vision catalog bundle");

console.log("Media model download readiness: OK");
