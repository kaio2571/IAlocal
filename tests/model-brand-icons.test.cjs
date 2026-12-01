"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets/app.js"), "utf8");
const script = fs.readFileSync(path.join(root, "assets/model-brand-icons.js"), "utf8");
const docs = fs.readFileSync(path.join(root, "assets/model-brands/AI-LOCAL-ICONS-v4.md"), "utf8");
const attribution = fs.readFileSync(path.join(root, "assets/model-brands/ATTRIBUTION.md"), "utf8");
const storePage = fs.readFileSync(path.join(root, "pages/store.html"), "utf8");
const modelPage = fs.readFileSync(path.join(root, "pages/model.html"), "utf8");
for (const page of [storePage, modelPage]) {
  assert.ok(page.includes("app.js?v=provider-icons-2026-12-01"),
    "model card pages must bypass the cached pre-provider-icon app.js");
  assert.ok(page.includes("model-brand-icons.js?v=provider-icons-2026-12-01"),
    "model card pages must bypass the cached pre-provider-icon brand decorator");
}


const mapStart = app.indexOf("const MODEL_BRAND_ICONS=");
const mapEnd = app.indexOf("const MODEL_PROVIDER_ICON_FILES=", mapStart);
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

const providerMapStart = app.indexOf("const MODEL_PROVIDER_ICON_FILES=");
const providerMapEnd = app.indexOf("const MODEL_PROVIDER_ICON_MONOCHROME=", providerMapStart);
assert.ok(providerMapStart >= 0 && providerMapEnd > providerMapStart,
  "canonical provider icon map must exist");
const providerMapSource = app.slice(providerMapStart, providerMapEnd)
  .replace("const MODEL_PROVIDER_ICON_FILES=", "").trim().replace(/;$/, "");
const providerMap = new Function("return (" + providerMapSource + ");")();
for (const [brand, file] of Object.entries({
  openai: "openai.svg",
  anthropic: "anthropic.svg",
  google: "google-color.svg",
  microsoft: "microsoft-color.svg",
  mistral: "mistral-color.svg",
  nvidia: "nvidia-color.svg",
  ibm: "ibm.svg",
  tii: "tii-color.svg",
  baai: "baai.svg",
  internlm: "internlm-color.svg",
  cohere: "cohere-color.svg",
  apple: "apple.svg",
  qwen: "qwen-color.svg",
  gemma: "gemma-color.svg",
  llama: "meta-color.svg",
  deepseek: "deepseek-color.svg",
  coqui: "coqui-color.svg",
  fishaudio: "fishaudio.svg",
  stability: "stability-color.svg",
  luma: "luma-color.svg",
  azureai: "azureai-color.svg",
  bfl: "bfl.svg",
  ollama: "ollama.svg",
  lmstudio: "lmstudio.svg",
  huggingface: "huggingface-color.svg",
  perplexity: "perplexity-color.svg"
})) {
  assert.equal(providerMap[brand], file, brand + " must resolve to its exact canonical provider SVG");
}
for (const file of new Set(Object.values(providerMap))) {
  assert.ok(fs.statSync(path.join(root, "assets/provider-icons/icons", file)).size > 0,
    file + " canonical provider asset must exist and be non-empty");
}
assert.ok(app.includes("MODEL_PROVIDER_ICON_MONOCHROME.has(key)"));
assert.ok(script.includes("monochromeProviders.has(brand)"));

assert.ok(app.includes("function modelProviderIconUrl(file)"), "the app must resolve provider assets relative to app.js");
assert.ok(app.includes("sources.push(modelProviderIconUrl(providerFile))"), "canonical provider SVGs must be preferred");
assert.ok(app.includes("sources.push(fallbackSource)"), "the existing local brand art must remain a fallback");
assert.ok(app.includes("appendModelBrandFallback(mark,key)"), "missing icons must degrade to a safe monogram");

for (const [brand, file] of Object.entries({
  openai: "openai.svg",
  anthropic: "anthropic.svg",
  qwen: "qwen-color.svg",
  gemma: "gemma-color.svg",
  llama: "meta-color.svg",
  deepseek: "deepseek-color.svg",
  coqui: "coqui-color.svg",
  fishaudio: "fishaudio.svg",
  stability: "stability-color.svg",
  luma: "luma-color.svg",
  azureai: "azureai-color.svg",
  bfl: "bfl.svg",
  ollama: "ollama.svg",
  lmstudio: "lmstudio.svg",
  huggingface: "huggingface-color.svg",
  perplexity: "perplexity-color.svg"
})) {
  assert.ok(script.includes(brand + ': "' + file + '"'),
    brand + " must use the matching provider icon in the shared card decorator");
}
assert.ok(script.includes('const providerRoot = new URL("./provider-icons/icons/", scriptUrl)'));
assert.ok(script.includes('const legacyRoot = new URL("./model-brands/", scriptUrl)'));
assert.ok(script.includes("if (sourceIndex < candidates.length)"), "provider SVG failures must fall back safely");
assert.ok(!script.includes("raw.githubusercontent.com"), "provider marks must not depend on remote GitHub assets");
assert.ok(!script.includes("cdn-avatars.huggingface.co"), "provider marks must not depend on remote avatar assets");
assert.match(docs, /Qwen3-TTS/);
assert.match(docs, /DeepSeek/);
assert.match(attribution, /Qwen TTS/);
assert.match(attribution, /Stability AI/);
assert.match(attribution, /PixArt/);
assert.match(attribution, /playground.webp/);
assert.match(docs, /não associar por semelhança/i);
console.log("Exact brand-to-card icon mapping tests passed.");
