"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");

const requiredIds = [
  "setupNotice", "settingsPersistenceCard", "settingsPersistenceTitle",
  "settingsPersistenceStatus", "settingsPersistencePath", "settingsPersistenceCopy",
  "setupChecks", "setupRefreshButton",
  "environmentProvisionerPanel", "environmentProvisionerTitle",
  "environmentProvisionerStatus", "environmentProvisionerRefresh",
  "environmentProvisionerSummary", "environmentProvisionerGroups",
  "environmentProvisionerLanguages", "environmentProvisionerExecutors",
  "environmentProvisionerRecommendations", "environmentProvisionerLimitations",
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

assert.match(html, /environment-provisioner-0\.3\.0/);
assert.match(html, /id="environmentProvisionerPanel"/);
assert.match(html, /Inventário read-only/);
assert.match(css, /\.environment-provisioner-groups\{display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/);
assert.match(css, /@media\(max-width:900px\)\{[\s\S]*?\.environment-provisioner-groups\{grid-template-columns:minmax\(0,1fr\);gap:10px\}/);
assert.match(css, /\.environment-provisioner-command\{/);
assert.match(html, /não executam sudo, apt, pacman ou dnf automaticamente/);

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
assert.match(html, /environment-provisioner-0\.3\.0/);
assert.match(html, /id="personalizationSettings"/);
assert.match(html, /id="maintenanceSettings"/);
assert.match(html, /id="setupRuntimePanel"/);
assert.match(html, /id="chatAppearancePanel"/);
assert.match(html, /id="gpuPowerPanel"/);
assert.match(css, /\.settings-persistence-card/);
assert.match(css, /\.settings-persistence-storage code/);
assert.match(css, /\.settings-persistence-copy-button/);
assert.match(html, /id="settingsPersistenceCard"/);
assert.match(html, /id="settingsPersistenceCopy"/);
assert.match(html, /id="selfUpdatePanel"/);
assert.match(html, /id="setupInstallPanel"/);
assert.match(html, /assets\/app\.css\?v=environment-provisioner-0\.3\.0/);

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
  const styleVersion = file === "pages/store.html" || file === "pages/model.html" ? "store-unified-cards-0.2.0" : file === "pages/chat.html" ? "chat-rendering-fix-0.2.0" : file === "pages/setup.html" ? "environment-provisioner-0.3.0" : file === "pages/storage.html" ? "storage-disk-hierarchy-0.2.0" : file === "pages/models.html" ? "model-location-uninstall-0.1.0" : "sidebar-alignment-motion-0.1.0";
  assert.ok(pageHtml.includes("assets/app.css?v=" + styleVersion), file + " must use the refreshed shared stylesheet");
}


assert.match(css, /\/\* Manifest-driven local environment provisioner — compact diagnostic cards \*\//);
const compactProvisionerStyles = css.slice(
  css.indexOf("/* Manifest-driven local environment provisioner — compact diagnostic cards */"),
  css.indexOf("/* Generated files library", css.indexOf("/* Manifest-driven local environment provisioner — compact diagnostic cards */"))
);
assert.match(compactProvisionerStyles, /\.environment-provisioner-summary\{display:flex;flex-wrap:wrap/,
  "environment metadata must be shown as a compact, wrapping summary strip");
assert.match(compactProvisionerStyles, /\.environment-provisioner-summary-chip-metric\.ok/,
  "required readiness must have a concise positive state");
assert.match(compactProvisionerStyles, /\.environment-provisioner-groups\{display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/,
  "diagnostic groups must remain in two balanced desktop columns");
assert.match(compactProvisionerStyles, /\.environment-provisioner-group\{[^}]*border:1px solid #[0-9a-f]{6}[^}]*background:#0d0d0d/,
  "diagnostic groups must be visually contained in neutral compact cards");
assert.match(compactProvisionerStyles, /\.environment-provisioner-row>summary\{display:grid;grid-template-columns:6px minmax\(0,1fr\) auto auto/,
  "each diagnostic item must use a compact summary row");
assert.match(compactProvisionerStyles, /\.environment-provisioner-row-detail\{[^}]*background:#101010/,
  "long technical descriptions must stay available in a separated disclosure");
assert.match(compactProvisionerStyles, /@media\(max-width:900px\)\{[\s\S]*?\.environment-provisioner-groups\{grid-template-columns:minmax\(0,1fr\)/,
  "diagnostic cards must stack before columns become too narrow");
assert.match(compactProvisionerStyles, /\.environment-provisioner-command\{/);
assert.match(app, /function environmentStatusRow\(parent,item\)/);
assert.match(app, /environmentNode\("details","environment-provisioner-row"\)/,
  "tool diagnostics must expose native keyboard-accessible detail disclosures");
assert.match(app, /environment-provisioner-row-meta/);
assert.match(app, /Ferramentas opcionais disponíveis: /,
  "the compact summary must preserve optional tool readiness information");
assert.equal((html.match(/class="environment-provisioner-details"/g)||[]).length, 4,
  "all four expandable diagnostic sections must remain present");


assert.match(app, /name:"hf\.co\/bartowski\/Meta-Llama-3\.1-8B-Instruct-abliterated-GGUF:Q4_K_M"/,
  "the Q4_K_M Llama GGUF must be available through the Ollama quick catalog");
assert.match(app, /displayName:"Meta-Llama 3\.1 8B Instruct Abliterated · Q4_K_M"/,
  "the Ollama identifier must have a readable model card title");
assert.match(app, /downloadId:"chroma1-hd"/,
  "Chroma1-HD must be present in the image model catalog");
assert.match(app, /Chroma FP8 \+ T5 FP8 \+ VAE/,
  "the Chroma card must describe the complete model bundle");
assert.match(store, /13 modelos para geração visual/);
assert.match(store, /13 opções/);

console.log("Friendly settings layout tests passed.");
