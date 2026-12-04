"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const settingsCss = fs.readFileSync(path.join(root, "assets", "settings.css"), "utf8");

const requiredIds = [
  "setupNotice", "settingsPersistenceCard", "settingsPersistenceTitle",
  "settingsPersistenceStatus", "settingsPersistencePath", "settingsPersistenceCopy",
  "setupChecks", "setupRefreshButton",
  "setupRuntimeStatus", "setupRuntimeInfo", "setupStartButton",
  "setupRestartButton", "setupStopButton", "chatFontSizeRange",
  "chatFontSizeValue", "gpuPowerStatus", "gpuPowerValue",
  "gpuPowerWatts", "gpuPowerRange", "gpuPowerApply",
  "gpuPowerRefresh", "gpuPowerDetail", "gpuPowerPermissionCommand",
  "gpuPowerCopyPermission", "selfUpdateBadge", "selfUpdateInfo",
  "selfUpdateCheck", "selfUpdateApply", "setupInstallCommand",
  "setupCopyInstall", "voiceActiveStatus", "voiceModelSelect",
  "voiceDiagnosticStatus", "voiceTechnicalOutput", "voiceRefreshButton",
  "voiceActivateButton", "voiceTestButton"
];
for (const id of requiredIds) {
  assert.ok(html.includes('id="' + id + '"'), "settings must preserve control " + id);
}

assert.match(html, /id="environmentSettings"/);

const sectionOrder = [
  html.indexOf('id="personalizationSettings"'),
  html.indexOf('id="environmentSettings"'),
  html.indexOf('id="performanceSettings"'),
  html.indexOf('id="maintenanceSettings"')
];
assert.ok(sectionOrder.every(position => position >= 0));
assert.deepEqual(sectionOrder, sectionOrder.slice().sort((a,b) => a-b),
  "settings must progress from basic preferences to environment, hardware, and advanced maintenance");
assert.match(html, /id="voiceSettingsPanel"/);
assert.match(html, /id="voiceModelSelect"/);
assert.match(html, /id="voiceTestButton"/);
assert.match(html, /Mostrar detalhes técnicos/);
assert.match(html, /id="performanceSettings"/);
assert.match(html, /settings-persistence-v0\.9\.0/);
assert.match(html, /id="personalizationSettings"/);
assert.match(html, /id="maintenanceSettings"/);
assert.match(html, /id="setupRuntimePanel"/);
assert.match(html, /id="chatAppearancePanel"/);
assert.match(html, /id="gpuPowerPanel"/);
assert.match(html, /assets\/settings\.css\?v=settings-visual-hierarchy-0\.1\.0/);
assert.match(html, /settings-jump-index">01/);
assert.match(html, /settings-jump-index">05/);
assert.equal((html.match(/class="avatar-control-group(?:\\s|")/g)||[]).length, 4,
  "avatar settings must separate interaction, voice, calibration and preview controls");
assert.match(html, /id="avatarInteractionTitle"/);
assert.match(html, /id="avatarVoiceTitle"/);
assert.match(html, /id="avatarTuningTitle"/);
assert.match(html, /id="avatarExpressionTitle"/);
assert.match(html, /data-lucide="audio-lines"/);
assert.match(html, /data-lucide="monitor-check"/);
assert.match(settingsCss, /grid-template-columns:repeat\(5,minmax\(0,1fr\)\)/,
  "desktop section navigation must have five clear destinations");
assert.match(settingsCss, /avatar-setting-check small\{[\s\S]*?white-space:normal/,
  "avatar explanations must wrap instead of clipping");
assert.match(settingsCss, /filter:none!important/);
assert.match(settingsCss, /grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/,
  "small screens must keep a two-column section index");
assert.match(css, /\.settings-persistence-card/);
assert.match(css, /\.settings-persistence-storage code/);
assert.match(css, /\.settings-persistence-copy-button/);
assert.match(html, /id="settingsPersistenceCard"/);
assert.match(html, /id="settingsPersistenceCopy"/);
assert.match(html, /id="selfUpdatePanel"/);
assert.match(html, /id="setupInstallPanel"/);
assert.match(html, /assets\/app\.css\?v=settings-persistence-v0\.9\.0/);

assert.match(css, /\.sidebar-toggle\{[^}]*display:none/);
assert.match(css, /@media\(max-width:780px\)\{[\s\S]*?\.sidebar-toggle\{display:inline-grid\}/);
assert.match(css, /\.settings-card-grid\{display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/);
assert.match(css, /\.settings-card-grid>\.panel\.settings-card\{margin:0;align-self:stretch\}/,
  "settings cards must ignore the generic adjacent-panel margin and stretch to the same row height");
assert.match(css, /\.settings-card\{[^}]*border-radius:9px/);
assert.match(css, /body:has\(\.settings-card:hover\) \.settings-card-grid \.settings-card:not\(:hover\)/,
  "every non-hovered settings card across all sections must blur while any settings card is hovered");
assert.match(css, /filter:blur\(1\.5px\)/,
  "the inactive settings cards must receive the intended blur");
assert.match(css, /@media\(hover:hover\) and \(pointer:fine\)/,
  "the focus-and-blur effect must be limited to pointer devices with hover support");
assert.match(css, /@media\(max-width:900px\)\{[\s\S]*?\.settings-card-grid\{grid-template-columns:minmax\(0,1fr\)\}/);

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
  const pageHtml = fs.readFileSync(path.join(root, file), "utf8");
  const styleVersion = file === "pages/store.html" || file === "pages/model.html" ? "store-unified-cards-0.2.0" : file === "pages/chat.html" ? "chat-image-generation-0.1.0" : file === "pages/setup.html" ? "settings-persistence-v0.9.0" : file === "pages/storage.html" ? "storage-disk-hierarchy-0.2.0" : file === "pages/models.html" ? "model-location-uninstall-0.1.0" : "sidebar-alignment-motion-0.1.0";
  assert.ok(pageHtml.includes("assets/app.css?v=" + styleVersion), file + " must use the refreshed shared stylesheet");
}

console.log("Friendly settings layout tests passed.");
