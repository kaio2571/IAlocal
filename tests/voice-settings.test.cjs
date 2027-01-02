"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const app = readAppSource();
const manager = fs.readFileSync(path.join(root, "agent", "voice_install_manager.py"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const runtime = fs.readFileSync(path.join(root, "agent", "voice_runtime_server.py"), "utf8");

for (const id of [
  "voiceSettingsPanel", "voiceActiveStatus", "voiceModelSelect",
  "voiceDiagnosticStatus", "voiceTechnicalOutput", "voiceRefreshButton",
  "voiceActivateButton", "voiceTestButton"
]) {
  assert.ok(html.includes('id="' + id + '"'), "settings UI must expose " + id);
}

assert.match(app, /VOICE_STATUS_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/voice\/status"/);
assert.match(app, /VOICE_ACTIVATE_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/voice\/activate"/);
assert.match(app, /async function refreshVoiceSettings\(\)/);
assert.match(app, /async function activateSelectedVoice\(\)/);
assert.match(app, /async function playVoiceVerificationSample\(\)/);
assert.match(app, /samples_f32le/);
assert.match(app, /context\.createBuffer\(1,count,rate\)/);
assert.match(app, /speech_generation_failed/);
assert.match(app, /credential_migrated/);

assert.match(manager, /def activate\(self, model_id: str\)/);
assert.match(manager, /def diagnostics\(self\)/);
assert.match(manager, /item\["can_activate"\] = bool\(item\["status"\] == "ready" and item\["ready"\]\)/);
assert.match(manager, /voice_runtime_artifact_unsafe/);
assert.match(manager, /Keep the venv entry-point path/);
assert.match(agent, /runtime_python_entry/);
assert.match(agent, /def _read_voice_runtime_token/);
assert.match(agent, /def _probe_voice_runtime/);
assert.match(agent, /route == "\/v1\/voice\/status"/);
assert.match(agent, /route == "\/v1\/voice\/activate"/);
assert.match(agent, /voice_runtime_port_conflict/);
assert.match(runtime, /PiperVoice\.load\(str\(model\), config_path=str\(config\), use_cuda=False\)/);

console.log("Voice selection and diagnostics tests passed.");
