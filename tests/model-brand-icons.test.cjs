"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.resolve(__dirname, "..");
const app = readAppSource();
const script = fs.readFileSync(path.join(root, "assets/model-brand-icons.js"), "utf8");
const providerRoot = path.join(root, "assets/provider-icons");
const providerManifest = JSON.parse(fs.readFileSync(path.join(providerRoot, "manifest.json"), "utf8"));
const providerReadme = fs.readFileSync(path.join(providerRoot, "README.md"), "utf8");
const curatedDocs = fs.readFileSync(path.join(root, "assets/model-brands/AI-LOCAL-ICONS-v4.md"), "utf8");
const attribution = fs.readFileSync(path.join(root, "assets/model-brands/ATTRIBUTION.md"), "utf8");

const mapStart = app.indexOf("const MODEL_BRAND_ICONS=");
const mapEnd = app.indexOf("const MODEL_BRAND_MONOGRAMS=", mapStart);
assert.ok(mapStart >= 0 && mapEnd > mapStart, "central brand icon map must exist");
const mapSource = app.slice(mapStart, mapEnd).replace("const MODEL_BRAND_ICONS=", "").trim().replace(/;$/, "");
const iconMap = new Function("return (" + mapSource + ");")();

const monogramStart = app.indexOf("const MODEL_BRAND_MONOGRAMS=");
const monogramEnd = app.indexOf("const MODEL_FAMILY_BRANDS=", monogramStart);
assert.ok(monogramStart >= 0 && monogramEnd > monogramStart, "central brand monogram map must exist");
const monogramSource = app.slice(monogramStart, monogramEnd).replace("const MODEL_BRAND_MONOGRAMS=", "").trim().replace(/;$/, "");
const monogramMap = new Function("return (" + monogramSource + ");")();

for (const brand of ["lmstudio", "perplexity"]) {
  assert.equal(Object.prototype.hasOwnProperty.call(iconMap, brand), false,
    brand + " must not reference a provider SVG removed from the local asset set");
  assert.ok(monogramMap[brand], brand + " must retain a text fallback");
}

