"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const runtime = fs.readFileSync(path.join(__dirname, "..", "assets", "agents-runtime.js"), "utf8");
const page = fs.readFileSync(path.join(__dirname, "..", "pages", "agents.html"), "utf8");
const styles = fs.readFileSync(path.join(__dirname, "..", "assets", "app.css"), "utf8");
const responsiveStyles = fs.readFileSync(path.join(__dirname, "..", "assets", "agents-responsive.css"), "utf8");
const combinedStyles = `${styles}\n${responsiveStyles}`;

const start = runtime.indexOf("function renderTeamArtifacts");
const end = runtime.indexOf("function renderTeamSession", start);
assert.ok(start >= 0 && end > start, "team artifact renderer must exist");
const renderer = runtime.slice(start, end);
const previewStart = runtime.indexOf("function openArtifactPreview(");
const previewEnd = runtime.indexOf("function renderTeamArtifacts(", previewStart);
assert.ok(previewStart >= 0 && previewEnd > previewStart, "library-style artifact preview dialog must exist");
const previewDialog = runtime.slice(previewStart, previewEnd);
assert.match(previewDialog, /library-preview-dialog/);
assert.match(previewDialog, /library-preview-dialog-canvas/);
assert.match(previewDialog, /frame\.srcdoc = buildArtifactPreview\(artifact\.content\)/);
assert.match(previewDialog, /setAttribute\("sandbox", ""\)/);
assert.doesNotMatch(previewDialog, /allow-scripts|allow-same-origin|postMessage/);
assert.match(runtime, /script-src 'none'/);
assert.match(runtime, /script-src-attr 'none'/);
assert.doesNotMatch(runtime, /script-src 'unsafe-inline'/);
assert.match(runtime, /new DOMParser\(\)\.parseFromString/);
assert.match(runtime, /script, iframe, frame, frameset, fencedframe, portal, object, embed/);
assert.match(runtime, /name\.startsWith\("on"\)/);
assert.match(runtime, /navigate-to 'none'/);
assert.match(styles, /\.library-preview-dialog-canvas/);
assert.match(styles, /\.agents-team-assistant-bubble/);
assert.match(page, /class="chat-bubble agents-team-assistant-bubble"/);

