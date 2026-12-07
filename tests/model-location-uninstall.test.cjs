"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const ggufInspector = fs.readFileSync(path.join(root, "agent", "gguf_inspector.py"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const installer = fs.readFileSync(path.join(root, "agent", "install.sh"), "utf8");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "agent", "environment-manifest.json"), "utf8"));

const start = app.indexOf("function groupInventoryModels(models){");
const end = app.indexOf("\nfunction renderModels(data){", start);
assert.ok(start >= 0 && end > start, "model grouping function must exist");
const groupInventoryModels = new Function(app.slice(start, end) + "; return groupInventoryModels;")();
const model = groupInventoryModels([
  {name:"model.safetensors",source:"model-file",relative_path:"stable-diffusion-1-5/model.safetensors",path:"/mnt/AI/Models/stable-diffusion-1-5/model.safetensors",locations:["/mnt/AI/Models/stable-diffusion-1-5/model.safetensors","/home/user/Models/stable-diffusion-1-5/model.safetensors"],size_bytes:100},
  {name:"diffusion_pytorch_model.bin",source:"model-file",relative_path:"stable-diffusion-1-5/diffusion_pytorch_model.bin",path:"/mnt/AI/Models/stable-diffusion-1-5/diffusion_pytorch_model.bin",locations:["/mnt/AI/Models/stable-diffusion-1-5/diffusion_pytorch_model.bin"],size_bytes:200}
])[0];

assert.deepEqual(model.location_roots.sort(), [
  "/home/user/Models/stable-diffusion-1-5",
  "/mnt/AI/Models/stable-diffusion-1-5"
].sort(), "each physical model copy must appear once as an uninstallable location");
assert.equal(model.artifact_count, 2);
const qwenShards = groupInventoryModels([
  "00001", "00002", "00003", "00004"
].map((part) => ({
  name: "qwen3-coder-next-f16-" + part + "-of-00004.gguf",
  source: "model-file",
  relative_path: "Qwen3-Coder-Next-F16/qwen3-coder-next-f16-" + part + "-of-00004.gguf",
  path: "/mnt/AILocal/AI/Models/Qwen3-Coder-Next-F16/qwen3-coder-next-f16-" + part + "-of-00004.gguf",
  size_bytes: 100
})));
assert.equal(qwenShards.length, 1, "four GGUF shards from one directory must be grouped as one model");
assert.equal(qwenShards[0].display_name, "Qwen3-Coder-Next-F16");
assert.equal(qwenShards[0].artifact_count, 4);
assert.equal(qwenShards[0].size_bytes, 400);
assert.match(app, /data-remove-source="model-file-location"/);
assert.match(app, /data-remove-location=/);
assert.match(app, /location\?\{location\}/, "the selected location must be sent to the Agent");
assert.match(app, /configurações e outros arquivos serão preservados/);
assert.match(agent, /def uninstall_model_file_location\(/);
assert.match(agent, /import gguf_inspector/, "Agent must include the bounded local GGUF metadata reader");
assert.match(agent, /"\/v1\/models\/gguf\/inspect"/, "GGUF metadata inspection must use an explicit local Agent route");
assert.match(ggufInspector, /MAX_HEADER_BYTES = 64 \* 1024 \* 1024/, "GGUF inspection must enforce a bounded header read");
assert.match(app, /const GGUF_INSPECT_URL = "http:\/\/127\.0\.0\.1:47653\/v1\/models\/gguf\/inspect"/, "GGUF inspection must remain on the loopback Agent");
assert.match(app, /data-inspect-gguf=/, "Grouped GGUF models must expose a metadata inspection action");
assert.match(app, /function inspectGgufModel\(button\)/, "Models UI must render the read-only GGUF report");
assert.match(app, /Payloads dos tensores: não lidos · Pesos carregados: não · Checksums: não calculados/, "The report must disclose the exact scope of read-only inspection");
assert.match(agent, /Path\("\/mnt\/AILocal\/AI\/Models"\)/, "canonical IAlocal model store must be scanned");
assert.match(agent, /max_model_files_per_root = 2500/, "model-file scan budget must be independent for each root");
assert.match(agent, /path\.suffix\.lower\(\) not in MODEL_EXTENSIONS/, "non-model files must not consume model scan budget");
const agentVersion = agent.match(/^VERSION = "([^"]+)"$/m)?.[1];
const installerVersion = installer.match(/^EXPECTED_AGENT_VERSION="([^"]+)"$/m)?.[1];
assert.ok(agentVersion, "Agent version must be declared");
assert.equal(installerVersion, agentVersion, "Installer expected version must match the Agent package version");
assert.equal(manifest.agent_version, agentVersion, "Environment manifest version must match the Agent package version");
assert.match(agent, /import llama_cpp_runtime/, "Agent must include the llama.cpp runtime integration");
const modelsPage = fs.readFileSync(path.join(root, "pages", "models.html"), "utf8");
assert.match(modelsPage, /id="modelsRefreshButton"/, "Models page must expose a manual inventory refresh");
assert.match(app, /page==="models"\?"modelsRefreshButton":"scanButton"/, "manual Models refresh must reuse the shared inventory scan");
assert.match(app, /refreshButton\.addEventListener\("click",\(\)=>void scanComputer\(\{automatic:false,redirectToOverview:false\}\)\)/, "manual refresh must bypass the five-minute saved-inventory freshness check");
assert.match(agent, /model_location_outside_recognized_roots/);
assert.match(agent, /model_location_symlink_not_followed/);
assert.match(agent, /target\.unlink\(\)/, "only individually recognized weight files may be removed");
assert.match(css, /\.model-location-list/);
console.log("Model location uninstall regression checks passed.");
