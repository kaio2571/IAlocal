"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const runtime = fs.readFileSync(path.join(__dirname, "..", "assets", "agents-runtime.js"), "utf8");
const page = fs.readFileSync(path.join(__dirname, "..", "pages", "agents.html"), "utf8");
const agent = fs.readFileSync(path.join(__dirname, "..", "agent", "ialocal_agent.py"), "utf8");
const workspace = fs.readFileSync(path.join(__dirname, "..", "agent", "agents_runtime.py"), "utf8");

assert.match(page, /id="agentTeamNewConversation"/);
assert.match(page, /id="agentTeamConversationHistory"/);
assert.match(page, /Conversas da equipe/);
assert.match(page, /team-chat-workspace-0\\.9\\.0/);
assert.match(runtime, /currentConversationId/);
assert.match(runtime, /conversation_id: conversationId/);
assert.match(runtime, /\/v1\/agents\/team\/conversations/);
assert.match(runtime, /function renderTeamConversationHistory\(/);
assert.match(runtime, /function startNewTeamConversation\(/);
assert.match(runtime, /function deleteTeamConversation\(/);
assert.match(runtime, /method: "DELETE"/);
assert.match(runtime, /data-delete-team-conversation-id/);
assert.match(agent, /def do_DELETE\(/);
assert.match(agent, /\/v1\/agents\/team\/conversations/);
assert.match(workspace, /def list_team_conversations\(/);
assert.match(workspace, /def delete_team_conversation\(/);
assert.match(workspace, /def _team_conversation_context\(/);
assert.match(workspace, /"conversation_id": conversation_id/);
assert.match(workspace, /_migrate_legacy_team_conversations/);
assert.match(workspace, /def _activate_local_fallback/);
assert.match(workspace, /def _probe_workspace_writable/);
assert.match(workspace, /fallback_active/);
assert.match(runtime, /agent_storage_fallback_unavailable/);
assert.match(runtime, /MINIMUM_AGENT_VERSION = "0\\.31\\.36"/);

console.log("Shared-agent conversation continuity and deletion tests passed.");
