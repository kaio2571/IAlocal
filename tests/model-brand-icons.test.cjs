"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets/app.js"), "utf8");
const script = fs.readFileSync(path.join(root, "assets/model-brand-icons.js"), "utf8");
const docs = fs.readFileSync(path.join(root, "assets/model-brands/AI-LOCAL-ICONS-v4.md"), "utf8");
const attribution = fs.readFileSync(path.join(root, "assets/model-brands/ATTRIBUTION.md"), "utf8");

const mapStart = app.indexOf("const MODEL_BRAND_ICONS=");
const mapEnd = app.indexOf("const MODEL_BRAND_MONOGRAMS=", mapStart);
assert.ok(mapStart >= 0 && mapEnd > mapStart, "central brand icon map must exist");
const mapSource = app.slice(mapStart, mapEnd).replace("const MODEL_BRAND_ICONS=", "").trim().replace(/;$/, "");
const iconMap = new Function("return (" + mapSource + ");")();

for (const [brand, file] of Object.entries({
  qwen: "qwen.webp",
  llama: "meta.svg",
  "qwen-tts": "qwen-tts.webp",
  deepseek: "deepseek.webp",
  bfl: "black-forest-labs.webp",
  stability: "stability.webp",
  pixart: "pixart.webp",
  playground: "playground.webp",
  gemma: "gemma.webp",
  piper: "piper-tts.png",
  kokoro: "kokoro.webp",
  f5: "f5-tts.webp",
  luma: "luma.webp",
  azureai: "azureai.webp"
})) {
  assert.equal(iconMap[brand], "../assets/model-brands/" + file,
    brand + " must map to its own supplied brand asset");
  assert.ok(fs.statSync(path.join(root, "assets/model-brands", file)).size > 0,
    brand + " asset must exist and be non-empty");
}
assert.equal(iconMap.gemma, "../assets/model-brands/gemma.webp", "Gemma must use the user-supplied Gemma mark");
assert.equal(iconMap.llama, "../assets/model-brands/meta.svg", "Llama cards must use the Meta mark");

const mediaStart = app.indexOf("const MEDIA_MODEL_CATALOG={");
const mediaEnd = app.indexOf("\nfunction setupMediaModelCatalog(){", mediaStart);
assert.ok(mediaStart >= 0 && mediaEnd > mediaStart, "media model catalog must exist");
const mediaSource = app.slice(mediaStart, mediaEnd).replace("const MEDIA_MODEL_CATALOG=", "return ");
const mediaCatalog = new Function(mediaSource)();
const qwenTts = mediaCatalog.tts.find(item => item.name === "Qwen3-TTS 0.6B");
assert.equal(qwenTts?.brand, "qwen-tts", "Qwen3-TTS must use its distinct Qwen TTS mark");
assert.deepEqual(mediaCatalog.image.filter(item => item.brand === "bfl").map(item => item.name),
  ["FLUX.1 Schnell", "FLUX.1 Dev"], "BFL mark must remain exclusive to FLUX cards");

assert.ok(script.includes('qwen: new URL("./model-brands/qwen.webp"'));
assert.ok(script.includes('"qwen-tts": new URL("./model-brands/qwen-tts.webp"'));
assert.ok(script.includes('gemma: new URL("./model-brands/gemma.webp"'));
assert.ok(script.includes('llama: new URL("./model-brands/meta.svg"'));
assert.ok(script.includes('piper: new URL("./model-brands/piper-tts.png"'));
assert.ok(script.includes('kokoro: new URL("./model-brands/kokoro.webp"'));
assert.ok(script.includes('f5: new URL("./model-brands/f5-tts.webp"'));
assert.ok(script.includes('deepseek: new URL("./model-brands/deepseek.webp"'));
assert.ok(script.includes('bfl: new URL("./model-brands/black-forest-labs.webp"'));
assert.ok(script.includes('stability: new URL("./model-brands/stability.webp"'));
assert.ok(script.includes('pixart: new URL("./model-brands/pixart.webp"'));
assert.ok(script.includes('playground: new URL("./model-brands/playground.webp"'));
assert.ok(script.includes('luma: new URL("./model-brands/luma.webp"'));
assert.ok(script.includes('azureai: new URL("./model-brands/azureai.webp"'));
assert.match(docs, /Qwen3-TTS/);
assert.match(docs, /DeepSeek/);
assert.match(attribution, /Qwen TTS/);
assert.match(attribution, /Stability AI/);
assert.match(attribution, /PixArt/);
assert.match(attribution, /playground.webp/);
assert.match(docs, /não associar por semelhança/i);
console.log("Exact brand-to-card icon mapping tests passed.");
