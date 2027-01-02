"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource, readModule } = require("./helpers/frontend-source.cjs");

const root = path.resolve(__dirname, "..");
const page = fs.readFileSync(path.join(root, "pages/engine.html"), "utf8");
const app = readAppSource();
const runtime = fs.readFileSync(path.join(root, "assets/engine.js"), "utf8");
const styles = fs.readFileSync(path.join(root, "assets/engine.css"), "utf8");
const studio = fs.readFileSync(path.join(root, "assets/model-studio.js"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent/ialocal_agent.py"), "utf8");
const chatModelRoutes = fs.readFileSync(path.join(root, "agent/backend/api/routes/chat_models.py"), "utf8");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "agent/environment-manifest.json"), "utf8"));

assert.match(page, /data-page="engine"/);

assert.match(page, /data-engine-tab="overview"/);
for (const [tab, icon] of Object.entries({overview:"layout-dashboard",models:"brain",runtimes:"cpu",context:"brain-circuit",orchestration:"workflow",observability:"activity"})) {
  assert.ok(page.includes('data-engine-tab="' + tab + '"'), "missing Engine navigation item: " + tab);
  assert.ok(page.includes('data-lucide="' + icon + '"'), "missing compact navigation icon: " + icon);
}
assert.match(page, /id="enginePropertiesBackdrop"[^>]*tabindex="-1"/, "legacy backdrop ID must remain outside the tab sequence");
assert.match(page, /id="enginePropertiesClose"/, "legacy close control ID must remain available for integrations");
assert.match(page, /id="enginePropertiesPanel"[^>]*role="complementary"/, "inspector must be a persistent complementary rail");
assert.doesNotMatch(page, /role="dialog" aria-modal="true"/, "inspector must no longer behave as a modal");
assert.match(page, /<details id="engineDetailsDisclosure"/, "details rail must be collapsible on narrow screens");
for (const tab of ["models", "runtimes", "context", "orchestration", "observability"]) {
  assert.ok(page.includes('data-engine-tab="' + tab + '"'), "missing Engine tab: " + tab);
  assert.ok(page.includes('data-engine-panel="' + tab + '"'), "missing Engine panel: " + tab);
}
assert.match(page, /assets\/engine\.js/);
assert.match(app, /engine:\["IA Engine"/);
assert.match(page, /data-page-link="engine"[^>]*aria-current="page"><span class="nav-icon" aria-hidden="true"><svg class="lucide-icon"/, "the IA Engine item must ship in the page markup, active and with its icon");
assert.doesNotMatch(readModule("app.js"), /^\s*engine:/m, "IA Engine owns its controller; the shared entry point must not mount another page module");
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
assert.equal(manifest.agent_version, "0.31.96");
assert.match(page, /não inicia, interrompe ou troca runtimes/i);
assert.ok(page.includes('data-engine-open-tab="studio"'), "Dataset preparation must remain reachable without a primary Studio tab");
assert.match(styles, /@media\(max-width:760px\)/);
assert.match(styles, /\.engine-tabs/);
assert.match(page, /engineAssetTree/);
assert.match(runtime, /const node=key=>/, "SVG graph nodes are rendered through the shared node factory");
assert.match(runtime, /const nodeOrder=\["input","tokenizer","embedding","transformer"/, "the graph preserves the transformer node in the ordered model graph");
assert.match(runtime, /document\.addEventListener\("click",event=>/, "SVG graph nodes continue to share the inspector selection handler");
assert.match(page, /data-engine-panel="observability"/);
assert.match(page, /engineInspectorVRAM/);
assert.match(runtime, /function renderEngineStructureTree/, "workspace must render a dedicated model structure tree");
assert.match(page, /Sem trace de kernels por requisição/i);
assert.match(runtime, /renderAssetBrowser/);
assert.match(runtime, /renderInspector/);
assert.ok(runtime.includes("/v1/engine/model-studio/datasets"), "Asset Browser must read the existing Model Studio dataset registry");
assert.match(styles, /backdrop-filter:blur/);
assert.match(styles, /engine-workbench-grid/);
assert.ok(!page.includes('data-engine-tab="studio"'), "Studio must stay outside primary navigation");
assert.ok(!page.includes('data-engine-tab="resources"'), "Resource metrics belong to Observability / Inspector");

assert.match(styles, /\.engine-content\{width:calc\(100% - 48px\);max-width:none;min-width:0;margin-inline:auto\}/, "IA Engine must use the available workspace width without a fixed desktop cap");
assert.match(styles, /\.engine-workspace-main-grid\{[^}]*grid-template-columns:minmax\(190px,220px\) minmax\(0,1fr\) minmax\(330px,360px\)/, "workspace reserves 220px and 280px rails around a flexible graph");
assert.match(styles, /@media\(min-width:1181px\)\{\s*\.engine-workspace \.engine-workspace-main-grid:not\(\.is-tree-collapsed\)\{\s*width:calc\(100% \+ 44px\);margin-inline:-22px;box-sizing:border-box;\s*grid-template-columns:minmax\(284px,324\.5px\) minmax\(0,1fr\) minmax\(280px,318px\);gap:2px;\s*\}\s*\}/, "desktop side rails widen and reduce both gaps while the middle graph column keeps its previous width");
assert.match(styles, /@media\(min-width:1081px\) and \(max-width:1180px\)\{\s*\.engine-workspace \.engine-workspace-main-grid:not\(\.is-tree-collapsed\)\{\s*width:calc\(100% \+ 44px\);margin-inline:-22px;box-sizing:border-box;\s*grid-template-columns:minmax\(281px,321\.5px\) minmax\(0,1fr\) minmax\(277px,315px\);gap:2px;\s*\}\s*\}/, "intermediate desktop side rails widen without changing the graph column");
assert.match(styles, /grid-template-columns:minmax\(0,calc\(15% \+ 227\.525px\)\) minmax\(0,calc\(70% - 452\.55px\)\) minmax\(0,calc\(15% \+ 221\.025px\)\)/, "wide desktop transfers the unused graph-track margins into the side rails while retaining the graph width");
assert.match(styles, /grid-template-columns:minmax\(0,calc\(15% \+ 225\.425px\)\) minmax\(0,calc\(70% - 448\.35px\)\) minmax\(0,calc\(15% \+ 218\.925px\)\)/, "intermediate desktop uses the equivalent track redistribution");
assert.match(styles, /\.engine-workspace \.engine-workspace-structure,\s*\.engine-workspace \.engine-workspace-details,\s*\.engine-workspace \.engine-workspace-graph\{width:100%;justify-self:stretch;box-sizing:border-box\}/, "the three visible panels must stretch to their grid tracks");
assert.match(styles, /\.engine-graph-node\{[^}]*width:min\(100%,760px\)/, "graph nodes expand inside the central canvas");
assert.match(styles, /\.engine-graph-group\{display:flex;flex-direction:column;align-items:center;gap:8px;width:min\(100%,780px\)/, "nested Transformer group uses the central canvas width");
assert.match(styles, /@media\(max-width:760px\)\{\.engine-content\{width:calc\(100% - 30px\)\}\}/, "mobile width must retain compact gutters");
assert.match(styles, /@media\(max-width:460px\)\{\.engine-content\{width:calc\(100% - 24px\)\}\}/, "narrow mobile width must keep safe gutters");



assert.match(page, /id="enginePropertiesSearch"/, "Node Properties must provide contextual property search");
assert.match(page, /id="enginePropertiesModelSelect"/, "Node Properties must allow inspection of a model from the local inventory");
assert.match(page, /id="enginePropertiesGroups"/, "Node Properties must render categorized property groups");
assert.match(runtime, /propertyGroupMarkup\("Identificação",generalRows,false\)/, "property groups start collapsed by default");
assert.match(runtime, /propertyGroupMarkup\("Modelo",modelRows,false\)/, "model properties start collapsed by default");
assert.match(runtime, /propertyGroupMarkup\("Operação",operationRows\(key,model\),false\)/, "operation properties start collapsed by default");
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
assert.match(styles, /\.engine-workspace-details \.engine-properties-panel\{[\s\S]*position:static!important/, "details panel must live inside the workspace grid");
assert.match(styles, /\.engine-workspace-details \.engine-properties-panel\{[\s\S]*width:100%!important/, "details panel fills the responsive right rail");
assert.match(page, /<details id="engineStructureDisclosure"/, "model tree must be collapsible on narrow screens");
assert.match(styles, /@media\(max-width:760px\)[\s\S]*\.engine-workspace-main-grid\{[^}]*grid-template-areas:"graph" "structure" "details"/, "mobile layout stacks the graph and collapsible rails");

assert.match(page, /enginePropertiesBackdrop[^>]*tabindex="-1"/, "backdrop must not enter the dialog tab sequence");
assert.match(styles, /\.engine-page-head \.page-description\{[^}]*font-size:14px/, "Engine page descriptions must remain readable");
assert.match(styles, /\.engine-workspace \.engine-property-value>strong\{font-size:13px!important/, "workspace property values must meet the 13px minimum");



// Property inspector content must remain reachable in short viewports and gain usable width.
assert.match(styles, /\.engine-workspace-details \.engine-properties-panel\{[\s\S]*overflow:auto/, "the details rail must scroll instead of clipping lower controls");
assert.match(styles, /\.engine-properties-groups\{[^}]*overflow:visible/, "property groups must expand naturally inside the side rail");
assert.match(styles, /\.engine-workspace \.engine-property-value>strong\{font-size:13px!important/, "property values remain readable inside the right rail");


assert.match(page, /id="engineStartScreen"/, "IA Engine must open with a model-or-new-architecture start screen");
assert.match(page, /id="engineStartModelList"/, "start screen must list models from the connected inventory");
assert.match(page, /id="engineNewArchitectureForm"/, "start screen must expose the blank architecture draft flow");
assert.match(page, /id="engineGraphDraft"/, "blank architecture drafts must open an empty graph canvas");
assert.match(page, /id="engineWindowDock"/, "minimized panels must remain restorable from a window dock");
assert.match(page, /id="engineWindowBackdrop"/, "maximized windows must have a dismissible backdrop");
assert.match(page, /id="engineWorkspaceBottomTabs"/, "workspace must expose bottom panel navigation");
for (const panel of ["resources","console","profiler"]) assert.ok(page.includes('data-engine-workspace-tab="' + panel + '"'), "missing bottom panel: " + panel);
assert.match(page, /data-engine-open-tab="studio"/, "Datasets must open the existing Studio tab");
assert.match(runtime, /const ENGINE_WORKSPACE_STEPS=\[/, "workspace stages must have one source list");
assert.equal((runtime.match(/ENGINE_WORKSPACE_STEPS/g)||[]).length,2, "stage list must be declared once and consumed by its renderer");
assert.match(runtime, /function configureWorkspacePanels/, "responsive details must collapse on narrow screens");
assert.match(runtime, /function openEngineWorkspace/, "model and draft selection must enter the Workbench");
assert.match(runtime, /function returnToEngineStart/, "users must be able to return to model selection");
assert.match(runtime, /ialocal\.engine\.architecture-drafts\.v1/, "blank architecture drafts must have a local persistence namespace");
assert.match(runtime, /nodes:\[\],\s*edges:\[\]/, "new architecture drafts must start with an empty graph");
assert.match(runtime, /não foi carregado nem alterou o runtime ativo/i, "choosing an existing model must not falsely imply runtime activation");
assert.match(runtime, /não executável/i, "local architecture drafts must be clearly distinguished from executable models");
assert.match(styles, /\.engine-workspace-main-grid\{[^}]*grid-template-columns:minmax\(190px,220px\) minmax\(0,1fr\) minmax\(330px,360px\)/, "workspace preserves the required desktop column proportions");
assert.match(styles, /@media\(min-width:1081px\)\{\s*\.engine-workspace \.engine-workspace-main-grid:not\(\.is-tree-collapsed\)\{grid-template-columns:minmax\(252px,292\.5px\) minmax\(0,1fr\) minmax\(248px,286px\)\}/, "model structure rail is 50% wider on desktop while graph and details keep their configured columns");
assert.match(styles, /\.engine-workspace-main-grid\{[^}]*grid-template-columns:minmax\(190px,220px\) minmax\(0,1fr\) minmax\(330px,360px\)/);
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
assert.match(page, /engine\.css\?v=0\.8\.12-toolbar-layout/);
assert.match(page, /engine\.js\?v=0\.5\.9-half-size-draggable\.9/);
assert.match(styles, /\.engine-workspace-toolbar\{[\s\S]*padding:7px 9px/, "the workbench toolbar uses a reduced visual footprint");
assert.match(styles, /white-space:nowrap;overflow:hidden;text-overflow:ellipsis/, "long toolbar identity and status details must truncate within the compact toolbar");

assert.ok(page.includes("../assets/app.js?v=modular-1.0.0"), "IA Engine must load the versioned shared entry point");

assert.match(page, /id="engineWorkspaceSteps"/);
assert.match(page, /id="engineWorkspaceAgentStatus"/);
assert.match(page, /id="engineWorkspaceRefresh"/);
assert.match(page, /id="engineWorkspaceModeToggle"/);
assert.match(page, /id="engineGraphGenericNotice"/);
assert.match(runtime, /function selectEngineNode\(key\)/);
assert.match(runtime, /function renderWorkspaceResources\(/);
assert.match(runtime, /ialocal\.engine\.workspace-mode\.v1/);
assert.match(runtime, /Modo somente leitura/);
assert.doesNotMatch(runtime, /Em breve/, "workspace must not repeat unavailable-state labels");
assert.match(runtime, /function returnToEngineStart/);
assert.match(styles, /\.engine-workspace-details \.engine-property-row\{[^}]*grid-template-columns:minmax\(0,1fr\)/, "property rows stack labels above values");
assert.match(page, /id="engineGraphSvg"/, "workspace must render a navigable SVG architecture graph");
assert.match(page, /id="engineGraphZoomIn"/, "graph must provide zoom controls");
assert.match(page, /id="engineInspectorVRAMSparkline"/, "resource cards must expose telemetry history sparklines");
assert.match(runtime, /function renderEngineArchitectureGraph\(/, "graph must be derived from the selected model architecture profile");
assert.match(runtime, /function inspectSelectedModelArchitecture\(/, "selected Ollama model must be enriched through read-only metadata");
assert.match(runtime, /\/v1\/chat\/models\/inspect\?model=/, "selected model inspection must query only its local Ollama metadata");
assert.match(runtime, /function recordResourceHistory\(/, "resource history must use periodic telemetry samples");
assert.match(runtime, /feed_forward_length/, "architecture inspector must expose FFN dimensions");

assert.match(runtime, /PREFILL \+ BLOCOS TRANSFORMER/, "prefill must be represented as the first pass through Transformer blocks");
assert.match(runtime, /Prefill \+ Blocos Transformer/, "the prefill operation is part of the Transformer execution profile");
assert.match(runtime, /Prefill \+ Transformer/, "graph represents prefill and Transformer layers as one compact node");
assert.doesNotMatch(runtime, /node\("prefill"/, "prefill must not appear as a sequential node before Transformer blocks");
assert.doesNotMatch(runtime, /item\("prefill"/, "model tree must not present prefill as a separate stage before Transformer");
assert.ok(runtime.includes("const loopX=Math.min(bounds.width-8"), "KV reuse loop follows live node coordinates within the canvas");
assert.ok(runtime.includes("data-edge-from="), "graph links expose their source and target nodes for drag geometry checks");
assert.doesNotMatch(runtime, /contagem de blocos não reportada|Dimensões não reportadas|Dimensão FFN não reportada|Índice não reportado/, "missing architecture dimensions must not be repeated inside graph nodes");
assert.match(runtime, /architectureInspection/, "the UI must distinguish a selected-model metadata inspection from missing model dimensions");
assert.match(styles, /\.engine-workspace \.engine-svg-node-title\{fill:#f0f5fa;font-size:14px/, "SVG node titles use compact graph typography");
assert.match(styles, /\.engine-workspace \.engine-svg-node-detail\{fill:#c2cfdb;font-size:10.5px/, "SVG details use one compact data line");
assert.match(runtime, /const nodeWidth=\(title,detail,badge\)=>[\s\S]*?Math\.min\(240/, "SVG nodes use content-aware widths capped at 240px");
assert.match(runtime, /const badge=profileBacked\?"P":"C"/, "compact provenance marker moves into the node title row");
assert.match(runtime, /const accessible=\[spec\.title,spec\.detail,spec\.meta,provenance\]/, "full provenance remains available to assistive technology");
assert.match(runtime, /data-node-meta=/, "secondary labels remain available to assistive technology and node inspection");
assert.match(runtime, /const node=document\.querySelector\('#engineGraphNodes \[data-engine-node=/, "inspector reads metadata from the selected SVG graph node before tree items");
assert.match(runtime, /label:"Rótulo complementar",value:node\.getAttribute\("data-node-meta"\)/, "secondary graph labels are shown in the Details inspector");
assert.doesNotMatch(styles, /engine-svg-node-(?:title|detail|meta)\{font-size:(?:23|18|15)px/, "legacy oversized SVG type overrides must be absent");
assert.match(runtime, /state\.graphDetailsExpanded\?645:500/, "compact canvas height adapts to collapsed and expanded operations");
assert.match(styles, /aspect-ratio:auto/, "mobile SVG follows its dynamic viewBox ratio");
assert.match(page, /engine\.js\?v=0\.5\.9-half-size-draggable\.9/);
assert.match(styles, /\.engine-workspace-toolbar\{[\s\S]*padding:7px 9px/, "the workbench toolbar uses a reduced visual footprint");
assert.match(styles, /\.engine-workspace \.engine-kicker\{font-size:13px/);
assert.match(styles, /\.engine-workspace-details \.engine-properties-panel\{/);
assert.match(page, /id="engineGraphDetailsToggle"/, "Transformer internals need an expand/collapse control");
assert.match(page, /id="engineStructureToggle"/, "model structure rail needs a quick collapse control");
assert.match(page, /id="engineWorkspaceFreshness"/, "workspace exposes last inventory refresh time");
assert.match(runtime, /graphDetailsExpanded:false/, "internal graph nodes start collapsed");
assert.match(runtime, /Fluxo conceitual · Prefill integrado ao Transformer · sem trace por camada\/tensor\./, "graph labels the macro flow as conceptual and unmeasured");
assert.doesNotMatch(page, /enginePropertiesTitle|engineSelectedNodeDescription/, "inspector must not duplicate the selected node title or description");
assert.match(page, /engineOpenChat[^>]*href="chat\.html"/, "Chat action stays beside model identity");
assert.match(page, /data-engine-workspace-tab="datasets"/, "Datasets is a native workspace dock tab");
assert.match(page, /id="engineWorkspaceDatasets"/, "Datasets dock panel is present");
assert.match(page, /id="engineWorkspaceDatasetsSummary"/, "Datasets dock uses the Agent inventory summary");
assert.match(page, /id="engineWorkspaceInspectionStatus"/, "toolbar exposes Ollama architecture inspection state");
assert.match(page, /id="engineWorkspaceLastUpdated"/, "toolbar exposes Agent and /api/show timestamps");
assert.match(runtime, /function renderWorkspaceDatasets/);
assert.match(runtime, /function renderWorkspaceInspectionStatus/);
assert.match(runtime, /architectureInspectionAt:null/);
assert.match(runtime, /\/api\/show indisponível/);
assert.match(runtime, /Perfil parcial · \/api\/show/);
assert.match(runtime, /\["resources","console","profiler","datasets"\]/, "Datasets is wired into dock panel switching");
assert.match(styles, /\.engine-workspace-bottom-tabs\{flex-wrap:nowrap;overflow-x:auto/, "dock tabs scroll instead of clipping on narrow screens");

assert.match(agent, /def inspect_ollama_chat_model\(model_name: str\)/, "selected-model inspection has a dedicated backend contract");
assert.ok(agent.includes("chat_model_routes.handle_get("), "AgentHandler dispatches Chat model GET requests to the route controller");
assert.ok(chatModelRoutes.includes('route == "/v1/chat/models/inspect"'), "the selected-model inspection route is registered independently");
assert.ok(chatModelRoutes.includes('route == "/v1/chat/models"'), "the Chat model listing route is registered in its controller");

assert.match(agent, /"measured": False/, "architecture metadata must not be represented as runtime measurement");
assert.match(runtime, /ARCHITECTURE_INSPECTION_TTL_MS=300000/, "architecture inspection uses a five-minute cache");
assert.match(runtime, /\/v1\/chat\/models\/inspect\?model=/, "the workbench fetches only the selected model profile");
assert.doesNotMatch(runtime, /\/v1\/chat\/models\?inspect=/, "selected inspection must not rebuild the model inventory");
assert.match(runtime, /architectureInspectionCache:new Map\(\)/, "inspection cache is explicit and invalidatable");
assert.match(runtime, /function hasInspectableArchitectureProfile\(/, "internal operations are gated by a validated architecture profile");
assert.match(runtime, /verified:"Verificado · Agent\/runtime"/, "verified metadata has an explicit provenance state");
assert.match(runtime, /profile:"Perfil arquitetural"/, "architecture profile has its own provenance state");
assert.match(runtime, /unavailable:"Indisponível"/, "missing runtime fields have an explicit unavailable state");
assert.match(runtime, /disconnected:"Desconectado"/, "Agent disconnects are distinguished from missing metadata");
assert.match(page, /id="engineStructureSearch"/, "the structure tree is searchable");
assert.match(runtime, /treeGroupOpen:\{entry:true,blocks:true,output:true\}/, "tree group expansion state is preserved");
assert.match(page, /id="engineGraphProvenance"/, "the graph carries a persistent provenance badge");
assert.match(page, /id="enginePropertiesSource"/, "the inspector identifies the selected field source");
assert.match(page, /id="engineGraphZoomFit"/, "the graph supports fit-to-screen");
assert.match(page, /data-engine-dock-size="minimized"/, "the bottom dock has a minimized snap");
assert.match(page, /data-engine-dock-size="compact"/, "the bottom dock has a compact snap");
assert.match(page, /data-engine-dock-size="expanded"/, "the bottom dock has an expanded snap");
assert.match(runtime, /function fitEngineGraphToViewport\(/, "fit-to-screen centers the graph");
assert.match(runtime, /inspectorZoomGuard.addEventListener\("wheel"/, "properties rail blocks accidental browser zoom");
assert.match(runtime, /Loop conceitual de KV cache no decode; sem medição por camada neste modo\./, "KV reuse remains explicitly conceptual");
assert.match(runtime, /function setWorkspaceBottomDockSize\(/, "dock snap controls update the actual panel layout");
const resourceRefresh = runtime.slice(runtime.indexOf("async function refreshResources"), runtime.indexOf("function activateTab"));
assert.doesNotMatch(resourceRefresh, /\/v1\/chat\/models/, "five-second resource polling never reloads the complete model inventory");
assert.match(runtime, /if\(!state\.workspace\)paths\.splice\(3,0,\["models","\/v1\/chat\/models"\]\)/, "workspace refresh skips the full model inventory and invalidates only the selected model profile");
assert.match(runtime, /Dados locais atualizados/, "workspace freshness does not claim a fresh full inventory");
assert.match(runtime, /if\(\(key==="attention"\|\|key==="mlp"\).*state\.graphDetailsExpanded=true/s, "tree selection reveals a selected internal graph operation");

assert.match(runtime, /source=profileBacked\?"profile":"conceptual"/, "graph nodes identify profile-backed versus conceptual provenance");
assert.match(runtime, /data-measured="false"/, "no graph node is represented as an observed runtime measurement");
assert.match(runtime, /PERFIL · NÃO MEDIDO/, "profile-backed graph nodes are explicitly marked as not measured");
assert.match(runtime, /FLUXO · CONCEITUAL/, "conceptual graph nodes are explicitly marked as conceptual");
assert.match(page, /id="engineWorkspaceModelPicker"[^>]*for="enginePropertiesModelSelect"/, "the inspected model selector lives in the workspace topbar");
assert.match(runtime, /if\(picker\)picker\.hidden=!\(state\.workspace&&state\.workspace\.kind==="model"\)/, "the topbar model selector is only shown for model workspaces");
assert.match(runtime, /openEngineWorkspace\(\{kind:"model",name:selected\.name\}\)/, "changing the selector uses the full workspace transition");


const inspectionFlow = runtime.slice(runtime.indexOf("async function inspectSelectedModelArchitecture"), runtime.indexOf("function renderEngineStructureTree"));
const inspectionStatus = runtime.slice(runtime.indexOf("function renderWorkspaceInspectionStatus"), runtime.indexOf("function renderAll"));
const startInventory = runtime.slice(runtime.indexOf("function renderEngineStartScreen"), runtime.indexOf("function setEngineWorkspaceVisible"));
assert.match(startInventory, /if\(!state\.models\)/, "empty or unavailable model inventory has an explicit empty state");
assert.match(startInventory, /if\(!sections\.length\)/, "a connected Agent with an empty model list has a distinct empty state");
assert.match(startInventory, /Nenhum modelo ou pacote foi encontrado no inventário local\./, "the empty inventory explains that no models were reported");
assert.match(runtime, /select\.disabled=models\.length===0/, "the topbar model selector is disabled when the inventory is empty");
assert.match(inspectionStatus, /if\(!state\.health\).*status="disconnected"/s, "offline Agent is explicitly represented as disconnected");
assert.match(inspectionStatus, /else if\(!model\).*status="unavailable"/s, "a workspace without a selected model is explicitly unavailable");
assert.match(inspectionStatus, /architecture_profile indisponível/, "models without an architecture profile stay unavailable instead of receiving inferred layers");
assert.match(runtime, /if\(!profile\|\|typeof profile!=="object"\|\|Array\.isArray\(profile\)\)return null/, "missing and malformed architecture profiles are rejected");
assert.match(inspectionFlow, /requestId!==state\.architectureRequestId/, "late inspection responses are rejected after a model switch");
assert.match(inspectionFlow, /state\.workspace\.name!==name/, "inspection results are bound to the workspace model that requested them");
assert.match(runtime, /architectureInspectionCache\.clear\(\);state\.architectureRequestId\+=1/, "model changes invalidate cached profiles and pending requests");

assert.match(runtime, /const internalKeys=expanded\?\["transformer","attention","mlp"\]:\["transformer"\]/, "Transformer cluster follows its internal graph nodes when dragged");
assert.match(runtime, /output:\{x:centerX,y:expanded\?556:430\}/, "macro and expanded graph layouts retain their bounded default output position");
assert.match(styles, /\.engine-workspace \.engine-graph-viewport\{min-height:588px;max-height:none\}/, "desktop visualization viewport grows by 40% without changing graph coordinates");
assert.match(styles, /\.engine-workspace \.engine-graph-viewport\{min-height:549px;max-height:none\}/, "intermediate visualization viewport grows by 40% without changing graph coordinates");
assert.match(runtime, /return compact\?\{width:560,height:height,layout:"compact"\}/, "mobile graph keeps its original logical canvas height");
assert.doesNotMatch(runtime, /Math\.round\(height\*1\.4\)/, "logical graph canvas must not be inflated to fake a larger viewing area");
assert.match(styles, /\.engine-workspace-graph\{align-self:start;min-height:0/, "graph board remains independent of the inspector height");
assert.match(styles, /@media\(min-width:761px\)\{\s*\.engine-workspace \.engine-workspace-graph\{width:70%;box-sizing:border-box;justify-self:center\}/, "the outer graph panel is 30% narrower on desktop and tablet");

console.log("IA Engine page contracts: PASS");

assert.match(styles, /engine-workspace \.engine-graph-controls\{display:grid;grid-template-columns:minmax\(0,1fr\);gap:6px\}/, "mobile graph controls use a compact vertical stack");
assert.match(styles, /engine-workspace \.engine-workspace-state\{display:none\}/, "mobile graph header removes duplicate state metadata");

assert.ok(runtime.includes("const originalWidth=Math.max(144,Math.min(240"), "SVG node widths remain content-adaptive");
assert.ok(runtime.includes("const NODE_WIDTH_SCALE=.5"), "SVG node cards retain their original width");
assert.ok(runtime.includes("width/2-7"), "node provenance marker maintains safe inset inside original-size cards");
assert.ok(runtime.includes("return Math.round(originalWidth*NODE_WIDTH_SCALE);"), "all graph nodes use the reduced width scale");
assert.ok(runtime.includes("const NODE_HEIGHT=25"), "SVG node cards are exactly half their former 50px height");
assert.ok(runtime.includes("function engineGraphNodePositionStorageKey"), "node positions persist separately by model and layout");
assert.ok(runtime.includes("data-node-x="), "draggable nodes expose their graph coordinates");
assert.ok(runtime.includes('const badge=profileBacked?"P":"C"'), "compact provenance marker keeps full provenance in the accessible label");
assert.ok(runtime.includes("fitText(spec.title,8.5"), "node titles are fitted to the narrower card width");
assert.ok(styles.includes(".engine-workspace .engine-svg-node-title{font-size:8.5px"), "narrower nodes retain compact title typography");
assert.ok(styles.includes(".engine-workspace .engine-svg-node-detail{display:none"), "secondary text remains in node metadata outside the compact card");

// Neutral workbench: inspect the effective start-screen declarations, not legacy rules.
for (const selector of [".engine-start-heading", ".engine-start-card", ".engine-start-resource-metric", ".engine-start-model"]) {
  const rules = styles.split(selector + "{").slice(1).map(part => part.split("}")[0]);
  assert.ok(rules.some(rule => /background:var\(--ui-surface(?:-raised)?\)/.test(rule)), selector + " must consume canonical surface tokens");
}

// Structure icons use the existing offline SVG catalog, not square placeholders.
const treeIcons = JSON.parse(runtime.match(/const treeIcons=(\{[^\n]+\});/)[1]);
assert.deepEqual(treeIcons, {"input":"arrow-right","tokenizer":"type","embedding":"layout-dashboard","transformer":"cpu","attention":"brain-circuit","mlp":"workflow","lm_head":"brain","decode":"activity","output":"send"});
for (const icon of [...Object.values(treeIcons), "file"]) {
  assert.ok(app.includes('  "' + icon + '":') || app.includes('  ' + icon + ':'), "missing local icon: " + icon);
}
assert.ok(runtime.includes("window.IAlocalLucideSvg(treeIcons[key]"));
assert.ok(runtime.includes("treeIcon(key)"));
assert.match(styles, /\.engine-tree-icon\{[^}]*width:16px/);
assert.doesNotMatch(styles, /\.engine-tree-marker\{[^}]*border:1px/);

// Compact HUD keeps diagnostic status IDs available in an accessible disclosure.
const hud = page.match(/<details class="engine-hud-status">([\s\S]*?)<\/details>/);
assert.ok(hud, "HUD diagnostics must be available on demand");
for (const id of ["engineWorkspaceFreshness","engineWorkspaceInspectionStatus","engineWorkspaceLastUpdated"]) assert.ok(hud[1].includes('id="'+id+'"'));
assert.ok(hud[1].includes("<summary>Dados e origem</summary>"));
assert.match(styles, /\.engine-hud-status-content\{/);

assert.match(styles, /\.engine-workspace \.engine-workspace-step\{display:inline-flex;flex:0 0 auto;align-items:center;white-space:nowrap/);
assert.match(styles, /\.engine-workspace \.engine-workspace-step span\{overflow-wrap:normal;white-space:nowrap/);
assert.match(styles, /\.engine-workspace \.engine-workspace-toolbar\{display:flex;flex-wrap:wrap/);
assert.doesNotMatch(styles, /max-width:150px;gap:5px;overflow:hidden/);
