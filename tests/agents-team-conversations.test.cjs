"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const read = relative => fs.readFileSync(path.join(__dirname, "..", relative), "utf8");
const runtime = read("assets/agents-runtime.js");
const page = read("pages/agents.html");
const agent = read("agent/ialocal_agent.py");
const workspace = read("agent/agents_runtime.py");
const orchestrator = read("agent/backend/agents/team_orchestrator.py");
const styles = read("assets/agents-responsive.css");

for (const id of [
  "agentTeamNewConversation", "agentTeamConversationHistory", "agentTeamHistoryView",
  "agentTeamHistorySearch", "agentTeamHistoryBack", "agentTeamHistoryLoadMore",
  "agentTeamHistoryNotice", "agentTeamDetailsDialog", "agentTeamDetailsContent"
]) assert.ok(page.includes('id="' + id + '"'), "Missing Agents conversation target #" + id);

assert.match(page, /agents-workspace-v2\.5\.0/);
assert.match(runtime, /historyCursor/);
assert.match(runtime, /loadMoreTeamHistory/);
assert.match(runtime, /\/v1\/agents\/team\/conversations\?limit=50/);
assert.match(runtime, /currentConversationId/);
assert.match(runtime, /const requestBody = \{\s*message,\s*model: selectedModel,\s*new_conversation: state\.currentConversationIsNew,\s*think: state\.thinkEnabled\s*\};/);
assert.match(runtime, /if \(conversationId\) requestBody\.conversation_id = conversationId;/);
assert.match(runtime, /if \(!conversationId && state\.stagedAttachments\.length\)/);
assert.match(runtime, /requestBody\.attachments = uploadedReferences\.map\(item => item\.id\)/);
assert.match(runtime, /function renderTeamConversationHistory\(/);
assert.match(runtime, /function startNewTeamConversation\(/);
assert.match(runtime, /function deleteTeamConversation\(/);
assert.match(runtime, /function setHistoryView\(/);
assert.match(runtime, /chat-history-entry/);
assert.match(runtime, /chat-history-delete/);
assert.match(runtime, /last_user_message/);
assert.match(runtime, /result\.deleted_conversation_id !== conversationId/);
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
assert.match(orchestrator, /"conversation_id": conversation_id/);
assert.match(workspace, /_migrate_legacy_team_conversations/);
assert.match(workspace, /def _encode_team_history_cursor/);
assert.match(workspace, /def _decode_team_history_cursor/);
assert.match(workspace, /def _ensure_team_conversation_capacity/);
assert.match(orchestrator, /resource_admission_history/);
assert.match(workspace, /def _create_team_migration_backup/);
assert.match(workspace, /def restore_team_migration_backup/);
assert.match(workspace, /minimum_free_memory_across_unpinned_devices/);
assert.match(orchestrator, /single_shared_model_dependency_dag_v2/);
assert.match(orchestrator, /single_shared_model_sequential_roles_v1/);
assert.match(orchestrator, /admission_context_tokens/);
assert.match(workspace, /weights_admitted_at_session_start/);
assert.match(orchestrator, /ThreadPoolExecutor/);
assert.match(orchestrator, /max_workers=len\(batch\)/);
assert.match(orchestrator, /batch = ready_assignments\[:_workers\]/);
assert.match(workspace, /server_parallelism=server_parallelism/);
assert.match(workspace, /def _activate_local_fallback/);
assert.match(workspace, /def _probe_workspace_writable/);
assert.match(workspace, /fallback_active/);
assert.match(agent, /resource_snapshot_provider=collect_hardware_snapshot/);

assert.match(styles, /\.agents-team-history-view\s*\{[^}]*width:\s*100%/);
assert.match(styles, /\.agents-team-monitor-dock/);
assert.match(styles, /grid-template-areas:\s*"conversation monitor"/);
assert.match(styles, /@media\s*\(max-width:\s*1099px\)[\s\S]*?grid-template-areas:[\s\S]*?"conversation"[\s\S]*?"monitor"/);
assert.match(styles, /\.agents-team-history-load-more\s*\{[^}]*display:\s*block/);
assert.match(styles, /\.agents-team-history-load-more\[hidden\]\s*\{[^}]*display:\s*none\s*!important/);
assert.match(page, /agents-workspace-v2\.5\.0/);
assert.match(runtime, /MINIMUM_AGENT_VERSION = "0\.31\.91"/);

console.log("Shared-agent conversation continuity, deletion and workspace v2 contract tests passed.");
