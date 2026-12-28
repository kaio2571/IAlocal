"use strict";

const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "chat.html"), "utf8");
const agentsHtml = fs.readFileSync(path.join(root, "pages", "agents.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const designTokens = fs.readFileSync(path.join(root, "assets", "design-tokens.css"), "utf8");
const avatarCss = fs.readFileSync(path.join(root, "assets", "avatar", "avatar-conversation.css"), "utf8");
const favicon = fs.readFileSync(path.join(root, "favicon.svg"), "utf8");
const resourceMonitorCss = css.slice(css.indexOf("/* Shared Chat + Agents floating resource monitor. */"));
const resourceMonitorStart = app.indexOf("function setupFloatingResourceMonitor()");
const resourceMonitorEnd = app.indexOf("async function initialize()", resourceMonitorStart);
const resourceMonitorSource = app.slice(resourceMonitorStart, resourceMonitorEnd);

assert.ok(app.includes("function setupFloatingResourceMonitor()"), "Chat and Agents must share one monitor initializer");
assert.ok(resourceMonitorSource.includes("function scheduleDockPositionSync()") &&
  resourceMonitorSource.includes('document.addEventListener("transitionend",scheduleDockPositionSync,true)') &&
  resourceMonitorSource.includes("scheduleDockPositionSync();"),
  "the shared resource dock must remeasure after layout transitions and initial paint");
assert.ok(app.includes("http://127.0.0.1:47653/v1/telemetry/resources"), "the floating monitor must use the Agent resource telemetry endpoint");
assert.ok(app.includes('if(page==="chat"||page==="agents")setupFloatingResourceMonitor();'), "the monitor must initialize on Chat and Agents");
assert.equal((app.match(/function setupFloatingResourceMonitor\(\)/g)||[]).length,1,"the shared monitor initializer must exist exactly once");
assert.equal((app.match(/if\(page==="chat"\|\|page==="agents"\)setupFloatingResourceMonitor\(\);/g)||[]).length,1,"the shared monitor must have exactly one page initialization call");
assert.ok(resourceMonitorSource.includes('if(document.getElementById("ialocalResourceMonitor")||!["chat","agents"].includes(page))return;'),"the monitor initializer must be idempotent and page-scoped");
assert.ok(css.includes(".resource-monitor-dock.is-expanded"), "the shared monitor must use the Store-style expandable dock");
assert.ok(app.includes('window.requestAnimationFrame(()=>root.classList.add("is-visible"));'), "the shared monitor must fade in after mounting");
assert.ok(resourceMonitorCss.includes(".resource-monitor-dock.is-visible{opacity:1}"), "the mounted dock must transition to visible");
assert.ok(resourceMonitorCss.includes("transition:opacity .22s ease,transform .22s ease,visibility 0s linear .22s"), "collapsed content must fade out");
assert.ok(resourceMonitorCss.includes("transition:opacity .22s ease,transform .22s ease,visibility 0s"), "expanded content must fade in");
assert.doesNotMatch(resourceMonitorCss, /backdrop-filter|linear-gradient|radial-gradient/i, "resource monitors must not use glass blur or gradients");
assert.doesNotMatch(resourceMonitorCss, /box-shadow/i, "resource monitors must not use glow shadows");
assert.doesNotMatch(resourceMonitorSource, /PROCESSADOR|PROCESSAMENTO GRÁFICO|MEMÓRIA DO SISTEMA|SENSOR TÉRMICO|data-resource-meta|data-resource-bar/, "resource cards must omit technical category labels, descriptions and bars");
assert.ok(resourceMonitorSource.includes('<strong>CPU</strong>') && resourceMonitorSource.includes('<strong>GPU</strong>') && resourceMonitorSource.includes('<strong>RAM</strong>') && resourceMonitorSource.includes('<strong>TEMP. GPU</strong>'), "each resource card must show only its short name");
const resourceTokens = [
  "--ui-resource-cpu: #72aaff;",
  "--ui-resource-gpu: #b699ff;",
  "--ui-resource-memory: #62d5a2;",
  "--ui-resource-temperature: #ffad66;"
];
assert.ok(resourceTokens.every(token => designTokens.includes(token)),
  "CPU, GPU, RAM and GPU temperature must retain four distinct semantic accent colors");
assert.ok(css.includes("--resource-cpu: var(--ui-resource-cpu);") &&
  css.includes("--resource-gpu: var(--ui-resource-gpu);") &&
  css.includes("--resource-memory: var(--ui-resource-memory);") &&
  css.includes("--resource-temperature: var(--ui-resource-temperature);"),
  "the shared monitor must map each telemetry channel to its canonical resource token");
assert.ok(resourceMonitorSource.includes('data-resource-tone="cpu"') && resourceMonitorSource.includes('data-resource-tone="gpu"') && resourceMonitorSource.includes('data-resource-tone="memory"') && resourceMonitorSource.includes('data-resource-tone="temperature"'), "the compact monitor strip must use the same four resource accents");
const metricParserStart=resourceMonitorSource.indexOf("const readFiniteMetric=value=>");
const metricParserEnd=resourceMonitorSource.indexOf("function renderPercent",metricParserStart);
assert.ok(metricParserStart>=0&&metricParserEnd>metricParserStart,"the shared monitor must expose one pure telemetry validation block");
const metricValidators=vm.runInNewContext(
  resourceMonitorSource.slice(metricParserStart,metricParserEnd)+";({readFiniteMetric,formatPercent,formatTemperature})"
);
assert.ok(Number.isNaN(metricValidators.readFiniteMetric(null)));
assert.ok(Number.isNaN(metricValidators.readFiniteMetric(undefined)));
assert.ok(Number.isNaN(metricValidators.readFiniteMetric("")));
assert.ok(Number.isNaN(metricValidators.readFiniteMetric(false)));
assert.equal(metricValidators.readFiniteMetric("38"),38);
assert.equal(metricValidators.readFiniteMetric(0),0);
assert.equal(metricValidators.formatPercent(""),"—");
assert.equal(metricValidators.formatPercent(101),"—");
assert.equal(metricValidators.formatPercent(0),"0%");
assert.equal(metricValidators.formatTemperature(""),"—");
assert.equal(metricValidators.formatTemperature(151),"—");
assert.equal(metricValidators.formatTemperature(0),"0°C");
assert.ok(resourceMonitorSource.includes("const readFiniteMetric=value=>"), "all resource telemetry must use a single strict numeric parser");
assert.ok(resourceMonitorSource.includes('if(value===null||value===undefined||value===""||(typeof value!=="number"&&typeof value!=="string"))return NaN;'), "empty, missing and non-numeric telemetry values must not be converted to zero");
assert.ok(resourceMonitorSource.includes("const number=readFiniteMetric(value);"), "formatted values and availability states must share the same parsed numeric value");
assert.ok(resourceMonitorSource.includes("const hasRpm=Number.isFinite(rpm)&&rpm>=0;") && resourceMonitorSource.includes("const hasCeiling=Number.isFinite(maxRpm)&&maxRpm>0;"), "the fan gauge must distinguish absent RPM data from a real 0 RPM reading");
assert.ok(resourceMonitorSource.includes("Number.isFinite(temperatureValue)&&temperatureValue>=0&&temperatureValue<=150"), "GPU temperature availability must match the displayed safe range");
assert.ok(resourceMonitorSource.includes("function renderFanSnapshot(fan)"), "the shared monitor must render live GPU fan RPM telemetry");
assert.ok(resourceMonitorSource.includes("gpuCard.title=detailText")
  && resourceMonitorSource.includes('gpuCard.setAttribute("aria-label","GPU · "+detailText);'),
  "the GPU card must expose detailed telemetry through its tooltip and accessible label without adding visual children");
assert.ok(resourceMonitorSource.includes("gpu&&gpu.vram_available_bytes")
  && resourceMonitorSource.includes("gpu&&gpu.gtt_used_bytes")
  && resourceMonitorSource.includes("gpu&&gpu.gpu_clock_mhz")
  && resourceMonitorSource.includes("gpu&&gpu.memory_clock_mhz")
  && resourceMonitorSource.includes("gpu&&gpu.power_w"),
  "the GPU monitor must display shared snapshot values without inventing unavailable readings");
assert.doesNotMatch(resourceMonitorSource, /resource-monitor-gpu-meta|data-resource-gpu-meta/,
  "detailed GPU telemetry must not add a visual child to the compact resource card");
assert.ok(resourceMonitorSource.includes('data-resource-fan-compact'), "the collapsed dock must retain a compact fan gauge above the resource strip");
assert.ok(resourceMonitorSource.includes("compactFanGauge=expandedFanGauge.cloneNode(true)"), "the collapsed gauge must reuse the expanded fan gauge markup");
assert.ok(resourceMonitorSource.includes("fanRpmNodes.forEach") && resourceMonitorSource.includes("fanRings.forEach"), "both fan gauges must receive the same live RPM, percentage and ring progress");
assert.ok(resourceMonitorCss.includes(".resource-monitor-fan-compact{") && resourceMonitorCss.includes("inset-block-end:calc(100% + 12px)"), "the compact fan gauge must be anchored above the collapsed dock");
assert.ok(resourceMonitorCss.includes("width:26px;height:26px") && resourceMonitorCss.includes("font-size:.78rem;line-height:1.1;font-weight:800"), "the compact fan icon and RPM value must use enlarged typography");
assert.ok(resourceMonitorCss.includes("font-size:.60rem;line-height:1.1;font-weight:650"), "the compact fan ceiling percentage must use enlarged typography");
assert.ok(resourceMonitorCss.includes(".resource-monitor-dock.is-expanded .resource-monitor-fan-compact"), "the compact gauge must hide when the full monitor is expanded");

assert.ok(resourceMonitorSource.includes('(rpm/maxRpm)*100'), "the fan ring must be normalized against the selected RPM ceiling");
assert.ok(resourceMonitorSource.includes('data-resource-fan-rpm') && resourceMonitorSource.includes('data-resource-fan-percent'), "the fan gauge must show the icon's RPM and ceiling percentage");
assert.ok(resourceMonitorCss.includes(".resource-monitor-fan-gauge{") && resourceMonitorCss.includes("width:50%;min-width:0;"), "the fan gauge must occupy exactly half of the available popup width");

assert.ok(css.includes('.resource-monitor-dock[data-placement="side"]'), "Chat and Agents must support the bottom-right resource-monitor placement");
assert.match(resourceMonitorCss, /\.resource-monitor-dock\[data-placement="side"\]\{[\s\S]*?width:min\(400px,calc\(100vw - 36px\)\)/,
  "Chat and Agents must share the 400px collapsed side-dock width");
assert.match(resourceMonitorCss, /\.resource-monitor-dock\[data-placement="side"\]\.is-expanded\{[\s\S]*?width:min\(440px,calc\(100vw - 36px\)\)/,
  "Chat and Agents must share the 440px expanded side-dock width");
assert.doesNotMatch(resourceMonitorCss, /\.resource-monitor-dock\[data-agents-(?:mode|progress)="true"\]\[data-placement="side"\][^{]*\{[^}]*\bwidth\s*:/s,
  "Agent mode must not override the shared Chat monitor width");
assert.ok(css.includes('.resource-monitor-dock[data-placement="center"]{'), "the dock must reset side styles when a viewport becomes narrow");
assert.ok(resourceMonitorCss.includes('.resource-monitor-dock[data-placement="side"][data-agents-progress="true"]{'),
  "only an active Agent progress session may adapt the resource dock to its own column width");
assert.ok(resourceMonitorCss.includes('inset-inline-end:var(--agents-resource-monitor-end-inset,24px);'),"the active Agent side dock must stay within the progress column");
assert.ok(resourceMonitorCss.includes("width:34px;height:34px;flex:0 0 34px;"),"the consolidated resource-card icon base style must retain its final dimensions");
assert.ok(!resourceMonitorCss.includes(".resource-monitor-card{min-width:0;padding:13px 14px 12px"),"the obsolete duplicate resource-card shell rule must be removed");
assert.ok(!resourceMonitorCss.includes(".resource-monitor-card-heading{display:flex;align-items:center;gap:9px;min-width:0}"),"the obsolete duplicate resource-card heading rule must be removed");
assert.ok(!resourceMonitorCss.includes(".resource-monitor-card-heading strong{color:#e7e7e7;font-size:.75rem"),"the obsolete duplicate resource-card title rule must be removed");
assert.equal((resourceMonitorCss.match(/\.resource-monitor-dock\{\s*--resource-cpu/g)||[]).length,1,"resource accent variables must be declared only once");
assert.ok(resourceMonitorCss.includes('.resource-monitor-dock[data-agents-mode="true"] .resource-monitor-fan-compact{'), "Agent fan preview must stay hidden so it never floats over conversation content");
assert.ok(resourceMonitorCss.includes('.resource-monitor-dock[data-agents-progress="true"].is-expanded{'), "the floating resource monitor must use the lower lane while preserving the team rail");
assert.ok(resourceMonitorCss.includes('@media(max-width:1239px)') && resourceMonitorCss.includes('visibility:hidden;opacity:0;'), "the compact fan preview must leave the conversation area on narrower screens");
assert.ok(app.includes('const agentsDock=page==="agents"&&window.matchMedia("(min-width: 960px)").matches;'), "Agents must use the right-side dock from the medium-desktop breakpoint");
assert.ok(app.includes('const sidePlacement=(page==="chat"&&desktopDock)||agentsDock;'), "Chat keeps its original breakpoint while Agents adapts to zoomed desktops");
assert.ok(app.includes('root.dataset.agentsMode=String(page==="agents");'), "Agent dock sizing and fan behavior must be scoped to Agents");
assert.ok(app.includes('root.dataset.agentsProgress=String(hasTeamProgress);'), "the shared dock must respond to the Agent progress rail without changing placement");
assert.ok(app.includes("const sideDockSharesComposerLane=Boolean(") &&
  app.includes("let bottom=18;") &&
  app.includes("applyDockBottom();\n    const dockRect=root.getBoundingClientRect();") &&
  app.includes("const dockOverlapsComposer=Boolean(") &&
  app.includes("const expandedSideDockNeedsLane=Boolean(") &&
  app.includes('const shouldAvoid=page==="agents"') &&
  app.includes("?dockOverlapsComposer||expandedSideDockNeedsLane") &&
  app.includes(":composerInView&&!sidePlacement;") &&
  app.includes("if(shouldAvoid)bottom=Math.max(18,window.innerHeight-rect.top+composerClearance);"),
  "Agents dock must detect actual natural-anchor collisions and reserve the composer lane before expansion");
assert.ok(app.includes('hoverSuppressed=root.matches(":hover");'),
  "closing the resource monitor must suppress hover only while the pointer is still inside it");
assert.ok(resourceMonitorSource.includes("function pointInsideRect(rect,x,y)"),
  "the resource monitor must validate pointer position against the current dock geometry");
assert.ok(resourceMonitorSource.includes("hoverHandoffRect=unionRects(hoverOriginRect,currentRect);"),
  "a hover-triggered dock relocation must preserve the old and new pointer regions");
assert.ok(resourceMonitorSource.includes('document.addEventListener("pointermove",handleHoverHandoff,{passive:true});'),
  "the hover handoff must close only after the pointer leaves the relocation region");
assert.ok(resourceMonitorSource.includes("document.removeEventListener(\"pointermove\",handleHoverHandoff);"),
  "the hover handoff listener must be cleaned up when the page unloads");
assert.ok(app.includes("const availableHeight=Math.max(0,Math.floor(window.innerHeight-railRect.bottom-18-16));"), "the floating resource monitor must fit below the full 50vh team rail with a visible gap");
assert.ok(app.includes('const composerId=page==="agents"?"agentTeamRunForm":"chatForm";')
  && app.includes("function resolveComposer(){")
  && app.includes("const current=document.getElementById(composerId);"),
  "the floating resource monitor must resolve the current composer rather than retain a detached DOM node");
assert.ok(app.includes("if(resizeObserver&&observedComposer)resizeObserver.unobserve(observedComposer);")
  && app.includes("if(resizeObserver&&observedComposer)resizeObserver.observe(observedComposer);"),
  "composer replacement must transfer ResizeObserver ownership to the live form");
assert.ok(app.includes("childList:true,")
  && app.includes("subtree:true")
  && app.includes("const composerChanged=currentComposer!==previousComposer;"),
  "the Agents workspace observer must detect composer replacement and reposition the resource monitor");

assert.ok(app.includes("let pollTimer=null,requestController=null,resizeObserver=null,observedComposer=null;") &&
  app.includes("resizeObserver.observe(root);") && app.includes("resizeObserver.observe(progressRail);") &&
  app.includes("resolveComposer();") &&
  app.includes("if(resizeObserver)resizeObserver.disconnect();"),
  "the shared ResizeObserver must track the monitor, live composer and progress rail and disconnect on unload");
assert.ok(app.includes("if(root.classList.contains(\"is-expanded\"))measureExpandedHeight();\n      syncDockPosition();"), "ResizeObserver must measure the expanded panel before recalculating rail geometry");
assert.ok(app.includes('root.dataset.placement=sidePlacement?"side":"center";'), "side placement must track the page layout");
assert.ok(app.includes("const sideProgressRail=sidePlacement?progressRail:null;"),"the lower progress lane must only constrain a desktop side dock");
assert.ok(app.includes("const resourceWidth=Math.max(180,Math.floor(railRect.width-24));"),"the Agent dock width must fit inside the progress column with both horizontal gutters");
assert.ok(app.includes('document.body.style.setProperty("--agents-resource-monitor-end-inset",endInset+"px");'),"the active Agent dock must align to the progress column's right edge");
assert.ok(app.includes('document.body.style.removeProperty("--agents-resource-monitor-end-inset");'),"leaving the active side lane must clear its dynamic right inset");
assert.ok(app.includes("const composerClearance=12;"),"Agents and Chat must share the same composer clearance");
assert.ok(app.includes("const composerVisible=Boolean(rect&&rect.bottom>0&&rect.top<window.innerHeight);"),
  "Agents must detect a composer partially visible in a short viewport");
assert.ok(app.includes("const dockNearComposer=Boolean(")
  && app.includes("dockRect.left<rect.right+composerClearance")
  && app.includes("dockRect.bottom>rect.top-composerClearance"),
  "Agents must reserve the visual clearance zone when the side dock touches or nearly touches the composer");
assert.ok(app.includes("const dockOverlapsComposer=Boolean("), "resource monitor placement must measure actual dock/composer rectangle intersection");
assert.ok(app.includes('const shouldAvoid=page==="agents"'), "the additional geometry collision policy must be scoped to Agents");
assert.ok(app.includes('?dockOverlapsComposer||expandedSideDockNeedsLane'), "Agents must detect actual dock/composer intersection");
assert.ok(app.includes(':composerInView&&!sidePlacement;'), "Chat must retain its original centered-dock avoidance and bottom-side anchoring");
assert.doesNotMatch(app, /const shouldAvoid=composerInView&&/);
assert.ok(app.includes("if(resizeObserver)resizeObserver.disconnect();"),"the shared resize observer must be disconnected when the page unloads");
assert.ok(css.includes('.resource-monitor-dock.is-expanded .resource-monitor-close-mark{inset:0;width:100%;height:100%;'), "the expanded close glyph must stay inside its own toggle");
assert.ok(app.includes("const RESOURCE_MONITOR_REFRESH_INTERVAL_MS = 1250;"), "resource telemetry must use a 1.25-second refresh interval");
assert.ok(app.includes("window.setInterval(()=>void refresh(),RESOURCE_MONITOR_REFRESH_INTERVAL_MS)"), "resource telemetry polling must use the configured refresh interval");
for(const pageHtml of [html,agentsHtml]){
  assert.equal((pageHtml.match(/resourceMonitor=1\.0.9/g)||[]).length,2,"each page must cache-bust both the shared resource CSS and runtime with the same version");
}
assert.match(html, /data-lucide="mic"/, "the automatic speech control must show a microphone icon");
assert.match(html, /data-auto-speak-label>Voz desligada/);
assert.match(html, /class="chat-composer-primary-tools" role="group" aria-label="Modelo e anexos"/,
  "model selection and file attachment must be grouped as primary tools");
assert.match(html, /class="chat-composer-response-tools" role="group" aria-label="Opções da resposta"/,
  "response options and send action must be grouped separately");
assert.match(html, /id="chatThinkToggle"/);
assert.match(html, /id="chatAutoSpeakToggle"/);
assert.match(html, /id="chatSendButton"/);
assert.match(html, /id="chatThinkControl"/, "Think must own a compact anchored popover");
assert.match(html, /id="chatThinkPanel"[^>]*role="group"[^>]*hidden/, "the Think choices must be hidden until the trigger is opened");
for(const mode of ["off","normal","deep","extended"]){
  assert.match(html,new RegExp('data-think-mode="'+mode+'"'),"the Think panel must expose the "+mode+" mode");
}
assert.match(html, /aria-haspopup="true" aria-expanded="false" aria-controls="chatThinkPanel"/,
  "the Think trigger must expose its popover state to assistive technology");
assert.match(html, /id="chatThinkModeLabel"/, "the trigger must show the currently selected Think level");
assert.match(app, /function selectedThinkMode\(\)/, "the selected profile must reflect the persisted Think preference");
assert.match(app, /saveLocalPreference\("think_mode",mode\)/, "Normal, Deep and Extended must use the durable local Agent preference");
assert.match(app, /saveLocalPreference\("chat_think_enabled",false\)/, "the Off option must disable Think without discarding its remembered depth");
assert.match(app, /closeThinkPanel\(\{restoreFocus:true\}\)/, "Escape must close the popover and restore focus to its trigger");
assert.match(app, /thinkControl\.contains\(event\.target\)/, "clicking outside the Think control must close the popover");
assert.match(css, /\.chat-think-panel\[hidden\]\{display:none\}/, "the Think panel must respect the hidden state");
assert.match(css, /\.chat-think-panel\{position:absolute;right:0;bottom:calc\(100% \+ 9px\)/,
  "the Think panel must open above its trigger without displacing the composer");
assert.match(css, /@media\(max-width:1150px\)/, "the Think panel must remain covered by the responsive composer rules");
assert.match(css, /@media\(max-width:560px\)\{[\s\S]*?\.chat-think-current-mode,\.chat-think-chevron\{display:none\}/,
  "the Think trigger must stay compact on narrow mobile composers");
assert.ok(html.includes("thinkModeMenu=0.1.0"), "Chat must cache-bust the Think menu markup and behavior");
assert.ok(html.includes('accept=".txt,.md,.csv,.json,.docx,.xlsx'),
  "the file picker must advertise DOCX and XLSX support");
assert.ok(app.includes('const allowed=new Set([".txt",".md",".csv",".json",".docx",".xlsx"'),
  "client-side validation must accept the same Office formats as the Agent");
const codeDownloadStart = app.indexOf("function attachChatCodeDownloads(target){");
const codeDownloadEnd = app.indexOf("\n// Chat response renderer", codeDownloadStart);
const codeDownloadSource = app.slice(codeDownloadStart, codeDownloadEnd);
const wrapperInsert = codeDownloadSource.indexOf("parent.insertBefore(wrapper,pre)");
const previewMove = codeDownloadSource.indexOf("preview.append(previewLabel,pre)");
const wrapperAppend = codeDownloadSource.indexOf("wrapper.append(toolbar,preview)");
assert.ok(codeDownloadStart >= 0 && codeDownloadEnd > codeDownloadStart,
  "the chat code-download decorator must remain discoverable");
assert.ok(wrapperInsert >= 0 && wrapperInsert < previewMove && previewMove < wrapperAppend,
  "the wrapper must be inserted beside <pre> before <pre> moves under its preview; otherwise a DOM ancestor cycle occurs");
assert.match(codeDownloadSource, /\["html","htm"\]\.includes\(extension\)/,
  "HTML and HTM Markdown files must expose a preview action");
assert.match(codeDownloadSource, /previewText\.textContent="Visualizar"/,
  "the HTML code card must label its preview action clearly");
assert.match(codeDownloadSource, /new CustomEvent\("ialocal:select-artifact"/,
  "the preview action must reuse the existing isolated runtime artifact handoff");
assert.match(codeDownloadSource, /detail:\{file,files:responseFiles\}/,
  "HTML preview must receive sibling code files so local CSS and JavaScript can be resolved");
assert.match(app, /if\(runtimeDock\)runtimeDock\.hidden=false;/,
  "selecting a Markdown code artifact must reveal the runtime dock");
assert.match(app, /setRuntimeArtifact\(detail\.file,detail\.files\)/,
  "the runtime dock must load the selected Markdown artifact");
assert.match(css, /\.chat-generated-file-actions\{display:flex;align-items:center;gap:6px;flex:0 0 auto\}/,
  "Markdown preview and download controls must share the existing responsive file-action layout");
assert.match(css, /\.chat-generated-file-select\{/,
  "the Markdown preview action must reuse the established file-selection button styling");
assert.match(css, /\.chat-main-column\{min-width:0;container-type:inline-size;container-name:chat-main\}/,
  "the Chat column must expose its available width so the composer can adapt when preview is open");
assert.match(css, /@container chat-main \(max-width: 700px\)/,
  "the composer must stack its tool groups when the side-by-side preview narrows the Chat column");
assert.match(app, /function applyReducedTransparencyPreference\(\)/,
  "the optional transparency preference must be applied without an unsupported CSS media query");
assert.match(app, /matchMedia\("\(prefers-reduced-transparency: reduce\)"\)/);
assert.match(css, /:root\.prefers-reduced-transparency\{/);
assert.match(avatarCss, /:root\.prefers-reduced-transparency\{/);
assert.doesNotMatch(css, /@media\s*\(\s*prefers-reduced-transparency/i);
assert.doesNotMatch(avatarCss, /@media\s*\(\s*prefers-reduced-transparency/i);
assert.match(html, /rel="icon" type="image\/svg\+xml" href="\.\.\/favicon\.svg"/);
assert.match(favicon, /<svg[^>]+viewBox="0 0 64 64"/);
assert.match(html, /app\.css\?v=chat-image-reference-edit-0\.1\.0/);
assert.match(html, /chatRuntimePreview=0\.1\.1/, "Chat must cache-bust the responsive preview layout stylesheet");
assert.match(agentsHtml, /chatRuntimePreview=0\.1\.1/, "Agents must stay cache-coherent with the shared stylesheet");
assert.match(html, /chatCodeCards=0\.2\.1/, "Chat must refresh shared app.css after removing the legacy generated-file arrow");
assert.ok(html.indexOf("chat-file-cards.css?v=0.3.0") > html.indexOf("../assets/app.css?"), "Chat must load the redesigned attachment and file-card stylesheet after the base styles");
const fileCardsCss = fs.readFileSync(path.join(root, "assets", "chat-file-cards.css"), "utf8");
assert.ok(fileCardsCss.includes(".chat-code-artifact") && fileCardsCss.includes("border-radius:var(--ui-radius-lg)"), "Markdown file cards must use the shared large container radius");
assert.ok(fs.readFileSync(path.join(root, "assets", "design-tokens.css"), "utf8").includes("--ui-radius-lg: 12px;"), "the shared large radius must remain 12px");
assert.ok(fileCardsCss.includes('.chat-code-file-details::before') && fileCardsCss.includes('content:"ARQUIVO DE CÓDIGO"'), "Markdown file cards must identify the content as a source artifact");
assert.ok(fileCardsCss.includes(".chat-code-action-preview") && fileCardsCss.includes("background:var(--ui-border-subtle)"), "Preview must remain a neutral secondary action");
assert.ok(fileCardsCss.includes("align-self:flex-start"), "Desktop file actions must align with the metadata row");
assert.ok(fileCardsCss.includes(".chat-code-action-download") && fileCardsCss.includes("background:var(--ui-neutral-100)"), "Download must remain the high-contrast primary action");
assert.ok(fileCardsCss.includes("@container chat-main"), "File cards must adapt to the actual Chat column width");
assert.ok(fileCardsCss.includes("@media(prefers-reduced-motion:reduce)"), "Card transitions must respect reduced-motion preferences");
assert.match(agentsHtml, /chatCodeCards=0\.1\.1/, "Agents must refresh shared app.css after removing the legacy generated-file arrow");
assert.match(html, /avatar-conversation\.css\?v=0\.4\.1/);
assert.match(html, /chatHeaderActions=0\.2\.0/);
assert.match(html, /role="group" aria-label="Ações da conversa"/);
assert.match(html, /chat-header-action-avatar/);
assert.match(html, /chat-header-action-history/);
assert.match(html, /chat-header-action-new/);
assert.match(html, /chat-artifact-surgical-edit-0\.1\.0/);
assert.match(html, /chatBackendRouting=0\.1\.0/, "the browser must load the backend-aware chat bundle");
assert.match(html, /rustingStrataChat=0\.1\.6/, "the Chat page must load the current RustingStrata-aware bundle");
assert.match(agentsHtml, /rustingStrataChat=0\.1\.6/, "the shared application bundle must stay cache-coherent on Agents");
assert.match(html, /chatMarkdownPreview=0\.1\.2/, "the Chat page must load the Markdown preview behavior");
assert.match(agentsHtml, /chatMarkdownPreview=0\.1\.2/, "the shared app bundle preview behavior must remain cache-coherent on Agents");
assert.match(html, /developmentAgentPack=0\.3\.0/,
  "Chat must load the bundle with specialist runtime diagnostics");
assert.match(agentsHtml, /developmentAgentPack=0\.3\.0/,
  "Agents must load the same updated specialist pack bundle");
assert.match(html, /chatGeneratedLibrary=0\.1\.0/, "Chat must load unified generated-artifact persistence");
assert.ok(html.includes("chat-file-cards.css?v=0.3.0"), "Chat must load the refreshed attachment and Lucide file-card styles after cache invalidation");
assert.ok(html.includes("chatLucideFileActions=0.1.0") && agentsHtml.includes("chatLucideFileActions=0.1.0"), "Chat and Agents must refresh the app bundle containing the corrected file action icons");
assert.match(agentsHtml, /chatGeneratedLibrary=0\.1\.0/, "Agents must share the unified generated-artifact persistence bundle");
assert.match(app, /rustingstrata_unavailable:/, "the Chat must explain when the managed Strata endpoint is offline");
assert.match(app, /rustingstrata_model_not_ready:/, "the Chat must explain when Strata does not expose the managed model");
assert.ok(app.includes("Nenhum modelo local encontrado"), "empty model state must account for every local runtime");
assert.match(app, /item\?\.backend==="rustingstrata"\?"RustingStrata"/, "the model picker must label the RustingStrata executor");
assert.match(app, /rustingstrataSelected&&hasAttachments/, "the Chat must prevent unsupported attachments on RustingStrata");
assert.match(app, /rustingstrataSelected/, "the Chat must recognize RustingStrata as an independent local backend");
assert.match(app, /const structuredFileIntent=!imageRequested&&\(artifactEditIntent\|\|isChatFileCreationRequest\(effectiveContent,intentMessages\)\)/, "programming and file-creation intent must be detected separately from structured file assembly");
assert.match(app, /const fileRequested=structuredFileIntent&&!localModelSelected&&!rustingstrataSelected&&!agentPackSelected/, "only backends with structured artifact support may enter the file-assembly endpoint");
assert.match(app, /const codeBlockRequested=structuredFileIntent&&!fileRequested/, "llama.cpp and RustingStrata must receive code-generation requests through normal chat");
assert.doesNotMatch(app, /if\(\(localModelSelected\|\|rustingstrataSelected\)&&fileRequested\)/, "unsupported structured-file adapters must not reject ordinary programming requests");
assert.match(app, /selected\.backend!=="rustingstrata"/, "Ollama-only requirements must not block a ready RustingStrata model");
assert.match(app, /EXPERIMENTAL_MODELS_STATUS_URL/, "Chat must recognize an installed Strata package before its server is started");
assert.match(app, /availability_status:serverRunning\?"Verificando API":"Inicie na Loja"/, "an installed but stopped Strata model must remain visible but unavailable");
assert.match(app, /const canStartRustingStrata=item\.backend==="rustingstrata"&&item\.ready!==true&&\s*item\.server_running!==true&&item\.availability_status==="Inicie na Loja"/,
  "a verified stopped Strata package must be actionable directly from the Chat model picker");
assert.match(app, /if\(!item\.ready\)\{\s*if\(canStartRustingStrata\)void applyChatModelSelection\(item\.name\);\s*return;/,
  "clicking the stopped Strata row must invoke the managed activation flow");
assert.match(app, /started_runtimes/,
  "the Chat must report managed runtimes started during model selection");
assert.match(css, /\.chat-model-option\.is-startable \.chat-model-option-status/,
  "the start action must be visually distinguishable from unavailable models");
assert.match(app, /server_pid:serverRunning&&Number\.isInteger\(serverPid\)&&serverPid>1\?serverPid:null/, "Strata availability must be tied to the verified server process");
assert.match(app, /const CHAT_MODEL_READINESS_GRACE_MS = 24000/, "a transient status probe must not immediately disable a previously verified model");
assert.match(app, /lastRustingStrataReady/, "Chat must retain the last successful Strata readiness check");
assert.match(app, /lastRustingStrataReady\.serverPid===installedStrataCandidate\.server_pid/, "cached readiness must only survive for the same RustingStrata PID");
assert.match(app, /!strataStatus\.reachable/, "a failed status probe must be distinguished from a verified stopped or uninstalled runtime");
assert.match(app, /if\(strataIndex>=0\)nextModels\.splice\(strataIndex,1\)/, "a reachable status endpoint that cannot verify the managed runtime must invalidate stale readiness");
assert.match(app, /readiness_cached:true/, "the UI must mark a temporarily retained readiness result");
assert.match(app, /busy=false;sendLabel\.textContent="Enviar";renderChatAttachments\(\);updateSendState\(\)/, "every completed or failed send must release the Chat composer");
assert.match(app, /CHAT_MODEL_REFRESH_INTERVAL_MS = 8000/, "Chat must periodically refresh local runtime availability");
assert.match(app, /loadModels\(\{background:true\}\)/, "Chat must discover runtimes started after the page is opened");
assert.match(css, /grid-template-rows:auto auto minmax\(0,1fr\) auto/, "the model picker must reserve a bounded track for its scrollable list");
assert.match(css, /max-height:min\(330px,calc\(65vh - 140px\)\)/, "the model list must shrink with the viewport while remaining independently scrollable");
assert.match(css, /overflow-y:auto;overscroll-behavior:contain/, "model options must scroll inside the panel without escaping it");
assert.match(html, /chatModelPicker=0\.1\.2/, "Chat must refresh the corrected model picker styles");


assert.match(css, /\.chat-composer-primary-tools/);
assert.match(css, /\.chat-composer-response-tools/);
assert.match(css, /@media\(max-width:1150px\)/,
  "composer groups must stack cleanly when the sidebar reduces available width");
assert.match(css, /@media\(max-width:380px\)/,
  "composer controls must remain compact on narrow phones");
assert.match(app, /mic: '<rect x="9" y="2" width="6" height="12" rx="3"/, "the microphone icon must be bundled locally");
assert.match(app, /paperclip: '<path d=/, "the attachment icon must be bundled locally");
assert.match(app, /function renderChatAttachments\(\)/);
assert.match(app, /const CHAT_BACKEND_PREFERENCE_KEY = "ialocal\.chat\.backend\.v1"/, "the chat must retain an explicit backend choice");
assert.match(app, /const chatBackendLabel=item=>item\?\.backend==="agent-pack"\?"Equipe IAlocal · 5 especialistas":item\?\.backend==="llama\.cpp"\?"llama\.cpp":item\?\.backend==="rustingstrata"\?"RustingStrata":"Ollama"/, "model picker must identify the five-specialist pack, Ollama, llama.cpp and RustingStrata");
assert.match(app, /preference==="rustingstrata"\?item\.backend==="rustingstrata"/, "an explicit RustingStrata backend choice must be retained");
assert.match(app, /preference==="ollama"\?item\.backend!=="llama\.cpp"&&item\.backend!=="rustingstrata"&&item\.backend!=="agent-pack"/, "an explicit Ollama choice must not select llama.cpp, RustingStrata or the agent pack");
assert.match(app, /selectedBackendLabel=chatBackendLabel\(selected\)/, "first-fragment progress must name the selected executor");
assert.match(app, /Preparando sua resposta · "\+clock/, "the waiting message must stay user-friendly instead of exposing backend internals");
assert.match(app, /modelActivityLabel="O modelo está elaborando a resposta"/, "Think activity must not look like an idle model");
assert.match(app, /modelActivityLabel=message/, "status events must keep the visible activity label in sync");
assert.match(app, /Lendo os anexos/, "attachment preparation must use plain-language feedback");
assert.match(app, /Aguardando o modelo ficar disponível/, "queued requests must explain why they are waiting");
assert.match(app, /modelActivityLabel="Planejando a solução"/, "structured generation must show planning activity");
assert.match(app, /modelActivityLabel="Montando os arquivos"/, "structured generation must show file assembly activity");
assert.match(app, /Conferindo os arquivos gerados/, "structured generation must explain the validation stage");

assert.match(app, /setCognitiveStatus\("Preparando sua resposta"/, "cognitive activity must use user-facing progress language");
assert.match(app, /event\.backend==="llama\.cpp"/, "Agent status events must carry their actual backend identity");
assert.match(app, /attachmentSupportReady=data\.capabilities\?\.chat_attachments===true/, "the composer must negotiate attachment support with the running Agent");
assert.match(app, /attachmentGateBlocked=hasAttachments&&!attachmentSupportReady/, "an older Agent must not accept an unsupported attachment send");
assert.match(app, /chat_failed:"O Agent encontrou uma falha interna/, "unexpected Agent failures must have a visible explanation");
assert.match(app, /input\.value=content\|\|effectiveContent/, "attachment-only failed prompts must remain available for retry");
assert.match(app, /chat-message-error/, "failed sends must leave a visible error in the conversation");
assert.match(app, /pendingUserMessage=\{id:createChatId\(\),role:"user",content:effectiveContent\}/, "the current outgoing message must have a stable ID for persistent conversation memory");
assert.match(app, /state\.messages\.lastIndexOf\(pendingUserMessage\)/, "failure recovery must remove only the pending outgoing message");
assert.match(css, /\.chat-error-bubble/, "failed sends must have a distinct visible error style");

assert.match(app, /stateLabel\.textContent="Pronto para enviar"/, "stored attachments must show an actionable ready state");
assert.match(app, /será incluído no contexto quando você enviar a próxima mensagem/i, "the stored attachment tooltip must explain when it enters context");
assert.match(app, /requestPayload\.attachments=attachmentReferences\.map\(item=>item\.id\)/, "normalized stored attachment IDs must accompany chat requests");
assert.match(app, /deleteConversationAttachments\(conversation\)/);
const attachmentDeleteStart = app.indexOf("async function deleteConversationAttachments");
const attachmentDeleteEnd = app.indexOf("\n  function updateConversationHeading", attachmentDeleteStart);
const attachmentDeleteSource = app.slice(attachmentDeleteStart, attachmentDeleteEnd);
assert.match(attachmentDeleteSource, /if\(!response\.ok\)/, "attachment deletion must reject non-2xx responses");
assert.match(attachmentDeleteSource, /deleted_attachment_ids/, "attachment deletion must validate confirmed IDs");
assert.match(attachmentDeleteSource, /already_absent_attachment_ids/, "idempotent absence must count as confirmed deletion");
assert.match(attachmentDeleteSource, /return false;/, "attachment deletion failures must propagate to the history handler");
const historyDeleteStart = app.indexOf('remove.addEventListener("click",async event=>');
const historyDeleteEnd = app.indexOf("row.append(open,remove)", historyDeleteStart);
const historyDeleteSource = app.slice(historyDeleteStart, historyDeleteEnd);
assert.match(historyDeleteSource, /await deleteConversationAttachments\(conversation\)/);
assert.match(historyDeleteSource, /if\(!attachmentsDeleted\)/);
assert.ok(
  historyDeleteSource.indexOf("if(!attachmentsDeleted)") < historyDeleteSource.indexOf("chatHistory.conversations=chatHistory.conversations.filter"),
  "local history must not be deleted before the Agent confirms attachment cleanup"
);
assert.match(app, /function scrollChatToLatest\(force=false\)/);
assert.match(app, /createFrameTextBuffer/, "stream text must be rendered through a frame-batched buffer");
assert.match(app, /streamTextBuffer\.push\("content",fragment\)/, "content fragments must be accumulated before DOM writes");
assert.match(app, /ensureLiveBubbleText\(\)\.appendData\(batch\.content\)/, "the response must append to a stable text node");
assert.match(app, /if\(batch\.thinking\|\|batch\.content\)scrollChatToLatest\(\)/, "auto-follow must run once per rendered frame batch");
assert.match(app, /queueLiveSpeechText\(fragment\)/, "live narration must use its own queue");
assert.doesNotMatch(app, /await liveSpeech\.pushText\(event\.content\)/, "the stream reader must never wait for audio synthesis");
assert.match(app, /maxIntervalSeconds|streamTextBuffer\.flush\(\)/, "completion and cancellation must flush pending visual text");
assert.match(app, /followLatestDuringGeneration=\(window\.scrollY\+window\.innerHeight\)>=documentHeight-180/);
assert.match(app, /generationActive=true;followLatestDuringGeneration=true;scrollChatToLatest\(true\)/);
assert.match(app, /generationActive=false;/);
assert.match(app, /scrollChatToLatest\(\);/);
assert.match(html, /id="chatAttachmentInput" type="file" multiple/);
assert.match(html, /id="chatAttachmentButton"/);
assert.match(html, /id="chatAttachmentInput" type="file" multiple aria-label="Arquivos para anexar"/);
assert.match(html, /id="chatAttachmentList"/);
assert.match(app, /CHAT_ATTACHMENTS_INGEST_URL/);
assert.match(app, /CHAT_ATTACHMENTS_DELETE_URL/);
assert.match(app, /uploadStagedAttachments/);
assert.match(app, /binaryUploadReady=data\.capabilities\?\.chat_binary_uploads===true/, "large uploads must require explicit Agent capability negotiation");
assert.match(app, /if\(!binaryUploadReady\)return uploadStagedAttachmentsLegacy\(files\)/, "older Agents must retain the bounded Base64 path");
assert.match(app, /CHAT_UPLOAD_INIT_URL/);
assert.match(app, /CHAT_UPLOADS_URL/);
assert.match(app, /crypto\.subtle\.digest\("SHA-256"/, "each binary chunk must be hashed before transfer");
assert.match(app, /"Content-Type":"application\/octet-stream"/, "large uploads must use binary transport rather than Base64 JSON");
assert.match(app, /"X-IAlocal-Chunk-SHA256":checksum/, "binary chunk requests must carry their SHA-256");
assert.match(app, /missing_chunks/, "upload retries must request only missing chunks");
assert.match(app, /received_chunk_hashes/, "resume must validate prior chunks against the reselected file");
assert.match(app, /uploadSessionMatchesFile/, "different files with identical name and size must not share upload chunks");
assert.match(app, /restartMismatchedUploadSession/, "a mismatched resume session must be discarded and restarted");
assert.match(app, /localStorage\.setItem\(storageKey/, "resumable upload ID must survive browser reloads");
assert.match(app, /cancelPendingUpload\(item\)/, "removing a staged file must cancel its incomplete upload session");
assert.match(app, /file\.size>maximumFileBytes/, "the composer must apply the negotiated 100 MiB limit");
assert.match(app, /requestPayload\.attachments=attachmentReferences\.map\(item=>item\.id\)/, "only normalized attachment IDs must be sent");
assert.match(app, /attachment_context_budget_exceeded/);
assert.match(app, /event\.error==="attachment_context_budget_exceeded"&&event\.details/, "context budget errors must expose the estimate and selected limit");
assert.match(app, /estimated_total_with_reserve/, "the UI must report the conservative prompt estimate");
assert.match(app, /context_window_tokens/, "the UI must report the selected context window");
assert.match(app, /Use um modelo com maior capacidade de contexto ou envie os arquivos em partes menores/, "budget errors must offer an actionable recovery path");
assert.match(app, /attachment_json_complexity_limit/);
assert.match(app, /attachment_csv_complexity_limit/);
assert.match(app, /event\.type==="attachment_context"/);
assert.match(app, /event\.phase==="deep_inspection"/, "Deep Inspection must have a distinct processing state");
assert.match(app, /index_coverage/, "attachment context must distinguish full index coverage from model context coverage");
assert.match(app, /Deep Inspection concluída/, "UI must disclose that the model received only selected segments");
assert.match(app, /event\.phase==="deep_inspection"/, "Deep Inspection must have a distinct processing state");
assert.match(app, /const coverage=String\(source\.coverage\|\|"full"\)/, "the UI must render the selected model coverage from source metadata");
assert.match(app, /const indexCoverage=String\(source\.index_coverage\|\|""\)/, "the UI must distinguish source-index coverage from model coverage");
assert.match(app, /Array\.isArray\(source\.segments\)\?source\.segments:\[\]/, "the UI must present selected segment locators");
assert.match(app, /index_coverage/, "attachment context must distinguish index coverage from model context coverage");
assert.match(app, /Deep Inspection concluída/, "UI must not label selected segments as full-document context");
assert.match(app, /estimated_total_with_reserve/);
assert.match(app, /Proveniência dos anexos/);
assert.match(app, /normalizeChatAttachmentReferences\(item\.attachments\)/);
assert.match(css, /\.chat-attachment-chip/);
assert.match(css, /\.chat-attachment-list\[hidden\]/);
assert.match(css, /\.chat-messages/);
require("./deep-inspection-ui.test.cjs");


assert.match(app, /const latestMessageIndex=state\.messages\.length-1/,
  "the Chat must identify the single newest message before rendering the avatar action");
assert.match(app, /const isLatestAssistantResponse=messageIndex===latestMessageIndex/,
  "the avatar action must only be eligible on the latest conversation item");
assert.match(app, /if\s*\(isLatestAssistantResponse\)\s*header\.appendChild\(createAvatarConversationAction\(\)\)/,
  "only the latest assistant response may expose the avatar action in its header");
assert.match(app, /context\.className="chat-message-context"/,
  "activity and reasoning must be grouped into one supporting-details region");
assert.match(app, /article\.appendChild\(bubble\);[\s\S]*?if\(context\.childElementCount\)article\.appendChild\(context\)/,
  "the response text must appear before activity and reasoning panels");
assert.match(css, /\.chat-message\.assistant\{[\s\S]*?width:min\(100%,940px\)/,
  "assistant replies must use a consistent readable column");
assert.match(css, /\.chat-message-footer/);
assert.match(css, /\.chat-message\.assistant \.chat-avatar-open-button/);
assert.match(css, /\.chat-message-context \.chat-cognitive-panel/);
assert.match(css, /\.chat-message-context \.chat-thinking-details/);

assert.match(app, /function updateCognitiveMetrics\(event\)/,
  "Chat must render live throughput during generation");
assert.match(app, /estimated_output_tokens_per_second/,
  "live throughput must use the streaming estimate until completion");
assert.match(app, /observed_output_tokens_per_second/,
  "final throughput must use executor-reported performance data");
assert.doesNotMatch(app, /chat-generation-token-count|chat-generation-metrics-note|Tokens gerados/,
  "the Chat must not display token counts or explanatory metric notes");
assert.match(css, /\.chat-generation-metrics\{display:grid;grid-template-columns:minmax\(0,1fr\)/,
  "the generation panel must contain only one throughput metric");
assert.ok(html.includes("liveTokenTelemetry=0.2.0"),
  "Chat must refresh cached assets for throughput-only telemetry");

const generationMetricsStart = app.indexOf('const metrics=document.createElement("div");metrics.className="chat-generation-metrics"');
const generationMetricsEnd = app.indexOf("details.append(summary,list,metrics)", generationMetricsStart);
assert.ok(generationMetricsStart >= 0 && generationMetricsEnd > generationMetricsStart,
  "the live metrics panel markup must exist");
const generationMetricsMarkup = app.slice(generationMetricsStart, generationMetricsEnd);
assert.match(generationMetricsMarkup, /rateLabel\.textContent="Tokens por segundo"/);
assert.doesNotMatch(generationMetricsMarkup, /token-count|Tokens gerados|metrics-note/);

const footerMetricsStart = app.indexOf("const metricParts=[]");
const footerMetricsEnd = app.indexOf("if(hasFooterContent)article.appendChild(footer)", footerMetricsStart);
assert.ok(footerMetricsStart >= 0 && footerMetricsEnd > footerMetricsStart,
  "the completed-message metric renderer must exist");
const footerMetricsSource = app.slice(footerMetricsStart, footerMetricsEnd);
assert.match(footerMetricsSource, /observed_output_tokens_per_second/);
assert.match(footerMetricsSource, /performance\.gpu_placement/);
assert.match(footerMetricsSource, /metrics\.title=residency/);
assert.match(footerMetricsSource, /Residência VRAM/);
assert.match(footerMetricsSource, /gpuPlacement\.available===false/);
assert.match(footerMetricsSource, /model_not_resident/);
assert.doesNotMatch(footerMetricsSource, /metricParts\.push\(["']residência VRAM/);
assert.doesNotMatch(footerMetricsSource, /prompt_eval_count|eval_count|first_fragment_ms|queue_wait_ms/,
  "completed messages must show only output tokens per second");

const telemetryStart = app.indexOf("function updateCognitiveMetrics(event){");
const telemetryEnd = app.indexOf("\n  function updateCognitiveProgress", telemetryStart);
assert.ok(telemetryStart >= 0 && telemetryEnd > telemetryStart, "live telemetry updater must exist");
const telemetryNodes = new Map([
  [".chat-generation-token-rate", {textContent:"Calculando…"}]
]);
const telemetryPanel = {
  hidden:true,
  dataset:{},
  querySelector(selector){return telemetryNodes.get(selector)||null;}
};
const cognitivePanelFixture = {
  querySelector(selector){return selector===".chat-generation-metrics"?telemetryPanel:null;}
};
const updateTelemetry = new Function("cognitivePanel",
  app.slice(telemetryStart,telemetryEnd)+"; return updateCognitiveMetrics;"
)(cognitivePanelFixture);
updateTelemetry({
  phase:"streaming",
  estimated_eval_count:40,
  estimated_output_tokens_per_second:10.5,
  metrics_estimated:true
});
assert.match(telemetryNodes.get(".chat-generation-token-rate").textContent,/^~10,5 tokens\/s$/);
assert.equal(telemetryPanel.dataset.state,"estimated");
assert.equal(telemetryPanel.hidden,false);
updateTelemetry({
  phase:"complete",
  eval_count:42,
  observed_output_tokens_per_second:12.75
});
assert.match(telemetryNodes.get(".chat-generation-token-rate").textContent,/^12,8 tokens\/s$/);
assert.equal(telemetryPanel.dataset.state,"confirmed");
updateTelemetry({phase:"complete",eval_count:42});
assert.equal(telemetryNodes.get(".chat-generation-token-rate").textContent,"Não informado");
assert.equal(telemetryPanel.dataset.state,"estimated");


assert.ok(app.includes("function renderChatMessageAttachments(target,message)"),
  "user messages must have a dedicated attachment-card renderer");
assert.ok(app.includes('if(item.role==="user")renderChatMessageAttachments(article,item)'),
  "sent attachments must render inside the user message");
assert.ok(app.includes("pendingUserMessage.attachments=messageAttachmentReferences"),
  "uploaded references must move onto the message that was sent");
assert.ok(app.includes("normalizeChatAttachmentContext(context)"),
  "verified attachment provenance must be normalized and stored");
assert.ok(app.includes("normalizeChatAttachmentReferences(pendingUserMessage?.attachments)"),
  "the request must consume only attachments belonging to the current message");
assert.ok(app.includes("if(attachmentsMovedToMessage)"),
  "failed generations must restore unconsumed references to the composer");
assert.ok(fileCardsCss.includes(".chat-message-attachment-card") &&
  fileCardsCss.includes(".chat-message-attachment-provenance"),
  "sent attachments must use the file-card design and expose provenance");


assert.ok(app.includes("function getChatConversationAttachmentReferences(conversation)"),
  "conversation cleanup and limits must aggregate composer and sent-message attachments");
assert.ok(app.includes("getChatConversationAttachmentReferences(activeConversation).length+stagedAttachments.length"),
  "the ten-file conversation limit must include files already sent in earlier messages");
assert.ok(app.includes("getChatConversationAttachmentReferences(conversation)"),
  "deleting a conversation must also delete files attached to its messages");


assert.ok(fileCardsCss.includes("@container chat-main (max-width:760px)") &&
  fileCardsCss.includes(".chat-composer-actions{display:grid"),
  "Chat toolbar groups must stack when the runtime preview narrows the workbench column");

assert.match(app, /CHAT_MODEL_SWITCH_URL/, "model selection must use the Agent lifecycle switch endpoint");
assert.match(app, /event\.error==="development_pack_specialist_failed"&&event\.details/,
  "the five-specialist pack must expose structured failure diagnostics");
assert.match(app, /details\.cause\|\|details\.cause_type/, "the Chat error must show the model/runtime cause instead of only a generic pack error");
assert.match(app, /event\.error==="development_pack_prompt_exceeds_context"&&event\.details/,
  "the Chat must explain when a specialist prompt cannot fit the AMCS context window");
assert.match(app, /estimated_prompt_tokens/,
  "the Chat context-overflow diagnostic must show the measured prompt budget");

assert.match(app, /Equipe IAlocal · 5 especialistas/, "the five-specialist pack must appear as one model in Chat");
assert.match(app, /preference==="agent-pack"/, "Chat must persist selection of the virtual development pack");
assert.match(app, /agentPackSelected/, "Chat must recognize the pack and disable unsupported attachment flow");
assert.match(app, /A equipe de desenvolvimento ainda não recebe anexos/i,
  "Chat must explain that attachments are not supported by this first pack version");
assert.match(app, /applyChatModelSelection/, "the new model must become selected only after release confirmation");
assert.match(app, /modelSwitching/, "the composer must be locked while the previous model is being unloaded");
assert.match(app, /chat_runtime_generation_busy/, "a failed safe switch must preserve the previous selection");
assert.match(app, /kv\.placement==="system_ram"/, "llama.cpp must show its RAM-resident KV budget");
assert.match(app, /OLLAMA|KV gerenciado pelo Ollama/, "Ollama KV placement must not be misrepresented as user-pinned RAM");


const artifactDiagnosticStart=app.indexOf("function formatArtifactReleaseGateDiagnostic(");
const artifactDiagnosticEnd=app.indexOf("\nfunction setupChat()",artifactDiagnosticStart);
assert.ok(artifactDiagnosticStart>=0&&artifactDiagnosticEnd>artifactDiagnosticStart,
  "artifact release-gate diagnostics must be available to the Chat UI");
const formatArtifactReleaseGateDiagnostic=new Function(
  app.slice(artifactDiagnosticStart,artifactDiagnosticEnd)+"\nreturn formatArtifactReleaseGateDiagnostic;"
)();
const runtimeArtifactDiagnostic=formatArtifactReleaseGateDiagnostic({
  status:"failed",
  findings:[{severity:"error",code:"artifact_browser_verification_failed",detail:"browser_page_exception"}],
  runtime:{status:"failed",findings:[
    {severity:"error",code:"browser_page_exception",detail:"TypeError: Cannot read properties of null"},
    {severity:"error",code:"browser_external_network_dependency",detail:"https://example.invalid/font.woff2"}
  ]}
});
assert.match(runtimeArtifactDiagnostic,/exceção ao abrir a página/i,
  "runtime failures must expose the concrete browser exception instead of only the generic gate code");
assert.doesNotMatch(runtimeArtifactDiagnostic,/example\.invalid/,
  "blocked external URLs must not leak URL data into the Chat error");
const staticArtifactDiagnostic=formatArtifactReleaseGateDiagnostic({
  validation:{
    status:"failed",
    findings:[{severity:"error",code:"bundle_dependency_missing",filename:"index.html",detail:"app.js"}],
    files:[]
  },
  repair_attempted:true
});
assert.match(staticArtifactDiagnostic,/arquivo index\.html/i,
  "static artifact failures must identify the file that failed validation");
assert.doesNotMatch(staticArtifactDiagnostic,/tentativa automática de reparo|tentativa controlada de reparo/i,
  "the formatter must not duplicate repair status inside validation diagnostics");
assert.ok(app.includes("A tentativa controlada de reparo também falhou."),
  "the streaming error handler must disclose an exhausted repair exactly once");
assert.ok(app.includes('event.error==="ollama_artifact_bundle_validation_failed"'),
  "the Chat must render the Ollama artifact-bundle validation error instead of a generic generation failure");
assert.ok(app.includes('event.error==="chat_artifact_release_gate_failed"'),
  "single-model release-gate errors must render actionable diagnostics");
assert.ok(app.includes('event.error==="development_pack_artifact_validation_failed"'),
  "five-specialist release-gate errors must render actionable diagnostics");
assert.ok(app.includes('event.error==="chat_artifact_browser_verifier_unavailable"'),
  "missing Chromium must have an actionable user-facing message");
assert.ok(html.includes("artifactGateDiagnostics=0.2.0")&&agentsHtml.includes("artifactGateDiagnostics=0.2.0"),
  "Chat and Agents must refresh the shared diagnostic renderer");

assert.ok(app.includes("ollama_output_token_limit"),
  "the Chat must distinguish output-token exhaustion from prompt-context overflow");
assert.ok(app.includes("Isso não comprova estouro do contexto de entrada"),
  "the Chat must explain that a length finish reason alone does not prove context overflow");
assert.ok(app.includes("recuperação(ões) compacta(s)"),
  "the Chat must disclose when bounded compact retries were exhausted");

console.log("Chat UI regression checks passed.");
