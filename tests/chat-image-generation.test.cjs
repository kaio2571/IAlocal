"use strict";

const assert = require("node:assert/strict");
const image = require("../assets/chat-image-generation.js");

for (const prompt of [
  "crie a imagem de um gato",
  "gere uma ilustração de uma cidade futurista",
  "faça uma foto de uma montanha",
  "desenhe um wallpaper minimalista",
  "generate an image of a cat",
  "renderize uma arte abstrata"
]) assert.equal(image.isGenerationRequest(prompt), true, prompt);

for (const prompt of [
  "Você consegue gerar imagens?",
  "Como gerar uma imagem no AI Local?",
  "Quais modelos servem para geração de imagem?",
  "Explique como funciona o Stable Diffusion.",
  "A imagem ficou muito boa.",
  "quero conversar sobre geração de imagens"
]) assert.equal(image.isGenerationRequest(prompt), false, prompt);

const available = image.buildAvailableModels(
  ["sd15.safetensors", "nested/model.safetensors", "../unsafe.safetensors", "readme.txt"],
  [
    { model_id: "sdxl-base", name: "SDXL Base", format: "diffusers", supported: true, activated: true },
    { model_id: "not-ready", name: "Not Ready", format: "diffusers", supported: true, activated: false },
    { model_id: "../escape", name: "Unsafe", format: "diffusers", supported: true, activated: true },
    { model_id: "unsupported", name: "Unsupported", format: "other", supported: false, activated: true }
  ]
);
assert.deepEqual(available.map(item => item.value), [
  "checkpoint|sd15.safetensors",
  "checkpoint|nested/model.safetensors",
  "diffusers|sdxl-base"
]);
assert.equal(image.resolveModelSelection("auto", available).value, "checkpoint|sd15.safetensors");
assert.equal(image.resolveModelSelection("diffusers|sdxl-base", available).model_type, "diffusers");
assert.equal(image.resolveModelSelection("checkpoint|missing.safetensors", available), null);
assert.equal(image.resolveModelSelection("auto", []), null);

assert.deepEqual(
  image.normalizeImageReference({ filename: "IAlocal_00001_.png", subfolder: "", type: "output" }),
  { filename: "IAlocal_00001_.png", subfolder: "", type: "output" }
);
assert.equal(image.normalizeImageReference({ filename: "../secret.png", type: "output" }), null);
assert.equal(image.normalizeImageReference({ filename: "image.png", subfolder: "../private", type: "output" }), null);
assert.equal(image.normalizeImageReference({ filename: "image.svg", type: "input" }), null);
assert.equal(image.isSupportedImageMime("image/png"), true);
assert.equal(image.isSupportedImageMime("image/svg+xml"), false);

console.log("Chat image generation tests passed.");
