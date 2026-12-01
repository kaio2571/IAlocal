"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets/app.js"), "utf8");
const script = fs.readFileSync(path.join(root, "assets/model-brand-icons.js"), "utf8");
const docs = fs.readFileSync(path.join(root, "assets/model-brands/AI-LOCAL-ICONS-v4.md"), "utf8");
const attribution = fs.readFileSync(path.join(root, "assets/model-brands/ATTRIBUTION.md"), "utf8");
const bfl = fs.readFileSync(path.join(root, "assets/model-brands/black-forest-labs.webp"));

const mapStart = app.indexOf("const MODEL_BRAND_ICONS=");
const mapEnd = app.indexOf("const MODEL_BRAND_MONOGRAMS=", mapStart);
assert.ok(mapStart >= 0 && mapEnd > mapStart, "central brand icon map must exist");
const mapSource = app.slice(mapStart, mapEnd).replace("const MODEL_BRAND_ICONS=", "").trim().replace(/;$/, "");
const iconMap = new Function("return (" + mapSource + ");")();

assert.equal(iconMap.bfl, "../assets/model-brands/black-forest-labs.webp",
  "Black Forest Labs asset must map only to the BFL/FLUX brand key");
assert.equal(iconMap.gemma, "", "Google Gemini must not be misattributed to Gemma");
assert.ok(Object.entries(iconMap).every(([brand, asset]) =>
  !asset || (brand === "bfl" && asset.endsWith("/black-forest-labs.webp"))),
  "every active icon mapping must have an exact brand match");
assert.ok(bfl.length > 0, "the local Black Forest Labs asset must exist");

assert.match(script, /bfl:\s*new URL\("\.\/model-brands\/black-forest-labs\.webp"/);
assert.doesNotMatch(script, /gemma|google-gemini\.webp|https?:\/\//i,
  "the observer must not attach Google Gemini to Gemma or fetch remote logos");
assert.doesNotMatch(app, /google-gemini\.webp/,
  "the main catalog renderer must not reference the mismatched Google Gemini asset");

const mediaStart = app.indexOf("const MEDIA_MODEL_CATALOG={");
const mediaEnd = app.indexOf("\nfunction setupMediaModelCatalog(){", mediaStart);
assert.ok(mediaStart >= 0 && mediaEnd > mediaStart, "media model catalog must exist");
const mediaSource = app.slice(mediaStart, mediaEnd).replace("const MEDIA_MODEL_CATALOG=", "return ");
const mediaCatalog = new Function(mediaSource)();
const fluxCards = mediaCatalog.image.filter(item => item.brand === "bfl");
assert.deepEqual(fluxCards.map(item => item.name), ["FLUX.1 Schnell", "FLUX.1 Dev"],
  "the BFL icon must be used only by the two FLUX cards");

for (const brand of ["OpenAI", "Anthropic", "NVIDIA", "Microsoft Copilot", "Suno",
  "Claude", "Midjourney", "Firefly", "Cursor", "Runway", "MiniMax",
  "ACE-Step", "ElevenLabs", "Docker", "Hugging Face", "AMD Radeon"]) {
  assert.match(docs, new RegExp(brand.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
    "provenance must document why " + brand + " has no matching catalog card");
}
assert.match(docs, /Gemini.*Gemma/);
assert.match(attribution, /não é aplicado ao card Gemma/i);
assert.match(docs, /não criar um card fictício/i);
console.log("Exact brand-to-card icon mapping tests passed.");
