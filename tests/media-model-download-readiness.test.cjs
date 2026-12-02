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
assert.ok(app.includes("item.downloadDisabledReason"), "unsupported models display an explicit unavailable reason");
assert.ok(app.includes("rawStagePercent===null||rawStagePercent===undefined?NaN:Number(rawStagePercent)"), "indeterminate preparation stages must not be rendered as 0%");
console.log("Media model download readiness: OK");