assert.match(runtime, /session\.artifacts/);
assert.match(runtime, /function renderTeamArtifacts\(artifacts, workspaceState\)/);
assert.match(runtime, /renderTeamArtifacts\(session\.artifacts, session\.artifact_workspace\)/);
assert.match(renderer, /Workspace salvo/);
assert.match(renderer, /workspaceState\.preview_status/);
assert.match(renderer, /URL\.createObjectURL/);
assert.match(runtime, /URL\.revokeObjectURL/);
assert.match(renderer, /download\.download = filename/);
assert.match(renderer, /open\.addEventListener\("click", \(\) => openArtifactPreview\(artifact, open\)\)/);
assert.doesNotMatch(renderer, /createElement\("iframe"\)|sourceDetails|Ver código-fonte/);
assert.doesNotMatch(renderer, /allow-same-origin/);
assert.match(renderer, /agents-team-attachment/);
assert.doesNotMatch(renderer, /\.innerHTML\s*=/);
assert.match(runtime, /connect-src .*none/);
assert.match(runtime, /form-action .*none/);
assert.match(page, /id="agentTeamArtifacts"/);
assert.match(page, /id="agentTeamArtifactList"/);
assert.match(page, /class="chat-panel agents-chat-panel"/);
assert.match(page, /id="agentTeamMonitor" class="chat-messages agents-chat-monitor"/);
assert.match(page, /id="agentTeamRunForm" class="chat-composer agents-chat-composer"/);
assert.match(page, /id="agentTeamUserPrompt"/);
assert.match(page, /id="agentTeamHistoryView"[^>]*hidden/);
assert.doesNotMatch(page, /<h1[^>]*id="pageHeading"/);
assert.doesNotMatch(page, /<h1[^>]*>Conversa compartilhada<\/h1>/);
assert.ok(runtime.includes("function setHistoryView(open)"));
assert.match(runtime, /agentTeamHistoryCount/);
assert.match(combinedStyles, /\.agents-chat-panel/);
assert.match(styles, /\.agents-chat-monitor/);
assert.match(responsiveStyles, /\.agents-chat-composer/);
assert.match(page, /agents-chat-workspace-0\.6\.8/);
assert.ok(page.includes("team-chat-workspace-0.18.0"));
assert.match(page, /Content-Security-Policy/);
assert.doesNotMatch(page, /cdn\.jsdelivr\.net|markdown-it@|highlight\.min\.js/);
assert.match(runtime, /function appendTeamInlineMarkdown\(/);
assert.doesNotMatch(runtime, /window\.markdownit|window\.hljs|target\.innerHTML/);
assert.match(styles, /\.agents-team-attachment/);
assert.match(styles, /\.agents-team-artifact-download/);
assert.match(runtime, /workbench\.classList\.toggle\("has-team-progress", shouldShow\)/);
assert.match(runtime, /section\.hidden = !shouldShow;/);
assert.match(runtime, /emptyState\.hidden = true;/);
assert.match(runtime, /chatPanel\.hidden = state\.historyViewOpen;/);
assert.match(combinedStyles, /agents-chat-workbench\.has-team-progress/);
assert.match(responsiveStyles, /Canonical Agents workspace layout/);
assert.match(responsiveStyles, /max-width:1080px/);
assert.match(responsiveStyles, /max-width:1320px/);
assert.match(responsiveStyles, /grid-template-columns:minmax\(0,1fr\) minmax\(300px,min\(540px,42%\)\)/);
assert.match(responsiveStyles, /grid-template-areas:"conversation monitor"/);
assert.match(responsiveStyles, /grid-template-areas:"conversation" "monitor"/);
assert.match(responsiveStyles, /\.agents-team-monitor-dock/);
assert.match(responsiveStyles, /grid-area:monitor;/);
assert.doesNotMatch(combinedStyles, /min\(60%,1180px\)|minmax\(0,min\(60%,1180px\)\)|max-width:\s*1760px/);

assert.match(page, /id="agentTeamProgressList"/);

assert.match(page, /id="agentTeamDetailsToggle"/);
assert.match(page, /id="agentTeamDetailsDialog"/);
assert.match(page, /id="agentTeamDetailsContent"/);
assert.match(page, /id="agentTeamTimelineDetails"/);
assert.match(runtime, /function renderTeamGenerationDetails\(session\)/);
assert.match(runtime, /Contribuições dos agentes/);
assert.match(runtime, /Revisão do Auditor/);
assert.match(runtime, /Falhas e recuperações/);
assert.match(runtime, /Métricas e configuração/);
assert.match(styles, /\.agents-team-details-dialog/);
assert.match(styles, /\.agents-team-details-agent-list/);
assert.match(styles, /\.agents-team-details-toggle/);
const progressAsideStart = page.indexOf('<aside id="agentTeamProgress"');
const progressListEnd = page.indexOf('</div>', page.indexOf('id="agentTeamProgressList"', progressAsideStart));
const detailsButton = page.indexOf('id="agentTeamDetailsToggle"', progressAsideStart);
const dialog = page.indexOf('<dialog id="agentTeamDetailsDialog"', progressAsideStart);
const timeline = page.indexOf('id="agentTeamTimelineDetails"');
const resultStart = page.indexOf('id="agentTeamResult"');
const resultEnd = page.indexOf('</section>', resultStart);
assert.ok(progressAsideStart >= 0 && detailsButton > progressListEnd && dialog > detailsButton,
  "generation details button and dialog must be below team progress");
assert.ok(timeline > dialog && (timeline < page.indexOf("</dialog>", dialog)),
  "execution timeline must be inside the generation details panel");
assert.ok(timeline < resultStart || timeline > resultEnd,
  "technical timeline must not occupy the final chat result");

assert.doesNotMatch(page, /markdown-it|highlight\.min\.js|cdn\.jsdelivr\.net/);
assert.match(runtime, /function pollTeamMonitor\(\)/);
assert.match(runtime, /function renderTeamProgress\(session\)/);
assert.match(runtime, /function renderTeamMarkdown\(target, content\)/);
const chatPanelStart = page.indexOf('<section id="agentTeamChatPanel" class="chat-panel agents-chat-panel"');
const chatFormEnd = page.indexOf("</form>", chatPanelStart);
const chatPanelEnd = page.indexOf("</section>", chatFormEnd);
const progressAside = page.indexOf('<aside id="agentTeamProgress"');
const workbenchEnd = page.indexOf("</main>", progressAside);
assert.ok(chatPanelStart >= 0 && chatFormEnd > chatPanelStart, "chat panel and composer must exist");
assert.ok(progressAside > chatPanelEnd, "team progress must be outside the chat panel");
assert.ok(workbenchEnd > progressAside, "team progress must remain inside the shared Chat workbench");
assert.ok(page.includes('id="agentTeamProgressEmpty"'), "team monitor fallback placeholder must remain available");
assert.match(page, /<aside id="agentTeamProgress"[^>]*hidden/);

const assistantBubble = page.indexOf('class="chat-bubble agents-team-assistant-bubble"');
const attachedFiles = page.indexOf('id="agentTeamArtifacts"');
const assistantEnd = page.indexOf("</article>", assistantBubble);
assert.ok(assistantBubble >= 0 && attachedFiles > assistantBubble && assistantEnd > attachedFiles,
  "generated files must be attached inside the assistant chat message");
assert.doesNotMatch(page, /Artefatos gerados|Pré-visualização isolada, download e código-fonte/);

console.log("Shared-team artifact preview and download tests passed.");
