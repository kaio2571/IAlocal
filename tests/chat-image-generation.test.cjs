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

const stable = image.buildStableDiffusionCppModels({
  recipes: [
    { id: "sd1-checkpoint", name: "SD 1.x", slots: [{ id: "model", required: true }, { id: "vae", required: false }] },
    { id: "sdxl-checkpoint", name: "SDXL", slots: [{ id: "model", required: true }, { id: "tae", required: false }] },
    { id: "flux1-dev", name: "FLUX.1 dev", slots: [{ id: "diffusion_model", required: true }, { id: "clip_l", required: true }] },
    { id: "sd1-checkpoint-malformed", name: "Unsafe", slots: [{ id: "model", required: true }, { id: "clip", required: true }] }
  ],
  files: [
    { id: "checkpoints/sd15.safetensors", name: "sd15.safetensors", category: "checkpoints" },
    { id: "checkpoints/nested/sdxl.gguf", name: "sdxl.gguf", category: "checkpoints" },
    { id: "@root-2/checkpoints/duplicate.safetensors", name: "duplicate.safetensors", category: "checkpoints" },
    { id: "../escape.safetensors", name: "escape.safetensors", category: "checkpoints" },
    { id: "vae/vae.safetensors", name: "vae.safetensors", category: "vae" },
    { id: "checkpoints/readme.txt", name: "readme.txt", category: "checkpoints" }
  ]
});
assert.deepEqual(stable.map(item => item.recipe), [
  "sd1-checkpoint", "sdxl-checkpoint",
  "sd1-checkpoint", "sdxl-checkpoint",
  "sd1-checkpoint", "sdxl-checkpoint"
]);
assert.deepEqual(stable.slice(0, 2).map(item => item.model.models.model), [
  "checkpoints/sd15.safetensors",
  "checkpoints/sd15.safetensors"
]);
assert.equal(stable[4].model.models.model, "@root-2/checkpoints/duplicate.safetensors");
assert.equal(stable.some(item => item.name === "escape.safetensors"), false);
assert.equal(stable.some(item => item.name === "readme.txt"), false);
assert.equal(stable.some(item => item.recipe === "flux1-dev"), false);
assert.equal(image.resolveModelSelection(stable[0].value, stable).model_type, "stable-diffusion.cpp");
assert.equal(image.resolveModelSelection(stable[0].value, stable).model.recipe, "sd1-checkpoint");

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
