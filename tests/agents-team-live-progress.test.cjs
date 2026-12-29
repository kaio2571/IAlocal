"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const read = relative => fs.readFileSync(path.join(__dirname, "..", relative), "utf8");
const runtime = read("assets/agents-runtime.js");
const page = read("pages/agents.html");
const styles = read("assets/agents-responsive.css");
const appStyles = read("assets/app.css");
const resourceRuntime = read("assets/app.js");
const agent = read("agent/ialocal_agent.py");
const workspace = read("agent/agents_runtime.py");
const orchestrator = read("agent/backend/agents/team_orchestrator.py");
const planning = read("agent/backend/agents/team_planning.py");
const teamImplementation = workspace + "\n" + orchestrator + "\n" + planning;
const agentRoutes = read("agent/backend/api/routes/agents.py");
const execution = read("agent/team_execution_runtime.py");
const manifest = JSON.parse(read("agent/environment-manifest.json"));

for (const id of [
  "agentTeamModelSelect", "agentTeamModelHint", "agentTeamRunForm", "agentTeamTask",
  "agentTeamRunButton", "agentTeamHistoryToggle", "agentTeamHistoryView",
  "agentTeamHistorySearch", "agentTeamHistoryBack", "agentTeamHistoryLoadMore",
  "agentTeamConversationHistory", "agentTeamLiveProgress", "agentTeamProgress",
  "agentTeamProgressList", "agentTeamDetailsDialog", "agentTeamTimeline",
  "agentTeamArtifacts", "agentTeamResourceSummary", "agentTeamTokenRate",
  "agentTeamThinkToggle", "agentTeamThinkPanel", "agentTeamThinkModeLabel",
  "agentTeamAttachmentButton", "agentTeamAttachmentInput", "agentTeamAttachmentList",
  "agentTeamUserAttachments"
]) {
  if (id === "agentTeamResourceSummary") continue; // Resource cards are created from the session report.
  assert.ok(page.includes('id="' + id + '"'), "Agents v2 must preserve controller target #" + id);
}

assert.match(page, /agents-workspace-v2\.4\.1/);
assert.match(page, /agents-runtime\.js\?v=agents-workspace-v2\.4\.1/);
for (const mode of ["off", "normal", "deep", "extended"]) {
  assert.ok(page.includes('data-think-mode="' + mode + '"'), "Agents must expose Think mode " + mode);
}
assert.ok(page.includes('accept=".txt,.md,.csv,.json,.docx,.xlsx,.pptx,.pdf'));
assert.ok(page.includes("Até 4.096 tokens"));
assert.match(page, /class="chat-workbench agents-chat-workbench"/);
assert.match(page, /class="chat-main-column agents-main-column agents-workspace-main"/);
assert.match(page, /class="agents-monitor-panel chat-runtime-dock agents-team-monitor-dock agents-team-progress agents-team-progress-rail" aria-label="Monitor da equipe" hidden/);
assert.ok(page.includes('class="agents-model-control agents-team-model-picker"'));
assert.ok(page.includes('class="agents-history-view agents-team-history-view panel chat-history-view"'));
assert.ok(page.includes('class="agents-load-more agents-team-history-load-more"'));

