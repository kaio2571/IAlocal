"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const read = relative => fs.readFileSync(path.join(__dirname, "..", relative), "utf8");
const runtime = read("assets/agents-runtime.js");
const page = read("pages/agents.html");
const styles = read("assets/agents-responsive.css");
const agent = read("agent/ialocal_agent.py");
const workspace = read("agent/agents_runtime.py");
const manifest = JSON.parse(read("agent/environment-manifest.json"));

assert.match(page, /id="agentTeamLiveProgress"/);
assert.match(page, /team-chat-workspace-0\\.10\\.0/);
assert.match(page, /agents-responsive-1\\.1\\.0/);

assert.match(runtime, /MINIMUM_AGENT_VERSION = "0\\.31\\.38"/);
assert.match(runtime, /function renderTeamLiveProgress\\(session\\)/);
assert.match(runtime, /function cancelTeamRun\\(\\)/);
assert.match(runtime, /async function sendTeamCancellation\\(sessionId\\)/);
assert.match(runtime, /prompt\\.value = "";/);
assert.match(runtime, /<span>Parar<\\/span>/);
assert.match(runtime, /cancelTeamRun\\(\\);/);
assert.match(runtime, /agent_team_cancelled/);
assert.match(runtime, /agentTeamLiveProgress/);
assert.match(runtime, /output\\.hidden = sessionActive/);
assert.match(runtime, /result\\.hidden = false/);
assert.doesNotMatch(runtime, /result\\.hidden = sessionActive/);
assert.match(runtime, /sessions\\/" \\+ encodeURIComponent\\(sessionId\\) \\+ "\/cancel"/);
assert.match(runtime, /error\\.details = payload\\.details/);

assert.match(agent, /VERSION = "0\\.31\\.38"/);
assert.match(agent, /sessions\\/\(\[a-f0-9\]\{32\}\)\\/cancel/);
assert.match(agent, /cancel_team_session\\(cancel_match\\.group\\(1\\)\\)/);
assert.match(workspace, /def cancel_team_session\\(/);
assert.match(workspace, /_TEAM_CANCEL_EVENTS/);
assert.match(workspace, /"status" = "cancelled"/);
assert.match(workspace, /agent_team_cancelled/);

assert.equal(manifest.agent_version, "0.31.38");
assert.equal(manifest.manifest_version, "1.0.44");
assert.match(styles, /\\.agents-team-live-progress/);
assert.match(styles, /\\.agents-team-live-phase/);
assert.match(styles, /is-cancelled/);

console.log("Shared-agent live phases and cooperative cancellation tests passed.");
