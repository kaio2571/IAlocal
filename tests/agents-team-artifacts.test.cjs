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
assert.match(renderer, /URL\.revokeObjectURL/);
assert.match(renderer, /download\.download = artifactFilename/);
assert.match(renderer, /preview\.srcdoc = buildArtifactPreview\(artifact\.content\)/);
assert.match(renderer, /preview\.setAttribute\("sandbox", "allow-scripts"\)/);
assert.doesNotMatch(renderer, /allow-same-origin/);
assert.match(renderer, /pre\.textContent = artifact\.content/);
assert.doesNotMatch(renderer, /\.innerHTML\s*=/);
assert.match(runtime, /connect-src \\'none\\"/);
assert.match(runtime, /form-action \\'none\\"/);
assert.match(page, /id="agentTeamArtifacts"/);
assert.match(page, /id="agentTeamArtifactList"/);
assert.match(page, /team-artifacts-0\.4\.0/);
assert.match(styles, /\.agents-team-artifact-preview/);
assert.match(styles, /\.agents-team-artifact-download/);

console.log("Shared-team artifact preview and download tests passed.");
