"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { readAppSource, readAppStyles, readModule } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const app = readAppSource();
const css = readAppStyles();
const designTokens = fs.readFileSync(path.join(root, "assets", "design-tokens.css"), "utf8");

const start = app.indexOf("function setupSidebar(){");
const end = app.indexOf("\n}\n", start);
assert.ok(start >= 0 && end > start, "shared sidebar setup must exist");
const setup = app.slice(start, end);

assert.match(app, /SIDEBAR_PIN_KEY\s*=\s*"ialocal\.sidebar\.pinned-open\.v1"/);
assert.match(setup, /let pinnedExpanded=false/);
assert.match(setup, /sidebar\.addEventListener\("pointerenter"/);
assert.match(setup, /sidebar\.addEventListener\("pointerleave"/);
assert.match(setup, /event\.pointerType==="touch"/);
assert.match(setup, /keyboardNavigation/);
assert.match(setup, /sidebar\.addEventListener\("focusin"/);
assert.match(setup, /sidebar\.addEventListener\("focusout"/);
assert.match(setup, /saveLocalPreference\("sidebar_pinned_open",pinnedExpanded\)/);

assert.match(css, /\.brand-mark\{[^}]*width:56px[^}]*height:30px[^}]*overflow:hidden/);
assert.match(css, /\.brand-mark \.brand-logo\{[^}]*width:174px[^}]*height:174px/);
assert.match(css, /\.brand-mark \.brand-logo\{[^}]*top:50%;left:calc\(50% - 3px\)/, "the geometric mark crop must preserve optical centering within the source image");
assert.match(css, /@media\(min-width:781px\)\{body\.sidebar-collapsed \.sidebar-brand \.brand-mark\{margin-inline:auto;transform:translateX\(7px\)\}\}/, "the collapsed sidebar logo viewport must align with the full sidebar center");
assert.match(css, /body\.sidebar-collapsed \.app-shell\{grid-template-columns:var\(--sidebar-small\)/);
assert.match(css, /body\.sidebar-collapsed \.nav-label\{opacity:0;visibility:hidden/);
assert.match(css, /body\.sidebar-collapsed \.nav-group\{margin-top:22px\}/, "collapsed groups must preserve expanded-state vertical spacing");
assert.match(css, /\.app-shell\{[^}]*transition:grid-template-columns var\(--ui-motion-enter\) var\(--ui-motion-ease\)/);
assert.match(css, /\.nav-link\{[^}]*padding var\(--ui-motion-base\) ease,gap var\(--ui-motion-enter\) var\(--ui-motion-ease\)/);
assert.match(designTokens, /--ui-motion-enter:\s*240ms/);
assert.match(designTokens, /--ui-motion-base:\s*200ms/);
assert.match(css, /body\.sidebar-collapsed \.nav-text\{max-width:0;opacity:0;visibility:hidden/);
assert.match(css, /@media\(max-width:780px\)/);
assert.match(css, /\.sidebar\.open\{transform:translateX\(0\)\}/);

const pages = [
  "index.html",
  "pages/agents.html",
  "pages/chat.html",
  "pages/codehub.html",
  "pages/engine.html",
  "pages/executors.html",
  "pages/hardware.html",
  "pages/library.html",
  "pages/model.html",
  "pages/models.html",
  "pages/overview.html",
  "pages/setup.html",
  "pages/software.html",
  "pages/storage.html",
  "pages/store.html"
];
const expectedNavigation = ["home","overview","models","store","agents","codehub","chat","engine","executors","hardware","storage","library","software","setup"];
assert.match(app, /users:\s*'<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"\/>/, "Lucide users path must be bundled locally");
assert.match(app, /function setupAgentsPage\(\)/, "Agents page must have explicit initialization");
assert.doesNotMatch(readModule("js/pages/agents.js"), /startAutomaticInventoryScan|mountInventoryPage/, "Agents page must bypass unrelated inventory fallback states");

execFileSync(process.execPath, [path.join(root, "scripts", "sync-frontend.mjs"), "--check"], { stdio: "pipe" });

const codehubPage = fs.readFileSync(path.join(root, "pages", "codehub.html"), "utf8");
assert.match(codehubPage, /data-page-link="codehub"[^>]*title="Codehub"/, "the CodeHub page must expose its own navigation item");

let sharedAppVersion = null;
for (const file of pages) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  assert.match(html, /id="sidebar"/, file + " must expose the shared sidebar");
  const brandAssetPath = file === "index.html" ? "Minimalist%20iA%20Geometric%20Logo.png" : "../Minimalist%20iA%20Geometric%20Logo.png";
  assert.ok(html.includes('<span class="brand-mark"><img class="brand-logo" src="' + brandAssetPath + '" alt="Símbolo geométrico iA"></span>'), file + " must use the geometric iA logo instead of the legacy text mark");
  assert.match(html, /assets\/app\.css\?v=[^"]*split=1\.0\.0/, file + " must bust the shared CSS cache");
  const navigation = [...html.matchAll(/data-page-link="([^"]+)"/g)].map(match => match[1]);
  assert.deepEqual(navigation, expectedNavigation, file + " must expose identical ordered navigation destinations");
  assert.equal((html.match(/<span class="nav-icon" aria-hidden="true"><svg class="lucide-icon"/g) || []).length, expectedNavigation.length, file + " must ship every navigation icon in the markup");
  assert.equal((html.match(/class="nav-link active"/g) || []).length, 1, file + " must mark exactly one active destination");
  assert.match(html, /data-page-link="agents"[^>]*title="Agentes"/, file + " must expose the Agents destination with the short label");
  const scriptMatch = html.match(/(?:\.\.\/)?assets\/app\.js\?v=([a-z0-9.-]+)/);
  assert.ok(scriptMatch, file + " must load the versioned shared application script");
  if (sharedAppVersion === null) sharedAppVersion = scriptMatch[1];
  assert.equal(scriptMatch[1], sharedAppVersion, file + " must use the same application asset version");
}
assert.equal(sharedAppVersion, "modular-1.0.0", "every page must load the same entry point version");

console.log("Sidebar hover and responsive navigation tests passed.");
