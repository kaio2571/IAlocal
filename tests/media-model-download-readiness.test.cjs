"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const app = fs.readFileSync(path.join(__dirname, "..", "assets", "app.js"), "utf8");
const unsupported = [
  ["XTTS-v2", "xtts-v2"],
  ["F5-TTS", "f5-tts"],
  ["GPT-SoVITS", "gpt-sovits-pretrained"],
  ["Qwen3-TTS 0.6B", "qwen3-tts-0-6b"],
  ["CosyVoice 3", "cosyvoice3-0-5b"],
  ["Fish Speech S2 Pro", "fish-speech-s2-pro"],
];

for (const [name, id] of unsupported) {
  const line = app.split("\n").find(candidate => candidate.includes('name:"' + name + '"'));
  assert.ok(line, "catalog entry exists: " + name);
  assert.ok(!line.includes('downloadId:"' + id + '"'), name + " must not offer an unvalidated runtime download");
  assert.ok(line.includes("downloadDisabledReason:"), name + " must explain why installation is unavailable");
}

assert.ok(app.includes("if(item.downloadId)"), "validated models keep the normal download action");
assert.ok(app.includes('unavailable.textContent="Download não habilitado"'),
  "every unsupported media card must still render a visible disabled download button");
assert.ok(app.includes('sourceLink.textContent="Ver fonte oficial"'),
  "unsupported packages must keep an actionable link to their official source");
assert.ok(app.includes('sourceUrl.protocol==="https:"'),
  "official source links must be HTTPS-only");
assert.ok(app.includes('button.textContent="Download não habilitado"'),
  "the model detail page must show the same explicit disabled action");
assert.ok(app.includes("if(!item.downloadId)"),
  "model details must not call the managed downloader without a validated package ID");
assert.ok(app.includes("item.downloadDisabledReason"), "unsupported models display an explicit unavailable reason");
assert.ok(app.includes("function mediaDownloadProgressModel(data={})"), "download and preparation progress must use the lifecycle progress model");
assert.ok(app.includes("const stage=number(data.stage_progress)"), "preparation progress must use the stage-specific percentage");
console.log("Media model download readiness: OK");
