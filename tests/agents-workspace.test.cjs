"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const read = (relative) => fs.readFileSync(path.join(root, relative), "utf8");
const html = read("pages/agents.html");
const ui = read("assets/agents.js");
const runtime = read("agent/agent_runtime.py");
const api = read("agent/ialocal_agent.py");
const installer = read("agent/install.sh");
const manifest = JSON.parse(read("agent/environment-manifest.json"));
const docs = read("docs/agents-runtime-v1.md");

// The Agents page must be an operational workspace, not an informational mock.
for (const id of [
  "agentProfileForm", "agentName", "agentPurpose", "agentInstructions",
  "agentModel", "agentContextTokens", "agentOutputTokens", "agentTemperature",
  "agentTaskForm", "agentTaskInput", "agentExecutionPanel", "agentRuns"
]) {
  assert.match(html, new RegExp('id="' + id + '"'), "missing operational UI: " + id);
}
assert.match(html, /assets\/agents\.js\?v=/);
assert.match(html, /sem teto fixo|sem um número máximo configurado/i);

// The browser creates/updates profiles, starts tasks and resumes persisted runs.
assert.match(ui, /action: state\.editingId \? "update" : "create"/);
assert.match(ui, /action: "run"/);
assert.match(ui, /\/v1\/agents\/runs/);
assert.match(ui, /run\.status === "queued" \|\| run\.status === "running"/);
assert.match(ui, /new EventSource|pollRun/);

// The runtime has no configured profile or queue ceiling and deliberately
// serializes inference to keep concurrent model loads from exhausting memory.
assert.match(runtime, /"scheduler": "single-local-inference-worker"/);
assert.match(runtime, /"agent_count_limit": None/);
assert.match(runtime, /"queue_limit": None/);
assert.match(runtime, /self\._queue\.put\(run_id\)/);
assert.match(runtime, /status.*"queued"/);
assert.match(runtime, /MEMORY_TURNS_TO_LOAD/);
assert.match(runtime, /_recover_runs/);
assert.match(runtime, /agent_runtime_restarted/);

// Local API is guarded by the Agent's explicit POST allow-list and delegates to
// the same Ollama chat adapter used by the rest of IAlocal.
assert.match(api, /import agent_runtime/);
assert.match(api, /VERSION = "0\.31\.23"/);
assert.match(api, /"\/v1\/agents"/);
assert.match(api, /AgentRuntimeManager\(/);
assert.match(api, /chat=ollama_chat/);
assert.match(api, /context_window=ollama_attachment_context_window/);
assert.match(runtime, /_effective_generation_budgets/);
assert.match(runtime, /chat_context_budget\.plan_chat_context/);
assert.match(api, /action == "create"/);
assert.match(api, /action == "run"/);

// Installer packages the module and explicitly grants access only to the
// isolated registry, memory and runtime directories.
assert.match(installer, /EXPECTED_AGENT_VERSION="0\.31\.23"/);
assert.match(installer, /"\$AI_ROOT\/Agents\/Registry"/);
assert.match(installer, /"\$AI_ROOT\/Agents\/Memory"/);
assert.match(installer, /"\$AI_ROOT\/Agents\/Runtime"/);
assert.equal(manifest.agent_version, "0.31.23");
assert.equal(manifest.manifest_version, "1.0.29");
assert.ok(manifest.agent_python_modules.includes("agent_runtime.py"));
assert.match(docs, /single-local-inference-worker|um único worker/i);
assert.match(docs, /shell|ferramentas do sistema/i);

console.log("Agentes: interface, API local, persistência, scheduler, memória isolada e pacote de instalação validados.");
