"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const runtime = fs.readFileSync(path.join(__dirname, "..", "assets", "agents-runtime.js"), "utf8");
const page = fs.readFileSync(path.join(__dirname, "..", "pages", "agents.html"), "utf8");
const styles = fs.readFileSync(path.join(__dirname, "..", "assets", "app.css"), "utf8");

const start = runtime.indexOf("function renderTeamArtifacts");
const end = runtime.indexOf("function renderTeamSession", start);
assert.ok(start >= 0 && end > start, "team artifact renderer must exist");
const renderer = runtime.slice(start, end);

assert.match(runtime, /session\.artifacts/);
assert.match(renderer, /URL\.createObjectURL/);
assert.match(runtime, /URL\.revokeObjectURL/);
assert.match(renderer, /download\.download = artifactFilename/);
assert.match(renderer, /preview\.srcdoc = buildArtifactPreview\(artifact\.content\)/);
assert.match(renderer, /preview\.setAttribute\("sandbox", "allow-scripts"\)/);
assert.doesNotMatch(renderer, /allow-same-origin/);
assert.match(renderer, /pre\.textContent = artifact\.content/);
assert.doesNotMatch(renderer, /\.innerHTML\s*=/);
assert.match(runtime, /connect-src .*none/);
assert.match(runtime, /form-action .*none/);
assert.match(page, /id="agentTeamArtifacts"/);
assert.match(page, /id="agentTeamArtifactList"/);
assert.match(page, /class="chat-panel agents-chat-panel"/);
assert.match(page, /id="agentTeamMonitor" class="chat-messages agents-chat-monitor"/);
assert.match(page, /id="agentTeamRunForm" class="chat-composer agents-chat-composer"/);
assert.match(page, /id="agentTeamUserPrompt"/);
assert.match(page, /id="agentTeamHistoryPanel"[^>]*hidden/);
assert.doesNotMatch(page, /<h1[^>]*id="pageHeading"/);
assert.doesNotMatch(page, /<h1[^>]*>Conversa compartilhada<\/h1>/);
assert.match(runtime, /function setHistoryOpen\(open\)/);
assert.match(runtime, /agentTeamHistoryCount/);
assert.match(styles, /\.agents-chat-panel/);
assert.match(styles, /\.agents-chat-monitor/);
assert.match(styles, /\.agents-chat-composer/);
assert.match(page, /agents-chat-workspace-0\.6\.2/);
assert.match(page, /team-chat-workspace-0\.7\.0/);
assert.match(styles, /\.agents-team-artifact-preview/);
assert.match(styles, /\.agents-team-artifact-download/);
assert.match(runtime, /classList\.toggle\("has-team-progress", !section\.hidden\)/);
assert.match(styles, /\.agents-chat-result\.has-team-progress/);
assert.match(styles, /"output progress"/);
assert.match(styles, /grid-template-columns:minmax\\(0,1fr\\) 204px/);
assert.match(styles, /Agents team progress — compact right rail/);

assert.match(page, /id="agentTeamProgressList"/);
assert.match(page, /markdown-it@14\.3\.3/);
assert.match(runtime, /function pollTeamMonitor\(\)/);
assert.match(runtime, /function renderTeamProgress\(session\)/);
assert.match(runtime, /function renderTeamMarkdown\(target, content\)/);
console.log("Shared-team artifact preview and download tests passed.");
