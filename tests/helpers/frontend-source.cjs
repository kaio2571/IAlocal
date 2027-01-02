"use strict";
// Visão única do código do frontend para os testes de contrato.
// O código vive em módulos ES (assets/js) e folhas por recurso (assets/styles);
// aqui eles são lidos em uma ordem fixa, sem import/export, para que um contrato
// possa ser verificado sem depender do arquivo em que a função mora.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const assets = path.join(__dirname, "..", "..", "assets");

const SCRIPTS = [
  "js/core/icons.js", "js/core/config.js", "js/core/settings-store.js",
  "js/shell/agent-status.js", "js/shell/navigation.js", "js/shell/page-frame.js",
  "js/inventory/inventory-store.js", "js/core/dom.js", "js/inventory/gguf.js", "js/inventory/model-groups.js",
  "js/features/llama-runtime.js", "js/features/models-page.js", "js/features/inventory-pages.js",
  "js/features/storage-explorer.js", "js/inventory/views.js", "js/inventory/scan.js",
  "js/inventory/mount-inventory-page.js", "js/features/home.js", "js/features/home-video.js",
  "js/chat/intent.js", "js/chat/conversations.js", "js/library/generated-library.js",
  "js/chat/code-artifacts.js", "js/chat/markdown.js", "js/chat/message-text.js",
  "js/chat/chat-page.js", "js/chat/attachments.js", "js/chat/history-view.js", "js/chat/think-mode.js",
  "js/chat/models.js", "js/chat/runtime-dock.js", "js/chat/cognitive-panel.js", "js/chat/images.js",
  "js/chat/speech.js", "js/chat/message-view.js", "js/chat/send-message.js",
  "js/settings/settings-page.js", "js/settings/environment.js", "js/settings/voice.js",
  "js/settings/appearance.js", "js/settings/gpu-power.js", "js/settings/gpu-fan.js", "js/settings/updates.js",
  "js/store/catalog-data.js", "js/store/model-card.js", "js/store/ollama-pull.js",
  "js/store/download-dock.js", "js/store/ollama-catalog.js", "js/store/media-catalog-data.js", "js/store/experimental-models.js",
  "js/store/universal-catalog.js", "js/store/media-catalog.js", "js/store/model-detail.js",
  "js/library/library-page.js",
  "js/engine/elements.js", "js/engine/api.js", "js/engine/resources.js", "js/engine/architecture.js",
  "js/engine/model-view.js", "js/engine/datasets-view.js", "js/engine/computer-view.js", "js/engine/engine-page.js",
  "js/store/rwkv-data.js", "js/store/rwkv-catalog.js", "js/shell/resource-monitor.js",
  "js/pages/home.js", "js/pages/inventory.js", "js/pages/models.js", "js/pages/storage.js",
  "js/pages/store.js", "js/pages/model.js", "js/pages/library.js", "js/pages/chat.js",
  "js/pages/agents.js", "js/pages/engine.js", "js/pages/setup.js", "app.js"
];

const STYLES = [
  "app.css", "styles/chat.css", "styles/store.css", "settings.css", "styles/library.css",
  "styles/models.css", "storage.css", "agents-responsive.css", "styles/engine.css", "styles/resource-monitor.css"
];

function filesUnder(directory) {
  return fs.readdirSync(path.join(assets, directory), { recursive: true, withFileTypes: true })
    .filter(entry => entry.isFile())
    .map(entry => path.relative(assets, path.join(entry.parentPath || entry.path, entry.name)).split(path.sep).join("/"));
}

// Um arquivo novo precisa entrar na lista; caso contrário ficaria fora dos contratos em silêncio.
assert.deepEqual(filesUnder("js").sort(), SCRIPTS.filter(file => file.startsWith("js/")).sort(),
  "every module in assets/js must be listed in tests/helpers/frontend-source.cjs");
assert.deepEqual(filesUnder("styles").sort(), STYLES.filter(file => file.startsWith("styles/")).sort(),
  "every stylesheet in assets/styles must be listed in tests/helpers/frontend-source.cjs");

const read = file => fs.readFileSync(path.join(assets, file), "utf8");

function readModule(file) {
  return read(file)
    .replace(/^import\b[^"';]*?from\s*"[^"]+";\n/gm, "")
    .replace(/^export (?=(?:async )?function|const|let|class)/gm, "");
}

// `chat.` e `setup.` são os contextos compartilhados dos controladores (ver docs/architecture/frontend.md).
const withoutContext = source => source.replace(/(?<![\w$.])(?:chat|setup)\.(?=[a-zA-Z])/g, "");

exports.readAppSource = () => SCRIPTS.map(readModule).map(withoutContext).join("\n");
exports.readAppStyles = () => STYLES.map(read).join("\n");
exports.readModule = file => readModule(file);
exports.SCRIPTS = SCRIPTS;
