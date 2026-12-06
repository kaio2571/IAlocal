"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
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
assert.match(app, /saveLocalPreference\("chat_think_enabled",thinkEnabled\)/);
assert.match(app, /saveLocalPreference\("sidebar_pinned_open",pinnedExpanded\)/);
assert.match(setup, /id="settingsPersistenceStatus"/,
  "the settings page must show the local persistence path/state");
assert.match(setup, /id="settingsPersistenceCard"/,
  "the local configuration state must have a dedicated status panel");
assert.match(setup, /id="settingsPersistencePath"/,
  "the actual PC config directory must be shown separately from connection status");
assert.match(setup, /id="settingsPersistenceCopy"/,
  "the local config directory must be copyable");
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


const provisionerStylesStart = css.indexOf("/* Manifest-driven local environment provisioner — compact diagnostic layout */");
assert.ok(provisionerStylesStart >= 0, "the compact diagnostic stylesheet must be present");
const provisionerStyles = css.slice(provisionerStylesStart);
assert.match(setup, /app\\.css\\?v=environment-provisioner-0\\.2\\.0/,
  "the setup page must request the refreshed compact provisioner stylesheet");
assert.match(setup, /id="environmentProvisionerGroups"/,
  "the compact view must preserve the live group diagnostics");
assert.match(setup, /id="environmentProvisionerRecommendations"/,
  "the compact view must preserve package recommendations");
assert.match(setup, /id="environmentProvisionerLimitations"/,
  "the compact view must preserve diagnostic limitations");
assert.match(provisionerStyles, /\\.environment-provisioner-group\\{[^}]*border:0[^}]*background:transparent/,
  "diagnostic groups must no longer render as nested bordered cards");
assert.match(provisionerStyles, /\\.environment-provisioner-summary\\{[^}]*background:transparent/,
  "the diagnostic summary must be presented as a subtle metadata line");
assert.match(provisionerStyles, /\\.environment-provisioner-state\\{[^}]*border:0/,
  "individual statuses must use quiet text labels instead of repeated outlined badges");
assert.match(provisionerStyles, /\\.environment-provisioner-details\\{[^}]*border:0[^}]*border-top/,
  "secondary diagnostics must use flat dividers rather than nested boxes");
assert.match(provisionerStyles, /@media\\(max-width:780px\\)[^}]*grid-template-columns:minmax\\(0,1fr\\)/,
  "diagnostic groups must collapse to one column on narrow screens");
assert.equal((setup.match(/class="environment-provisioner-details"/g)||[]).length, 4,
  "all four expandable diagnostic sections must remain available");

console.log("Local PC settings persistence tests passed.");
