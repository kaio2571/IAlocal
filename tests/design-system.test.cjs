"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppStyles } = require("./helpers/frontend-source.cjs");
const root = path.resolve(__dirname, "..");
const read = (relative) => fs.readFileSync(path.join(root, relative), "utf8");

const tokens = read("assets/design-tokens.css");
const appCss = readAppStyles();
const requiredTokens = [
  "--ui-canvas", "--ui-sidebar", "--ui-surface", "--ui-surface-raised",
  "--ui-border", "--ui-border-subtle", "--ui-text", "--ui-text-secondary",
  "--ui-accent", "--ui-focus", "--ui-focus-ring",
  "--ui-mode-thinking", "--ui-mode-thinking-bg", "--ui-mode-thinking-border",
  "--ui-status-success", "--ui-status-warning", "--ui-status-danger",
  "--ui-status-info-soft", "--ui-status-info-border",
  "--ui-resource-cpu", "--ui-resource-cpu-soft", "--ui-resource-cpu-border",
  "--ui-resource-gpu", "--ui-resource-gpu-soft", "--ui-resource-gpu-border",
  "--ui-resource-memory", "--ui-resource-memory-soft", "--ui-resource-memory-border",
  "--ui-resource-temperature", "--ui-resource-temperature-soft", "--ui-resource-temperature-border",
  "--ui-glass-1", "--ui-glass-2", "--ui-glass-panel",
  "--ui-radius-xs", "--ui-radius-sm", "--ui-radius-md", "--ui-radius-lg",
  "--ui-space-1", "--ui-space-2", "--ui-space-3", "--ui-space-4",
  "--ui-font-sans", "--ui-font-mono", "--ui-motion-base"
];

for (const token of requiredTokens) {
  const defined = tokens.split(/\r?\n/).some((line) => line.trim().startsWith(token + ":"));
  assert.ok(defined, "Missing canonical design token: " + token);
}