for (const [brand, assetPath] of Object.entries(iconMap)) {
  if (!assetPath) continue;
  assert.ok(assetPath.startsWith("../assets/"), brand + " asset must remain repository-local");
  const localPath = path.join(root, assetPath.replace(/^\.\.\//, ""));
  assert.ok(fs.existsSync(localPath), brand + " must not point to a missing local asset: " + assetPath);
}

assert.equal(providerManifest.source_collection_file_count, 1001,
  "the local selection must identify the complete 1,001-icon Roadmap source collection");
assert.equal(providerManifest.imported_asset_count, 27);
assert.equal(providerManifest.imported_assets.length, 27);
assert.equal(providerManifest.source_repository, "https://github.com/kaio2571/IARoadMap-for-Projects");
assert.equal(providerManifest.source_collection_commit, "85264f158a48649f4074a72a726bef119d886e3b");
assert.equal(providerManifest.licensing.status, "third_party_brand_assets");

const providerIcons = {
  rwkv: "rwkv-color.svg",
  qwen: "qwen-color.svg",
  gemma: "gemma-color.svg",
  google: "google-color.svg",
  llama: "meta-color.svg",
  deepseek: "deepseek-color.svg",
  coqui: "coqui-color.svg",
  fishaudio: "fishaudio.svg",
  stability: "stability-color.svg",
  luma: "luma-color.svg",
  azureai: "azureai-color.svg",
  bfl: "bfl.svg",
  microsoft: "microsoft-color.svg",
  mistral: "mistral-color.svg",
  nvidia: "nvidia-color.svg",
  ibm: "ibm.svg",
  tii: "tii-color.svg",
  baai: "baai.svg",
  allenai: "ai2.svg",
  internlm: "internlm-color.svg",
  cohere: "cohere-color.svg",
  apple: "apple.svg",
  openai: "openai.svg",
  anthropic: "anthropic.svg",
  ollama: "ollama.svg",
  huggingface: "huggingface-color.svg",
  llamaindex: "llamaindex-color.svg",
  ai2: "ai2.svg"
};

for (const [brand, file] of Object.entries(providerIcons)) {
  assert.equal(iconMap[brand], "../assets/provider-icons/icons/" + file,
    brand + " must map to the exact Roadmap provider mark");
  const localPath = path.join(providerRoot, "icons", file);
  assert.ok(fs.statSync(localPath).size > 0, brand + " SVG must exist locally");
  const svg = fs.readFileSync(localPath, "utf8");
  assert.match(svg, /^<svg\b/, brand + " must remain a raw SVG asset");
  assert.match(svg, /<title>/, brand + " SVG must retain its original identity title");
  assert.ok(providerManifest.imported_assets.some(asset =>
    asset.file === file && asset.brand_keys.includes(brand)),
    brand + " must be recorded in the local provenance manifest");
  assert.ok(script.includes('new URL("./provider-icons/icons/' + file + '", scriptUrl).href'),
    brand + " must resolve from the local brand decorator");
}

for (const [brand, file] of Object.entries({
  "qwen-tts": "qwen-tts.webp",
  piper: "piper-tts.png",
  kokoro: "kokoro.webp",
  f5: "f5-tts.webp",
  pixart: "pixart.webp",
  playground: "playground.webp"
})) {
  assert.equal(iconMap[brand], "../assets/model-brands/" + file,
    brand + " must retain its exact curated IAlocal mark because the Roadmap collection has no exact match");
  assert.ok(fs.statSync(path.join(root, "assets/model-brands", file)).size > 0);
}

assert.equal(iconMap.llama, "../assets/provider-icons/icons/meta-color.svg",
  "the Meta mark is used only for Llama, never as a generic provider substitute");
assert.equal(iconMap.allenai, "../assets/provider-icons/icons/ai2.svg",
  "AllenAI cards use the AI2 identity mark");
assert.equal(iconMap.nomic, "");
assert.equal(iconMap.salesforce, "");
assert.equal(iconMap["01ai"], "",
  "providers without an exact collection asset must keep a monogram fallback");

const mediaStart = app.indexOf("const MEDIA_MODEL_CATALOG={");
const mediaEnd = app.indexOf("\nfunction setupMediaModelCatalog(){", mediaStart);
assert.ok(mediaStart >= 0 && mediaEnd > mediaStart, "media model catalog must exist");
const mediaSource = app.slice(mediaStart, mediaEnd).replace("const MEDIA_MODEL_CATALOG=", "return ");
const mediaCatalog = new Function(mediaSource)();
assert.deepEqual(mediaCatalog.tts.map(item => item.brand),
  ["piper", "piper", "piper", "kokoro", "kokoro", "kokoro", "qwen-tts"],
  "the visible TTS catalog must use the curated Piper, Kokoro and Qwen TTS marks");
assert.ok(mediaCatalog.tts.every(item => Boolean(item.downloadId)),
  "every displayed TTS card must point to an Agent-managed download package");
const qwenTtsEntry = mediaCatalog.tts.find(item => item.name === "Qwen3-TTS 0.6B Base");
assert.ok(qwenTtsEntry && qwenTtsEntry.downloadId === "qwen3-tts-0-6b" && !qwenTtsEntry.downloadDisabledReason,
  "Qwen3-TTS must expose its real Agent-managed download action");
assert.deepEqual(mediaCatalog.image.filter(item => item.brand === "bfl").map(item => item.name),
  ["FLUX.1 Schnell", "FLUX.1 Dev"], "BFL mark must remain exclusive to FLUX cards");

assert.ok(!script.includes("https://"), "card logo resolution must not depend on external image hosts");
assert.match(providerReadme, /1,001 SVG/);
assert.match(providerReadme, /respective owners retain those rights/);
assert.match(providerReadme, /No icon is selected merely because/);
assert.match(curatedDocs, /Qwen3-TTS/);
assert.match(attribution, /Qwen TTS/);
console.log("Roadmap provider SVG mappings and local provenance tests passed.");
