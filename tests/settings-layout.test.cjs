"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const designTokens = fs.readFileSync(path.join(root, "assets", "design-tokens.css"), "utf8");
const settingsCss = fs.readFileSync(path.join(root, "assets", "settings.css"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const avatar = fs.readFileSync(path.join(root, "assets", "avatar", "avatar-settings.mjs"), "utf8");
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
  "chatFontSizeValue", "thinkModeSelect", "thinkModeDescription", "gpuPowerStatus", "gpuPowerValue",
  "gpuPowerWatts", "gpuPowerRange", "gpuPowerApply",
  "gpuPowerRefresh", "gpuPowerDetail", "gpuPowerPermissionCommand",
  "gpuPowerCopyPermission", "gpuFanStatus", "gpuFanEnabled", "gpuFanProfile", "gpuFanRpm", "gpuFanPwm", "gpuFanControlTemp", "gpuFanEdge", "gpuFanJunction", "gpuFanMemory", "gpuFanApply", "gpuFanRefresh", "gpuFanDetail", "gpuFanPermissionCommand", "gpuFanCopyPermission", "selfUpdateBadge", "selfUpdateInfo",
  "selfUpdateCheck", "selfUpdateApply", "setupInstallCommand",
  "gpuPowerPreviewStatus", "gpuFanFeedback", "avatarSettingsFeedback", "ollamaOptimizationFeedback",
  "setupCopyInstall", "voiceActiveStatus", "voiceModelSelect",
  "voiceDiagnosticStatus", "voiceTechnicalOutput", "voiceRefreshButton",
  "voiceActivateButton", "voiceTestButton"
];
for (const id of requiredIds) {
  assert.ok(html.includes('id="' + id + '"'), "settings must preserve control " + id);
}

assert.match(html, /id="environmentSettings"/);

assert.match(html, /environment-provisioner-0\.4\.0/);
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
assert.match(html, /environment-provisioner-0\.4\.0/);
assert.match(html, /id="personalizationSettings"/);
assert.match(html, /id="maintenanceSettings"/);
assert.match(html, /id="setupRuntimePanel"/);
assert.match(html, /id="chatAppearancePanel"/);
assert.match(html, /id="thinkModeSettingsPanel"/);
assert.match(html, /value="normal"[\s\S]*?value="deep"[\s\S]*?value="extended"/,
  "global Think settings must expose Normal, Deep and Extended profiles");
assert.match(html, /id="gpuPowerPanel"/);
assert.match(html, /id="gpuFanPanel"/);
assert.match(html, /Ventoinha inteligente/);
assert.match(settingsCss, /gpu-fan-telemetry/);
assert.match(app, /const GPU_FAN_URL = "http:\/\/127\.0\.0\.1:47653\/v1\/settings\/gpu-fan"/);
const gpuFanApplyStart = app.indexOf("async function applyGpuFan(){");
const gpuFanApplyEnd = app.indexOf("\n  function setUpdateState(", gpuFanApplyStart);
assert.ok(gpuFanApplyStart >= 0 && gpuFanApplyEnd > gpuFanApplyStart, "GPU fan apply handler must exist");
const gpuFanApplySource = app.slice(gpuFanApplyStart, gpuFanApplyEnd);
assert.match(gpuFanApplySource, /let failureMessage=""/, "GPU fan failures must be retained while telemetry refreshes");
assert.match(gpuFanApplySource, /await refreshGpuFan\(false\);\s*gpuFanStatus\.textContent="Falha no controlador"/,
  "the failure status must be restored after refreshing sensor telemetry");
assert.match(gpuFanApplySource, /if\(!failureMessage\)await refreshGpuFan\(false\)/,
  "the final refresh must not overwrite a failed GPU fan operation");
assert.match(gpuFanApplySource, /gpu_fan_service_not_installed:[^\n]+0\.31\.47/,
  "the missing-service message must reference the current Agent version");
assert.match(gpuFanApplySource, /gpu_fan_service_action_failed:/,
  "systemd action failures must have a useful diagnostic message");
assert.match(html, /gpuFan=adaptive-0\.3\.0/,
  "the setup page must request the updated GPU fan error handling bundle");
assert.match(app, /async function refreshGpuFan\(/);
assert.match(app, /async function applyGpuFan\(/);
assert.match(css, /\.settings-persistence-card/);
assert.match(css, /\.settings-persistence-storage code/);
assert.match(css, /\.settings-persistence-copy-button/);
assert.match(html, /id="settingsPersistenceCard"/);
assert.match(html, /id="settingsPersistenceCopy"/);
assert.match(html, /id="selfUpdatePanel"/);
assert.ok(html.includes("selfUpdate=diagnostics-0.1.0"),
  "the setup page must bypass a cached bundle after self-update diagnostics change");
assert.ok(app.includes("failure.httpStatus=response.status"),
  "update-check failures must retain the local HTTP status");
assert.ok(app.includes("error.httpStatus===404"),
  "only a real missing endpoint must be classified as a legacy Agent");
assert.ok(app.includes("update_check_failed"));
assert.ok(app.includes("Falha na verificação"),
  "a backend check failure must not tell the user to reinstall an already installed updater");
assert.ok(!app.includes("/HTTP 404|not_found|update_check_failed/i"),
  "generic update-check errors must not be conflated with a missing updater");
assert.match(html, /id="setupInstallPanel"/);
assert.match(html, /assets\/app\.css\?v=environment-provisioner-0\.4\.0/);

assert.match(css, /\.sidebar-toggle\{[^}]*display:none/);
assert.match(css, /@media\(max-width:780px\)\{[\s\S]*?\.sidebar-toggle\{display:inline-grid\}/);
assert.match(css, /\.settings-card-grid\{display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/);
assert.match(css, /\.settings-card-grid>\.panel\.settings-card\{margin:0;align-self:stretch\}/,
  "settings cards must ignore the generic adjacent-panel margin and stretch to the same row height");
assert.match(css, /\.settings-card\{[^}]*border:1px solid var\(--ui-border-card\);border-radius:var\(--ui-radius-md\);background:var\(--ui-surface-raised\);box-shadow:none/);
assert.ok(designTokens.includes("--ui-border-card: #303030;"));
assert.ok(designTokens.includes("--ui-radius-md: 8px;"));
assert.match(settingsCss, /filter:none!important/,
  "settings cards must remain readable when another card is hovered");
assert.match(settingsCss, /\.settings-card-grid \.settings-card:hover\{transform:none;box-shadow:none\}/,
  "hover must not shift settings cards while the user adjusts controls");
assert.match(settingsCss, /@media\(hover:hover\) and \(pointer:fine\)/,
  "card lift effects must be limited to devices with hover support");
assert.match(html, /assets\/settings\.css\?v=settings-compact-feedback-0\.4\.0&gpuFan=adaptive-0\.1\.0/);
assert.match(html, /settings-jump-index">01[\s\S]*?settings-jump-index">05/,
  "the five settings destinations must have sequential section numbers");
assert.equal((html.match(/class="avatar-control-group(?: |")/g)||[]).length, 3,
  "avatar settings must group interaction, voice and tuning controls");
assert.match(html, /id="avatarInteractionTitle"/);
assert.match(html, /id="avatarVoiceTitle"/);
assert.match(html, /id="avatarGestureControl"/);
assert.match(html, /Permitir gestos sociais do Agent/);
assert.match(html, /id="avatarTuningTitle"/);
assert.doesNotMatch(html, /avatar-animation-library|avatarAnimationButtons|avatarAnimationLoop|avatarAnimationStopButton|07 CLIPES/,
  "the settings page must not expose the removed seven-clip VRMA library");
assert.doesNotMatch(html, /avatarExpressionTitle|avatarSpeechPreviewToggle|avatarFaceStageButtons|avatarSpeechStageButtons/);
assert.match(settingsCss, /grid-template-columns:repeat\(5,minmax\(0,1fr\)\)/,
  "desktop settings navigation must have five destinations");
assert.match(settingsCss, /avatar-setting-check small\{[\s\S]*?white-space:normal/,
  "avatar descriptions must wrap instead of being clipped");
assert.match(settingsCss, /@media\(max-width:560px\)[\s\S]*?settings-jump-nav\{[\s\S]*?grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/,
  "settings navigation must adapt to a two-column mobile index");
assert.match(settingsCss, /@media\(max-width:1050px\)[\s\S]*?avatar-settings-layout\{[\s\S]*?grid-template-columns:minmax\(0,1fr\)/,
  "avatar preview and controls must stack before tablet columns become cramped");
assert.match(css, /@media\(max-width:900px\)\{[\s\S]*?\.settings-card-grid\{grid-template-columns:minmax\(0,1fr\)\}/);


assert.match(html, /class="settings-persistence-details"/,
  "storage path and copy action must stay available without occupying the default settings layout");
assert.match(html, /id="settingsPersistenceCard"[^>]*data-state="loading"/,
  "local persistence must expose its initial state");
for (const id of ["gpuPowerPreviewStatus", "gpuFanFeedback", "avatarSettingsFeedback", "ollamaOptimizationFeedback"]) {
  assert.match(html, new RegExp('id="' + id + '"[^>]*role="status"'),
    id + " must expose an accessible feedback region");
}
assert.match(settingsCss, /\.settings-feedback-line/);
assert.match(settingsCss, /data-state="pending"/);
assert.match(settingsCss, /:focus-visible/);
assert.match(settingsCss, /prefers-reduced-motion:reduce/);
assert.match(app, /card.dataset.state="saving"/,
  "local preference writes must announce the saving state");
assert.match(app, /function updateGpuFanPendingFeedback\(/,
  "GPU fan settings must distinguish local edits from the saved driver profile");
assert.match(app, /Alteração pendente/,
  "the GPU power slider must not imply that an unsaved selection is already applied");
assert.match(app, /gpuPowerCurrentPercent!==gpuPowerTargetPercent/,
  "the power-cap feedback must compare the saved preference with the live driver reading");
assert.match(app, /Confirmado · preferência salva e limite atual do driver em /,
  "the saved state must require the current driver limit to match the saved preference");
assert.match(app, /setSettingsFeedback\(ollamaOptimizationFeedback,applying\?"Aplicando o perfil e reiniciando o serviço Ollama…":"Restaurando as configurações anteriores do Ollama…","saving"\)/);
assert.match(avatar, /avatarSettingsFeedback/);
assert.match(avatar, /Configurações do avatar salvas neste navegador/);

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
  const styleVersion = file === "pages/store.html" ? "store-download-history-responsive-0.1.0" : file === "pages/model.html" ? "store-unified-cards-0.2.0" : file === "pages/chat.html" ? "chat-image-reference-edit-0.1.0" : file === "pages/setup.html" ? "environment-provisioner-0.4.0" : file === "pages/storage.html" ? "storage-disk-hierarchy-0.2.0" : file === "pages/models.html" ? "llama-cpp-runtime-0.1.0" : "sidebar-alignment-motion-0.1.0";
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
assert.match(compactProvisionerStyles, /\.environment-provisioner-group\{[^}]*border:1px solid var\(--ui-border\)[^}]*background:var\(--ui-surface-quiet\)/,
  "diagnostic groups must be visually contained in neutral compact cards");
assert.match(compactProvisionerStyles, /\.environment-provisioner-row>summary\{display:grid;grid-template-columns:6px minmax\(0,1fr\) auto auto/,
  "each diagnostic item must use a compact summary row");
assert.match(compactProvisionerStyles, /\.environment-provisioner-row-detail\{[^}]*background:var\(--ui-surface-low\)/,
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
