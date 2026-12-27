"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const developmentAgentPack = fs.readFileSync(path.join(root, "agent", "development_agent_pack.py"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");
const library = fs.readFileSync(path.join(root, "pages", "library.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const libraryCssStart = css.indexOf("/* Generated files library — aligned");
const libraryCssEnd = css.indexOf("/* llama.cpp adaptive local executor", libraryCssStart);
assert.ok(libraryCssStart >= 0 && libraryCssEnd > libraryCssStart, "library CSS section boundaries must remain discoverable");
const libraryStyles = css.slice(libraryCssStart, libraryCssEnd);

assert.match(app, /MODEL_PULL_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/models\/pull"/);
assert.match(app, /function setupModelStore\(/);
const modelStoreRendererStart = app.indexOf("function setupModelStore(){");
const mediaModelCatalogStart = app.indexOf("\nconst MEDIA_MODEL_CATALOG", modelStoreRendererStart);
const modelStoreRenderer = app.slice(modelStoreRendererStart, mediaModelCatalogStart);
assert.match(modelStoreRenderer,
  /const filtered=MODEL_STORE_CATALOG\.filter\(item=>\{[\s\S]*?\}\)\.sort\(\(a,b\)=>\{[\s\S]*?aVram-bVram;\s*\}\);/,
  "quick catalog results must be sorted by estimated VRAM ascending after search filtering");
assert.doesNotMatch(app, /function createModelGuidanceBox\(/, "legacy verbose card builder must stay removed");
assert.match(app, /function appendModelGuidanceMeta\(/);
assert.match(app, /getModelRuntimeGuidance\("ollama"/);
assert.match(app, /getModelRuntimeGuidance\("universal",item\)/);
for (const name of ["qwen2.5-coder:3b", "starcoder2:3b", "deepseek-coder:1.3b"]) {
  assert.ok(app.includes('name:"' + name + '"'), name + " must be installable from the local Ollama catalog");
}
const additionalOllamaModels = [
  "qwen2.5-coder:1.5b","qwen2.5-coder:7b","starcoder2:7b","granite-code:3b",
  "yi-coder:1.5b","phi4-mini:3.8b","llama3.2:3b","qwen3:8b",
  "hf.co/souvik-biswas/qwen-frontend-0.8b-gguf",
  "hf.co/JetBrains/Mellum-4b-sft-python-gguf:Q8_0",
  "hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q6_K",
  "hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q8_0",
  "hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q4_K_M",
  "hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q5_K_M",
  "hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q6_K_L",
  "hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q4_K_M",
  "hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q5_K_M",
  "hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q6_K",
  "hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q6_K_L",
  "hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q8_0",
  "hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q4_K_M",
  "hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q5_K_M",
  "hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q6_K",
  "hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q6_K_L",
  "hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q8_0",
  "sqlcoder:7b","codegemma:2b","stable-code:3b","codeqwen:7b","deepcoder:1.5b","magicoder:7b",
  "gpt-oss:20b",
  "nanbeige/Nanbeige4.3-3B:q6_k","nanbeige/Nanbeige4.3-3B:q4_k_m",
  "gemma4:e4b-it-q4_K_M","granite4.2:8b",
  "oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU","qwen3.5:4b"
];
for (const name of ["gemma4:e4b-it-q4_K_M","granite4.2:8b","oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU","qwen3.5:4b"]) {
  assert.ok(app.includes('name:"' + name + '"'), name+" must be present in the quick-install Store catalog");
}
assert.match(app,/Equipe IAlocal · 5 especialistas/,"the five-model package must have one virtual Chat selector label");
assert.match(app,/development_agent_pack|agent-pack/,"Chat must recognize the virtual package backend");
for (const name of additionalOllamaModels) {
  assert.ok(app.includes('name:"' + name + '"'), name + " must be available in the local Ollama catalog");
}
const gptOssEntry = app.split("\n").find(line => line.includes('name:"gpt-oss:20b"'));
assert.ok(gptOssEntry, "gpt-oss:20b must be present in the Ollama store catalog");
for (const [field, label] of [
  ['brand:"openai"', "OpenAI brand identity"],
  ['parameters:"20,9B total · 3,6B ativos/token"', "total and active parameter counts"],
  ['architecture:"Transformer MoE · 24 camadas"', "MoE architecture"],
  ['downloadSizeLabel:"14 GB · MXFP4"', "official Ollama artifact size"],
  ['maxContextTokens:131072', "128K context"],
  ['license:"Apache License 2.0"', "Apache 2.0 license"],
  ['ramGb:12.8,vramGb:12.8,cpuFallback:true', "memory and CPU-offload estimates"],
  ['contextTokens:4096', "conservative initial context"]
]) {
  assert.ok(gptOssEntry.includes(field), "gpt-oss:20b must declare " + label);
}
assert.ok(gptOssEntry.includes("https://ollama.com/library/gpt-oss"), "the entry must link to the official Ollama tag");
assert.ok(gptOssEntry.includes("parâmetros ativos não representa"), "the description must distinguish active parameters from total weight footprint");

for (const [id, quantization, size, ram, vram, kv] of [
  ["nanbeige/Nanbeige4.3-3B:q6_k","Q6_K","3.47 GiB",6.5,4.8,"K q8_0 / V q5_1"],
  ["nanbeige/Nanbeige4.3-3B:q4_k_m","Q4_K_M","2.60 GiB",5.0,3.5,"K q5_1 / V q5_1"]
]) {
  const entry = app.split("\n").find(line => line.includes('name:"' + id + '"'));
  assert.ok(entry, id + " must have a dedicated store entry");
  for (const [field, label] of [
    ['developer:"Nanbeige LLM Lab"', "publisher"],
    ['architecture:"Looped Transformer"', "architecture"],
    ['parameters:"3B · parâmetros não-embedding"', "parameter count"],
    ['maxContextTokens:524288', "512K published maximum context"],
    ['license:"Apache-2.0"', "Apache 2.0 license"],
    ['contextTokens:8192', "conservative catalog context baseline"],
    ['amdBackendUnverified:true', "explicit unverified AMD backend"],
    ['ramGb:' + ram + ',vramGb:' + vram, "hardware estimates"]
  ]) {
    assert.ok(entry.includes(field), id + " must declare " + label);
  }
  assert.ok(entry.includes('variant:"GGUF ' + quantization), id + " must expose its quantization");
  assert.ok(entry.includes('downloadSizeLabel:"' + size + ' · GGUF ' + quantization), id + " must expose the published file size");
  assert.ok(entry.includes("https://ollama.com/nanbeige/Nanbeige4.3-3B"), id + " must link to the official Ollama model");
  assert.ok(entry.includes("https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF"), id + " must link to the official GGUF repository");
  assert.ok(entry.includes("KV alvo " + kv), id + " must document the published quantized KV target");
}
assert.match(app, /item\.maxContextTokens\?/,
  "model details must show the published maximum context separately from the safe initial context");
assert.match(app, /category:"Programação",task:"Geração e correção de código"/);
assert.match(app, /category:"Programação",task:"Completar código · Fill-in-the-Middle"/);
assert.match(app, /downloadId:"piper-cadu-medium"/);
assert.match(app, /downloadId:"dreamshaper-8-lcm"/);
assert.match(app, /downloadId:"realistic-vision-v6"/);
assert.match(app, /addSpec\("RAM necessária",options\.ramValue\)/);
assert.match(app, /addSpec\("GPU \/ VRAM",options\.vramValue\)/);
assert.doesNotMatch(app, /Download estimado/, "download-size details stay out of the compact shared card");
assert.match(app, /function setupUniversalCatalog\(/);
assert.match(app, /item\.voice_count\?Number\(item\.voice_count\)/,
  "universal catalog details must expose official voice counts such as Kokoro's 54 packs");
assert.match(app, /item\.voice_languages\?\.length\?/,
  "universal catalog details must expose the model's published voice languages");
assert.match(app, /item\.runtime_note\|\|\"\"/,
  "universal catalog details must distinguish upstream checkpoint from the validated local runtime");
const universalRendererStart = app.indexOf("function setupUniversalCatalog(){");
const universalRendererEnd = app.indexOf("\nfunction setupMediaModelCatalog(){", universalRendererStart);
const universalRenderer = app.slice(universalRendererStart, universalRendererEnd);
assert.ok(universalRenderer.includes("createStoreModelCard({"), "universal cards must use the shared card constructor");
assert.ok(app.includes('const base="http://127.0.0.1:47653/v1/catalog"'));
assert.ok(app.includes('request("/scan"'));
assert.ok(app.includes('request("/models?"'));
assert.ok(store.includes('id="universalCatalogScan"'));
const mediaNoticeIndex = store.indexOf('class="model-fit-guide media-catalog-notice"');
const storeFooterIndex = store.indexOf("<footer>");
const bottomAccordionsIndex = store.indexOf('class="store-bottom-accordions"');
const ollamaAccordionIndex = store.indexOf('id="modelStoreCustomAccordion"');
const specializedAccordionIndex = store.indexOf('id="mediaDownloadsAccordion"');
const universalAccordionIndex = store.indexOf('id="universalCatalogAccordion"');
assert.ok(bottomAccordionsIndex > mediaNoticeIndex && bottomAccordionsIndex < storeFooterIndex,
  "the three advanced store panels must be grouped at the bottom");
assert.ok(ollamaAccordionIndex < specializedAccordionIndex && specializedAccordionIndex < universalAccordionIndex,
  "Ollama install, specialized downloads, and universal catalog must be grouped in that order");
for (const id of ["modelStoreCustomAccordion", "mediaDownloadsAccordion", "universalCatalogAccordion"]) {
  const index = store.indexOf('id="' + id + '"');
  const tagStart = store.lastIndexOf("<details", index);
  const tag = store.slice(tagStart, store.indexOf(">", tagStart));
  assert.ok(tagStart >= 0 && !/\bopen(?:[ >])/.test(tag), id + " must start collapsed");
}
assert.ok(store.includes('id="modelStoreCustomForm"') && store.includes('id="modelPullProgress"'),
  "moving the Ollama panel must preserve its form and progress controls");
const downloadCenterIndex=store.indexOf('id="storeDownloadCenter"');
const downloadCenterEnd=store.indexOf("</section>",downloadCenterIndex);
const downloadCenterMarkup=store.slice(downloadCenterIndex,downloadCenterEnd);
const workspaceCloseIndex=store.indexOf("</main></div>");
const appShellCloseIndex=store.indexOf("</div>\n<script",downloadCenterEnd);
assert.ok(downloadCenterIndex>workspaceCloseIndex&&downloadCenterEnd>downloadCenterIndex&&appShellCloseIndex>downloadCenterEnd,
  "the download center must be a separate app-shell layer outside the blurred workspace");
assert.ok(downloadCenterMarkup.includes('id="modelPullProgress"')&&downloadCenterMarkup.includes('id="mediaDownloadJobs"'),
  "Ollama and specialized download progress must share the visible download center");
assert.ok(!store.slice(bottomAccordionsIndex,storeFooterIndex).includes('id="modelPullProgress"'),
  "Ollama progress must not remain hidden in the collapsed installer accordion");
assert.ok(!store.slice(bottomAccordionsIndex,storeFooterIndex).includes('id="mediaDownloadJobs"'),
  "specialized progress jobs must not remain inside the collapsed downloads accordion");
assert.match(app,/if\(downloadCenter\)downloadCenter\.hidden=false/);
assert.match(app,/if\(center\)center\.hidden=false/);
assert.match(app,/aria-valuenow/);
assert.match(css,/\.store-download-center/);
assert.ok(store.includes('id="mediaDownloadToken"') && store.includes('id="mediaDownloadJobs"'),
  "moving specialized downloads must preserve token and transfer controls");
assert.ok(app.includes("if(customAccordion)customAccordion.open=true"),
  "starting an Ollama installation from the identifier form or quick catalog should reveal its progress panel");
assert.ok(app.includes("if(downloadsAccordion)downloadsAccordion.open=true"),
  "starting or recovering a specialized download should reveal its progress panel");
assert.ok(app.includes("downloadsSummaryCount.textContent"),
  "specialized download status should be reflected in its collapsed summary");
assert.ok(universalAccordionIndex > mediaNoticeIndex && universalAccordionIndex < storeFooterIndex,
  "the universal catalog must appear after specialized catalogs at the bottom of the store");
assert.ok(store.includes('<details id="universalCatalogAccordion"'),
  "the universal catalog must be a collapsible details panel");
assert.ok(store.includes('<summary class="universal-catalog-accordion-summary"'),
  "the compact summary must be the visible collapsed entry point");
const universalAccordionTagStart = store.lastIndexOf("<details", universalAccordionIndex);
const universalAccordionTag = store.slice(universalAccordionTagStart, store.indexOf(">", universalAccordionTagStart));
assert.ok(universalAccordionTagStart >= 0 && !/\bopen(?:[ >])/.test(universalAccordionTag),
  "the universal catalog must start collapsed");
assert.ok(store.includes('id="universalCatalogSummaryCount"'),
  "the collapsed summary must expose the catalog count or scan state");
assert.ok(app.includes('summaryCount.textContent=total.toLocaleString("pt-BR")+" modelos catalogados"'),
  "the collapsed summary count must stay synchronized with the catalog");
assert.ok(app.includes('if(data?.active_job&&universalAccordion)universalAccordion.open=true'),
  "an already-running scan should open the catalog automatically after reload");
assert.ok(css.includes(".universal-catalog-accordion-summary"),
  "the universal catalog compact summary must have dedicated styles");
assert.ok(css.includes(".universal-catalog-accordion[open] .universal-catalog-chevron"),
  "the accordion indicator must reflect its expanded state");
assert.ok(store.includes('id="universalCatalogList"'));
assert.ok(store.includes('id="universalCatalogCategory"'));
assert.ok(store.includes('id="universalCatalogProgress"'), "the universal catalog must contain a progress panel");
assert.ok(store.includes('role="progressbar"'), "the progress indicator must be accessible");
assert.ok(app.includes("function renderScanProgress(data)"));
assert.ok(app.includes('progress.records_seen??progress.seen'));
assert.ok(app.includes("async function monitorScan(initial)"));
assert.ok(app.includes("if(data?.active_job&&!scanPolling)"), "an active scan must resume monitoring after a page reload");
assert.ok(css.includes(".universal-catalog-progress-track.is-indeterminate"), "unlimited scans must use indeterminate progress animation");
assert.ok(css.includes("@media(prefers-reduced-motion:reduce)"), "progress animation must respect reduced-motion preference");
assert.match(app, /sources:\["huggingface"\]/);
assert.match(app, /model-store-card-horizontal/);
assert.match(app, /modelDetailDescription/);
assert.match(app, /model-store-card-details/);
assert.ok(app.includes("function formatModelParameterCount("));
assert.ok(app.includes('formatStoreCardMemory(ram,item.requirement_confidence==="estimated")'));
assert.ok(app.includes("function getModelCompatibilityGuidance("));
assert.ok(app.includes("formatCompatibilityGuidance(result,requirements,confidence)"));
assert.ok(app.includes('guidance&&guidance.processingLabel?"Processamento: "+guidance.processingLabel:""'), "processing details remain available in accessible status text");
assert.ok(app.includes('cpuFallback:req.cpu_fallback===true'));
assert.match(app, /O catálogo ainda não conseguiu estimar os requisitos de memória deste registro/);
assert.match(app, /appendModelBrandVisual\(mark,brand\)/);
assert.match(store, /organizações oficiais reconhecidas/);
assert.match(app, /function groupInventoryModels\(/);
assert.match(app, /Origem: /);
assert.match(app, /ollama_model_download_in_progress/);
const groupStart = app.indexOf("function groupInventoryModels(models){");
const groupEnd = app.indexOf("\nfunction renderModels(data){", groupStart);
assert.ok(groupStart >= 0 && groupEnd > groupStart, "logical model grouping helper must be present");
const groupInventoryModels = new Function(app.slice(groupStart, groupEnd) + "\nreturn groupInventoryModels;")();
const groupedArtifacts = groupInventoryModels([
  {name:"pytorch_model.fp16.bin",source:"model-file",relative_path:"Downloads/Image/stable-diffusion-1-5/text_encoder/pytorch_model.fp16.bin",path:"/AI/Models/Downloads/Image/stable-diffusion-1-5/text_encoder/pytorch_model.fp16.bin",size_bytes:100},
  {name:"diffusion_pytorch_model.fp16.bin",source:"model-file",relative_path:"Downloads/Image/stable-diffusion-1-5/unet/diffusion_pytorch_model.fp16.bin",path:"/AI/Models/Downloads/Image/stable-diffusion-1-5/unet/diffusion_pytorch_model.fp16.bin",size_bytes:200}
]);
assert.equal(groupedArtifacts.length, 1, "weight files from one model directory should be shown as one logical model");
assert.equal(groupedArtifacts[0].display_name, "stable-diffusion-1-5");
assert.equal(groupedArtifacts[0].artifact_count, 2);
assert.equal(groupedArtifacts[0].size_bytes, 300);

assert.match(app, /MODEL_STORE_CATALOG/);
assert.match(app, /MEDIA_MODEL_CATALOG/);
assert.match(app, /setupMediaModelCatalog/);
assert.equal((app.match(/\{name:"(?:Piper TTS · Cadu pt-BR|Piper TTS · Edresson pt-BR|Piper TTS · Faber pt-BR|Kokoro TTS · pf_dora|Kokoro TTS · pm_alex|Kokoro TTS · pm_santa|Qwen3-TTS 0.6B Base)"/g)||[]).length,7,"the seven TTS catalog entries must exist (six managed and one informational)");
assert.equal((app.match(/\{name:"(?:Stable Diffusion 1\.5|DreamShaper 8 LCM|Realistic Vision V6\.0|SDXL Turbo|PixArt-Alpha|Stable Diffusion XL 1\.0|PixArt-Sigma|Playground v2\.5|FLUX\.1 Schnell|FLUX\.1 Dev|Stable Diffusion 3\.5 Medium)"/g)||[]).length,11,"all eleven image entries must exist");
const mediaRendererStart = app.indexOf("function setupMediaModelCatalog(){");
const mediaRendererEnd = app.indexOf("\nfunction setupLibrary(){", mediaRendererStart);
assert.ok(mediaRendererStart >= 0 && mediaRendererEnd > mediaRendererStart);
assert.match(app.slice(mediaRendererStart, mediaRendererEnd), /Ver fonte oficial/,
  "media models without a managed download must expose their official source");
assert.match(app.slice(mediaRendererStart, mediaRendererEnd), /sourceUrl\.protocol===\"https:\"/,
  "official source actions must be restricted to HTTPS");
assert.match(app.slice(mediaRendererStart, mediaRendererEnd), /Download não habilitado/,
  "unsupported media cards must keep a visible disabled action");
assert.match(store, /mediaHardwareProfile/);
assert.ok(store.includes("media-model-compatibility.js"));
assert.match(app, /const downloadUrl="http:\/\/127\.0\.0\.1:47653\/v1\/models\/media\/download"/);
assert.match(app, /const jobsUrl="http:\/\/127\.0\.0\.1:47653\/v1\/models\/media\/downloads"/);
assert.match(app, /downloadId:"kokoro-82m"/);
assert.match(app, /downloadId:"flux-1-dev"/);
assert.match(store, /mediaDownloadToken/);
assert.match(store, /mediaDownloadJobs/);
assert.match(agent, /\/v1\/models\/media\/download/);
assert.match(agent, /\/v1\/models\/media\/cancel/);

assert.match(store, /ttsModelList/);
assert.match(store, /imageModelList/);
assert.match(store, /mediaModelSearch/);
assert.match(store, /compat-engine-0.2.0/);
assert.match(store, /Os botões Baixar modelo transferem snapshots/);
assert.match(app, /MODEL_FIT_LABELS/);
assert.match(app, /MODEL_BRAND_ICONS/);
assert.match(app, /MODEL_FAMILY_BRANDS/);
assert.match(app, /item\.brand\|\|MODEL_FAMILY_BRANDS\[item\.family\]/);
for (const family of ["Qwen", "Gemma", "Llama", "DeepSeek", "Nomic"]) {
  assert.match(app, new RegExp(family + ':"'));
}
assert.match(app, /model-brand-logo/);
assert.doesNotMatch(app, /MODEL_BRAND_LABELS/);
assert.match(store, /compat-engine-0.2.0/);
assert.match(app, /requirements:\{ramGb:/);
assert.match(app, /evaluateModelFit\(fitRequirements,hardwareProfile\)/);
assert.doesNotMatch(app, /fit:"(?:green|yellow|red)"/, "Ollama catalog must not hardcode compatibility badges");
assert.match(app, /Compatível · estimativa/);
assert.match(app, /\["Quantização",fitRequirements\.quantization\]/, "quantization remains available in model details");
assert.match(app, /\["Contexto-base",fitRequirements\.contextTokens/, "base context remains available in model details");
assert.match(app, /hardwareProfile=compatibility\.normalizeHardware\(null\)/);
assert.match(app, /subscribeHardware\(updateStoreHardware\)/);
assert.match(store, /model-fit-guide/);
assert.doesNotMatch(store, /RX 5700 XT 8 GB/, "store must not hardcode one user machine");
assert.match(store, /id="modelStoreHardwareProfile"/);
assert.match(app, /function setupLibrary\(/);
assert.match(app, /indexedDB\.open\(GENERATED_LIBRARY_DB,1\)/);
assert.match(app, /await saveGeneratedFilesToLibrary\(libraryFiles,activeConversation,assistant\.generatedAt,/);
assert.match(app, /artifactEditRequested\?files\.filter\(file=>file\.edit\?\.mode==="surgical"\):files/);
assert.match(app, /normalized\.generatedAt=Number\(item\.generatedAt\)/);
assert.match(agent, /def validate_ollama_model_name/);
assert.match(agent, /def ollama_pull_model/);
assert.match(agent, /"\/v1\/models\/pull"/);
for (const id of ["modelStoreList", "modelStoreCustomForm", "modelPullProgress"]) {
  assert.ok(store.includes('id="' + id + '"'), "store page must contain " + id);
}
for (const id of ["generatedLibraryList", "generatedLibrarySearch", "generatedLibraryFilter", "generatedLibrarySort", "generatedLibraryClear", "generatedLibraryCount", "generatedLibraryBytes"]) {
  assert.ok(library.includes('id="' + id + '"'), "library page must contain " + id);
}
for (const file of ["index.html", "pages/chat.html", "pages/models.html", "pages/setup.html"]) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  assert.match(html, /data-page-link="store"/, file + " must link to the model store");
  assert.match(html, /data-page-link="library"/, file + " must link to the generated library");
}


const navigationStart=app.indexOf("function makeModelCardNavigable(card,href,label){");
const navigationEnd=app.indexOf("\nfunction setupModelStore(){",navigationStart);
assert.ok(navigationStart>=0&&navigationEnd>navigationStart,"shared model-card navigation helper must exist");
const navigationSource=app.slice(navigationStart,navigationEnd);
let destination="";
class FakeElement{
  constructor(kind){this.kind=kind;}
  closest(selector){return selector.split(",").includes(this.kind)?this:null;}
}
const fakeWindow={location:{set href(value){destination=value;},get href(){return destination;}}};
const makeNavigable=new Function("Element","window",navigationSource+";return makeModelCardNavigable;")(FakeElement,fakeWindow);
function fakeCard(){
  const listeners={},attributes={};
  return {
    listeners,attributes,
    classList:{values:[],add(value){this.values.push(value);}},
    setAttribute(name,value){attributes[name]=value;},
    addEventListener(name,callback){listeners[name]=callback;}
  };
}
const card=fakeCard();
makeNavigable(card,"model.html?kind=universal&id=qwen","Qwen model");
assert.equal(card.attributes.role,"group");
assert.equal(card.attributes.tabindex,"0");
assert.ok(card.classList.values.includes("model-card-navigable"));
destination="";
card.listeners.click({target:new FakeElement("span")});
assert.equal(destination,"model.html?kind=universal&id=qwen","clicking the card content must open model details");
destination="";
card.listeners.click({target:new FakeElement("button")});
assert.equal(destination,"","the download button must keep its own action");
card.listeners.click({target:new FakeElement("a")});
assert.equal(destination,"","the direct-download and arrow links must keep their own destinations");
let prevented=false;
card.listeners.keydown({target:card,key:"Enter",preventDefault(){prevented=true;}});
assert.equal(destination,"model.html?kind=universal&id=qwen","Enter on the focused card must open its details");
assert.equal(prevented,true);
destination="";
card.listeners.keydown({target:new FakeElement("button"),key:"Enter",preventDefault(){}});
assert.equal(destination,"","keyboard activation of the download button must not navigate the card");

const sharedCardStart=app.indexOf("function createStoreModelCard(options={})");
const sharedCardEnd=app.indexOf("function getModelRuntimeGuidance(",sharedCardStart);
const sharedCardSource=app.slice(sharedCardStart,sharedCardEnd);
assert.match(sharedCardSource,/if\(options\.detailsHref\)makeModelCardNavigable\(card,details\.href,options\.name\|\|"modelo"\)/,
  "card details navigation must be centralized in the shared card constructor");
for (const [start,end,kind] of [
  ["function setupModelStore(){","const MEDIA_MODEL_CATALOG","ollama"],
  ["function setupUniversalCatalog(){","function setupMediaModelCatalog(){","universal"],
  ["function setupMediaModelCatalog(){","function setupLibrary(){","media"]
]) {
  const from=app.indexOf(start),to=app.indexOf(end,from),region=app.slice(from,to);
  assert.ok(from>=0&&to>from,kind+" renderer must exist");
  assert.ok(region.includes('detailsHref:"model.html?kind='+kind),kind+" cards must provide their details destination");
}
assert.match(fs.readFileSync(path.join(root,"assets","app.css"),"utf8"),/\.model-card-navigable:focus-visible/);

const libraryRendererStart=app.indexOf("function setupLibrary(){");
const libraryRendererEnd=app.indexOf("\nasync function initialize()",libraryRendererStart);
assert.ok(libraryRendererStart>=0&&libraryRendererEnd>libraryRendererStart,"generated-file library renderer must exist");
const libraryRenderer=app.slice(libraryRendererStart,libraryRendererEnd);
assert.match(libraryRenderer,/generatedLibrarySort/,"library sorting control must be wired");
assert.match(libraryRenderer,/sortBy==="largest"/,"library must support largest-first sorting");
assert.match(libraryRenderer,/new TextEncoder\(\)\.encode/,"file size must use UTF-8 byte length");
assert.match(libraryRenderer,/generatedLibrarySort/,"library sorting control must be wired");
assert.match(libraryRenderer,/sortBy==="largest"/,"library must support largest-first sorting");
assert.match(libraryRenderer,/new TextEncoder\(\)\.encode/,"file size must use UTF-8 byte length");
assert.match(libraryRenderer,/library-file-details/,"file metadata and content must be progressively disclosed");
assert.match(libraryRenderer,/function sanitizeHtmlPreviewSource\(source,\{interactive=false\}=\{\}\)/,"HTML preview must expose explicit static and interactive sanitization modes");
assert.match(libraryRenderer,/const scriptBlocks=\[\]/,"Interactive sanitization must protect script contents from markup-attribute rewriting");
assert.match(libraryRenderer,/IALOCAL_PREVIEW_SCRIPT_BLOCK_/,"Protected script blocks must be restored after HTML attribute sanitization");
assert.match(libraryRenderer,/function sanitizePreviewCss\(value\)/,"HTML preview CSS must strip remote imports and URL references");
assert.match(libraryRenderer,/function buildHtmlPreviewDocument\(source,\{interactive=false,assets=new Map\(\)\}=\{\}\)/,"HTML preview document builder must receive isolated mode and local assets");
assert.match(libraryRenderer,/HTML_PREVIEW_VIEWPORT_WIDTH=1600/,"HTML preview must use a desktop-width viewport");
assert.match(libraryRenderer,/HTML_PREVIEW_VIEWPORT_HEIGHT=900/,"HTML preview must use a desktop-height viewport");
assert.match(libraryRenderer,/content="width=1600,initial-scale=1"/,"HTML preview document must enforce the desktop viewport width");
assert.match(libraryRenderer,/body\{position:fixed!important;inset:0!important;box-sizing:border-box!important;width:100vw!important;height:100vh!important/,"HTML preview body must be anchored to the entire iframe viewport");
assert.match(libraryRenderer,/background-attachment:fixed!important;background-position:center center!important;background-size:cover!important;background-repeat:no-repeat!important/,"HTML preview body backgrounds must cover the complete viewport");
assert.match(libraryRenderer,/HTML_PREVIEW_MAX_BYTES=256\*1024/,"HTML preview must have a fixed content budget");
assert.match(libraryRenderer,/HTML_PREVIEW_ASSET_MAX_BYTES=256\*1024/,"Bundled local assets must have a separate byte budget");
assert.match(libraryRenderer,/function buildPreviewAssetMap\(file,libraryFiles\)/,"Local assets must be scoped to the source conversation");
assert.match(libraryRenderer,/function inlineLocalPreviewAssets\(source,assets\)/,"Sibling CSS and JavaScript must be embedded without network requests");
assert.match(libraryRenderer,/application\/x-ialocal-preview-script/,"Local JavaScript must remain inert until the sandbox document has parsed");
assert.match(libraryRenderer,/runBundledScripts=\(\)=>/,"Fullscreen preview must activate bundled scripts after parsing the HTML document");
assert.match(libraryRenderer,/placeholder\.replaceWith\(executable\)/,"Bundled scripts must execute as isolated script elements without HTML parser injection");
assert.match(libraryRenderer,/function previewBackgroundCoverBootstrap\(\)/,"Fullscreen preview must extend large nested backgrounds to the root viewport");
assert.match(libraryRenderer,/runBundledScripts\(\);apply\(\);document\.addEventListener\('keydown'/,"Fullscreen preview must apply its background immediately before installing the isolated Escape bridge");
assert.match(libraryRenderer,/root\.style\.setProperty\('background-size','cover','important'\)/,"Detected page background must cover the complete viewport");
assert.match(libraryRenderer,/script-src 'unsafe-inline'/,"Fullscreen preview must execute inline and bundled scripts");
assert.match(libraryRenderer,/script-src-attr 'unsafe-inline'/,"Fullscreen preview must allow local DOM event handlers inside the sandbox");
assert.doesNotMatch(libraryRenderer,/allow-same-origin/,"Interactive preview must never share the IAlocal origin");

assert.match(libraryRenderer,/function createHtmlFilePreview\(file,filename,libraryFiles\)/,"HTML previews must resolve sibling assets from the same conversation");
assert.match(libraryRenderer,/function createHtmlPreviewFrame\(source,filename,className,loading="lazy",options=\{\}\)/,"Thumbnail and fullscreen views must share the same configurable frame factory");
assert.match(libraryRenderer,/function openHtmlPreviewFullscreen\(filename,trigger,source,assets\)/,"Fullscreen preview must receive local same-conversation assets");
assert.match(libraryRenderer,/event\.source!==frame\.contentWindow/,"Preview close messages must be accepted only from the active iframe");
assert.match(libraryRenderer,/ialocal-preview-close/,"Escape inside the isolated preview must close its parent dialog through a restricted message");
assert.match(libraryRenderer,/dialog\.showModal\(\)/,"Fullscreen preview must use a native modal dialog");
assert.match(libraryRenderer,/close\.addEventListener\("click",\(\)=>dialog\.close\(\)\)/,"Fullscreen preview must expose a working close button");
assert.match(libraryRenderer,/if\(trigger\?\.isConnected\)trigger\.focus\(\{preventScroll:true\}\)/,"Closing fullscreen preview must restore focus to its trigger");
assert.match(libraryRenderer,/preview\.setAttribute\("role","button"\)/,"HTML thumbnail must be an accessible button-like trigger");
assert.match(libraryRenderer,/event\.key!=="Enter"&&event\.key!==" "/,"HTML thumbnail must support Enter and Space keyboard activation");
assert.match(libraryRenderer,/script-src 'none'/,"HTML preview must disable scripts with CSP");
assert.match(libraryRenderer,/connect-src 'none'/,"HTML preview must disable network connections with CSP");
assert.match(libraryRenderer,/frame\.setAttribute\("sandbox",interactive\?"allow-scripts":""\)/,"Only fullscreen previews may execute scripts, without same-origin permission");
assert.match(libraryRenderer,/frame\.setAttribute\("loading",loading\)/,"Shared preview frames must accept a loading policy");
assert.match(libraryRenderer,/className,loading="lazy"/,"HTML thumbnails must default to lazy loading");
assert.match(libraryRenderer,/createHtmlPreviewFrame\(source,filename,"library-preview-dialog-frame","eager",\{interactive:true,assets\}\)/,"Fullscreen preview must load immediately with its interactive sandbox and local assets");
assert.match(libraryRenderer,/row\.appendChild\(createHtmlFilePreview\(file,filename,files\)\)/,"HTML preview must receive the same-conversation asset collection");
assert.match(libraryRenderer,/summary\.textContent="Mostrar detalhes"/,"advanced details must use the Roadmap disclosure label");
assert.match(libraryRenderer,/downloadChatCodeFile/,"download behavior must remain available");
assert.match(libraryRenderer,/deleteGeneratedLibraryFile/,"single-file deletion must remain available");
assert.match(app,/function generatedLibraryTombstoneId\(id\)/,"Library deletions must have stable tombstone identities");
assert.match(app,/libraryTombstone:true/,"Deleted file tombstones must persist in IndexedDB");
assert.match(app,/if\(preserveDeleted&&tombstoneRequest\.result\)return/,"Legacy history migration must not restore files explicitly deleted from the library");
assert.match(app,/saveGeneratedFilesToLibrary\(message\.files,conversation,message\.generatedAt,\{\},\s*\{preserveDeleted:true\}\)/,"Chat-history migration must preserve library deletion decisions");
assert.match(app,/filter\(file=>!file\?\.libraryTombstone\)/,"Library listing must hide internal deletion tombstones");
assert.match(libraryRenderer,/const totalLabel=files\.length===1\?"arquivo":"arquivos"/,"Filtered library counts must use singular grammar when one file is stored");
assert.match(libraryRenderer,/clearGeneratedLibrary/,"clear-library behavior must remain available");
assert.match(css,/\.panel\{min-width:0;padding:20px 22px;border:1px solid var\(--line\)/,"library must inherit the shared panel surface");
assert.match(css,/\.library-file-row\{position:relative;display:grid;grid-template-columns:minmax\(0,1fr\) auto/,"files must use an independent list row layout");
assert.match(css,/\.library-file-list\{position:relative;display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/,"library files must use two columns on wide screens with a centered divider anchor");
assert.match(css,/@media\(max-width:1024px\)\{\s*\.library-file-list\{grid-template-columns:minmax\(0,1fr\)\}/,"library must return to one column on narrower screens");
assert.match(css,/\.library-action-delete/,"delete action must remain distinguishable");
assert.match(css,/\.library-file-preview-canvas\{position:relative;container-type:inline-size;width:min\(266\.6667px,100%\);aspect-ratio:16\/9/,"HTML preview must be a compact 16:9 desktop thumbnail");
assert.match(css,/\.library-preview-dialog\{[\s\S]*?width:calc\(100vw - 24px\);height:calc\(100vh - 24px\)/,"Fullscreen preview dialog must fill the available viewport");
assert.match(css,/\.library-preview-dialog-close\{[\s\S]*?min-height:34px/,"Fullscreen preview must have a visible close control");
assert.match(css,/\.library-preview-dialog-frame\{[^}]*pointer-events:auto/,"Fullscreen iframe must accept pointer interaction");
assert.match(css,/\.library-preview-dialog-canvas\{[\s\S]*?aspect-ratio:16\/9/,"Fullscreen preview must preserve the desktop viewport aspect ratio");
assert.match(css,/@media\(prefers-reduced-motion:reduce\)\{\s*\.library-file-preview,.library-preview-dialog/,"Fullscreen transition must respect reduced motion");
assert.match(css,/\.library-file-preview-frame\{position:absolute;top:0;left:0;display:block;width:1600px;height:900px/,"HTML preview iframe must retain a full desktop viewport before scaling");
assert.match(css,/transform:scale\(min\(\.1666667,calc\(100cqw \/ 1600px\)\)\)/,"HTML preview must scale the complete desktop viewport into its thumbnail");
assert.match(css,/\.library-file-list\{position:relative;display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\);column-gap:36px;row-gap:18px/,"Two-column library items must have more visual separation and a divider anchor");
assert.match(css,/\.library-file-list::before\{content:"";position:absolute;z-index:1;top:0;bottom:0;left:calc\(50% - \.5px\);width:1px;background:var\(--line\);pointer-events:none\}/,"The two-column grid must own a continuous centered divider");
assert.match(css,/@media\(max-width:1024px\)\{\s*\.library-file-list\{grid-template-columns:minmax\(0,1fr\)\}\s*\.library-file-list::before\{display:none\}/,"The centered divider must disappear when the library becomes one column");
assert.doesNotMatch(libraryStyles,/radial-gradient|linear-gradient/,"library must not add decorative gradients");
assert.match(css,/@media\(prefers-reduced-motion:reduce\)/,"library interactions must respect reduced-motion preference");

assert.match(app,/function extractChatCodeArtifacts\(markdown\)/,
  "Markdown-generated files must use the shared artifact extractor");
assert.match(app,/const markdownArtifacts=codeBlockRequested\?extractChatCodeArtifacts\(result\.content\):\[\]/,
  "only explicit code-generation requests may be extracted from normal Chat responses");
assert.ok(app.includes("assistantMessage.artifactIntent=true"),
  "normal Chat file generations must be marked for recovery and editing");
assert.ok(app.includes("assistantMessage.files=markdownArtifacts"),
  "normal Chat file generations must enter the same files[] contract as structured generations");
assert.ok(app.includes("saveGeneratedFilesToLibrary(markdownArtifacts,activeConversation,assistantMessage.generatedAt)"),
  "normal Chat artifacts must be persisted to the local IndexedDB Library");
assert.ok(app.includes("message.artifactIntent===true"),
  "history migration must recover legacy Markdown generations from the original generation marker");
assert.ok(app.includes("isChatFileCreationRequest(previousUser.content,messages.slice(0,index))"),
  "legacy recovery must infer artifact intent from the original user request");
assert.ok(app.includes("function notifyGeneratedLibraryChanged(reason="),
  "library writes must notify other open tabs without sharing file content");
assert.ok(app.includes("new BroadcastChannel(GENERATED_LIBRARY_SYNC_CHANNEL_NAME)"),
  "cross-tab synchronization must use BroadcastChannel when available");
assert.ok(app.includes("function subscribeGeneratedLibraryChanges(listener)"),
  "the Library page must subscribe to cross-tab changes");
assert.ok(app.includes("const unsubscribeLibraryChanges=subscribeGeneratedLibraryChanges"),
  "the Library view must refresh automatically after another tab saves or deletes files");
assert.ok(app.includes("existing.content===record.content"),
  "IndexedDB writes must remain idempotent when the same history item is recovered repeatedly");
assert.ok(app.includes("if(preserveDeleted&&tombstoneRequest.result)return"),
  "history recovery must preserve user deletion decisions");

assert.match(css,/\.model-reasoning-indicator\{[^}]*color:var\(--brand/,
  "Thinking and hybrid brain indicators must retain the Qwen brand blue");
assert.match(css,/\.model-reasoning-indicator\.is-non-thinking\{color:#9299a2\}/,
  "non-thinking brain with a diagonal slash must use a neutral gray");

const developmentPackModels = [
  "gemma4:e4b-it-q4_K_M",
  "granite4.2:8b",
  "oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU",
  "qwen3.5:4b",
  "nanbeige/Nanbeige4.3-3B:q6_k"
];
assert.match(store, /Equipe de Desenvolvimento · 5 especialistas/,
  "the Store must render the five-specialist pack as a distinct package");
assert.match(store, /id="developmentAgentPackInstall"/,
  "the Store package must have an explicit install action");
assert.match(store, /id="developmentAgentPackStatus"/,
  "the Store package must expose installation status");
assert.ok(store.includes("developmentAgentPackStore=0.1.0"),
  "the Store must refresh the shared app bundle for the package installer");
assert.ok(app.includes("const DEVELOPMENT_AGENT_PACK_MODELS=["),
  "the Store must own one explicit ordered list of package model IDs");
assert.ok(app.includes("async function installDevelopmentAgentPack()"),
  "the Store package install action must have a real installation workflow");
assert.ok(app.includes("const completed=await pullModel(model.name)"),
  "package installation must await each model pull before starting the next");
assert.ok(app.includes('if(!completed){\n          setNotice("Instalação do pacote pausada'),
  "a failed model pull must pause the package and preserve completed downloads");
assert.ok(app.includes("return installed.has(name);"),
  "individual download success must be reconciled against Ollama's installed inventory");
for (const name of developmentPackModels) {
  assert.ok(app.includes('name:"' + name + '"'),
    name + " must be included in the Store pack installer");
  assert.ok(developmentAgentPack.includes(name),
    name + " must exactly match the Agent pack's canonical specialist list");
}
assert.ok(app.includes("Pacote completo · os cinco modelos foram confirmados pelo inventário do Ollama"),
  "the package may be marked ready only after all five model IDs are installed");
assert.ok(app.includes("developmentPackInstall.disabled=developmentPackInstalling||pulling||ready||!pullSupported||!ollamaOnline"),
  "the package action must be disabled while unavailable, downloading, or already installed");
assert.ok(css.includes(".development-agent-pack-panel"));
assert.ok(css.includes(".development-agent-pack-specialists"));

console.log("Model store and generated-file library tests passed.");
