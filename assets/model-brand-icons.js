/* Local provider marks derived from the user-supplied AI Local Icons v4 pack.
 * Only confirmed marks with a matching catalog entry are activated.
 */
(() => {
  "use strict";

  const scriptUrl = document.currentScript && document.currentScript.src;
  if (!scriptUrl) return;

  // Keys are exact catalog brand identifiers; never map a neighboring or parent brand.
  const localAssets = {
    qwen: new URL("./model-brands/qwen.webp", scriptUrl).href,
    "qwen-tts": new URL("./model-brands/qwen-tts.webp", scriptUrl).href,
    deepseek: new URL("./model-brands/deepseek.webp", scriptUrl).href,
    bfl: new URL("./model-brands/black-forest-labs.webp", scriptUrl).href,
    piper: new URL("./model-brands/piper.svg", scriptUrl).href,
    espeak: new URL("./model-brands/espeak.svg", scriptUrl).href,
    kokoro: new URL("./model-brands/kokoro.svg", scriptUrl).href,
    coqui: new URL("./model-brands/coqui.svg", scriptUrl).href,
    f5: new URL("./model-brands/f5.svg", scriptUrl).href,
    "gpt-sovits": new URL("./model-brands/gpt-sovits.svg", scriptUrl).href,
    cosyvoice: new URL("./model-brands/cosyvoice.svg", scriptUrl).href,
    fishaudio: new URL("./model-brands/fishaudio.svg", scriptUrl).href,
    stability: new URL("./model-brands/stability.svg", scriptUrl).href,
    pixart: new URL("./model-brands/pixart.svg", scriptUrl).href,
    playground: new URL("./model-brands/playground.svg", scriptUrl).href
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
