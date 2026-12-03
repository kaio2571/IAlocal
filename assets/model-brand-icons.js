/* Local provider marks from the canonical IARoadMap 1,001-SVG collection.
 * Exact curated IAlocal assets remain only for brands with no matching Roadmap icon.
 * All selected logos are served from this repository; no external image host is required.
 */
(() => {
  "use strict";

  const scriptUrl = document.currentScript && document.currentScript.src;
  if (!scriptUrl) return;

  // Keys are exact catalog brand identifiers; never map a neighboring or parent brand.
  const localAssets = {
    qwen: new URL("./provider-icons/icons/qwen-color.svg", scriptUrl).href,
    "qwen-tts": new URL("./model-brands/qwen-tts.webp", scriptUrl).href,
    gemma: new URL("./provider-icons/icons/gemma-color.svg", scriptUrl).href,
    google: new URL("./provider-icons/icons/google-color.svg", scriptUrl).href,
    llama: new URL("./provider-icons/icons/meta-color.svg", scriptUrl).href,
    deepseek: new URL("./provider-icons/icons/deepseek-color.svg", scriptUrl).href,
    piper: new URL("./model-brands/piper-tts.png", scriptUrl).href,
    kokoro: new URL("./model-brands/kokoro.webp", scriptUrl).href,
    coqui: new URL("./provider-icons/icons/coqui-color.svg", scriptUrl).href,
    f5: new URL("./model-brands/f5-tts.webp", scriptUrl).href,
    fishaudio: new URL("./provider-icons/icons/fishaudio.svg", scriptUrl).href,
    stability: new URL("./provider-icons/icons/stability-color.svg", scriptUrl).href,
    pixart: new URL("./model-brands/pixart.webp", scriptUrl).href,
    playground: new URL("./model-brands/playground.webp", scriptUrl).href,
    luma: new URL("./provider-icons/icons/luma-color.svg", scriptUrl).href,
    azureai: new URL("./provider-icons/icons/azureai-color.svg", scriptUrl).href,
    bfl: new URL("./provider-icons/icons/bfl.svg", scriptUrl).href,
    microsoft: new URL("./provider-icons/icons/microsoft-color.svg", scriptUrl).href,
    mistral: new URL("./provider-icons/icons/mistral-color.svg", scriptUrl).href,
    nvidia: new URL("./provider-icons/icons/nvidia-color.svg", scriptUrl).href,
    ibm: new URL("./provider-icons/icons/ibm.svg", scriptUrl).href,
    tii: new URL("./provider-icons/icons/tii-color.svg", scriptUrl).href,
    baai: new URL("./provider-icons/icons/baai.svg", scriptUrl).href,
    allenai: new URL("./provider-icons/icons/ai2.svg", scriptUrl).href,
    internlm: new URL("./provider-icons/icons/internlm-color.svg", scriptUrl).href,
    cohere: new URL("./provider-icons/icons/cohere-color.svg", scriptUrl).href,
    apple: new URL("./provider-icons/icons/apple.svg", scriptUrl).href,
    openai: new URL("./provider-icons/icons/openai.svg", scriptUrl).href,
    anthropic: new URL("./provider-icons/icons/anthropic.svg", scriptUrl).href,
    ollama: new URL("./provider-icons/icons/ollama.svg", scriptUrl).href,
    huggingface: new URL("./provider-icons/icons/huggingface-color.svg", scriptUrl).href,
    lmstudio: new URL("./provider-icons/icons/lmstudio.svg", scriptUrl).href,
    perplexity: new URL("./provider-icons/icons/perplexity-color.svg", scriptUrl).href,
    llamaindex: new URL("./provider-icons/icons/llamaindex-color.svg", scriptUrl).href,
    ai2: new URL("./provider-icons/icons/ai2.svg", scriptUrl).href
  };

  function decorateCard(card) {
    if (!card || !card.classList) return;
    const brandClass = Array.from(card.classList).find(name => name.startsWith("brand-"));
    if (!brandClass) return;

    const brand = brandClass.slice(6);
    const source = localAssets[brand];
    if (!source) return;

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

    if (logo.dataset.localBrandAsset === brand) return;
    logo.dataset.localBrandAsset = brand;
    logo.src = source;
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
