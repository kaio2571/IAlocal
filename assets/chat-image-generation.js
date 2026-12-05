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
  const SD_CPP_RECIPES = new Set([
    "sd1-checkpoint", "sd2-512-checkpoint", "sd2-768-checkpoint",
    "sd-turbo", "sdxl-checkpoint", "sdxl-turbo"
  ]);
  const SD_CPP_FILE_ID = /^(?:@[A-Za-z0-9_-]{1,80}\/)?[A-Za-z0-9][A-Za-z0-9._/ -]{0,240}$/;

  function normalizeText(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLocaleLowerCase("pt-BR")
      .replace(/\s+/g, " ")
      .trim();
  }

  const VISUAL_TARGET_TERMS = [
    "imagem", "imagens", "figura", "figuras", "ilustracao", "ilustracoes",
    "fotografia", "fotografias", "desenho", "desenhos", "wallpaper",
    "poster", "posters", "image", "images", "picture", "pictures",
    "photo", "photos", "illustration", "illustrations", "artwork", "drawing"
  ];
  const FUZZY_VISUAL_TARGET_TERMS = VISUAL_TARGET_TERMS.filter(term => term.length >= 5);
  const IMAGE_ACTION_TERMS = new Set([
    "crie", "criar", "gere", "gerar", "gera", "faca", "fazer", "faz",
    "desenhe", "desenhar", "ilustre", "ilustrar", "produza", "produzir",
    "renderize", "renderizar", "create", "generate", "draw", "illustrate", "render"
  ]);

  function isOneEditAway(left, right) {
    if (left === right) return true;
    if (Math.abs(left.length - right.length) > 1) return false;

    if (left.length === right.length) {
      const mismatches = [];
      for (let index = 0; index < left.length; index += 1) {
        if (left[index] !== right[index]) mismatches.push(index);
        if (mismatches.length > 2) return false;
      }
      if (mismatches.length === 1) return true;
      if (mismatches.length !== 2) return false;
      const [first, second] = mismatches;
      return second === first + 1 &&
        left[first] === right[second] &&
        left[second] === right[first];
    }

    const shorter = left.length < right.length ? left : right;
    const longer = left.length < right.length ? right : left;
    let shortIndex = 0;
    let longIndex = 0;
    let skipped = false;
    while (shortIndex < shorter.length && longIndex < longer.length) {
      if (shorter[shortIndex] === longer[longIndex]) {
        shortIndex += 1;
        longIndex += 1;
        continue;
      }
      if (skipped) return false;
      skipped = true;
      longIndex += 1;
    }
    return true;
  }

  function normalizeVisualTargetTypos(value) {
    return value.replace(/[a-z]{5,}/g, token => {
      if (VISUAL_TARGET_TERMS.includes(token) || IMAGE_ACTION_TERMS.has(token)) return token;
      return FUZZY_VISUAL_TARGET_TERMS.find(term => isOneEditAway(token, term)) || token;
    });
  }

  function isGenerationRequest(value) {
    const normalized = normalizeText(value);
    if (!normalized) return false;
    // Correct a single-character typo or adjacent transposition only for visual
    // medium terms. This catches prompts such as "gere a iamgem..." without
    // making ordinary subjects or capability questions trigger image generation.
    const text = normalizeVisualTargetTypos(normalized);

    // Questions about capability or instructions stay in the conversational model.
    if (/^(?:como|por que|porque|o que|qual|quais|voce sabe como)\b/.test(text)) return false;
    if (/^(?:voce\s+)?(?:consegue|pode|e possivel|da para|sabe)\s+(?:me\s+)?(?:gerar|criar|fazer|produzir|desenhar|renderizar)\b/.test(text)) return false;

    const action = /\b(?:crie|criar|gere|gerar|gera|faca|fazer|faz|desenhe|desenhar|ilustre|ilustrar|produza|produzir|renderize|renderizar|create|generate|draw|illustrate|render)\b/;
    const visualTarget = /\b(?:imagem|imagens|figura|figuras|ilustracao|ilustracoes|foto|fotos|fotografia|arte|artes|desenho|desenhos|wallpaper|papel de parede|poster|posters|image|images|picture|pictures|photo|photos|illustration|illustrations|artwork|drawing)\b/;
    if (action.test(text) && visualTarget.test(text)) return true;

    // Short visual noun phrases are valid prompts too ("imagem de um cachorro").
    // Require an explicit visual medium plus a subject; a bare subject is ambiguous.
    const directSubject = /^(?:(?:quero|queria|gostaria de|preciso de|me mostre|mostre|show me|i want)\s+)?(?:(?:uma?|the|a|an)\s+)?(?:imagem|imagens|foto|fotos|fotografia|fotografias|ilustracao|ilustracoes|desenho|desenhos|figura|figuras|arte|artes|wallpaper|papel de parede|poster|posters|image|images|picture|pictures|photo|photos|illustration|illustrations|artwork|drawing)\s*(?:(?:de|do|da|dos|das|sobre|com|of|about|with)\s+|[:—-]\s*)\S/;
    if (!directSubject.test(text)) return false;

    // Do not reinterpret a clear statement about an existing picture as generation.
    if (/\b(?:ficou|esta|estava|parece|foi|era|recebi|baixei|enviei|apareceu|sumiu)\b/.test(text)) return false;
    return true;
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

  function buildStableDiffusionCppModels(catalog) {
    const recipes = Array.isArray(catalog?.recipes) ? catalog.recipes : [];
    const files = Array.isArray(catalog?.files) ? catalog.files : [];
    const models = [];
    const seen = new Set();
    const recipeMap = new Map();

    for (const recipe of recipes) {
      if (!recipe || typeof recipe.id !== "string" || !SD_CPP_RECIPES.has(recipe.id)) continue;
      if (Array.isArray(recipe.required_any) && recipe.required_any.length) continue;
      const slots = Array.isArray(recipe.slots) ? recipe.slots : [];
      const required = slots.filter(slot => slot && slot.required === true);
      if (required.length !== 1 || required[0].id !== "model") continue;
      recipeMap.set(recipe.id, recipe);
    }

    for (const file of files) {
      if (!file || file.category !== "checkpoints") continue;
      if (typeof file.id !== "string" || !SD_CPP_FILE_ID.test(file.id)) continue;
      const pathParts = file.id.replace(/^@[A-Za-z0-9_-]{1,80}\//, "").split("/");
      if (pathParts.some(part => !part || part === "." || part === "..")) continue;
      const name = String(file.name || file.relative_path || file.id);
      if (!/\.(?:safetensors|ckpt|pt|pth|gguf)$/i.test(name)) continue;
      for (const recipe of recipeMap.values()) {
        const value = "sdcpp|" + recipe.id + "|" + encodeURIComponent(file.id);
        if (seen.has(value)) continue;
        seen.add(value);
        models.push({
          value,
          backend: "stable-diffusion.cpp",
          model_type: "stable-diffusion.cpp",
          recipe: recipe.id,
          model: { recipe: recipe.id, models: { model: file.id } },
          name: name.slice(0, 180),
          label: String(recipe.name || recipe.id) + " · " + name.slice(0, 180),
          experimental: false
        });
      }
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

  function canShowStableDiffusionCppStart(runtime = {}) {
    const state = runtime && typeof runtime === "object" ? runtime : {};
    if (state.available === true) {
      return state.can_enable_autostart === true ||
        (state.managed === true && state.service_active === true && state.autostart_enabled === false);
    }
    return state.can_start === true;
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
    buildStableDiffusionCppModels, resolveModelSelection, canShowStableDiffusionCppStart,
    normalizeImageReference, isSupportedImageMime
  };
});
