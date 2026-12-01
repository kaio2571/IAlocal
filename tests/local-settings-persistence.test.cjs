"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const setup = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const installer = fs.readFileSync(path.join(root, "agent", "install.sh"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");

assert.match(app, /LOCAL_SETTINGS_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/settings\/preferences"/);
assert.match(app, /async function loadLocalSettings\(\)/);
assert.match(app, /await loadLocalSettings\(\)/);
assert.match(app, /if\(!data\.exists\|\|data\.recovered\)/,
  "first connection must create the PC settings file and migrate old browser values");
assert.match(app, /readPendingLocalSettings\(\)/);
assert.match(app, /saveLocalPreference\("chat_font_size",size\)/);
assert.match(app, /saveLocalPreference\("chat_think_enabled",thinkEnabled\)/);
assert.match(app, /saveLocalPreference\("sidebar_pinned_open",pinnedExpanded\)/);
assert.match(setup, /id="settingsPersistenceStatus"/,
  "the settings page must show the local persistence path/state");
assert.match(installer, /settings_store\.py/);
assert.match(installer, /Agents\/ialocal-agent\/config/);
assert.match(installer, /chmod 0700 "\$AGENT_ROOT\/config"/);
assert.match(agent, /\/v1\/settings\/preferences/);

const sharedPages = [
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
for (const file of sharedPages) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  const scriptVersion = file === "pages/store.html" ? "universal-catalog-estimates-0.2.0" : "pc-settings-0.1.0";
  assert.ok(html.includes("assets/app.js?v=" + scriptVersion),
    file + " must load the updated preference integration");
}

console.log("Local PC settings persistence tests passed.");