assert.match(appCss, /font-family:\s*var\(--ui-font-sans\)/, "Shared interface typography must use the design-system stack");
assert.doesNotMatch(appCss, /font-family:\s*Inter/i, "Legacy Inter overrides must not bypass the shared font stack");
assert.match(appCss, /^@import\s+url\(["']\.\/design-tokens\.css\?v=1\.0\.0["']\);/m,
  "app.css must load the canonical token file before its component rules");

const pageFiles = [
  "index.html",
  ...fs.readdirSync(path.join(root, "pages"))
    .filter((name) => name.endsWith(".html"))
    .map((name) => path.join("pages", name))
].sort();

assert.equal(pageFiles.length, 16, "The design-system contract must cover all 16 first-party pages");

const seenPageIds = new Set();
for (const pageFile of pageFiles) {
  const html = read(pageFile);
  const body = html.match(/<body\b[^>]*>/i)?.[0] || "";
  const pageId = body.match(/data-page=["']([^"']+)["']/i)?.[1];

  assert.ok(pageId, pageFile + " must declare body[data-page] for page-scoped styles");
  assert.ok(!seenPageIds.has(pageId), "Duplicate page scope: " + pageId);
  seenPageIds.add(pageId);
  assert.match(html, /<link\b[^>]*rel=["']stylesheet["'][^>]*href=["'][^"']*assets\/app\.css/i,
    pageFile + " must use the shared app stylesheet and token import");
  assert.doesNotMatch(html, /<style\b/i,
    pageFile + " must not introduce an untracked inline stylesheet");

  const stylesheetLinks = [...html.matchAll(/<link\b[^>]*rel=["']stylesheet["'][^>]*href=["']([^"']+)["']/gi)];
  for (const [, href] of stylesheetLinks) {
    if (/^https?:\/\//i.test(href)) {
      assert.match(href, /^https:\/\/cdn\.jsdelivr\.net\/npm\/katex@/,
        "Unapproved remote stylesheet in " + pageFile + ": " + href);
      continue;
    }
    const localPath = decodeURIComponent(href.split("?")[0]);
    const resolved = path.resolve(path.dirname(path.join(root, pageFile)), localPath);
    assert.ok(resolved.startsWith(root + path.sep), "Stylesheet escapes repository root: " + href);
    assert.ok(fs.existsSync(resolved), "Missing stylesheet linked by " + pageFile + ": " + href);
  }
}

const agentsCss = read("assets/agents-responsive.css");
assert.match(agentsCss, /--agents-accent:\s*var\(--ui-accent\)/);
assert.ok(agentsCss.includes(".agents-think-toggle.is-active"), "Agents must expose the Think active state");
assert.ok(
  agentsCss.includes("border-color: var(--ui-mode-thinking-border);") &&
  agentsCss.includes("background: var(--ui-mode-thinking-bg);") &&
  agentsCss.includes("color: var(--ui-mode-thinking);"),
  "Agents must use the shared blue tokens for the active Think state"
);
assert.match(agentsCss, /\.agents-send-button\s*\{[^}]*background:\s*var\(--ui-neutral-100\)/s,
  "Agents primary action must use the neutral primary palette");
assert.doesNotMatch(agentsCss, /#d7f36a|#eaff9c|#d8ee9b|#f0f4e8|215,243,106/i,
  "Agents must not reintroduce its former lime identity accent");

assert.match(tokens, /--ui-mode-thinking:\s*#3b82f6/);
const storageCss = read("assets/storage.css");
const settingsCss = read("assets/settings.css");
assert.doesNotMatch(storageCss, /#a996ff/i, "Storage focus must use the shared neutral focus token");
assert.doesNotMatch(settingsCss, /#4a88df/i, "Settings focus must use the shared neutral focus token");
assert.match(settingsCss, /\.settings-think-select:focus-visible\s*\{[^}]*var\(--ui-focus\)/s);

assert.doesNotMatch(appCss, /#a996ff|#40206c/i,
  "General app controls must not carry the former purple accent");
assert.match(appCss, /\.chat-think-toggle\.is-active[^}]*var\(--ui-mode-thinking/);
assert.match(appCss, /\.resource-monitor-card\[data-resource-card="gpu"\] \.resource-monitor-card-icon\{border-color:var\(--ui-resource-gpu-border\);background:var\(--ui-resource-gpu-soft\)\}/);
assert.match(appCss, /\.model-fit-dot\{[^}]*var\(--ui-status-success\)/);
assert.match(appCss, /\.llama-runtime-state\.is-error\{color:var\(--ui-status-danger\)/);
assert.match(appCss, /\.model-detail-tabs a:hover,\.model-detail-tabs a\.active\{[^}]*var\(--ui-surface-hover\)/);

const engineCss = read("assets/engine.css");
assert.doesNotMatch(engineCss, /#79b4ee|#23364a|#d0ad5f|#8ba9c7|#78a9d8/i,
  "Engine graph selection must use neutral focus and state tokens");
for (const token of [
  "--engine-green: var(--ui-status-success)",
  "--engine-yellow: var(--ui-status-warning)",
  "--engine-red: var(--ui-status-danger)"
]) {
  assert.ok(engineCss.includes(token), "Engine status mapping missing: " + token);
}

const homeCss = read("assets/home.css");
assert.match(homeCss, /--ui-font-display:\s*"Orbitron",\s*var\(--ui-font-sans\)/,
  "The approved homepage display typeface remains a scoped exception");
assert.match(homeCss, /var\(--ui-canvas\)/, "Homepage canvas must use the shared palette");

const imageStudio = read("pages/image-studio.html");
assert.match(imageStudio, /data-page=["']image-studio["']/);
assert.match(imageStudio, /assets\/image-studio\.css/);
assert.doesNotMatch(imageStudio, /<style\b/i);

console.log("Design system contract: PASS (" + pageFiles.length + " pages, " +
  requiredTokens.length + " tokens, linked stylesheets checked)");
