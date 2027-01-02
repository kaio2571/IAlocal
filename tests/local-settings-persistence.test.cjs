"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const app = readAppSource();
const setup = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const installer = fs.readFileSync(path.join(root, "agent", "install.sh"), "utf8");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "agent", "environment-manifest.json"), "utf8"));
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");

assert.match(app, /LOCAL_SETTINGS_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/settings\/preferences"/);
assert.match(app, /async function loadLocalSettings\(\)/);
assert.match(app, /await loadLocalSettings\(\)/);
assert.match(app, /if\(!data\.exists\|\|data\.recovered\)/,
  "first connection must create the PC settings file and migrate old browser values");
assert.match(app, /readPendingLocalSettings\(\)/);
assert.match(app, /saveLocalPreference\("chat_font_size",size\)/);
assert.match(app, /saveLocalPreference\("chat_think_enabled",false\)/,
  "the Think popover Off option must persist the disabled state");
assert.match(app, /saveLocalPreference\("chat_think_enabled",true\)/,
  "Normal, Deep and Extended must enable Think through the persisted Agent setting");
assert.match(app, /saveLocalPreference\("think_mode",thinkModeSelect\.value\)/,
  "Think profile changes must use the persisted Agent settings contract");
assert.match(app, /think_mode:"normal"/,
  "Normal must remain the shared settings default");
assert.match(app, /saveLocalPreference\("sidebar_pinned_open",pinnedExpanded\)/);
assert.match(setup, /id="settingsPersistenceStatus"/,
  "the settings page must show the local persistence path/state");
assert.match(setup, /id="settingsPersistenceCard"/,
  "the local configuration state must have a dedicated status panel");
assert.match(setup, /id="settingsPersistencePath"/,
  "the actual PC config directory must be shown separately from connection status");
assert.match(setup, /id="settingsPersistenceCopy"/,
  "the local config directory must be copyable");
assert.match(app, /gpu_fan/,
  "the native adaptive fan profile must be stored in local PC preferences");
assert.match(app, /GPU_FAN_URL/,
  "the settings UI must talk to the local Agent fan controller endpoint");
assert.match(agent, /local_gpu_fan_configuration\(\)/,
  "the Agent must reconcile fan controller preferences with live sysfs and systemd state");
assert.ok(manifest.agent_python_modules.includes("gpu_fan.py"),
  "the environment manifest must ship the native fan controller");
assert.match(installer, /ialocal-gpu-fan\.service/,
  "the installer must create the dedicated unprivileged fan service");
assert.match(app, /gpu_power_percent/,
  "the requested GPU limit must be represented in the local settings contract");
assert.match(app, /const desiredPercent=savedPercent!==null\?savedPercent:/,
  "the GPU control must hydrate its value from the saved PC preference rather than the driver's transient default");
assert.match(app, /Salvo · aplicação pendente/,
  "the UI must distinguish persistence from successful application to the driver");
assert.match(app, /saved_percent/,
  "GPU UI must hydrate from the Agent's persisted power target");
assert.match(app, /restore_pending/,
  "GPU UI must distinguish a saved target from a driver value that is not yet applied");
assert.match(agent, /gpu_power_percent/,
  "the Agent must store the requested GPU power target in preferences.json");
assert.match(agent, /local_gpu_power_configuration\(\)/,
  "the Agent must reconcile the saved target against the live driver on read");
assert.ok(manifest.agent_python_modules.includes("settings_store.py"),
  "the environment manifest must declare the PC settings store module");
assert.match(installer, /environment-manifest\.json/,
  "the installer must use the pinned manifest instead of a separate module list");
assert.match(installer, /< "\$MODULE_LIST"/,
  "the installer must fetch each Python module declared by the manifest");
assert.match(installer, /Agents\/ialocal-agent\/config/);
assert.match(installer, /chmod 0700 "\$AGENT_ROOT\/config"/);
assert.match(agent, /\/v1\/settings\/preferences/);
assert.match(app, /const AUTO_INVENTORY_MAX_AGE_MS = 5 \* 60 \* 1000/);
assert.match(app, /function startAutomaticInventoryScan\(payload\)/);
assert.match(app, /function isInventoryFresh\(payload,now=Date\.now\(\)\)/);
assert.match(app, /scanComputer\(\{automatic:true,redirectToOverview:false\}\)/);
assert.match(app, /if\(inventoryScanPromise\)return inventoryScanPromise/);
assert.match(agent, /def collect_inventory\(\)/);
assert.match(agent, /"scope": "local-read-only"/);
const freshnessStart = app.indexOf("function isInventoryFresh(");
const freshnessEnd = app.indexOf("\nasync function fetchAgentInventory", freshnessStart);
assert.ok(freshnessStart >= 0 && freshnessEnd > freshnessStart, "the session freshness helper must exist");
const isInventoryFresh = new Function("AUTO_INVENTORY_MAX_AGE_MS",
  app.slice(freshnessStart, freshnessEnd) + "\nreturn isInventoryFresh;"
)(5 * 60 * 1000);
const now = Date.now();
assert.equal(isInventoryFresh({data:{},scanned_at:new Date(now - 2 * 60 * 1000).toISOString()}, now), true,
  "a recent inventory should be reused during navigation");
assert.equal(isInventoryFresh({data:{},scanned_at:new Date(now - 6 * 60 * 1000).toISOString()}, now), false,
  "an inventory older than five minutes should be refreshed");
assert.equal(isInventoryFresh(null, now), false, "a new session must trigger an automatic scan");
assert.equal(isInventoryFresh({data:{},scanned_at:new Date(now + 60 * 1000).toISOString()}, now), false,
  "future-dated inventory must not be treated as fresh");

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
let sharedAppVersion = null;
for (const file of sharedPages) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  const scriptMatch = html.match(/(?:\.\.\/)?assets\/app\.js\?v=([a-z0-9-]+)/);
  assert.ok(scriptMatch, file + " must load the versioned shared application script");
  if (sharedAppVersion === null) sharedAppVersion = scriptMatch[1];
  assert.equal(scriptMatch[1], sharedAppVersion, file + " must use the same application asset version");
}

console.log("Local PC settings persistence tests passed.");
