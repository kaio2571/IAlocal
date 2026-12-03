"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "index.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "home.css"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");

assert.match(html, /<body data-page="home">/);
assert.match(html, /<main class="content home-content">/);
assert.match(html, /id="pageHeading"[^>]*>[\s\S]*?IA local\.[\s\S]*?Sob seu controle\./);
assert.match(html, /id="pageDescription"[^>]*class="page-description home-lead"/);
assert.match(html, /class="home-hero"/);
assert.match(html, /class="home-visual" aria-hidden="true"/);
assert.match(html, /id="home-capabilities"/);
assert.match(html, /id="home-environment"/);
assert.match(html, /href="pages\/store\.html"/);
assert.match(html, /href="pages\/chat\.html"/);
assert.match(html, /href="pages\/hardware\.html"/);
assert.match(html, /href="pages\/executors\.html"/);
assert.match(html, /href="pages\/models\.html"/);
assert.match(html, /href="pages\/storage\.html"/);
assert.match(html, /href="pages\/library\.html"/);
assert.match(html, /href="pages\/setup\.html"/);
assert.match(html, /id="scanButton"/);
assert.match(html, /id="scanState"[^>]*role="status"/);
assert.match(html, /id="pageAgentStatus"/);
assert.match(html, /id="connectionSection"/);
assert.match(html, /id="installDetails"/);
assert.match(html, /id="copyInstall"/);
assert.match(html, /id="clearButton"/);
assert.match(html, /assets\/home\.css\?v=home-presentation-v1/);
const registryStart = app.indexOf("const LUCIDE_PATHS = {");
const registryEnd = app.indexOf("const NAV_ICONS =", registryStart);
assert.ok(registryStart >= 0 && registryEnd > registryStart, "shared Lucide registry must exist");
const registry = new Function(app.slice(registryStart, registryEnd) + "; return LUCIDE_PATHS;")();
for (const [,icon] of html.matchAll(/data-lucide="([^"]+)"/g)) {
  assert.ok(registry[icon], "home page icon must exist in the shared Lucide registry: " + icon);
}

assert.doesNotMatch(html, /Áreas do inventário/);
assert.doesNotMatch(html, /class="executor-list"/);
assert.match(app, /home:\["Início","IA local\. Sob seu controle\."/);
assert.match(app, /heading&&page!==\"home\"/);
assert.match(app, /subtitle&&page!==\"home\"/);
assert.match(app, /page===\"home\"\?\"AMBIENTE DE IA LOCAL\"/);
assert.match(css, /\.home-hero\s*\{/);
assert.match(css, /\.home-visual\s*\{/);
assert.match(css, /\.home-process-grid\s*\{/);
assert.match(css, /\.home-environment\s*\{/);
assert.match(css, /@media\(max-width:850px\)/);
assert.match(css, /@media\(max-width:620px\)/);
assert.match(css, /@media\(prefers-reduced-motion:reduce\)/);
assert.match(css, /\.home-button:focus-visible|\.home-button-primary/);

console.log("Home product presentation tests passed.");
