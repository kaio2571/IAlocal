"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const manager = fs.readFileSync(path.join(root, "agent", "media_model_manager.py"), "utf8");
const voice = fs.readFileSync(path.join(root, "agent", "voice_install_manager.py"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");

const catalogStart = app.indexOf("const MEDIA_MODEL_CATALOG={");
const catalogEnd = app.indexOf("\\nfunction setupUniversalCatalog(){", catalogStart);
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
assert.equal(rows.length, expected.length, "the visible TTS catalog must contain only six managed voice packages");
assert.equal(rows.length, 6);
assert.doesNotMatch(tts, /downloadDisabledReason|Download não habilitado/,
  "the visible TTS catalog must not contain disabled download cards");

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
  "Qwen3-TTS 0.6B", "CosyVoice 3", "Fish Speech S2 Pro",
]) {
  assert.ok(!tts.includes('name:"' + removed + '"'), removed + " must no longer appear as a disabled TTS option");
}

assert.match(app, /if\(item\.downloadId\)/, "validated TTS models must keep the shared managed download action");
assert.ok(app.includes('const downloadUrl="http://127.0.0.1:47653/v1/models/media/download"'));
assert.match(app, /function mediaDownloadProgressModel\(data=\{\}\)/,
  "downloads and voice preparation must keep the shared lifecycle progress model");
assert.match(app, /const stage=number\(data\.stage_progress\)/,
  "voice preparation progress must use the current stage percentage");
assert.match(store, /6 modelos de voz com download gerenciado/,
  "the store heading must describe the six directly downloadable and preparable voice packages");
assert.match(store, /6 opções/, "the visible TTS count must match the managed catalog");

console.log("Media model download readiness: OK");
