const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const modelsHtml = fs.readFileSync(path.join(root, "pages", "models.html"), "utf8");
const chatHtml = fs.readFileSync(path.join(root, "pages", "chat.html"), "utf8");
const setupHtml = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const appJs = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const appCss = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const llamaRuntime = fs.readFileSync(path.join(root, "agent", "llama_cpp_runtime.py"), "utf8");

for (const id of [
  "llamaRuntimePanel", "llamaModelSelect", "llamaRuntimeProfileSummary", "llamaResidentMode",
  "llamaRuntimeAutoLoadButton", "llamaRuntimeStopButton", "llamaRuntimeState",
  "llamaAdvancedDetails", "llamaAdvancedSummary", "llamaManualProfileToggle",
  "llamaManualProfileFields", "llamaContextSize", "llamaGpuLayers",
  "llamaMoeCacheMiB", "llamaMoeCacheCpuShare", "llamaMoeCacheHostMiB",
  "llamaRuntimeBuildButton", "llamaRuntimePreflightButton",
  "llamaRuntimeSmokeButton", "llamaRuntimeWarmupButton", "llamaRuntimeDetails",
  "llamaRuntimeBuildOutputPanel", "llamaRuntimeBuildOutput", "llamaRuntimeBuildOutputStatus"
]) {
  assert.match(modelsHtml, new RegExp('id="' + id + '"'), "Modelos page must expose " + id);
}
assert.match(modelsHtml, /llamaRuntime=adaptive-0\.10\.0/, "Models page must invalidate the shared runtime script/style cache");
assert.match(chatHtml, /llamaRuntime=adaptive-0\.10\.0/, "Chat page must invalidate the shared runtime script/style cache");
assert.match(modelsHtml, /<details id="llamaAdvancedDetails"/, "advanced details must use native disclosure");
assert.match(modelsHtml, /<summary id="llamaAdvancedSummary">Mostrar detalhes<\/summary>/, "advanced details start collapsed with the prescribed label");
assert.doesNotMatch(modelsHtml.match(/<details id="llamaAdvancedDetails"[\s\S]*?<\/details>/)?.[0]||"", /\sopen(?:\s|>)/, "advanced details must start collapsed");
assert.match(appJs, /GGUF_RUNTIME_URL/);
assert.match(appJs, /let llamaRuntimeStatusRequestSerial=0;/, "runtime status refreshes must sequence overlapping requests");
assert.match(appJs, /function renderLlamaRuntimeBuildOutput\(/, "build output must have a dedicated incremental renderer");
assert.match(appJs, /setInterval\(\(\)=>\{\s*if\(document\.visibilityState!==\"hidden\"\)void refreshLlamaRuntimeStatus\(\);\s*\},2500\)/, "an active build must remain monitored after a page reload");
assert.match(appJs, /await llamaRuntimeWait\(1800\)/, "build output must refresh frequently while the build is active");
assert.match(appJs, /requestSerial!==llamaRuntimeStatusRequestSerial/, "stale status responses must not overwrite a newer runtime snapshot");
assert.match(appJs, /item\.backend==="llama\.cpp"/);
assert.match(appJs, /llamaRuntimeFetch\("\/recommend"/, "automatic mode must request a backend resource recommendation");
assert.match(appJs, /async function runLlamaRuntimeWorkflow\(/, "primary action must run the full local preparation workflow");
assert.match(appJs, /async function llamaRuntimeEnsureBuild\(/, "missing or incompatible binaries must be prepared before loading");
assert.match(appJs, /async function llamaRuntimeWaitForModel\(/, "runtime startup must be polled until the local server is healthy");
assert.match(appJs, /last_smoke_test\?\.status==="passed"/, "successful loading must be checked against persisted inference validation");
assert.match(appJs, /llama_runtime_other_model_active/, "automation must not silently switch an active model");
assert.match(appJs, /llama_adaptive_capacity_pressure/, "automation must block when pressure remains at the minimum context");
assert.match(modelsHtml, /id="llamaManualProfileToggle"/, "manual parameters require an explicit opt-in control");
assert.match(modelsHtml, /id="llamaMoeCacheHostMiB"[^>]*value="0"/, "MoE host cache must be opt-in and default to zero");
assert.match(appJs, /llamaManualProfileToggle/, "manual parameters must require an explicit opt-in");
assert.match(appJs, /llamaRuntimeFetch\("\/smoke-test"/);
assert.match(appJs, /if\(lastSmoke\.status==="passed"\)lines\.push\("Smoke test: PASS"\)/, "persisted inference validation must remain visible after the final status refresh");
assert.match(llamaRuntime, /recommend_profile\(/, "runtime must own evidence-based profile selection");
assert.match(llamaRuntime, /generic-vulkan-adaptive/, "generic GGUFs must get adaptive Vulkan layer selection");
assert.match(llamaRuntime, /RADV_NOGTTSPILL_MIN_MESA = \(25, 2\)/, "nogttspill must be version-gated");
assert.match(appJs, /GGUF · Vulkan adaptativo/, "the UI must identify generic Vulkan profiles");
assert.match(appJs, /Flash Attention:/, "the UI must expose attention backend policy");
assert.match(appJs, /vulkanNeedsRebuild/, "the automatic flow must rebuild a CPU-only binary when Vulkan is ready");
assert.match(llamaRuntime, /KV_CACHE_RAM_SHARE = adaptive_memory_controller\.TARGET_KV_RAM_SHARE/, "llama.cpp must consume the shared AMCS KV budget policy");
assert.match(llamaRuntime, /def _kv_cache_ram_budget\(/, "runtime must calculate budget from current available RAM");
assert.match(llamaRuntime, /--no-kv-offload/, "KV cache must remain in system RAM");
assert.match(appJs, /kv_cache_ram_budget_bytes/, "UI must display the selected RAM budget");
assert.match(appJs, /KV Cache na RAM/, "UI must identify the host KV cache placement");
assert.match(modelsHtml, /40% da memória <code>MemAvailable<\/code>/);
assert.match(modelsHtml, /llamaRuntime=adaptive-0\.10\.0/);
assert.match(chatHtml, /llamaRuntime=adaptive-0\.10\.0/);
assert.match(llamaRuntime, /moe_cache_cpu_share/);
assert.match(llamaRuntime, /moe_cache_host_mib/, "runtime must expose the optional upstream MoE host tier");
assert.match(llamaRuntime, /pinned_revision_ready/, "the runtime must reject executables built from an older upstream pin");
assert.match(appJs, /revisionNeedsRebuild/, "the UI must rebuild executables when the upstream pin changes");
assert.match(llamaRuntime, /llama_smoke_test_http_/, "smoke-test failures must preserve HTTP status diagnostics");
assert.match(agent, /\/v1\/models\/gguf\/runtime\/recommend/, "Agent must allow the adaptive recommendation route");
assert.match(agent, /recommend_profile\(/, "Agent must delegate profile selection to the runtime manager");
assert.match(appCss, /\.llama-runtime-advanced/);
assert.match(agent, /def llama_cpp_chat_models\(/);
assert.match(agent, /"inference_validated": True/);
assert.match(agent, /"llama_runtime_busy"/);

assert.match(modelsHtml, /id="llamaResidentMode"[^>]*checked/, "the resident-session control must default enabled for explicit model loading");
assert.match(modelsHtml, /id="llamaRuntimeWarmupButton"/, "model panel must expose a warm-up retry");
assert.match(appJs, /resident_mode:residentMode/, "the load workflow must pass the resident preference");
assert.match(appJs, /llamaRuntimeFetch\("\/warmup"/, "the UI must invoke the measured warm-up endpoint");
assert.match(appJs, /last_warmup\?\.status==="passed"/, "resident readiness must require successful warm-up");
assert.match(appJs, /resident_enabled/, "resident readiness must require systemd enable confirmation");
assert.match(agent, /"\/v1\/models\/gguf\/runtime\/warmup"/, "Agent must expose a protected warm-up POST route");
assert.match(agent, /"\/v1\/models\/gguf\/runtime\/residency\/enable"/, "Agent must expose a protected enable-residency route");
assert.match(appJs, /llamaRuntimeFetch\("\/residency\/enable"/, "the Agent, not the sandboxed model service, enables the user-session target");
assert.match(appJs, /resident_ready/, "the UI must distinguish loaded from resident-ready");
assert.match(llamaRuntime, /def warmup\(/, "runtime must implement a measured warm-up");
assert.match(llamaRuntime, /first_fragment_ms/, "warm-up must record first-fragment latency");
assert.match(llamaRuntime, /self\._systemctl\("enable", UNIT_NAME/, "session autostart must be enabled after successful gates");

assert.match(modelsHtml, /id="llamaSpeculativeMode"/, "the GGUF runtime must expose opt-in N-gram speculative decoding");
assert.match(modelsHtml, /N-gram speculative não carrega um segundo modelo/, "the UI must disclose the N-gram memory/behavior tradeoff");
assert.match(appJs, /speculative_mode/, "the UI must pass the selected speculative policy to preflight, recommendation and start");
assert.match(appJs, /llama_speculative_mode_requires_reload/, "changing speculative policy must require a managed runtime restart");
assert.match(llamaRuntime, /--spec-type", "ngram-mod"/, "the pinned llama.cpp server must receive the N-gram mode only when selected");
assert.match(llamaRuntime, /SPECULATIVE_NGRAM_MEMORY_RESERVE_BYTES/, "N-gram cache must be included in the managed memory reserve");
assert.match(setupHtml, /id="ollamaOptimizationApply"/, "Setup must expose explicit Ollama profile application");
assert.match(setupHtml, /id="ollamaOptimizationRestore"/, "Setup must expose safe removal of the managed Ollama profile");
assert.match(setupHtml, /id="ollamaKvCacheType"/, "Setup must expose KV cache quantization control");
assert.match(setupHtml, /id="ollamaNumParallel"/, "Setup must expose bounded parallelism control");
assert.match(setupHtml, /id="ollamaGpuOverhead"/, "Setup must expose per-GPU overhead control");
assert.match(appJs, /profileOptions=applying\?\{/, "Setup must submit the validated advanced profile options");
assert.match(appJs, /gpu_overhead_mib:Number\(ollamaGpuOverhead/, "VRAM overhead control must be sent in MiB");
assert.match(fs.readFileSync(path.join(root, "assets", "app.css"), "utf8"), /\.ollama-optimization-options/, "advanced controls must have responsive styling");

assert.match(appJs, /OLLAMA_OPTIMIZATION_URL/, "the UI must call the protected Ollama optimization endpoints");
assert.match(agent, /ollama_optimization_action/, "the Agent must own the Ollama service configuration action");
assert.match(agent, /\/v1\/ollama\/optimization\/apply/, "the protected apply route must be allowlisted");
assert.match(agent, /\/v1\/ollama\/optimization\/restore/, "the protected restore route must be allowlisted");
assert.match(fs.readFileSync(path.join(root, "agent", "ollama_runtime_tuning.py"), "utf8"), /DROPIN_MARKER/, "Ollama changes must be stored in an owned reversible drop-in");

console.log("llama.cpp, N-gram speculation and Ollama optimization UI contracts: PASS");
