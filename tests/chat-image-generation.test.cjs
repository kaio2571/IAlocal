"use strict";

const assert = require("node:assert/strict");
const image = require("../assets/chat-image-generation.js");

for (const prompt of [
  "crie a imagem de um gato",
  "gere uma ilustração de uma cidade futurista",
  "faça uma foto de uma montanha",
  "desenhe um wallpaper minimalista",
  "generate an image of a cat",
  "renderize uma arte abstrata",
  "gere a iamgem de um cachorro",
  "crie uma imgaem de um gato",
  "gerar uma imagn de um lobo",
  "produza uma fotogafia de uma montanha"
]) assert.equal(image.isGenerationRequest(prompt), true, prompt);

for (const prompt of [
  "imagem de um cachorro",
  "uma imagem de um cachorro brincando na praia",
  "foto do cachorro no parque",
  "quero uma imagem de um cachorro",
  "gostaria de uma foto do cachorro",
  "ilustração de uma cidade futurista",
  "a picture of a cat",
  "I want a picture of a cat",
  "wallpaper de uma floresta à noite",
  "gere uma imagem de um gato",
  "desenhe um wallpaper minimalista"
]) assert.equal(image.isGenerationRequest(prompt), true, prompt);

for (const prompt of [
  "Você consegue gerar imagens?",
  "Você consegue gerar uma imagem de um cachorro?",
  "Como gerar uma imagem no AI Local?",
  "Como gerar uma imagem de um cachorro?",
  "Quais modelos servem para geração de imagem?",
  "Explique como funciona o Stable Diffusion.",
  "A imagem de um cachorro ficou muito boa.",
  "Essa foto de cachorro está bonita.",
  "quero conversar sobre geração de imagens",
  "um cachorro",
  "como gerar uma iamgem de cachorro?",
  "você consegue gerar uma iamgem de cachorro?",
  "a iamgem do cachorro ficou ótima"
]) assert.equal(image.isGenerationRequest(prompt), false, prompt);

const previousComfyUiImage = [{
  role: "assistant",
  model: "ComfyUI · SD 1.5",
  image: { filename: "IAlocal_00001_.png", subfolder: "", type: "output", backend: "ComfyUI" }
}];
assert.equal(image.isImageEditRequest("coloque 2 pessoas na praia", previousComfyUiImage), true);
assert.equal(image.isGenerationRequest("coloque 2 pessoas na praia", previousComfyUiImage), true);
assert.deepEqual(image.getImageEditSource(previousComfyUiImage), {
  filename: "IAlocal_00001_.png", subfolder: "", type: "output", backend: "ComfyUI"
});
assert.equal(image.isGenerationRequest("coloque 2 pessoas na praia"), true,
  "a direct scene-composition command should be recognized without requiring the word imagem");
assert.equal(image.isImageEditRequest("coloque 2 pessoas na praia"), false,
  "an edit source must not be invented when there is no prior generated image");
