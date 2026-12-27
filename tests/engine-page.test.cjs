"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const page = fs.readFileSync(path.join(root, "pages/engine.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets/app.js"), "utf8");
const runtime = fs.readFileSync(path.join(root, "assets/engine.js"), "utf8");
const styles = fs.readFileSync(path.join(root, "assets/engine.css"), "utf8");
const studio = fs.readFileSync(path.join(root, "assets/model-studio.js"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent/ialocal_agent.py"), "utf8");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "agent/environment-manifest.json"), "utf8"));

assert.match(page, /data-page="engine"/);

assert.match(page, /data-engine-tab="overview"/);
for (const [tab, icon] of Object.entries({overview:"layout-dashboard",models:"brain",runtimes:"cpu",context:"brain-circuit",orchestration:"workflow",observability:"activity"})) {
  assert.ok(page.includes('data-engine-tab="' + tab + '"'), "missing Engine navigation item: " + tab);
  assert.ok(page.includes('data-lucide="' + icon + '"'), "missing compact navigation icon: " + icon);
}
assert.match(page, /id="enginePropertiesBackdrop"/, "property inspector must have a dismissible modal backdrop");
assert.match(page, /role="dialog" aria-modal="true"/, "property inspector must expose dialog semantics");
assert.match(runtime, /enginePropertiesBackdrop/, "property inspector backdrop must be wired to close");
assert.match(runtime, /engine-properties-open/, "opening the inspector must lock background scrolling");
assert.match(runtime, /propertiesPanel\.addEventListener\("keydown"/, "property inspector must trap keyboard focus");
for (const tab of ["models", "runtimes", "context", "orchestration", "observability"]) {
  assert.ok(page.includes('data-engine-tab="' + tab + '"'), "missing Engine tab: " + tab);
  assert.ok(page.includes('data-engine-panel="' + tab + '"'), "missing Engine panel: " + tab);
}
assert.match(page, /assets\/engine\.js/);
assert.match(app, /engine:\s*"cpu"/);
assert.match(app, /engine:\["IA Engine"/);
assert.match(app, /function setupEngineNavigation/);
assert.match(app, /if\(page==="engine"\)return/);
for (const endpoint of ["/health", "/v1/telemetry/resources", "/v1/hardware", "/v1/chat/models", "/v1/models/gguf/runtime", "/v1/experimental/models/status", "/v1/catalog/status"]) {
  assert.ok(runtime.includes(endpoint), "missing read-only endpoint: " + endpoint);
}
assert.match(runtime, /method:"GET"/);
assert.match(runtime, /value===null\|\|value===undefined/);
assert.doesNotMatch(runtime, /method:"POST"|method:"DELETE"|\/start|\/stop|\/apply/);
assert.match(runtime, /targetAddressSpace:"loopback"/);
assert.match(page, /Origem e licença são metadados declarados pelo usuário/);
assert.match(studio, /method: "POST"/);
assert.ok(studio.includes("/v1/engine/model-studio/datasets"), "studio import must target the dataset endpoint");
assert.match(studio, /targetAddressSpace: "loopback"/);
assert.ok(studio.includes("MAX_FILE_BYTES = 16 * 1024 * 1024"));
assert.ok(studio.includes("/v1/engine/model-studio/datasets/delete"), "Model Studio must expose explicit local dataset removal");
assert.ok(!studio.includes("/start") && !studio.includes("/stop") && !studio.includes("/train"), "Model Studio must not expose training/runtime actions");
assert.match(agent, /import model_studio/);
assert.ok(agent.includes("model_studio.register_routes"), "Agent must register Model Studio routes");
for (const endpoint of ["/v1/engine/model-studio/status", "/v1/engine/model-studio/datasets", "/v1/engine/model-studio/datasets/delete"]) {
  assert.ok(agent.includes(endpoint), "missing Model Studio endpoint allowlist: " + endpoint);
}
assert.ok(manifest.agent_python_modules.includes("model_studio.py"));
assert.ok(manifest.agent_python_modules.includes("engine_contracts.py"));
assert.ok(manifest.agent_support_files.includes("engine-contracts-v1.schema.json"));
assert.equal(manifest.agent_version, "0.31.95");
assert.match(page, /não inicia, interrompe ou troca runtimes/i);
assert.ok(page.includes('data-engine-open-tab="studio"'), "Dataset preparation must remain reachable without a primary Studio tab");
assert.match(styles, /@media\(max-width:760px\)/);
assert.match(styles, /\.engine-tabs/);
assert.match(page, /engineAssetTree/);
assert.match(page, /data-engine-node="transformer"/);
assert.match(page, /data-engine-panel="observability"/);
assert.match(page, /engineInspectorVRAM/);
assert.ok(runtime.includes("QUANTIZATIONS"), "Asset Browser must separate reported quantization metadata");
assert.match(page, /sem trace ativo de kernels/i);
assert.match(runtime, /renderAssetBrowser/);
assert.match(runtime, /renderInspector/);
assert.ok(runtime.includes("/v1/engine/model-studio/datasets"), "Asset Browser must read the existing Model Studio dataset registry");
assert.match(styles, /backdrop-filter:blur/);
assert.match(styles, /engine-workbench-grid/);
assert.ok(!page.includes('data-engine-tab="studio"'), "Studio must stay outside primary navigation");
assert.ok(!page.includes('data-engine-tab="resources"'), "Resource metrics belong to Observability / Inspector");

assert.match(styles, /\.engine-content\{width:calc\(100% - 48px\);max-width:none;min-width:0;margin-inline:auto\}/, "IA Engine must use the available workspace width without a fixed desktop cap");
assert.match(styles, /\.engine-workbench-grid\{[^}]*grid-template-columns:minmax\(220px,\.9fr\) minmax\(0,2\.3fr\) minmax\(280px,1\.1fr\)/, "the three Workbench columns must scale with the available width");
assert.match(styles, /\.engine-graph-node\{[^}]*width:min\(100%,640px\)/, "Execution Graph nodes must expand with the central column");
assert.match(styles, /\.engine-graph-group\{width:min\(100%,680px\)/, "nested Transformer group must use the expanded graph width");
assert.match(styles, /@media\(max-width:760px\)\{\.engine-content\{width:calc\(100% - 30px\)\}\}/, "mobile width must retain compact gutters");
assert.match(styles, /@media\(max-width:460px\)\{\.engine-content\{width:calc\(100% - 24px\)\}\}/, "narrow mobile width must keep safe gutters");



assert.match(page, /id="enginePropertiesSearch"/, "Node Properties must provide contextual property search");
assert.match(page, /id="enginePropertiesModelSelect"/, "Node Properties must allow inspection of a model from the local inventory");
assert.match(page, /id="enginePropertiesGroups"/, "Node Properties must render categorized property groups");
assert.match(page, /Detalhes da Engine/, "advanced engine details must remain available without dominating the default view");
assert.doesNotMatch(page, /engineNodeSchemaForm|Validar payload|ComponentManifest · schema 1\.2/, "internal contract manifests must not be exposed as the default node editor");
assert.match(runtime, /const graphNodeProfiles=/, "graph stages must have contextual roles instead of generic schema mappings");
assert.match(runtime, /function modelArchitectureRows/, "the inspector must use the model's reported architecture profile");
assert.match(runtime, /architecture_profile/, "architecture values must come from the connected model inventory");
assert.match(runtime, /function applyNodePropertySearch/, "property search must filter the categorized inspector");
assert.match(runtime, /No registered ComponentManifest is attached to this graph node/, "the inspector must not imply a component manifest is bound to a structural node");
assert.doesNotMatch(runtime, /graphContracts|engineNodeSchemaForm|loadEngineSchema|validateJsonSchema/, "the generic schema form must be removed from the node inspector");
assert.match(runtime, /No architecture mutation or operation-config endpoint is connected/, "read-only state must be explicit while architecture editing has no backing API");
assert.match(styles, /\.engine-property-group/);
assert.match(styles, /\.engine-properties-search/);
assert.match(styles, /\.engine-properties-model-context/);
assert.match(styles, /\.engine-properties-edit-note/);

assert.match(styles, /body\.sidebar-collapsed \.engine-sidebar-tabs \.engine-tab-icon\{display:grid\}/, "collapsed Engine navigation must show centered icons");
assert.match(styles, /\.engine-properties-panel\{position:fixed/, "property inspector must be anchored to the viewport, not the workbench height");
assert.match(styles, /\.engine-properties-backdrop\{position:fixed/, "property inspector must use a viewport backdrop");
assert.match(styles, /height:min\(88dvh,760px\)/, "mobile property inspector must use a bounded bottom-sheet height");

assert.match(page, /enginePropertiesBackdrop[^>]*tabindex="-1"/, "backdrop must not enter the dialog tab sequence");
assert.match(styles, /\.engine-page-head \.page-description\{[^}]*font-size:14px/, "Engine page descriptions must remain readable");
assert.match(styles, /\.engine-property-value>strong\{font-size:11px/, "property values must not use micro typography");



// Property inspector content must remain reachable in short viewports and gain usable width.
assert.match(styles, /\.engine-properties-panel\{[^}]*display:flex;[^}]*flex-direction:column;[^}]*overflow-y:auto/, "the full properties drawer must scroll instead of clipping its lower controls");
assert.match(styles, /width:clamp\(420px,42vw,680px\)/, "desktop properties drawer must provide a larger readable width");
assert.match(styles, /max-width:calc\(100vw - 32px\)/, "properties drawer must stay inside narrow viewports");
assert.match(styles, /\.engine-properties-groups\{[^}]*overflow:visible/, "property groups must expand naturally inside the drawer scroll area");
assert.match(styles, /\.engine-properties-panel \.engine-property-value>strong\{font-size:12px/, "property values must remain readable at the larger inspector size");


assert.match(page, /id="engineStartScreen"/, "IA Engine must open with a model-or-new-architecture start screen");
assert.match(page, /id="engineStartModelList"/, "start screen must list models from the connected inventory");
assert.match(page, /id="engineNewArchitectureForm"/, "start screen must expose the blank architecture draft flow");
assert.match(page, /id="engineGraphDraft"/, "blank architecture drafts must open an empty graph canvas");
assert.match(page, /id="engineWindowDock"/, "minimized panels must remain restorable from a window dock");
assert.match(page, /id="engineWindowBackdrop"/, "maximized windows must have a dismissible backdrop");
for (const windowName of ["assets", "inspector", "console", "profiler"]) {
  assert.ok(page.includes('data-engine-window="' + windowName + '"'), "missing window panel: " + windowName);
  assert.ok(page.includes('data-engine-window-action="minimize" data-engine-window="' + windowName + '"'), "missing minimize control: " + windowName);
  assert.ok(page.includes('data-engine-window-action="maximize" data-engine-window="' + windowName + '"'), "missing maximize control: " + windowName);
}
assert.match(runtime, /function handleEngineWindowAction/, "Workbench windows must support minimize, maximize, and restore actions");
assert.match(runtime, /event\.key==="Tab"&&state\.windowLayout&&state\.windowLayout\.maximized/, "maximized windows must keep keyboard focus inside the active window");
assert.match(runtime, /function applyEngineWindowLayout/, "window states must be reflected in the Workbench layout");
assert.match(runtime, /data-engine-window-restore/, "minimized panels must be restorable from the dock");
assert.match(runtime, /sessionStorage\.getItem\("ialocal\.engine\.window-layout\.v1"\)/, "window layout must survive reloads within the session");
assert.match(runtime, /function openEngineWorkspace/, "model and draft selection must enter the Workbench");
assert.match(runtime, /function returnToEngineStart/, "users must be able to return to model selection");
assert.match(runtime, /ialocal\.engine\.architecture-drafts\.v1/, "blank architecture drafts must have a local persistence namespace");
assert.match(runtime, /nodes:\[\],\s*edges:\[\]/, "new architecture drafts must start with an empty graph");
assert.match(runtime, /não foi carregado nem alterou o runtime ativo/i, "choosing an existing model must not falsely imply runtime activation");
assert.match(runtime, /não está registrado no Agent nem é executável/i, "local architecture drafts must be clearly distinguished from executable models");
assert.match(styles, /\.engine-window\.is-maximized\{position:fixed!important/, "Workbench panels must be able to maximize into the available workspace");
assert.match(styles, /\.engine-window\.is-minimized\{display:none!important/, "minimized Workbench panels must leave the main grid");
assert.match(styles, /\.engine-window-dock/, "minimized panels must have a visible restore dock");
assert.match(styles, /\.engine-start-layout/, "the start screen must use a responsive two-path layout");


assert.match(page, /id="engineStartResourceSummary"/, "start screen must show current hardware and inventory summaries");
assert.match(page, /id="engineStartTemplateSelector"/, "new architecture flow must expose selectable conceptual templates");
for (const templateId of ["micro-llm", "classifier-chat", "blank"]) {
  assert.ok(page.includes('data-engine-template="' + templateId + '"'), "missing architecture starter template: " + templateId);
}
assert.match(runtime, /function getEngineCapacitySnapshot\(/, "start screen preflight must read current RAM and GPU capacity");
assert.match(runtime, /vram_free_bytes/, "preflight must prefer explicitly reported free VRAM when available");
assert.match(runtime, /usedKnown/, "preflight must not infer full free VRAM when both used and free memory are unavailable");
assert.match(runtime, /VRAM livre não reportada/, "preflight must mark incomplete GPU memory telemetry as unknown");
assert.match(runtime, /<button type="button" class="engine-start-model"/, "full-card inspection control must use native button semantics");
assert.match(runtime, /class="engine-start-model-family"/, "model family details must use phrasing-only markup inside the card button");
assert.match(runtime, /read\("\/v1\/hardware"\)/, "periodic preflight updates must refresh the hardware memory snapshot");
assert.match(runtime, /function estimateModelCapacity\(/, "model cards must compare artifact size with observed free memory");
assert.match(runtime, /KV cache, contexto, buffers e overhead não estão incluídos/, "capacity estimate must explain its limits");
assert.match(runtime, /function modelAvailabilityDetail\(/, "non-ready inventory cards must explain supplied backend availability details");
assert.match(runtime, /availability_detail/, "non-ready status must use a reason when the Agent provides one");
assert.match(runtime, /class="engine-start-model" data-engine-start-model=/, "the complete model card must be the selectable control");
assert.match(runtime, /Procurar ou importar modelos/, "an odd inventory grid must be able to link to the model store");
assert.match(runtime, /function renderEngineDraftBlueprint\(/, "conceptual templates must render a distinct, non-executable blueprint");
assert.match(runtime, /conceptual_outline/, "starter templates must persist their conceptual outline without populating graph nodes");
assert.match(runtime, /nodes:\[\],\s*edges:\[\]/, "template drafts must remain disconnected empty graphs");
assert.match(styles, /\.engine-start-resource-summary\{display:grid;grid-template-columns:repeat\(3/, "hardware summary must use a compact three-metric layout");
assert.match(styles, /\.engine-start-model:focus-visible/, "model cards must remain keyboard-focusable");
assert.match(styles, /\.engine-graph-draft-outline/, "conceptual blueprint must have its own responsive presentation");
assert.match(page, /engine\.css\?v=0\.7\.0/, "the revised start screen must bust the Engine CSS cache");
assert.match(page, /engine\.js\?v=0\.4\.0/, "the revised start screen must bust the Engine runtime cache");

assert.ok(page.includes("../assets/app.js?v=nanbeige43-catalog-0.1.1&engineNav=0.1.0"), "IA Engine must load the cache-busted shared navigation renderer");

console.log("IA Engine page contracts: PASS");
