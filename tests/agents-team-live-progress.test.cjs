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
const manifest = JSON.parse(read("agent/environment-manifest.json"));

assert.ok(page.includes('id="agentTeamLiveProgress"'));
assert.ok(page.includes('id="agentTeamHistoryView"'));
assert.ok(page.includes('id="agentTeamHistorySearch"'));
assert.ok(page.includes('id="agentTeamHistoryBack"'));
assert.ok(page.includes('id="agentTeamHistoryViewCount"'));
assert.ok(page.includes('id="agentTeamHistoryNotice"'));
assert.ok(runtime.includes("function setHistoryNotice(message, kind = \"info\")"));
assert.ok(styles.includes('.agents-team-history-notice[data-state="error"]'));
assert.ok(runtime.includes("function setHistoryView(open)"));
assert.ok(runtime.includes('row.className = "chat-history-entry"'));
assert.ok(runtime.includes("result.deleted_conversation_id !== conversationId"));
assert.ok(workspace.includes("def _team_conversation_lock("));
assert.ok(workspace.includes("agent_team_conversation_already_running"));
assert.ok(workspace.includes("recovered_after_restart"));
assert.ok(workspace.includes('"conversation_id": item.get("conversation_id")'));
assert.ok(runtime.includes("state.activeConversationId = String(session.conversation_id)"));
assert.ok(runtime.includes('item.disabled = state.busy && item.dataset.deleteTeamConversationId === state.activeConversationId'));
assert.ok(page.includes("team-chat-workspace-0.15.0"));
assert.ok(page.includes("agents-responsive-1.16.0"));
assert.ok(page.includes('id="agentTeamHistoryLoadMore"'));
assert.ok(page.includes("agents-responsive-1.15.0"));

assert.match(runtime, /MINIMUM_AGENT_VERSION = "[0-9]+\.[0-9]+\.[0-9]+"/);
assert.ok(runtime.includes("function renderTeamLiveProgress(session)"));
assert.ok(runtime.includes("function cancelTeamRun()"));
assert.ok(runtime.includes("async function sendTeamCancellation(sessionId)"));
assert.ok(runtime.includes('prompt.value = "";'));
assert.ok(runtime.includes("<span>Parar</span>"));
assert.ok(runtime.includes("cancelTeamRun();"));
assert.ok(runtime.includes("agent_team_cancelled"));
assert.ok(runtime.includes("agentTeamLiveProgress"));
assert.ok(runtime.includes("output.hidden = sessionActive"));
assert.ok(runtime.includes("result.hidden = false"));
assert.ok(!runtime.includes("result.hidden = sessionActive"));
assert.ok(runtime.includes('sessions/" + encodeURIComponent(sessionId) + "/cancel'));
assert.ok(runtime.includes("error.details = payload.details"));

