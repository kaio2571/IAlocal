const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const modelsHtml = fs.readFileSync(path.join(root, "pages", "models.html"), "utf8");
const chatHtml = fs.readFileSync(path.join(root, "pages", "chat.html"), "utf8");
const appJs = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const appCss = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const llamaRuntime = fs.readFileSync(path.join(root, "agent", "llama_cpp_runtime.py"), "utf8");

for (const id of [
  "llamaRuntimePanel", "llamaModelSelect", "llamaContextSize", "llamaGpuLayers",
  "llamaMoeCacheMiB", "llamaMoeCacheCpuShare",
  "llamaRuntimeBuildButton", "llamaRuntimePreflightButton", "llamaRuntimeStartButton",
  "llamaRuntimeSmokeButton", "llamaRuntimeStopButton", "llamaRuntimeState", "llamaRuntimeDetails"
]) {
  assert.match(modelsHtml, new RegExp('id="' + id + '"'), "Modelos page must expose " + id);
}
assert.match(modelsHtml, /app\.js\?v=llama-cpp-runtime-0\.3\.0/);
assert.match(modelsHtml, /<section class="panel">[\s\S]*id="modelList"/);
assert.match(chatHtml, /app\.js\?v=llama-cpp-runtime-0\.3\.0/);
assert.match(appJs, /GGUF_RUNTIME_URL/);
assert.match(appJs, /item\.backend==="llama\.cpp"/);
assert.match(appJs, /llamaModelSelect/);
assert.match(appJs, /moe_cache_mib/);
assert.match(appJs, /moe_cache_cpu_share/);
assert.match(llamaRuntime, /--moe-cache-mib/);
assert.match(llamaRuntime, /--moe-cache-cpu-share/);
assert.match(appJs, /llamaRuntimeFetch\("\/smoke-test"/);
assert.match(appJs, /let actionFeedback=""/, "runtime action feedback must be retained through the final status refresh");
assert.match(appJs, /Resultado da ação \(/, "runtime panel must display action feedback after refreshing status");
assert.match(appJs, /lastSmoke\.status==="failed"&&lastSmoke\.error/, "runtime panel must display persisted smoke-test failures");
assert.match(llamaRuntime, /llama_smoke_test_http_/, "smoke-test failures must preserve HTTP status diagnostics");
assert.match(llamaRuntime, /"status": "failed"/, "smoke-test failures must be persisted");
assert.match(appJs, /selected\.backend==="llama\.cpp"/);
assert.match(appJs, /status\.can_start\|\|status\.can_switch_model/);
assert.match(appJs, /não oferece anexos nem modo de raciocínio/);
assert.match(appCss, /\.llama-runtime-panel/);
assert.match(agent, /def llama_cpp_chat_models\(/);
assert.match(agent, /"inference_validated": True/);
assert.match(agent, /"llama_runtime_busy"/);
console.log("llama.cpp runtime UI and chat integration contracts: PASS");
