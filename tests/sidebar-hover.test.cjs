"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");

const start = app.indexOf("function setupSidebar(){");
const end = app.indexOf("\nfunction shellMarkup", start);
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

assert.match(css, /body\.sidebar-collapsed \.app-shell\{grid-template-columns:var\(--sidebar-small\)/);
assert.match(css, /body\.sidebar-collapsed \.nav-label\{opacity:0;visibility:hidden/);\nassert.match(css, /body\.sidebar-collapsed \.nav-group\{margin-top:22px\}/, "collapsed groups must preserve expanded-state vertical spacing");\nassert.match(css, /\.app-shell\{[^}]*transition:grid-template-columns \.28s/);\nassert.match(css, /\.nav-link\{[^}]*padding \.24s ease,gap \.24s ease/);\nassert.match(css, /body\.sidebar-collapsed \.nav-text\{max-width:0;opacity:0;visibility:hidden/);\nassert.match(css, /@media\(max-width:780px\)/);
assert.match(css, /\.sidebar\.open\{transform:translateX\(0\)\}/);

const pages = [
  "index.html",
  "pages/chat.html",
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
for (const file of pages) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  assert.match(html, /id="sidebar"/, file + " must expose the shared sidebar");
  const scriptVersion = file === "pages/store.html" ? "store-universal-bottom-0.1.0" : "provider-icons-1.0.0";
  assert.ok(html.includes("assets/app.js?v=" + scriptVersion), file + " must load the updated sidebar behavior");
}

console.log("Sidebar hover and responsive navigation tests passed.");
