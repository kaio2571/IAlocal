"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const compatibility = require("../assets/media-model-compatibility.js");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const hardwareRoutes = fs.readFileSync(path.join(root, "agent", "backend", "api", "routes", "hardware.py"), "utf8");
const mediaManager = fs.readFileSync(path.join(root, "agent", "media_model_manager.py"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");
const modelDetailPage = fs.readFileSync(path.join(root, "pages", "model.html"), "utf8");
const library = fs.readFileSync(path.join(root, "pages", "library.html"), "utf8");

assert.match(app, /MODEL_PULL_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/models\/pull"/);
assert.match(app, /function setupModelStore\(/);
assert.match(app, /function formatGb\(value,estimated=false\)[^\n]*GiB/);
assert.match(app, /const gb=v=>[^\n]*GiB/);
assert.match(app, /MODEL_STORE_CATALOG/);
assert.match(app, /MEDIA_MODEL_CATALOG/);
assert.match(app, /setupMediaModelCatalog/);
assert.ok(app.includes('name:"Piper TTS · Cadu pt-BR"'), "Piper must expose a selectable Brazilian voice package");
const qwenEntryStart = app.indexOf('name:"Qwen3-TTS 0.6B Base"');
assert.ok(qwenEntryStart >= 0, "Qwen3-TTS must be visible in the catalog");
const qwenEntryEnd = app.indexOf("\n],\nimage:[", qwenEntryStart);
assert.ok(qwenEntryEnd > qwenEntryStart, "Qwen3-TTS catalog entry must be complete");
const qwenEntry = app.slice(qwenEntryStart, qwenEntryEnd);
assert.ok(qwenEntry.includes('downloadId:"qwen3-tts-0-6b"'), "Qwen3-TTS must expose a managed download");
assert.ok(!qwenEntry.includes("downloadDisabledReason:"), "Qwen3-TTS download must be enabled");
assert.equal((app.match(/\{name:"(?:Piper TTS · Cadu pt-BR|Piper TTS · Edresson pt-BR|Piper TTS · Faber pt-BR|Kokoro TTS · pf_dora|Kokoro TTS · pm_alex|Kokoro TTS · pm_santa|Qwen3-TTS 0.6B Base)"/g) || []).length, 7);
assert.equal((app.match(/\{name:"(?:Stable Diffusion 1\.5|DreamShaper 8 LCM|Realistic Vision V6\.0|SDXL Turbo|PixArt-Alpha|Stable Diffusion XL 1\.0|PixArt-Sigma|Playground v2\.5|FLUX\.1 Schnell|FLUX\.1 Dev|Stable Diffusion 3\.5 Medium|Chroma1-HD · FP8 Mixed|Chroma1-HD · GGUF Q4_K_S)"/g) || []).length, 13);
for (const model of ["qwen2.5-coder:3b", "starcoder2:3b", "deepseek-coder:1.3b"]) {
  assert.ok(app.includes('name:"' + model + '"'), model + " must be available in the Ollama coding catalog");
}
assert.match(mediaManager, /"piper-cadu-medium":/);
assert.match(mediaManager, /"kokoro-82m":/);
assert.match(mediaManager, /"dreamshaper-8-lcm":/);
assert.match(mediaManager, /"realistic-vision-v6":/);
assert.match(mediaManager, /"allow_patterns": \[/);
assert.match(mediaManager, /"sources": \[/);
assert.match(app, /const downloadUrl="http:\/\/127\.0\.0\.1:47653\/v1\/models\/media\/download"/);
assert.match(app, /const jobsUrl="http:\/\/127\.0\.0\.1:47653\/v1\/models\/media\/downloads"/);
assert.match(app, /async function ensureMediaAgentVersion\(\)/);
assert.match(app, /const required=\[0,29,8\]/);
assert.match(app, /Atualize o IAlocal Agent para a versão 0\.29\.8 ou superior/);
assert.match(app, /await ensureMediaAgentVersion\(\)/,
  "specialized downloads must block older Agents that ignore artifact allowlists");
assert.match(app, /downloadId:"kokoro-82m"/);
assert.match(app, /downloadId:"flux-1-dev"/);
assert.match(store, /mediaDownloadToken/);
assert.match(store, /mediaDownloadJobs/);
assert.match(store, /mediaHardwareProfile/);
assert.match(store, /compat-engine-0.2.0/);
assert.match(modelDetailPage, /compat-engine-0.2.0/);
assert.match(store, /app\.js\?v=nanbeige43-catalog-0\.1\.1/);
assert.match(modelDetailPage, /app\.js\?v=nanbeige43-catalog-0\.1\.1/);
assert.match(store, /qwen3TtsCatalog=0\.2\.0/);
assert.match(modelDetailPage, /qwen3TtsCatalog=0\.2\.0/);
assert.match(store, /app\.css\?v=store-download-history-responsive-0\.1\.0/);
assert.match(modelDetailPage, /app\.css\?v=store-unified-cards-0\.2\.0/);
assert.match(store, /13 opções/);
assert.match(store, /media-model-compatibility\.js/);
assert.match(agent, /\/v1\/models\/media\/download/);
assert.match(agent, /\/v1\/models\/media\/cancel/);
assert.match(agent, /\/v1\/models\/media\/installed/);
assert.match(agent, /\/v1\/models\/media\/prepare/);
assert.match(agent, /\/v1\/models\/media\/uninstall/);
assert.match(agent, /def collect_hardware_snapshot\(/);
assert.match(agent, /def collect_hardware_snapshot\(/);
assert.ok(agent.includes("hardware_routes.handle_get("), "AgentHandler must dispatch hardware routes");
assert.ok(agent.includes("collect_hardware_snapshot=collect_hardware_snapshot"));
assert.ok(agent.includes("collect_resource_telemetry=collect_resource_telemetry"));
assert.ok(hardwareRoutes.includes("/v1/hardware"));
assert.ok(hardwareRoutes.includes("/v1/telemetry/resources"));
assert.ok(!agent.includes("elif route == \"/v1/hardware\""));
assert.match(agent, /vram_used_bytes/);
assert.match(agent, /vram_free_bytes/);
assert.match(store, /ttsModelList/);
assert.match(store, /imageModelList/);
assert.match(store, /mediaModelSearch/);
assert.match(store, /Os botões Baixar modelo transferem snapshots/);

const mediaStart = app.indexOf("function setupMediaModelCatalog(){");
const mediaEnd = app.indexOf("\nfunction setupLibrary(){", mediaStart);
assert.ok(mediaStart >= 0 && mediaEnd > mediaStart, "media store renderer must exist");
const mediaRenderer = app.slice(mediaStart, mediaEnd);
assert.match(mediaRenderer, /Ver fonte oficial/,
  "disabled media models must provide an official source link");
assert.match(mediaRenderer, /sourceUrl\.protocol===\"https:\"/,
  "official source links must only use HTTPS");
assert.match(mediaRenderer, /unavailable\.disabled=true/,
  "unsupported media downloads must remain disabled");
assert.match(mediaRenderer, /fit-/);
const sharedCardStart = app.indexOf("function createStoreModelCard(options={})");
const sharedCardEnd = app.indexOf("function getModelRuntimeGuidance(", sharedCardStart);
const sharedCardSource = app.slice(sharedCardStart, sharedCardEnd);
assert.match(sharedCardSource, /appendModelBrandVisual\(mark,brand\)/,
  "official brand marks must be resolved by the shared card constructor");
assert.match(mediaRenderer, /brand:item\.brand\|\|"generic"/,
  "specialized cards must pass their catalog brand to the shared constructor");
assert.match(mediaRenderer, /evaluateModelFit/);
assert.match(mediaRenderer, /updateHardwareSummary/);
assert.match(mediaRenderer, /await ensureMediaAgentVersion\(\)/);
assert.match(mediaRenderer, /normalizeHardware\(null\)/);
assert.doesNotMatch(mediaRenderer, /fetchAgentInventory\(\)/, "media fit must use the light hardware endpoint, not full inventory");
assert.doesNotMatch(mediaRenderer, /getInventory\(\)/, "media fit must not use stale session inventory");
assert.match(mediaRenderer, /updateHardwareSummary[\s\S]*?render\(\)/,
  "live hardware updates must re-render the catalog and recalculate compatibility order");

const installPresentationStart = app.indexOf("function getMediaCatalogInstallPresentation(");
const installPresentationEnd = app.indexOf("\nfunction setupMediaModelCatalog(", installPresentationStart);
assert.ok(installPresentationStart >= 0 && installPresentationEnd > installPresentationStart,
  "catalog install-state helper must exist outside the DOM renderer");
const getInstallPresentation = new Function(
  app.slice(installPresentationStart, installPresentationEnd) + "\nreturn getMediaCatalogInstallPresentation;"
)();
assert.deepEqual(getInstallPresentation("tts", "piper-cadu-medium", null, false),
  {label:"Verificando instalação…", disabled:true, action:"none"});
assert.deepEqual(getInstallPresentation("tts", "piper-cadu-medium", null, true),
  {label:"Baixar modelo", disabled:false, action:"download"});
assert.deepEqual(getInstallPresentation("tts", "piper-cadu-medium", {status:"running"}, true),
  {label:"Baixando…", disabled:true, action:"none"});
assert.deepEqual(getInstallPresentation("tts", "piper-cadu-medium", {status:"preparing"}, true),
  {label:"Preparando…", disabled:true, action:"none"});
assert.deepEqual(getInstallPresentation("tts", "piper-cadu-medium", {status:"ready",ready:true}, true),
  {label:"Pronto para usar", disabled:true, action:"none"});
assert.deepEqual(getInstallPresentation("tts", "piper-cadu-medium", {status:"downloaded_unprepared",can_prepare:true}, true),
  {label:"Preparar modelo", disabled:false, action:"prepare"});
assert.deepEqual(getInstallPresentation("tts", "unsupported", {status:"downloaded_unprepared",can_prepare:false}, true),
  {label:"Baixado · runtime pendente", disabled:true, action:"none"});
assert.deepEqual(getInstallPresentation("tts", "piper-cadu-medium", {status:"failed"}, true),
  {label:"Tentar novamente", disabled:false, action:"download"});
assert.deepEqual(getInstallPresentation("image", "sdxl-turbo", null, false),
  {label:"Baixar modelo", disabled:false, action:"download"});
assert.match(mediaRenderer, /const installedMediaModels=new Map\(\)/);
assert.match(mediaRenderer, /Array\.isArray\(data\.jobs\)/);
assert.match(mediaRenderer, /getMediaCatalogInstallPresentation\(kind,item\.downloadId/);
assert.match(agent, /inventory\["jobs"\]\s*=\s*downloads\.get\("jobs",\s*\[\]\)/);

const catalogStart = app.indexOf("const MEDIA_MODEL_CATALOG={");
const catalogEnd = app.indexOf("\nfunction setupMediaModelCatalog(){", catalogStart);
const catalogCode = app.slice(catalogStart, catalogEnd).replace("const MEDIA_MODEL_CATALOG=", "return ");
const catalog = new Function(catalogCode)();
for (const category of ["tts", "image"]) {
  for (const item of catalog[category]) {
    assert.ok(item.brand, item.name + " must have a brand icon");
    assert.ok(item.requirements && item.requirements.ramGb > 0, item.name + " must have memory estimates");
    assert.ok(item.license, item.name + " must retain license metadata");
  }
}
assert.equal(catalog.tts.length, 7);
assert.equal(catalog.image.length, 13);
assert.equal(catalog.tts.find(item => item.downloadId === "kokoro-82m").downloadSizeLabel,
  "≈135,3 MiB · GGUF Q8 + voz");
assert.equal(catalog.image.find(item => item.downloadId === "realistic-vision-v6").downloadSizeLabel,
  "≈ 2,46 GB · fp16 + VAE");
assert.equal(catalog.image.find(item => item.downloadId === "chroma1-hd-gguf-q4-ks").downloadSizeLabel,
  "5,43 GB · GGUF Q4_K_S (somente o transformer)");
const chromaGguf = catalog.image.find(item => item.downloadId === "chroma1-hd-gguf-q4-ks");
assert.equal(chromaGguf.parameters, "8,9 bilhões");
assert.equal(chromaGguf.architecture, "FLUX.1 Schnell modificada");
assert.equal(chromaGguf.resolution, "Até 1024 × 1024 e além · depende do workflow e da memória");
assert.equal(chromaGguf.license, "Apache-2.0");
assert.equal(chromaGguf.requirements.quantization, "GGUF Q4_K_S · 5,43 GB");
assert.doesNotMatch(mediaRenderer, /spec\("Download estimado"/,
  "download-size metadata must stay in the catalog without adding a third card metric");
// Only verified user-supplied local brand assets are required to exist locally.
// Projects without a verified official mark intentionally use the neutral monogram fallback.
assert.ok(fs.existsSync(path.join(root, "assets", "model-brands", "black-forest-labs.svg")),
  "FLUX must retain its supplied Black Forest Labs mark");
for (const invented of [
  "piper.svg", "espeak.svg", "kokoro.svg", "coqui.svg", "f5.svg",
  "gpt-sovits.svg", "cosyvoice.svg", "fishaudio.svg", "stability.svg",
  "pixart.svg", "playground.svg"
]) {
  assert.equal(fs.existsSync(path.join(root, "assets", "model-brands", invented)), false,
    invented + " must not be a hand-drawn placeholder");
}
const brandLoader = fs.readFileSync(path.join(root, "assets", "model-brand-icons.js"), "utf8");
assert.ok(brandLoader.includes('coqui: new URL("./provider-icons/icons/coqui-color.svg", scriptUrl).href'),
  "Coqui must use its exact local Roadmap SVG");
assert.ok(brandLoader.includes('fishaudio: new URL("./provider-icons/icons/fishaudio.svg", scriptUrl).href'),
  "Fish Audio must use its exact local Roadmap SVG");
assert.ok(!brandLoader.includes("https://"),
  "provider card logos must not depend on external image hosts");

const gib = 1024 ** 3;
const amdHost = compatibility.normalizeHardware({
  memory: { total_bytes: 16 * gib, available_bytes: 12 * gib },
  gpus: [{ name: "Radeon RX 5700 XT", vendor: "AMD", vram_bytes: 8 * gib }]
});
assert.equal(amdHost.gpuVendor, "AMD");
assert.equal(amdHost.vramGb, 8);
assert.equal(compatibility.evaluateModelFit({ vramGb: 0, ramGb: 1, cpuFallback: true }, amdHost).fit, "green");
const amdComfortFit=compatibility.evaluateModelFit({
  vramGb:4,ramGb:8,cpuFallback:true,amdBackendUnverified:true
},amdHost);
assert.equal(amdComfortFit.fit,"green",
  "adequate physical RAM/VRAM with comfort margin must be green even when the AMD backend is unverified");
assert.equal(amdComfortFit.backendUnverified,true,
  "backend uncertainty must remain independent from memory compatibility");
assert.match(amdComfortFit.reason,/backend AMD\/Vulkan ainda não foi validado/,
  "green memory compatibility must not imply that AMD GPU inference was proven");
const amdLimitedFit=compatibility.evaluateModelFit({
  vramGb:6.2,ramGb:8,cpuFallback:true,amdBackendUnverified:true
},amdHost);
assert.equal(amdLimitedFit.fit,"yellow",
  "yellow must remain when the physical memory minimum fits but the comfort margin is reduced");
assert.match(amdLimitedFit.reason,/margem é reduzida/,
  "the yellow status must identify reduced memory headroom");
assert.equal(compatibility.evaluateModelFit({ vramGb: 16, ramGb: 22, cpuFallback: false }, amdHost).fit, "red");

const amdBackendFit=amdComfortFit;
assert.equal(amdBackendFit.backendUnverified,true,
  "AMD backend uncertainty must be attached to the AMD hardware result");
const amdGuidance=compatibility.formatCompatibilityGuidance(
  amdBackendFit,{vramGb:4,ramGb:8,cpuFallback:true,amdBackendUnverified:true},"catalog_reference"
);
assert.equal(amdGuidance.statusLabel,"Compatível · estimativa");
assert.equal(amdGuidance.processingLabel,"GPU / Vulkan não validado · CPU possível");
assert.equal(amdGuidance.confidenceLabel,"Estimativa de referência do catálogo · não oficial");

const nvidiaHost=compatibility.normalizeHardware({
  memory:{total_bytes:32*gib,available_bytes:24*gib},
  gpus:[{name:"GeForce RTX",vendor:"NVIDIA",vram_bytes:16*gib}]
});
const nvidiaBackendFit=compatibility.evaluateModelFit({
  vramGb:4,ramGb:8,cpuFallback:true,amdBackendUnverified:true
},nvidiaHost);
assert.equal(nvidiaBackendFit.fit,"green",
  "AMD-specific uncertainty must not downgrade a non-AMD hardware path");
assert.equal(nvidiaBackendFit.backendUnverified,false);
const nvidiaGuidance=compatibility.formatCompatibilityGuidance(
  nvidiaBackendFit,{vramGb:4,ramGb:8,cpuFallback:true,amdBackendUnverified:true},"catalog_reference"
);
assert.doesNotMatch(nvidiaGuidance.processingLabel,/Vulkan não validado/);

const legacyRequirementGuidance=compatibility.formatCompatibilityGuidance(
  {fit:"unknown",reason:"Hardware não detectado.",executionMode:"unknown"},
  {ram_gb:8,gpu_min_vram_gb:4,cpu_fallback:true,backend_unverified:true},
  "source_metadata"
);
assert.equal(legacyRequirementGuidance.confidenceLabel,"Requisitos publicados pela fonte");
assert.match(legacyRequirementGuidance.processingLabel,/Backend GPU não validado/);

assert.equal(compatibility.evaluateModelFit({ vramGb: 2, ramGb: 3, cpuFallback: false }, compatibility.normalizeHardware(null)).fit, "unknown");
assert.match(compatibility.evaluateModelFit({ vramGb: 2, ramGb: 3, cpuFallback: false }, compatibility.normalizeHardware(null)).evidence, /nenhuma execução foi comprovada/);

assert.equal(compatibility.FIT_LABELS.green, "Compatível · estimativa");
assert.equal(compatibility.FIT_LABELS.unknown, "Não verificado");


const cpuHost = compatibility.normalizeHardware({
  memory: { total_bytes: 16 * gib, available_bytes: 10 * gib }, gpus: []
});
assert.equal(compatibility.evaluateModelFit({ vramGb: 0, ramGb: 1, cpuFallback: true }, cpuHost).fit, "green");
const noCpuFallback = compatibility.evaluateModelFit({ vramGb: 6, ramGb: 6, cpuFallback: false }, cpuHost);
assert.equal(noCpuFallback.fit, "red", "GPU-required model must be incompatible when no GPU is present");
const multiGpuHost = compatibility.normalizeHardware({
  memory: { total_bytes: 32 * gib, available_bytes: 24 * gib },
  gpus: [
    { name: "GPU A quase cheia", vendor: "NVIDIA", vram_bytes: 16 * gib, vram_used_bytes: 15 * gib },
    { name: "GPU B livre", vendor: "AMD", vram_bytes: 8 * gib, vram_free_bytes: 7 * gib }
  ]
});
assert.equal(multiGpuHost.gpus.length, 2);
assert.equal(multiGpuHost.gpuName, "GPU B livre", "choose the GPU with most usable VRAM, not simply the largest card");
const multiGpuFit = compatibility.evaluateModelFit({ vramGb: 5, ramGb: 8, cpuFallback: false }, multiGpuHost);
assert.equal(multiGpuFit.fit, "green");
assert.equal(multiGpuFit.selectedGpu, "GPU B livre");
const exhaustedGpu = compatibility.normalizeHardware({
  memory: { total_bytes: 32 * gib, available_bytes: 24 * gib },
  gpus: [{ name: "GPU sem VRAM livre", vendor: "NVIDIA", vram_bytes: 8 * gib, vram_free_bytes: 0 }]
});
const exhaustedGpuFit = compatibility.evaluateModelFit({ vramGb: 2, ramGb: 6, cpuFallback: false }, exhaustedGpu);
assert.equal(exhaustedGpuFit.fit, "green",
  "temporary VRAM occupancy must not turn sufficient installed capacity into incompatibility");
assert.equal(exhaustedGpuFit.resourcePressure.vram, true,
  "current VRAM pressure must remain visible independently from physical fit");

assert.equal(compatibility.FIT_LABELS.green, "Compatível · estimativa");
assert.equal(compatibility.FIT_LABELS.unknown, "Não verificado");
assert.match(compatibility.describeHardware(amdHost), /Radeon RX 5700 XT/);
const busyHost = compatibility.normalizeHardware({
  memory: { total_bytes: 4 * gib, available_bytes: 3.5 * gib },
  cpu: { name: "Test CPU", logical_threads: 12, architecture: "x86_64" },
  gpus: [{ name: "GPU busy", vendor: "AMD", vram_bytes: 8 * gib,
    vram_used_bytes: 7 * gib, vram_free_bytes: 1 * gib, utilization_percent: 92 }]
});
assert.equal(busyHost.vramFreeKnown, true);
assert.equal(busyHost.vramFreeGb, 1);
assert.equal(busyHost.gpuUtilizationPercent, 92);
assert.match(compatibility.describeHardware(busyHost), /Test CPU/);
assert.match(compatibility.describeHardware(busyHost), /1\.0 GiB livre/);
assert.match(compatibility.describeHardware(busyHost), /RAM 4\.0 GiB/);
assert.match(compatibility.evaluateModelFit({vramGb:2,ramGb:3,cpuFallback:false},busyHost).memory,/GiB/);
assert.equal(compatibility.evaluateModelFit({ vramGb: 2, ramGb: 3, cpuFallback: false }, busyHost).fit, "red");
const ampleHost = compatibility.normalizeHardware({
  memory: { total_bytes: 64 * gib, available_bytes: 52 * gib },
  gpus: [{ name: "Large GPU", vendor: "NVIDIA", vram_bytes: 24 * gib }]
});

assert.equal(compatibility.evaluateModelFit({vramGb:16,ramGb:22,cpuFallback:false},ampleHost).fit,"green");

// Regression: DeepSeek-R1 8B fits the user's 15 GiB RAM / 8 GiB RX 5700 XT
// capacity profile even when the current snapshot reports the model/GPU as occupied.
const modelCatalogStart = app.indexOf("const MODEL_STORE_CATALOG=[");
const modelCatalogEnd = app.indexOf("\n];", modelCatalogStart);
assert.ok(modelCatalogStart >= 0 && modelCatalogEnd > modelCatalogStart, "Ollama model store catalog must exist");
const modelCatalog = new Function(
  app.slice(modelCatalogStart, modelCatalogEnd + 3).replace("const MODEL_STORE_CATALOG=", "return ")
)();

const addedOllamaNames = [
  "qwen2.5-coder:1.5b","qwen2.5-coder:7b","starcoder2:7b","granite-code:3b",
  "yi-coder:1.5b","phi4-mini:3.8b","llama3.2:3b","qwen3:8b","gpt-oss:20b",
  "nanbeige/Nanbeige4.3-3B:q6_k","nanbeige/Nanbeige4.3-3B:q4_k_m",
  "gemma4:e4b-it-q4_K_M","granite4.2:8b",
  "oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU","qwen3.5:4b"
];
assert.equal(modelCatalog.length,58,"quick Ollama catalog must contain 20 existing and 38 additional entries");
assert.equal(new Set(modelCatalog.map(item=>item.name)).size,modelCatalog.length,
  "Ollama model identifiers must be unique");
for(const name of addedOllamaNames){
  const item=modelCatalog.find(candidate=>candidate.name===name);
  assert.ok(item,name+" must exist in the quick Ollama catalog");
  assert.ok(item.license,name+" must declare its publisher license");
  const expectedOllamaPrefix=name.startsWith("nanbeige/")?"https://ollama.com/nanbeige/":name.startsWith("oamazonasgabriel/")?"https://ollama.com/oamazonasgabriel/":"https://ollama.com/library/";
  assert.ok(item.source&&item.source.startsWith(expectedOllamaPrefix),
    name+" must point to its verified official Ollama model page");
  assert.ok(item.downloadSizeLabel,name+" must expose its published artifact size");
  assert.ok(item.requirements&&item.requirements.ramGb>0&&item.requirements.vramGb>0,
    name+" must have explicit estimated RAM and VRAM requirements");
  assert.equal(item.requirements.cpuFallback,true,name+" must allow CPU/offload fallback");
  const expectedInitialContext = ["gpt-oss:20b","gemma4:e4b-it-q4_K_M","granite4.2:8b","oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU","qwen3.5:4b"].includes(name) ? 4096 : 8192;
  assert.equal(item.requirements.contextTokens,expectedInitialContext,name+" must use its conservative initial context");
  assert.ok(item.maxContextTokens>=item.requirements.contextTokens,
    name+" must separate maximum published context from initial context");
}
assert.match(app,/item\.maxContextTokens\?/,
  "model details must render the maximum published context separately");

const nanbeigeQ6=modelCatalog.find(item=>item.name==="nanbeige/Nanbeige4.3-3B:q6_k");
const nanbeigeQ4=modelCatalog.find(item=>item.name==="nanbeige/Nanbeige4.3-3B:q4_k_m");
assert.equal(nanbeigeQ6.requirements.ramGb,6.5);
assert.equal(nanbeigeQ6.requirements.vramGb,4.8);
assert.equal(nanbeigeQ4.requirements.ramGb,5.0);
assert.equal(nanbeigeQ4.requirements.vramGb,3.5);

for(const name of ["gemma4:e4b-it-q4_K_M","granite4.2:8b","oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU","qwen3.5:4b"]){
  const entry=modelCatalog.find(item=>item.name===name);
  assert.equal(entry.requirements.contextTokens,4096,name+" must start with a conservative 4K context");
  assert.equal(entry.requirements.amdBackendUnverified,true,name+" must not imply validated AMD/Vulkan execution");
}
assert.match(modelCatalog.find(item=>item.name==="oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU").description,/comunitária/i,
  "Nemotron community quantization must be identified honestly");


const addedModels=modelCatalog.filter(item=>addedOllamaNames.includes(item.name));
const zyphonCatalogHost=compatibility.normalizeHardware({
  memory:{total_bytes:15*gib,available_bytes:7*gib},
  gpus:[{name:"Radeon RX 5700 XT",vendor:"AMD",vram_bytes:8*gib}]
});

assert.equal(compatibility.evaluateModelFit(nanbeigeQ6.requirements,zyphonCatalogHost).fit,"green",
  "Q6_K must fit the Zyphon physical memory estimate at the conservative 8K catalog context");
assert.equal(compatibility.evaluateModelFit(nanbeigeQ4.requirements,zyphonCatalogHost).fit,"green",
  "Q4_K_M must fit the Zyphon physical memory estimate at the conservative 8K catalog context");
assert.equal(nanbeigeQ6.requirements.amdBackendUnverified,true);
assert.equal(nanbeigeQ4.requirements.amdBackendUnverified,true);
for(const item of addedModels){
  const requirements={...item.requirements,amdBackendUnverified:item.requirements.vramGb>0};
  const fit=compatibility.evaluateModelFit(requirements,zyphonCatalogHost);
  if(item.name==="gpt-oss:20b"){
    assert.equal(fit.fit,"red","gpt-oss:20b must be marked physically incompatible with Zyphon's 15 GiB RAM / 8 GiB VRAM profile");
    assert.equal(fit.executionMode,"unavailable","CPU offload must not override insufficient physical system RAM");
    assert.match(fit.reason,/capacidade física de RAM/i,"the incompatibility must identify the RAM capacity limit");
  }else{
    assert.notEqual(fit.fit,"red",item.name+" must not be marked physically incompatible on the Zyphon capacity profile");
  }
  assert.equal(fit.backendUnverified,true,item.name+" must retain unverified AMD backend status");
}

const specializedCodingModels = [
  "hf.co/souvik-biswas/qwen-frontend-0.8b-gguf",
  "hf.co/JetBrains/Mellum-4b-sft-python-gguf:Q8_0",
  "sqlcoder:7b",
  "codegemma:2b",
  "stable-code:3b",
  "codeqwen:7b",
  "deepcoder:1.5b",
  "magicoder:7b"
];
for (const name of specializedCodingModels) {
  const item = modelCatalog.find(candidate=>candidate.name===name);
  assert.ok(item,name+" must exist in the specialized coding catalog");
  assert.ok(item.license,name+" must declare its model license");
  assert.ok(item.source&&item.source.startsWith("https://"),name+" must link to its official model source");
  assert.ok(item.downloadSizeLabel,name+" must expose its published artifact size");
  assert.ok(item.requirements&&item.requirements.ramGb>0&&item.requirements.vramGb>0,
    name+" must publish estimated RAM and VRAM requirements");
  assert.equal(item.requirements.cpuFallback,true,name+" must permit CPU/offload fallback");
  assert.ok(item.requirements.contextTokens>0&&item.maxContextTokens>=item.requirements.contextTokens,
    name+" must separate safe initial context from the published maximum");
}

const qwen3OllamaBase = modelCatalog.find(item => item.name === "qwen3:4b");
assert.ok(qwen3OllamaBase, "the existing Ollama Qwen3 4B base tag must remain in the catalog");
assert.equal(qwen3OllamaBase.reasoningMode,"hybrid",
  "the original Qwen3 4B supports selectable thinking and non-thinking modes");

const qwenThinking = modelCatalog.find(item =>
  item.name === "hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q6_K"
);
assert.ok(qwenThinking, "Qwen3-4B-Thinking-2507 Q6_K must be available in the quick catalog");
assert.equal(qwenThinking.parameters, "4,0B");
assert.equal(qwenThinking.maxContextTokens, 262144);
assert.equal(qwenThinking.requirements.contextTokens, 8192,
  "the catalog must use a conservative initial context instead of allocating the full native 256K window");
assert.equal(qwenThinking.requirements.quantization, "GGUF Q6_K · 3,31 GB");
assert.equal(qwenThinking.license, "Apache-2.0");
assert.equal(qwenThinking.source, "https://huggingface.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF");
assert.equal(qwenThinking.source_url, "https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507");
assert.match(qwenThinking.description, /exclusivamente em modo thinking/);
assert.equal(qwenThinking.requirements.cpuFallback, true);
const qwenThinkingFit = compatibility.evaluateModelFit({
  ...qwenThinking.requirements, amdBackendUnverified: true
}, zyphonCatalogHost);
assert.notEqual(qwenThinkingFit.fit, "red",
  "Qwen3-4B-Thinking Q6_K must not be marked physically incompatible on the 15 GiB RAM / 8 GiB RX 5700 XT host");
assert.equal(qwenThinkingFit.backendUnverified, true,
  "the catalog must not claim the AMD/Vulkan backend has been validated by memory estimation alone");

const qwenThinkingQ8 = modelCatalog.find(item =>
  item.name === "hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q8_0"
);
assert.ok(qwenThinkingQ8, "Qwen3-4B-Thinking-2507 Q8_0 must be available in the quick catalog");
assert.equal(qwenThinkingQ8.parameters, "4,0B");
assert.equal(qwenThinkingQ8.maxContextTokens, 262144);
assert.equal(qwenThinkingQ8.requirements.contextTokens, 8192,
  "Q8_0 must keep a conservative initial context rather than allocate the full native 256K window");
assert.equal(qwenThinkingQ8.requirements.quantization, "GGUF Q8_0 · 4,28 GB");
assert.equal(qwenThinkingQ8.downloadSizeLabel, "4,28 GB · GGUF Q8_0");
assert.equal(qwenThinkingQ8.license, "Apache-2.0");
assert.equal(qwenThinkingQ8.source, "https://huggingface.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF");
assert.equal(qwenThinkingQ8.source_url, "https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507");
assert.match(qwenThinkingQ8.description, /exclusivamente em modo thinking/);
assert.deepEqual(
  {ramGb:qwenThinkingQ8.requirements.ramGb,vramGb:qwenThinkingQ8.requirements.vramGb},
  {ramGb:8,vramGb:5.8}
);
assert.equal(qwenThinkingQ8.requirements.cpuFallback, true);
const qwenThinkingQ8Fit = compatibility.evaluateModelFit({
  ...qwenThinkingQ8.requirements, amdBackendUnverified: true
}, zyphonCatalogHost);
assert.notEqual(qwenThinkingQ8Fit.fit, "red",
  "Qwen3-4B-Thinking Q8_0 must not be marked physically incompatible on the 15 GiB RAM / 8 GiB RX 5700 XT host");
assert.equal(qwenThinkingQ8Fit.backendUnverified, true,
  "Q8_0 must retain an explicit unverified AMD/Vulkan backend status");

const qwen4bQuantSpecs = [
  ["Q4_K_M","2,50 GB",6.5,4.2],
  ["Q5_K_M","2,89 GB",6.8,4.5],
  ["Q6_K","3,31 GB",7.0,4.8],
  ["Q6_K_L","3,40 GB",7.2,4.9],
  ["Q8_0","4,28 GB",8.0,5.8]
];
const qwen4bFamilies = [
  {repo:"Qwen_Qwen3-4B-Thinking-2507-GGUF",mode:"thinking",native:262144,max:262144,source:"https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507"},
  {repo:"Qwen_Qwen3-4B-Instruct-2507-GGUF",mode:"non-thinking",native:262144,max:262144,source:"https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507"},
  {repo:"Qwen_Qwen3-4B-GGUF",mode:"hybrid",native:32768,max:131072,source:"https://huggingface.co/Qwen/Qwen3-4B"}
];
for (const family of qwen4bFamilies) {
  for (const [quant,size,ram,vram] of qwen4bQuantSpecs) {
    const id = "hf.co/bartowski/"+family.repo+":"+quant;
    const item = modelCatalog.find(candidate=>candidate.name===id);
    assert.ok(item,id+" must exist in the quick catalog");
    assert.equal(item.reasoningMode,family.mode,id+" must correctly identify its reasoning mode");
    assert.equal(item.parameters,"4,0B");
    assert.equal(item.maxContextTokens,family.max);
    assert.equal(item.nativeContextTokens,family.native);
    assert.equal(item.requirements.contextTokens,8192,id+" must use a safe 8K initial context");
    assert.equal(item.downloadSizeLabel,size+" · GGUF "+quant);
    assert.equal(item.requirements.quantization,"GGUF "+quant+" · "+size);
    assert.equal(item.license,"Apache-2.0");
    assert.equal(item.source,"https://huggingface.co/bartowski/"+family.repo);
    assert.equal(item.source_url,family.source);
    assert.equal(item.requirements.cpuFallback,true);
    assert.equal(item.requirements.amdBackendUnverified,true,
      "memory estimates must not imply AMD/Vulkan execution has been validated");
    assert.deepEqual({ramGb:item.requirements.ramGb,vramGb:item.requirements.vramGb},
      {ramGb:ram,vramGb:vram});
    const modePattern=family.mode==="thinking"?"exclusivamente em modo thinking":
      family.mode==="non-thinking"?"exclusivamente em modo não-thinking":"thinking e não-thinking selecionáveis";
    assert.ok(item.description.includes(modePattern),id+" must describe its reasoning mode");
    const fit=compatibility.evaluateModelFit(item.requirements,zyphonCatalogHost);
    assert.notEqual(fit.fit,"red",id+" must not be marked physically incompatible on Zyphon's 15 GiB RAM / 8 GiB RX 5700 XT profile");
    assert.equal(fit.backendUnverified,true,id+" must remain backend-unverified");
  }
}
assert.ok(app.includes("model-reasoning-indicator"),"the quick catalog must render reasoning-mode icons");
assert.ok(app.includes('lucideSvg("brain","model-reasoning-icon")'),"reasoning indicators must use the bundled Lucide brain icon");
assert.ok(app.includes("reasoningMode:item.reasoningMode"),"quick catalog rendering must pass each model reasoning mode");
assert.ok(app.includes('brainMarkup.replace("</svg>"'),"non-thinking models must visually strike through the brain icon");


const deepseekR1 = modelCatalog.find(item => item.name === "deepseek-r1:8b");
assert.ok(deepseekR1, "DeepSeek-R1 8B must exist in the Ollama catalog");
assert.deepEqual(
  {ramGb:deepseekR1.requirements.ramGb,vramGb:deepseekR1.requirements.vramGb,cpuFallback:deepseekR1.requirements.cpuFallback},
  {ramGb:11,vramGb:5.5,cpuFallback:true}
);
const deepseekHost = compatibility.normalizeHardware({
  memory:{total_bytes:15*gib,available_bytes:7*gib},
  gpus:[{name:"Radeon RX 5700 XT",vendor:"AMD",vram_bytes:8*gib,
    vram_used_bytes:8*gib,vram_free_bytes:0}]
});
const deepseekFit = compatibility.evaluateModelFit(deepseekR1.requirements,deepseekHost);
assert.equal(deepseekFit.fit,"green",
  "15 GiB RAM and 8 GiB VRAM physical capacity must not be red because the live snapshot is occupied");
assert.equal(deepseekFit.executionMode,"GPU");
assert.ok(deepseekFit.usableRamGb >= 11);
assert.ok(deepseekFit.usableVramGb >= 5.5);
assert.deepEqual(deepseekFit.resourcePressure,{ram:true,vram:true});

// A fully occupied RAM snapshot still has a known physical capacity. Free memory
// must affect the pressure indicator, not erase the hardware profile.
const saturatedRamHost = compatibility.normalizeHardware({
  memory:{total_bytes:15*gib,available_bytes:0},
  gpus:[{name:"Radeon RX 5700 XT",vendor:"AMD",vram_bytes:8*gib,
    vram_used_bytes:8*gib,vram_free_bytes:0}]
});
assert.equal(saturatedRamHost.detected,true,
  "zero free RAM must not make physically detected hardware unknown");
const saturatedRamFit = compatibility.evaluateModelFit(deepseekR1.requirements,saturatedRamHost);
assert.equal(saturatedRamFit.fit,"green",
  "installed capacity remains compatible when the live RAM snapshot is exhausted");
assert.equal(saturatedRamFit.resourcePressure.ram,true,
  "zero free RAM must remain visible as current resource pressure");

assert.match(deepseekFit.reason,/concorrência momentânea/);

// Hard capacity limits still prevent false positives.
const insufficientPhysicalRam = compatibility.normalizeHardware({
  memory:{total_bytes:8*gib,available_bytes:6*gib},
  gpus:[{name:"Radeon RX 5700 XT",vendor:"AMD",vram_bytes:8*gib}]
});
assert.equal(compatibility.evaluateModelFit(deepseekR1.requirements,insufficientPhysicalRam).fit,"red",
  "insufficient installed RAM capacity must remain incompatible");


assert.match(app, /function getModelCompatibilityGuidance\(/);
assert.match(fs.readFileSync(path.join(root,"assets","app.css"),"utf8"),/\.model-store-guidance-meta/);
assert.match(fs.readFileSync(path.join(root,"assets","app.css"),"utf8"),/\.model-store-guidance-runtime/);
assert.doesNotMatch(app, /function createModelGuidanceBox\(/, "model lists must not use the obsolete verbose guidance box");
assert.doesNotMatch(app, /model-store-guidance-processing/,
  "processing mode must be shown once per model card, not duplicated in guidance metadata");
const detailStart=app.indexOf("function setupModelDetail()");
const detailEnd=app.indexOf("\nfunction setupLibrary",detailStart);
assert.ok(detailStart>=0&&detailEnd>detailStart,"model detail renderer must exist");
const detailRenderer=app.slice(detailStart,detailEnd);
assert.match(detailRenderer,/currentGuidance=\{requirements:fitRequirements,confidence,runtimeMessage\}/,
  "detail page must preserve the same requirements contract used by the model card");
assert.match(detailRenderer,/evaluate\(current,currentGuidance\.requirements,currentGuidance\.confidence,currentGuidance\.runtimeMessage\)/,
  "detail page must recalculate using canonical requirements after live hardware updates");
assert.match(detailRenderer,/modelDetailRequirements/);
assert.match(detailRenderer,/modelDetailExecution/);
assert.match(app, /function getModelRuntimeGuidance\(/);
const runtimeGuidanceStart=app.indexOf("function getModelRuntimeGuidance(");
const runtimeGuidanceEnd=app.indexOf("\nfunction setupStoreDownloadOverlay",runtimeGuidanceStart);
assert.ok(runtimeGuidanceStart>=0&&runtimeGuidanceEnd>runtimeGuidanceStart,"shared runtime guidance helper must exist");
const getRuntimeGuidance=new Function(app.slice(runtimeGuidanceStart,runtimeGuidanceEnd)+"\nreturn getModelRuntimeGuidance;")();
assert.match(getRuntimeGuidance("ollama",{}, {}, {checked:false}),/Verificando o Agent/);
assert.match(getRuntimeGuidance("ollama",{}, {}, {checked:true,agentAvailable:false}),/instalação permanece bloqueada/);
assert.match(getRuntimeGuidance("ollama",{}, {}, {checked:true,agentAvailable:true,pullSupported:true,ollamaOnline:false}),/Ollama está offline/);
assert.match(getRuntimeGuidance("ollama",{}, {}, {checked:true,agentAvailable:true,installed:true}),/disponível para seleção no Chat/);
assert.match(getRuntimeGuidance("universal",{}),/arquivo individual/);
assert.match(getRuntimeGuidance("tts",{}, {status:"downloaded_unprepared"}),/ainda não ativados/);
assert.match(getRuntimeGuidance("tts",{}, {status:"ready",ready:true}),/Runtime preparado, validado e ativo/);
assert.match(getRuntimeGuidance("image",{}, {status:"downloaded"}),/executor de imagem ainda não foi integrado/);
assert.match(getRuntimeGuidance("image",{}, {status:"failed"}),/última tentativa falhou/);
assert.match(getRuntimeGuidance("tts",{}, {status:"interrupted"}),/Download interrompido/);

assert.match(app, /getModelRuntimeGuidance\("ollama"/);
assert.match(app, /getModelRuntimeGuidance\(kind,item/);
assert.match(app, /getModelRuntimeGuidance\("universal",item\)/);
assert.match(detailRenderer, /appendModelGuidanceMeta\(box,guidance,runtimeMessage\)/, "full compatibility explanation remains on the model detail page");
assert.match(app, /const confidence=item\.requirement_confidence/);
assert.match(app, /req\.cpuFallback===true\|\|req\.cpu_fallback===true/);
assert.match(app, /MODEL_FIT_LABELS/);
assert.match(app, /MODEL_BRAND_ICONS/);
assert.match(app, /MODEL_BRAND_MONOGRAMS/);
const brandMapStart = app.indexOf("const MODEL_BRAND_ICONS=");
const brandMapEnd = app.indexOf("const MODEL_BRAND_MONOGRAMS=", brandMapStart);
const brandMap = app.slice(brandMapStart, brandMapEnd);
assert.ok(brandMapStart >= 0 && brandMapEnd > brandMapStart);
assert.doesNotMatch(brandMap, /https?:/);
assert.match(app, /IAlocalMediaCompatibility/);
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
for (const id of ["generatedLibraryList", "generatedLibrarySearch", "generatedLibraryFilter", "generatedLibraryClear"]) {
  assert.ok(library.includes('id="' + id + '"'), "library page must contain " + id);
}
for (const file of ["index.html", "pages/chat.html", "pages/models.html", "pages/setup.html"]) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  assert.match(html, /data-page-link="store"/, file + " must link to the model store");
  assert.match(html, /data-page-link="library"/, file + " must link to the generated library");
}

console.log("Media model hardware compatibility and store regression tests passed.");

assert.match(mediaRenderer, /startHardwareMonitor/);
const compatibilityTestGib=1024**3;
const sorterStart = app.indexOf("function sortMediaModelsByCompatibility(");
const sorterEnd = app.indexOf("\nfunction setupMediaModelCatalog()", sorterStart);
assert.ok(sorterStart >= 0 && sorterEnd > sorterStart, "hardware compatibility sorter must exist");
const sortMediaModelsByCompatibility = new Function(
  app.slice(sorterStart, sorterEnd) + "\nreturn sortMediaModelsByCompatibility;"
)();
assert.match(mediaRenderer, /sortMediaModelsByCompatibility\(/,
  "each catalog render must rank cards using the current hardware snapshot");
const compatibilityOrderHost = compatibility.normalizeHardware({
  memory: { total_bytes: 16 * compatibilityTestGib, available_bytes: 12 * compatibilityTestGib },
  gpus: [{ name: "Radeon RX 5700 XT", vendor: "AMD", vram_bytes: 8 * compatibilityTestGib }]
});
const compatibilityOrderModels = [
  {name:"Incompatível",requirements:{vramGb:16,ramGb:22,cpuFallback:false}},
  {name:"AMD · memória suficiente · backend pendente",requirements:{vramGb:4,ramGb:8,cpuFallback:true,amdBackendUnverified:true}},
  {name:"Compatível",requirements:{vramGb:0,ramGb:1,cpuFallback:true}},
  {name:"Não verificado",requirements:{}},
  {name:"Segundo compatível",requirements:{vramGb:0,ramGb:1,cpuFallback:true}}
];
const compatibilityOrder = sortMediaModelsByCompatibility(
  compatibilityOrderModels, compatibilityOrderHost, compatibility.evaluateModelFit
);
assert.deepEqual(compatibilityOrder.map(entry=>entry.item.name), [
  "AMD · memória suficiente · backend pendente","Compatível","Segundo compatível","Incompatível","Não verificado"
], "catalog must rank memory-compatible models first even when their GPU backend remains unverified");
const ampleHardware = compatibility.normalizeHardware({
  memory:{total_bytes:64*compatibilityTestGib,available_bytes:52*compatibilityTestGib},
  gpus:[{name:"Large GPU",vendor:"NVIDIA",vram_bytes:24*gib}]
});
assert.equal(sortMediaModelsByCompatibility(
  compatibilityOrderModels,ampleHardware,compatibility.evaluateModelFit
)[0].item.name,"Incompatível",
"ordering must be recalculated when the live hardware profile changes");

assert.ok(mediaRenderer.includes("compatibility.subscribeHardware(updateHardwareSummary)"));
assert.doesNotMatch(mediaRenderer, /scheduleHardwareRefresh|refreshHardwareSnapshot|hardwareRefreshTimer/);