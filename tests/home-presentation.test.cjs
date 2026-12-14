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
assert.equal((html.match(/<h1\b/g) || []).length, 1, "home must contain exactly one title");
assert.match(html, /<h1 id="pageHeading">\s*<span>IA local\.<\/span>\s*<span class="home-title-line">Sob seu controle\.<\/span>\s*<\/h1>/);
assert.match(html, /<section class="home-hero" aria-labelledby="pageHeading">/);
assert.equal((html.match(/class="home-button home-button-primary"/g) || []).length, 1, "home must contain one primary action");
assert.match(html, /<a class="home-button home-button-primary" href="pages\/store\.html">Explorar modelos<\/a>/);
const main = html.slice(html.indexOf('<main class="content home-content">'), html.indexOf("</main>"));
assert.equal((main.match(/<a\b/g) || []).length, 1, "the landing content must expose only the model-store action");
assert.doesNotMatch(main, /pageDescription|home-visual|home-capabilities|home-process|home-environment|home-reach|home-divider|home-footer|scanButton|copyInstall|clearButton/);
assert.match(html, /assets\/home\.css\?v=home-hero-original-0\.1\.1/);
assert.match(html, /href="pages\/store\.html"/);

assert.match(css, /Futuristic%20Neural%20Circuit%20Chip\.png/, "the hero must use its original high-resolution repository image");
assert.match(css, /min-height:100vh/, "desktop hero must fill the visible workspace");
assert.match(css, /min-height:calc\(100dvh - 56px\)/, "mobile hero must account for the mobile navigation strip");
assert.match(css, /background-size:cover/, "the generated image must cover the hero");
assert.doesNotMatch(css, /radial-gradient|box-shadow|backdrop-filter|filter:\s*blur/i, "home hero must avoid decorative glow and glass effects");
assert.match(css, /\.home-button:focus-visible/);
assert.match(css, /@media\(max-width:780px\)/);
assert.match(css, /@media\(max-width:420px\)/);
assert.match(css, /@media\(prefers-reduced-motion:reduce\)/);

assert.match(app, /home:\["Início","IA local\. Sob seu controle\."/);
assert.match(app, /function setupHome\(payload\)/, "home inventory initialization must remain compatible with the simplified markup");

console.log("Home minimal hero tests passed.");
