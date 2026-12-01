/* Local provider marks derived from user-supplied assets and verified original sources.
 * Only confirmed marks with a matching catalog entry are activated.
 */
(() => {
  "use strict";
  const scriptUrl = document.currentScript && document.currentScript.src;
  if (!scriptUrl) return;
  const localAssets = {
    qwen: new URL("./model-brands/qwen.webp", scriptUrl).href,
    "qwen-tts": new URL("./model-brands/qwen-tts.webp", scriptUrl).href,
    deepseek: new URL("./model-brands/deepseek.webp", scriptUrl).href,
    bfl: new URL("./model-brands/black-forest-labs.webp", scriptUrl).href,
    stability: new URL("./model-brands/stability.webp", scriptUrl).href,
    pixart: new URL("./model-brands/pixart.webp", scriptUrl).href,
    playground: new URL("./model-brands/playground.webp", scriptUrl).href,
    piper: new URL("./model-brands/piper-tts.png", scriptUrl).href,
    kokoro: new URL("./model-brands/kokoro.webp", scriptUrl).href,
    f5: new URL("./model-brands/f5-tts.webp", scriptUrl).href,
    coqui: "https://raw.githubusercontent.com/coqui-ai/TTS/dev/images/coqui-log-green-TTS.png",
    fishaudio: "https://cdn-avatars.huggingface.co/v1/production/uploads/63124e13b843665ddc69837a/OwWIs3RNzXAdv4aSrV_xQ.png"
  };
  function decorateCard(card) {
    if (!card || !card.classList) return;
    const brandClass = Array.from(card.classList).find(name => name.startsWith("brand-"));
    if (!brandClass) return;
    const brand = brandClass.slice(6), source = localAssets[brand];
    if (!source) return;
    const mark = card.querySelector(".model-brand-mark");
    if (!mark) return;
    if (brand === "f5") { mark.style.background = "#f2f2f2"; mark.style.borderRadius = "50%"; }
    let logo = mark.querySelector("img.model-brand-logo");
    if (!logo) {
      logo = document.createElement("img");
      logo.className = "model-brand-logo"; logo.alt = "";
      logo.loading = "lazy"; logo.decoding = "async";
      mark.replaceChildren(logo);
    }
    if (brand === "piper") logo.style.filter = "none";
    if (logo.dataset.localBrandAsset === brand) return;
    logo.dataset.localBrandAsset = brand; logo.src = source;
  }
  function scan(root) {
    if (!root || root.nodeType !== 1) return;
    if (root.matches(".model-store-card")) decorateCard(root);
    root.querySelectorAll(".model-store-card").forEach(decorateCard);
  }
  function init() {
    scan(document.documentElement);
    const observer = new MutationObserver(records => {
      for (const record of records) for (const node of record.addedNodes) scan(node);
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once: true });
  else init();
})();