assert.match(runtime, /MINIMUM_AGENT_VERSION = "0\.31\.91"/);
assert.match(runtime, /async function loadThinkPreferences\(\)/);
assert.match(runtime, /async function selectThinkMode\(mode\)/);
assert.match(runtime, /async function uploadTeamAttachment\(file, conversationId\)/);
assert.match(runtime, /X-IAlocal-Chunk-SHA256/);
assert.match(runtime, /function teamSessionThroughput\(session\)/);
assert.match(runtime, /renderTeamTokenRate\(session\)/);
assert.match(runtime, /function renderTeamLiveProgress\(session\)\s*\{\s*renderTeamTokenRate\(session\)/);
assert.match(runtime, /"Think", session\.think_enabled/);
assert.match(runtime, /generation_summary/);
assert.match(runtime, /observed_output_tokens_per_second/);
assert.match(runtime, /new_conversation: state\.currentConversationIsNew/);
assert.match(runtime, /think: state\.thinkEnabled/);
assert.match(runtime, /function renderTeamLiveProgress\(session\)/);
assert.match(runtime, /function cancelTeamRun\(\)/);
assert.match(runtime, /async function sendTeamCancellation\(sessionId\)/);
assert.match(runtime, /function setHistoryView\(open\)/);
assert.match(runtime, /function setHistoryNotice\(message, kind = "info"\)/);
assert.match(runtime, /TEAM_MODEL_STORAGE_KEY/);
assert.match(runtime, /const requestBody = \{\s*message,\s*model: selectedModel,\s*new_conversation: state\.currentConversationIsNew,\s*think: state\.thinkEnabled\s*\};/);
assert.match(runtime, /if \(conversationId\) requestBody\.conversation_id = conversationId;/);
assert.match(runtime, /if \(!conversationId && state\.stagedAttachments\.length\)/);
assert.match(runtime, /requestBody\.attachments = uploadedReferences\.map\(item => item\.id\)/);
assert.match(runtime, /attachment_context_budget_exceeded/);
assert.match(runtime, /resourceLifecycle = session\.resource_lifecycle/);
assert.match(runtime, /Ciclo de memória e GPU/);
assert.match(runtime, /ollama_model_placement/);
assert.match(runtime, /Descarregado · ausência confirmada em \/api\/ps/);
assert.match(runtime, /state\.availableTeamModels\.includes\(selectedModel\)/);
assert.match(runtime, /agent_team_cancelled/);

assert.match(agent, /^VERSION = "0\.31\.96"$/m);
assert.match(agent, /attachment_processor\.prepare_full_context\(/);
assert.match(agent, /think=think_enabled/);
assert.match(agent, /create_conversation=new_conversation/);
assert.match(agent, /agents_routes\.handle_get\(/);
assert.match(agent, /agents_routes\.handle_delete\(/);
assert.match(agent, /agents_routes\.handle_post\(/);
assert.match(agent, /if route == "\/v1\/agents\/team\/run":/, "Team generation remains in the HTTP handler");
assert.match(agentRoutes, /\/v1\/agents\/team\/conversations/);
assert.match(agentRoutes, /\/v1\/agents\/team\/sessions/);
assert.match(agentRoutes, /\/v1\/agents\/team\/backups/);
assert.doesNotMatch(agentRoutes, /\/v1\/agents\/team\/run/);
assert.match(agent, /TeamExecutionController/);
assert.match(agent, /team_controller\.run\(/);
assert.match(manifest.agent_version, /^0\.31\.96$/);
assert.match(manifest.manifest_version, /^1\.1\.19$/);
assert.ok(manifest.agent_python_modules.includes("team_execution_runtime.py"));
assert.ok(manifest.agent_python_package_modules.includes("backend/agents/team_orchestrator.py"));
assert.ok(manifest.agent_python_package_modules.includes("backend/agents/team_planning.py"));
assert.ok(manifest.agent_python_package_modules.includes("backend/agents/team_parallelism.py"));

assert.match(workspace, /gpu_partial_offload_available/);
assert.match(workspace, /execution_mode": "gpu_candidate" if gpu_partial_offload_available else "ollama_auto"/);
assert.doesNotMatch(teamImplementation, /generation_options\["num_gpu"\]\s*=\s*0/);
assert.doesNotMatch(teamImplementation, /planner_options\["num_gpu"\]\s*=\s*0/);
assert.match(workspace, /def record_team_resource_lifecycle\(/);
assert.match(orchestrator, /def record_team_resource_lifecycle\(/);
assert.match(workspace, /class _TeamOrchestrator/);
assert.match(workspace, /return _TeamOrchestrator\(self\)\.run\(/);
assert.match(workspace, /from backend\.agents\.team_orchestrator import TeamOrchestrator/);
assert.match(orchestrator, /class TeamOrchestrator/);
assert.match(execution, /class TeamExecutionRuntime/);
assert.match(execution, /class TeamExecutionController/);
assert.match(execution, /max_concurrent_generations/);
assert.match(execution, /_configured_server_parallelism/);
assert.match(orchestrator, /ThreadPoolExecutor/);
assert.match(orchestrator, /batch = ready_assignments\[:_workers\]/);
assert.match(planning, /planner_dependency_target_missing/);
assert.match(planning, /class TeamPlanningService/);
assert.match(planning, /def _plan_team\(/);
assert.match(workspace, /def _plan_team\(/);
assert.match(orchestrator, /def _planning_service\(/);
assert.match(orchestrator, /_planning_service\(\)\._plan_team\(/);
assert.match(planning, /self\._select_auto_model\(/);
assert.match(orchestrator, /specialist_retry/);
assert.match(orchestrator, /peer_review_retry/);
assert.match(orchestrator, /synthesis_retry_reason/);
assert.match(execution, /self\._generation_condition = threading\.Condition\(\)/);
assert.match(execution, /self\._active_generations = 0/);
assert.match(execution, /while self\._active_generations:/);
assert.match(execution, /self\._close_lock = threading\.Lock\(\)/);
assert.match(execution, /think_enabled/);
assert.match(execution, /attachment_context/);
assert.match(workspace, /input_attachments/);
assert.match(workspace, /attachment_context/);
assert.match(workspace, /create_conversation/);
assert.match(execution, /keep_alive/);
assert.match(execution, /unloaded_verified/);
assert.match(execution, /memory\.current/);
assert.match(execution, /host_resident_model_bytes/);
assert.match(execution, /measurements_are_not_additive/);
assert.match(resourceRuntime, /dockOverlapsComposer\|\|expandedSideDockNeedsLane\|\|dockNearComposer\|\|\(!sidePlacement&&composerVisible\)/);

assert.match(styles, /\.agents-composer-tools/);

assert.match(runtime, /function renderTeamIcon\(name\)/);
assert.ok(runtime.includes("return '<span data-lucide=\"" + "' + name + '" + "\" aria-hidden=\"true\">" + "' + markup + '" + "</span>';"),
  "dynamic send/stop icons must preserve the same data-lucide wrapper DOM as static controls");
assert.match(runtime, /window\.IAlocalLucideSvg/);
assert.doesNotMatch(runtime, /window\.lucide\.createIcons/);
assert.match(resourceRuntime, /window\.IAlocalLucideSvg = lucideSvg/);
assert.match(resourceRuntime, /async function initialize\(\)\{\s*applyReducedTransparencyPreference\(\);\s*\/\/ Paint local SVGs before any network-backed preference loading can delay the UI\.\s*renderNavigationIcons\(\);\s*await loadLocalSettings\(\);/,
  "local Lucide icons must render before asynchronous settings initialization");
for (const iconName of ["paperclip", "brain", "chevron-down", "shield-check", "arrow-left", "arrow-right", "list-checks", "arrow-up-right", "loader-circle", "arrow-up", "history", "plus"]) {
  assert.ok(
    resourceRuntime.includes("  " + iconName + ":") || resourceRuntime.includes('  "' + iconName + '":'),
    "Bundled Lucide renderer must contain " + iconName
  );
}
assert.match(styles, /\.agents-tool-button > \[data-lucide\]/);
assert.match(styles, /\.agents-tool-button > \[data-lucide\] > svg/);
assert.match(styles, /\.agents-quiet-button > \[data-lucide\]/);
assert.match(styles, /\.agents-quiet-button > \[data-lucide\] > svg/);
assert.match(styles, /\.agents-header-actions \.chat-history-count/);
assert.equal(
  styles.split('body[data-page="agents"] .agents-quiet-button {').length - 1,
  1,
  "Quiet button layout must have one canonical base rule"
);
assert.equal(
  styles.split('body[data-page="agents"] .agents-quiet-button > [data-lucide] > svg {').length - 1,
  1,
  "Quiet button nested SVG must have one canonical sizing rule"
);
assert.match(page, /agentTeamHistoryToggle[\s\S]*data-lucide="history"/);
assert.match(page, /agentTeamNewConversation[\s\S]*data-lucide="plus"/);
assert.match(styles, /\.agents-think-option \[data-lucide\] > svg/);
assert.match(styles, /\.agents-composer-info > \[data-lucide\] > svg/);
assert.doesNotMatch(styles, /\.agents-tool-button \[data-lucide\] \{ width:14px;height:14px; \}/);
assert.doesNotMatch(appStyles, /\.agents-chat-composer\{/);

assert.equal((styles.match(/\.agents-composer-tools\s*\{[^}]*display:\s*grid;/g) || []).length, 1,
  "Agents composer layout must have one canonical grid rule");
assert.equal((styles.match(/\.agents-tool-button\s*\{/g) || []).length, 1,
  "Agents tool button base must not be duplicated");
assert.equal((styles.match(/\.agents-think-toggle\s*\{/g) || []).length, 1,
  "Think toggle base must not be duplicated");
assert.match(styles, /\.agents-tool-button > svg/);
assert.match(styles, /\.agents-chat-composer > textarea/);
assert.match(styles, /\.agents-send-button > svg/);
assert.match(styles, /min-height:\s*42px/);
assert.match(styles, /\.agents-think-panel/);
assert.match(styles, /\.agents-token-rate/);
assert.match(styles, /grid-template-areas:\s*"conversation monitor"/);
assert.match(styles, /grid-template-areas:\s*"conversation"\s*"monitor"/);
assert.match(styles, /grid-template-columns:\s*minmax\(0,1fr\)\s+minmax\(300px,min\(360px,32%\)\)/);
assert.match(styles, /height:\s*min\(50dvh,540px\)/);
assert.match(styles, /min-height:\s*min\(420px,calc\(100dvh - 180px\)\)/);
assert.match(styles, /max-height:\s*min\(540px,calc\(100dvh - 180px\)\)/);
assert.match(styles, /\.agents-team-history-view\s*\{[^}]*width:\s*100%/);
assert.match(styles, /\.agents-team-history-load-more\s*\{[^}]*display:\s*block/);
assert.match(styles, /\.agents-team-history-notice\[data-state="error"\]/);
assert.match(styles, /\.agents-chat-workbench:has\(> \.agents-team-monitor-dock:not\(\[hidden\]\)\)/);
assert.ok(styles.includes("#ialocalResourceMonitor.is-expanded #resourceMonitorToggle"));

assert.ok(resourceRuntime.includes("--agents-resource-monitor-max-height"));
assert.ok(resourceRuntime.includes("--agents-resource-monitor-width"));
assert.ok(resourceRuntime.includes('workbench.querySelector(".agents-team-progress-rail:not([hidden])")'));
assert.ok(appStyles.includes('.resource-monitor-dock[data-placement="side"][data-agents-progress="true"]'));
assert.ok(appStyles.includes('.resource-monitor-dock[data-agents-progress="true"].is-expanded'));

console.log("Agents workspace v2 layout, sequential inference and memory lifecycle contracts passed.");
