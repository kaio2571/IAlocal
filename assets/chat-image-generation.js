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

  function normalizeImageEditSource(image, modelHint = "") {
    const reference = normalizeImageReference(image);
    if (!reference) return null;
    const explicitBackend = typeof image.backend === "string" ? image.backend : "";
    if (explicitBackend && !["ComfyUI", "stable-diffusion.cpp"].includes(explicitBackend)) return null;
    const hint = normalizeText([modelHint, image.model].filter(Boolean).join(" "));
    const backend = explicitBackend ||
      (reference.subfolder === "sdcpp" || hint.includes("stable-diffusion.cpp")
        ? "stable-diffusion.cpp" : "ComfyUI");
    return { ...reference, backend };
  }

  function getImageEditSource(messages = [], preferredSource = null) {
    const preferred = normalizeImageEditSource(preferredSource);
    if (preferred) return preferred;
    if (!Array.isArray(messages)) return null;
    // An explicitly selected image wins; otherwise only the latest assistant turn may supply the reference.
    for (let index = messages.length - 1; index >= 0; index -= 1) {
      const message = messages[index];
      if (!message || message.role !== "assistant") continue;
      if (!message.image || typeof message.image !== "object") return null;
      return normalizeImageEditSource(message.image, message.model || "");
    }
    return null;
  }

  function isImageEditRequest(value, messages = [], preferredSource = null) {
    const text = normalizeText(value);
    if (!text || !getImageEditSource(messages, preferredSource)) return false;
    if (/^(?:como|por que|porque|o que|qual|quais|voce sabe como)\b/.test(text)) return false;
    if (/^(?:voce\s+)?(?:consegue|pode|e possivel|da para|sabe)\b/.test(text)) return false;
    if (/\b(?:mude de assunto|troque de assunto|deixe para depois|coloque na fila)\b/.test(text)) return false;
    if (/\b(?:nova imagem|imagem nova|do zero|sem usar (?:a )?(?:imagem|referencia) anterior|uma imagem diferente|outra imagem independente)\b/.test(text)) return false;
    if (/\b(?:site|pagina|codigo|programa|jogo|aplicativo|app|arquivo|script|documento|planilha|interface|componente|botao)\b/.test(text)
        && /\b(?:no site|na pagina|no codigo|no programa|no jogo|no aplicativo|no app|no arquivo|no script|na interface|no componente)\b/.test(text)) {
      return false;
    }
    const editAction = /\b(?:adicione|adiciona|adicionar|acrescente|acrescentar|coloque|coloca|colocar|insira|inserir|inclua|incluir|remova|remover|retire|retirar|tire|tirar|troque|trocar|substitua|substituir|mude|mudar|altere|alterar|modifique|modificar|transforme|transformar|edite|editar|ajuste|ajustar|melhore|melhorar|deixe|deixar|aumente|aumentar|diminua|diminuir|reduza|reduzir|amplie|ampliar|recorte|recortar|gire|girar|clareie|clarear|escureca|escurecer|recrie|recriar|regerar|regenere|regenerar|refaca|refazer|varie|variar|gere|gerar|crie|criar|faca|fazer|faz|create|generate|draw|edit|make|put|place|set|add|remove|change|replace)\b/;
    if (!editAction.test(text)) return false;
    const editTarget = /\b(?:pessoas?|homens?|mulheres?|criancas?|bebes?|animais?|cachorros?|caes|gatos?|passaros?|arvores?|flores?|carros?|objetos?|roupas?|acessorios?|praia|mar|oceano|ceu|nuvens?|montanhas?|florestas?|floresta|cidades?|casas?|predios?|cores?|luz|iluminacao|fundo|cenario|cena|composicao|imagem|foto|rosto|cabelo|roupa|sombras?|contraste|resolucao|nitidez|realismo|estilo|elementos?|sorriso|sorrindo|sentado|sentada|andando|correndo|olhando|segurando|enquadramento|perspectiva|horizonte|areia|agua|ondas?|fogo|chamas?|incendio|fumaca|neve|chuva|raios?|tempestade|por do sol|nascer do sol|clima|monstro|castelo|cidade|forest|fire|flames|smoke|snow|rain|storm)\b/;
    const qualityTarget = /\b(?:mais|menos|melhor|pior|realista|realismo|claro|clara|escuro|escura|vivo|vibrante|minimalista|detalhado|detalhada|nitido|nitida|suave|brilhante|feliz|triste|sorridente)\b/;
    const standaloneVariation = /\b(?:regerar|recriar|refazer|gerar outra versao|fazer uma variacao|criar uma variacao)\b/.test(text);
    return editTarget.test(text) || qualityTarget.test(text) || standaloneVariation;
  }
  function isGenerationRequest(value, messages = [], preferredSource = null) {
    const normalized = normalizeText(value);
    if (!normalized) return false;
    // Correct one typo or adjacent transposition only for visual-medium terms.
    // Preserve the existing negative-intent checks and software-artifact routing.
    const text = normalizeVisualTargetTypos(normalized);
    if (isImageEditRequest(text, messages, preferredSource)) return true;

    // Questions about capability or instructions stay in the conversational model.
    if (/^(?:como|por que|porque|o que|qual|quais|voce sabe como)\b/.test(text)) return false;
    if (/^(?:voce\s+)?(?:consegue|pode|e possivel|da para|sabe)\s+(?:me\s+)?(?:gerar|criar|fazer|produzir|desenhar|renderizar)\b/.test(text)) return false;

    // Keep software/artifact creation out of the visual executor even when the request mentions photos or graphics.
    if (/\b(?:crie|criar|desenvolva|desenvolver|construa|construir|implemente|implementar|monte|montar|faca|fazer)\s+(?:um|uma|o|a)?\s*(?:site|pagina|programa|jogo|aplicativo|app|codigo|script|arquivo|documento|planilha|ferramenta|interface)\b/.test(text)) return false;

    const action = /\b(?:crie|criar|gere|gerar|gera|faca|fazer|faz|desenhe|desenhar|ilustre|ilustrar|produza|produzir|renderize|renderizar|create|generate|draw|illustrate|render)\b/;
    const visualTarget = /\b(?:imagem|imagens|figura|figuras|ilustracao|ilustracoes|foto|fotos|fotografia|arte|artes|desenho|desenhos|wallpaper|papel de parede|poster|posters|image|images|picture|pictures|photo|photos|illustration|illustrations|artwork|drawing)\b/;
    if (action.test(text) && visualTarget.test(text)) return true;

    // Natural scene-composition commands often omit the word "image".
    // Require both a composition verb and an unambiguous visual subject.
    const sceneAction = /\b(?:coloque|colocar|posicione|posicionar|adicione|adicionar|mostre|mostrar|crie|criar|gere|gerar|desenhe|desenhar|faca|fazer|make|put|place|show|create|generate)\b/;
    const sceneSubject = /\b(?:pessoas?|homens?|mulheres?|criancas?|bebes?|animais?|cachorros?|caes|gatos?|passaros?|arvores?|flores?|carros?|praia|mar|oceano|ceu|nuvens?|montanhas?|florestas?|cidades?|paisagem|paisagens|casa|casas|predio|predios|robo|robos|nave|naves|planeta|planetas|galaxia|galaxias|castelo|castelos|jardim|jardins|cachoeira|cachoeiras|deserto|desertos|island|beach|ocean|mountain|forest|city|landscape|people|person|animal|dog|cat|robot|castle|garden)\b/;
    if (sceneAction.test(text) && sceneSubject.test(text)) return true;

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
    if (!catalog || catalog.compatibility_schema_version !== 1) return [];
    const recipes = Array.isArray(catalog.recipes) ? catalog.recipes : [];
    const files = Array.isArray(catalog.files) ? catalog.files : [];
    const serverChoices = Array.isArray(catalog.choices) ? catalog.choices : [];
    const models = [], seen = new Set(), recipeMap = new Map(), fileMap = new Map();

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
      if (typeof file.root !== "string" || !/^@[A-Za-z0-9_-]{1,80}$/.test(file.root)) continue;
      if (typeof file.relative_path !== "string" || !file.relative_path ||
          file.relative_path.startsWith("/") || file.relative_path.includes("\\") ||
          file.relative_path.split("/").some(part => !part || part === "." || part === "..")) continue;
      const qualified = file.id.match(/^(@[A-Za-z0-9_-]{1,80})\/(.+)$/);
      if (qualified) {
        if (qualified[1] !== file.root || qualified[2] !== file.relative_path) continue;
      } else if (file.id !== file.relative_path) continue;
      const name = String(file.name || file.relative_path);
      if (!/\.(?:safetensors|ckpt|pt|pth|gguf)$/i.test(name)) continue;
      fileMap.set(file.id, { file, name });
    }

    const recipeFamily = {
      "sd1-checkpoint": "sd1", "sd-turbo": "sd1",
      "sd2-512-checkpoint": "sd2", "sd2-768-checkpoint": "sd2",
      "sdxl-checkpoint": "sdxl", "sdxl-turbo": "sdxl"
    };
    for (const choice of serverChoices) {
      if (!choice || typeof choice.recipe !== "string" || !recipeMap.has(choice.recipe)) continue;
      const recipe = recipeMap.get(choice.recipe);
      const model = choice.model;
      if (!model || model.recipe !== choice.recipe || !model.models ||
          typeof model.models.model !== "string") continue;
      const fileId = model.models.model;
      const fileEntry = fileMap.get(fileId);
      if (!fileEntry) continue;
      const compatibility = choice.compatibility;
      if (!compatibility || compatibility.supported !== true ||
          compatibility.family !== recipeFamily[choice.recipe] ||
          !Array.isArray(compatibility.recipe_ids) ||
          !compatibility.recipe_ids.includes(choice.recipe)) continue;
      if (choice.recipe === "sd2-512-checkpoint" && compatibility.resolution !== 512) continue;
      if (choice.recipe === "sd2-768-checkpoint" && compatibility.resolution !== 768) continue;
      if ((choice.recipe === "sd-turbo" || choice.recipe === "sdxl-turbo") &&
          compatibility.variant !== "turbo") continue;
      if ((choice.recipe === "sd1-checkpoint" || choice.recipe === "sdxl-checkpoint" ||
           choice.recipe === "sd2-512-checkpoint" || choice.recipe === "sd2-768-checkpoint") &&
          compatibility.variant === "turbo") continue;
      const value = "sdcpp|" + choice.recipe + "|" + encodeURIComponent(fileId);
      if (seen.has(value)) continue;
      seen.add(value);
      const name = fileEntry.name.slice(0, 180);
      models.push({
        value, backend: "stable-diffusion.cpp", model_type: "stable-diffusion.cpp",
        recipe: choice.recipe, model: { recipe: choice.recipe, models: { model: fileId } },
        name, label: String(recipe.name || choice.recipe) + " · " + name,
        compatibility: Object.assign({}, compatibility),
        auto_recommended: choice.auto_recommended === true,
        experimental: false
      });
    }
    return models;
  }

  function resolveModelSelection(value, models) {
    const available = Array.isArray(models) ? models : [];
    if (value === "auto" || !value) {
      const selected = available.find(item => item.model_type === "checkpoint") ||
        available.find(item => item.model_type === "diffusers") ||
        available.find(item => item.model_type === "stable-diffusion.cpp" && item.auto_recommended === true) ||
        available[0];
      return selected ? Object.assign({}, selected) : null;
    }
    const selected = available.find(item => item.value === value);
    return selected ? Object.assign({}, selected) : null;
  }

  function resolveImageEditModelSelection(source, modelHint, models) {
    const reference = normalizeImageEditSource(source);
    if (!reference) return null;
    const expectedType = reference.backend === "stable-diffusion.cpp"
      ? "stable-diffusion.cpp" : null;
    const available = (Array.isArray(models) ? models : []).filter(item =>
      item && (expectedType
        ? item.model_type === expectedType
        : item.model_type === "checkpoint" || item.model_type === "diffusers")
    );
    if (!available.length) return null;

    const hint = typeof modelHint === "string" ? modelHint.trim() : "";
    if (hint) {
      const matching = available.find(item => item.label === hint || item.name === hint);
      return matching ? Object.assign({}, matching) : null;
    }
    const selected = available.find(item => item.auto_recommended === true) || available[0];
    return Object.assign({}, selected);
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
    normalizeText, isGenerationRequest, isImageEditRequest, getImageEditSource, normalizeImageEditSource, safeCheckpointName, buildAvailableModels,
    buildStableDiffusionCppModels, resolveModelSelection, resolveImageEditModelSelection, canShowStableDiffusionCppStart,
    normalizeImageReference, isSupportedImageMime
  };
});
