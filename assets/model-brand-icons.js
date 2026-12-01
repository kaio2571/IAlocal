/* Canonical provider SVGs are preferred. Existing project-local marks remain fallbacks. */
(() => {
  "use strict";

  const scriptUrl = document.currentScript && document.currentScript.src;
  if (!scriptUrl) return;

  const providerIconFiles = {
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
  };
  const monochromeProviders = new Set(["openai","anthropic","ibm","baai","apple","fishaudio","bfl","ollama","lmstudio"]);

  const legacyAssets = {
    qwen: "qwen.webp",
    "qwen-tts": "qwen-tts.webp",
    gemma: "gemma.webp",
    llama: "meta.svg",
    piper: "piper-tts.png",
    kokoro: "kokoro.webp",
    f5: "f5-tts.webp",
    deepseek: "deepseek.webp",
    bfl: "black-forest-labs.webp",
    stability: "stability.webp",
    pixart: "pixart.webp",
    playground: "playground.webp",
    luma: "luma.webp",
    azureai: "azureai.webp"
  };

  const providerRoot = new URL("./provider-icons/icons/", scriptUrl);
  const legacyRoot = new URL("./model-brands/", scriptUrl);

  function decorateCard(card) {
    if (!card || !card.classList) return;
    const brandClass = Array.from(card.classList).find(name => name.startsWith("brand-"));
    if (!brandClass) return;

    const brand = brandClass.slice(6);
    const candidates = [];
    if (providerIconFiles[brand]) candidates.push(new URL(providerIconFiles[brand], providerRoot).href);
    if (legacyAssets[brand]) {
      const legacy = new URL(legacyAssets[brand], legacyRoot).href;
      if (!candidates.includes(legacy)) candidates.push(legacy);
    }
    if (!candidates.length) return;

    const mark = card.querySelector(".model-brand-mark");
    if (!mark) return;

    let logo = mark.querySelector("img.model-brand-logo");
    if (!logo) {
      logo = document.createElement("img");
      logo.className = "model-brand-logo";
      logo.alt = "";
      logo.loading = "lazy";
      logo.decoding = "async";
      mark.replaceChildren(logo);
    }

    logo.style.filter = monochromeProviders.has(brand) ? "brightness(0) invert(1)" : "";
    if (logo.dataset.localBrandAsset === brand) return;
    logo.dataset.localBrandAsset = brand;
    let sourceIndex = 0;
    logo.addEventListener("error", () => {
      if (sourceIndex < candidates.length) {
        logo.src = candidates[sourceIndex++];
        return;
      }
      const fallback = document.createElement("span");
      fallback.className = "model-brand-monogram";
      fallback.textContent = brand.slice(0, 2).toUpperCase() || "?";
      mark.replaceChildren(fallback);
    });
    logo.src = candidates[sourceIndex++];
  }

  function scan(root) {
    if (!root || root.nodeType !== 1) return;
    if (root.matches(".model-store-card")) decorateCard(root);
    root.querySelectorAll(".model-store-card").forEach(decorateCard);
  }

  function init() {
    scan(document.documentElement);
    const observer = new MutationObserver(records => {
      for (const record of records) {
        for (const node of record.addedNodes) scan(node);
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
