(function(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.IAlocalChatImageGeneration = api;
})(typeof window !== "undefined" ? window : (typeof globalThis !== "undefined" ? globalThis : null), function() {
  "use strict";

  const CHECKPOINT_EXTENSIONS = /\.(?:safetensors|ckpt|pt|pth)$/i;
  const MODEL_ID = /^[a-z0-9][a-z0-9-]{0,80}$/;
  const FILENAME = /^[A-Za-z0-9][A-Za-z0-9._ -]{0,180}$/;
  const PATH_SEGMENT = /^[A-Za-z0-9][A-Za-z0-9._ -]{0,100}$/;
  const IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);

  function normalizeText(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLocaleLowerCase("pt-BR")
      .replace(/\s+/g, " ")
      .trim();
  }

  function isGenerationRequest(value) {
    const text = normalizeText(value);
    if (!text) return false;
    if (/^(?:como|por que|porque|o que|qual|quais|voce sabe como)\b/.test(text)) return false;
    if (/^(?:voce\s+)?(?:consegue|pode|e possivel|da para)\s+(?:me\s+)?(?:gerar|criar|fazer|produzir)\s+(?:uma?\s+)?(?:imagem|imagens|foto|fotos|ilustracao|arte)\s*[?.!]*$/.test(text)) return false;
    const action = /\b(?:crie|criar|gere|gerar|faca|fazer|desenhe|desenhar|ilustre|ilustrar|produza|produzir|renderize|renderizar|create|generate|draw|illustrate|render)\b/;
    const visualTarget = /\b(?:imagem|imagens|figura|figuras|ilustracao|ilustracoes|foto|fotos|fotografia|arte|artes|desenho|desenhos|wallpaper|papel de parede|poster|posters|image|images|picture|pictures|photo|photos|illustration|illustrations|artwork|drawing)\b/;
    return action.test(text) && visualTarget.test(text);
  }

  function safeCheckpointName(value) {
    if (typeof value !== "string" || !CHECKPOINT_EXTENSIONS.test(value)) return false;
    const parts = value.split("/");
    return parts.length > 0 && parts.every(part =>
      part !== "." && part !== ".." && /^[A-Za-z0-9][A-Za-z0-9._ -]{0,180}$/.test(part)
    );
  }

  function buildAvailableModels(checkpoints, libraryModels) {
    const models = [];
    const seen = new Set();
    for (const name of Array.isArray(checkpoints) ? checkpoints : []) {
      if (!safeCheckpointName(name)) continue;
      const value = "checkpoint|" + name;
      if (seen.has(value)) continue;
      seen.add(value);
      models.push({ value, model_type: "checkpoint", name, label: name, experimental: false });
    }
    for (const item of Array.isArray(libraryModels) ? libraryModels : []) {
      if (!item || item.supported !== true || item.activated !== true || item.format !== "diffusers") continue;
      if (typeof item.model_id !== "string" || !MODEL_ID.test(item.model_id)) continue;
      const value = "diffusers|" + item.model_id;
      if (seen.has(value)) continue;
      seen.add(value);
      const name = String(item.name || item.model_id).slice(0, 160);
      models.push({
        value, model_type: "diffusers", model: item.model_id, name,
        label: name + " · Diffusers experimental", experimental: true
      });
    }
    return models;
  }

  function resolveModelSelection(value, models) {
    const available = Array.isArray(models) ? models : [];
    if (value === "auto" || !value) {
      const selected = available.find(item => item.model_type === "checkpoint") || available[0];
      return selected ? Object.assign({}, selected) : null;
    }
    const selected = available.find(item => item.value === value);
    return selected ? Object.assign({}, selected) : null;
  }

  function normalizeImageReference(image) {
    if (!image || typeof image !== "object") return null;
    const filename = image.filename;
    const subfolder = typeof image.subfolder === "string" ? image.subfolder : "";
    if (typeof filename !== "string" || !FILENAME.test(filename) || filename === "." || filename === "..") return null;
    const parts = subfolder ? subfolder.replace(/\\/g, "/").split("/") : [];
    if (!parts.every(part => part !== "." && part !== ".." && PATH_SEGMENT.test(part))) return null;
    if (image.type !== undefined && image.type !== "output") return null;
    return { filename, subfolder: parts.join("/"), type: "output" };
  }

  function isSupportedImageMime(value) {
    const mime = String(value || "").split(";", 1)[0].trim().toLowerCase();
    return IMAGE_TYPES.has(mime);
  }

  return {
    normalizeText, isGenerationRequest, safeCheckpointName, buildAvailableModels,
    resolveModelSelection, normalizeImageReference, isSupportedImageMime
  };
});