assert.equal(image.isImageEditRequest("deixe a imagem mais clara", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("remova o poste da foto", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("como adiciono pessoas na imagem?", previousComfyUiImage), false);
assert.equal(image.isImageEditRequest("deixe ele sorrindo", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("coloque o botão no site", previousComfyUiImage), false,
  "software/UI follow-ups must not be mistaken for edits to the previous image");
assert.equal(image.isGenerationRequest("crie um site com fotos da praia"), false,
  "software creation must not be routed to the image executor just because it mentions photos");
assert.equal(image.isGenerationRequest("crie uma imagem para meu site"), true,
  "an explicit image request remains visual even when the image is intended for a website");
assert.equal(image.isImageEditRequest("mude de assunto", previousComfyUiImage), false);
assert.equal(image.isImageEditRequest("deixe essa floresta pegando fogo", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("recrie a mesma floresta com um incêndio ao fundo", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("set the same forest on fire", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("adicione chamas às árvores", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("regerar", previousComfyUiImage), true);
assert.equal(image.isImageEditRequest("crie uma nova imagem do zero de uma floresta", previousComfyUiImage), false);
assert.equal(image.isGenerationRequest("crie uma nova imagem do zero de uma floresta", previousComfyUiImage), true);
const selectedOlderImage = image.normalizeImageEditSource({
  filename: "IAlocal_00001_.png", subfolder: "", type: "output", backend: "ComfyUI"
});
assert.deepEqual(image.getImageEditSource([
  { role: "assistant", content: "A resposta mais recente é texto." }
], selectedOlderImage), selectedOlderImage);
assert.equal(image.normalizeImageEditSource({
  filename: "image.png", subfolder: "", type: "output", backend: "remote-provider"
}), null);
assert.equal(image.isGenerationRequest("coloque o botão no site"), false,
  "UI or code commands must not be reclassified as visual scene generation");
const previousVulkanImage = [{
  role: "assistant",
  model: "stable-diffusion.cpp · Vulkan · SDXL",
  image: { filename: "sdcpp_abc_0.png", subfolder: "sdcpp", type: "output" }
}];
assert.deepEqual(image.getImageEditSource(previousVulkanImage), {
  filename: "sdcpp_abc_0.png", subfolder: "sdcpp", type: "output", backend: "stable-diffusion.cpp"
});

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

assert.equal(image.canShowStableDiffusionCppStart({ can_start: true }), true);
assert.equal(image.canShowStableDiffusionCppStart({
  available: true, managed: false, service_active: false, can_start: true
}), false, "external servers must not expose the managed start/autostart action");
assert.equal(image.canShowStableDiffusionCppStart({
  available: true, managed: true, service_active: true, autostart_enabled: false,
  can_enable_autostart: true
}), true, "a running managed service may enable autostart");
assert.equal(image.canShowStableDiffusionCppStart({
  available: true, managed: true, service_active: false, autostart_enabled: false
}), false, "an external process must not be adopted even when a managed unit exists but is inactive");

const stable = image.buildStableDiffusionCppModels({
  compatibility_schema_version: 1,
  recipes: [
    { id: "sd1-checkpoint", name: "SD 1.x", slots: [{ id: "model", required: true }, { id: "vae", required: false }] },
    { id: "sdxl-checkpoint", name: "SDXL", slots: [{ id: "model", required: true }, { id: "tae", required: false }] },
    { id: "flux1-dev", name: "FLUX.1 dev", slots: [{ id: "diffusion_model", required: true }, { id: "clip_l", required: true }] },
    { id: "sd1-checkpoint-malformed", name: "Unsafe", slots: [{ id: "model", required: true }, { id: "clip", required: true }] }
  ],
  files: [
    { id: "checkpoints/sd15.safetensors", root: "@root-1", relative_path: "checkpoints/sd15.safetensors", name: "sd15.safetensors", category: "checkpoints" },
    { id: "checkpoints/sdxl.safetensors", root: "@root-1", relative_path: "checkpoints/sdxl.safetensors", name: "sdxl.safetensors", category: "checkpoints" },
    { id: "checkpoints/Chroma1-HD-Q4_K_S.gguf", root: "@root-1", relative_path: "checkpoints/Chroma1-HD-Q4_K_S.gguf", name: "Chroma1-HD-Q4_K_S.gguf", category: "checkpoints" },
    { id: "../escape.safetensors", root: "@root-1", relative_path: "../escape.safetensors", name: "escape.safetensors", category: "checkpoints" }
  ],
  choices: [
    {
      recipe: "sd1-checkpoint",
      model: { recipe: "sd1-checkpoint", models: { model: "checkpoints/sd15.safetensors" } },
      compatibility: { supported: true, family: "sd1", variant: "base", resolution: 512, confidence: "high", recipe_ids: ["sd1-checkpoint"] },
      auto_recommended: true
    },
    {
      recipe: "sdxl-checkpoint",
      model: { recipe: "sdxl-checkpoint", models: { model: "checkpoints/sdxl.safetensors" } },
      compatibility: { supported: true, family: "sdxl", variant: "base", resolution: 1024, confidence: "high", recipe_ids: ["sdxl-checkpoint"] }
    },
    {
      recipe: "sdxl-checkpoint",
      model: { recipe: "sdxl-checkpoint", models: { model: "checkpoints/sd15.safetensors" } },
      compatibility: { supported: true, family: "sd1", variant: "base", resolution: 512, confidence: "high", recipe_ids: ["sdxl-checkpoint"] }
    }
  ],
  unsupported_files: [{ name: "Chroma1-HD-Q4_K_S.gguf", reason: "FLUX/Chroma requer receita própria" }],
  unsupported_files_total: 1
});
assert.deepEqual(stable.map(item => item.recipe), ["sd1-checkpoint", "sdxl-checkpoint"]);
assert.deepEqual(stable.map(item => item.model.models.model), [
  "checkpoints/sd15.safetensors",
  "checkpoints/sdxl.safetensors"
]);
assert.equal(stable[0].auto_recommended, true);
assert.equal(stable[1].auto_recommended, false);
assert.equal(image.resolveModelSelection("auto", stable).value, stable[0].value);
assert.equal(image.resolveModelSelection(stable[1].value, stable).model.recipe, "sdxl-checkpoint");
assert.equal(image.buildStableDiffusionCppModels({
  recipes: [{ id: "sd1-checkpoint", slots: [{ id: "model", required: true }] }],
  files: [{ id: "checkpoints/sd15.safetensors", root: "@root-1", relative_path: "checkpoints/sd15.safetensors", name: "sd15.safetensors", category: "checkpoints" }],
  choices: [{ recipe: "sd1-checkpoint", model: { recipe: "sd1-checkpoint", models: { model: "checkpoints/sd15.safetensors" } } }]
}).length, 0, "an Agent without compatibility schema must fail closed");
assert.equal(image.resolveModelSelection(stable[0].value, stable).model_type, "stable-diffusion.cpp");
assert.equal(image.resolveModelSelection("sdcpp|sd1-checkpoint|missing", stable), null);

const sourceVulkanReference = image.getImageEditSource(previousVulkanImage);
const sourceVulkanModel = {
  ...stable[1],
  label: "Stable Diffusion XL · realistic-vision-v6.safetensors",
  name: "realistic-vision-v6.safetensors"
};
assert.deepEqual(
  image.resolveImageEditModelSelection(
    sourceVulkanReference,
    sourceVulkanModel.label,
    [stable[0], sourceVulkanModel]
  ),
  sourceVulkanModel,
  "Vulkan references must keep the checkpoint that generated the source image"
);
assert.equal(
  image.resolveImageEditModelSelection(
    sourceVulkanReference,
    sourceVulkanModel.label,
    [{ model_type: "checkpoint", name: "sd15.safetensors" }]
  ),
  null,
  "a Vulkan reference must never be silently routed to ComfyUI"
);
const sourceComfyReference = image.getImageEditSource(previousComfyUiImage);
const sourceComfyModel = { model_type: "checkpoint", name: "sd15.safetensors", label: "sd15.safetensors" };
assert.deepEqual(
  image.resolveImageEditModelSelection(sourceComfyReference, "sd15.safetensors", [
    sourceComfyModel,
    sourceVulkanModel
  ]),
  sourceComfyModel,
  "ComfyUI references must remain on a ComfyUI-compatible model"
);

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