const agentVersionMatch = agent.match(/^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"$/m);
const minimumVersionMatch = runtime.match(/MINIMUM_AGENT_VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"/);
assert.ok(agentVersionMatch, "Agent must publish a semantic version");
assert.ok(minimumVersionMatch, "Chat runtime must declare its minimum Agent version");
assert.equal(manifest.agent_version, agentVersionMatch[1]);
const versionParts = value => value.split(".").map(Number);
const isAtLeastVersion = (actual, minimum) => {
  const left = versionParts(actual);
  const right = versionParts(minimum);
  for (let index = 0; index < 3; index += 1) {
    if (left[index] !== right[index]) return left[index] > right[index];
  }
  return true;
};
assert.ok(
  isAtLeastVersion(agentVersionMatch[1], minimumVersionMatch[1]),
  `Agent ${agentVersionMatch[1]} is older than required ${minimumVersionMatch[1]}`
);
assert.match(manifest.manifest_version, /^[0-9]+\.[0-9]+\.[0-9]+$/);
assert.ok(agent.includes('r"/v1/agents/team/sessions/([a-f0-9]{32})/cancel"'));
assert.ok(agent.includes("cancel_team_session(cancel_match.group(1))"));
assert.ok(workspace.includes("def cancel_team_session("));
assert.ok(workspace.includes("_TEAM_CANCEL_EVENTS"));
assert.ok(workspace.includes('session["status"] = "cancelled"'));
assert.ok(workspace.includes("agent_team_cancelled"));


assert.ok(page.includes('class="chat-workbench agents-chat-workbench"'), "Agents must use the shared Chat workbench without reserving an idle monitor column");
assert.ok(page.includes('class="chat-main-column agents-main-column"'), "the Agent conversation must live in the Chat main column");
assert.ok(page.includes('class="chat-runtime-dock agents-team-monitor-dock agents-team-progress agents-team-progress-rail" aria-label="Monitor da equipe" hidden'), "the team monitor must start hidden until a real session exists");
assert.ok(page.includes('id="agentTeamProgressEmpty"'), "the dock must retain its accessible fallback placeholder");
assert.ok(styles.includes('grid-template-areas: "conversation monitor"'), "desktop Agents must mirror the two-track Chat workbench when monitoring a session");
assert.ok(/grid-template-areas:\s*"conversation"\s*"monitor";/.test(styles), "compact layouts must stack the team monitor below the chat");
assert.ok(styles.includes("grid-template-columns: minmax(0, 1fr) minmax(280px, clamp(280px, 24vw, 360px));"), "desktop Agents must use the consolidated two-column contract");
assert.ok(styles.includes(".agents-team-monitor-dock"), "the team monitor must be styled as a Chat right dock");
assert.ok(styles.includes("height: min(68dvh, 760px);"), "the active team monitor must have a viewport-bounded desktop height");
assert.ok(styles.includes("max-height: calc(100dvh - 120px);"), "the team monitor must remain inside the visible viewport");
assert.ok(resourceRuntime.includes("--agents-resource-monitor-max-height"), "the floating monitor must receive the remaining vertical lane");
assert.ok(resourceRuntime.includes("--agents-resource-monitor-width"), "the floating monitor must fit the available team monitor lane width");
assert.ok(appStyles.includes(".resource-monitor-dock[data-placement=\"side\"][data-agents-progress=\"true\"]"), "the floating monitor must not spill into the conversation column");
assert.ok(resourceRuntime.includes("window.innerHeight-railRect.bottom-18-16"), "the floating monitor must start below the full-height team dock with a 16px gap");
assert.ok(!resourceRuntime.includes("setProperty(\"--agents-resource-monitor-rail-max-height\""), "the resource dock must not reduce the team monitor height");
assert.ok(appStyles.includes(".resource-monitor-dock[data-agents-progress=\"true\"].is-expanded"), "the floating monitor must scroll inside its available lane");
assert.ok(styles.includes("#ialocalResourceMonitor.is-expanded #resourceMonitorToggle"), "the expanded monitor close control must remain above its content");
assert.ok(styles.includes("Unified Agents layout contract"), "legacy duplicate grid rules must be replaced by one layout contract");
assert.ok(runtime.includes("historyCursor") && runtime.includes("loadMoreTeamHistory"), "history should load cursor pages instead of truncating at the first page");
assert.ok(styles.includes(".agents-chat-workbench:not(.has-team-progress)"), "idle Agents must use the full conversation width");
assert.ok(styles.includes("width: calc(100% - 48px);"), "Agents must share the Chat content width contract");
assert.ok(runtime.includes("function setTeamMonitorVisible(visible)"), "team monitor visibility must be controlled by session state");
assert.ok(runtime.includes("setTeamMonitorVisible(hasSessionDetails);"), "a real team session must activate the monitor");
assert.ok(runtime.includes("teamSessionIsActive(latest.last_status)"), "finished history must not open its monitor until the user selects that conversation");
assert.ok(runtime.includes('section.hidden = !shouldShow;'), "the monitor must remain hidden without a session");
assert.ok(runtime.includes("chatPanel.hidden = state.historyViewOpen;"), "history replaces only the conversation while a session monitor is available");
assert.ok(runtime.includes("const targetWidth = availableWidth;"), "history fills the Chat main column rather than using a centered half-width");
assert.ok(styles.includes(".agents-team-live-progress"));
assert.ok(styles.includes(".agents-team-live-phase"));
assert.ok(styles.includes("is-cancelled"));

console.log("Shared-agent live phases, Chat-style history and cooperative cancellation tests passed.");
