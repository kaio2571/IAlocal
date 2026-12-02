"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");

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
assert.match(app, /data-remove-source="model-file-location"/);
assert.match(app, /data-remove-location=/);
assert.match(app, /location\?\{location\}/, "the selected location must be sent to the Agent");
assert.match(app, /arquivos de configuração e outros arquivos serão preservados/);
assert.match(agent, /def uninstall_model_file_location\(/);
assert.match(agent, /model_location_outside_recognized_roots/);
assert.match(agent, /model_location_symlink_not_followed/);
assert.match(agent, /expected_file\.unlink\(\)/, "only individually recognized weight files may be removed");
assert.match(css, /\.model-location-list/);
console.log("Model location uninstall regression checks passed.");
