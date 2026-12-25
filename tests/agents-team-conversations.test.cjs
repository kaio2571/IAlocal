"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const runtime = fs.readFileSync(path.join(__dirname, "..", "assets", "agents-runtime.js"), "utf8");
const page = fs.readFileSync(path.join(__dirname, "..", "pages", "agents.html"), "utf8");
const agent = fs.readFileSync(path.join(__dirname, "..", "agent", "ialocal_agent.py"), "utf8");
const workspace = fs.readFileSync(path.join(__dirname, "..", "agent", "agents_runtime.py"), "utf8");
const styles = fs.readFileSync(path.join(__dirname, "..", "assets", "agents-responsive.css"), "utf8");

assert.match(page, /id="agentTeamNewConversation"/);
assert.match(page, /id="agentTeamConversationHistory"/);
assert.match(page, /id="agentTeamHistoryView"/);
assert.match(page, /id="agentTeamHistorySearch"/);
assert.match(page, /id="agentTeamHistoryBack"/);
assert.match(page, /Histórico de conversas/);
assert.match(page, /team-chat-workspace-0\.16\.0/);
assert.match(page, /id="agentTeamHistoryLoadMore"/);
assert.match(runtime, /historyCursor/);
assert.match(runtime, /loadMoreTeamHistory/);
assert.match(runtime, /\/v1\/agents\/team\/conversations\?limit=50/);
assert.match(runtime, /currentConversationId/);
assert.match(runtime, /conversation_id: conversationId/);
assert.match(runtime, /\/v1\/agents\/team\/conversations/);
assert.match(runtime, /function renderTeamConversationHistory\(/);
assert.match(runtime, /function startNewTeamConversation\(/);
assert.match(runtime, /function deleteTeamConversation\(/);
assert.match(runtime, /function setHistoryView\(/);
assert.match(runtime, /chat-history-entry/);
assert.match(runtime, /chat-history-delete/);
assert.match(runtime, /last_user_message/);
assert.match(runtime, /result.deleted_conversation_id !== conversationId/);
assert.match(runtime, /method: "DELETE"/);
assert.match(runtime, /data-delete-team-conversation-id/);
assert.match(agent, /def do_DELETE\(/);
assert.doesNotMatch(agent, /^\s*do_DELETE\s*=\s*do_POST\s*$/m);
assert.match(agent, /\/v1\/agents\/team\/conversations/);
assert.match(workspace, /def list_team_conversations\(/);
assert.match(workspace, /def delete_team_conversation\(/);
assert.match(workspace, /def _team_conversation_lock\(/);
assert.match(workspace, /agent_team_conversation_already_running/);
assert.match(workspace, /recovered_after_restart/);
assert.match(workspace, /"last_user_message":/);
assert.match(workspace, /def _team_conversation_context\(/);
assert.match(workspace, /"conversation_id": conversation_id/);
assert.match(workspace, /_migrate_legacy_team_conversations/);
assert.match(workspace, /def _encode_team_history_cursor/);
assert.match(workspace, /def _decode_team_history_cursor/);
assert.match(workspace, /def _ensure_team_conversation_capacity/);
assert.match(workspace, /resource_admission_history/);
assert.match(workspace, /def _create_team_migration_backup/);
assert.match(workspace, /def restore_team_migration_backup/);
assert.match(workspace, /minimum_free_memory_across_unpinned_devices/);
assert.match(workspace, /single_shared_model_sequential_execution/);
assert.match(workspace, /def _activate_local_fallback/);
assert.match(workspace, /def _probe_workspace_writable/);
assert.match(workspace, /probe = self\.team_conversations_dir \/ \("\.write-probe-"/);
const sessionListStart = workspace.indexOf("def list_team_sessions(");
const sessionListEnd = workspace.indexOf("def _team_conversation_path(", sessionListStart);
assert.ok(sessionListStart >= 0 && sessionListEnd > sessionListStart);
assert.doesNotMatch(workspace.slice(sessionListStart, sessionListEnd), /_prepare_storage\(create=True\)/);
assert.match(agent, /list_team_sessions\(limit=limit, cursor=cursor\)/);
assert.match(agent, /list_team_conversations\(limit=limit, cursor=cursor\)/);
assert.match(agent, /restore_team_migration_backup/);
assert.match(agent, /resource_snapshot_provider=collect_hardware_snapshot/);
assert.doesNotMatch(workspace, /probe = self\.agents_root \/ \("\.write-probe-"/);
assert.match(workspace, /fallback_active/);
assert.match(workspace, /shutil\.rmtree\(artifact_path\)/);
assert.match(workspace, /Deletion needs ownership metadata/);
assert.match(runtime, /agent_history_delete_api_unavailable/);
assert.match(runtime, /const targetWidth = availableWidth;/);
assert.match(runtime, /window\.matchMedia\("\(max-width: 1100px\)"\)/);
assert.match(runtime, /error\.errno = Number\.isInteger\(payload\.errno\)/);
assert.match(runtime, /error\.errno === 5/);
assert.match(runtime, /EIO \(errno 5\)/);
assert.match(runtime, /const latest = await request\("\/v1\/agents\/team\/conversations"\)/);
assert.match(styles, /\.agents-team-history-view\s*\{[\s\S]*?width: 100%;/);
assert.match(styles, /\.agents-team-monitor-dock/);
assert.match(styles, /grid-template-areas\s*:\s*"conversation monitor"/);
assert.match(styles, /@media\s*\(\s*max-width:\s*850px\s*\)[\s\S]*?grid-template-areas\s*:[\s\S]*?"conversation"[\s\S]*?"monitor"/);
assert.match(styles, /\.agents-team-history-load-more\s*\{[\s\S]*?display:\s*block;/);
assert.match(styles, /\.agents-team-history-load-more\[hidden\]\s*\{[\s\S]*?display:\s*none\s*!important;/);
assert.match(styles, /@media\s*\(\s*max-width:\s*560px\s*\)[\s\S]*?\.agents-team-monitor-header\s*\{[\s\S]*?flex-direction:\s*column;[\s\S]*?\.agents-team-progress-summary\s*\{[\s\S]*?max-width:\s*100%;/);
assert.match(page, /agents-responsive-1\.18\.3/);
assert.match(runtime, /agent_storage_fallback_unavailable/);
assert.match(runtime, /MINIMUM_AGENT_VERSION = "[0-9]+\.[0-9]+\.[0-9]+"/);
const agentVersionMatch = agent.match(/^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"$/m);
const minimumVersionMatch = runtime.match(/MINIMUM_AGENT_VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"/);
assert.ok(agentVersionMatch, "Agent must publish a semantic version");
assert.ok(minimumVersionMatch, "Chat runtime must declare its minimum Agent version");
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
  "Agent " + agentVersionMatch[1] + " is older than required " + minimumVersionMatch[1]
);

console.log("Shared-agent conversation continuity and deletion tests passed.");
