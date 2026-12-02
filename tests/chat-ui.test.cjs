"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "chat.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");

assert.match(html, /data-lucide="mic"/, "the automatic speech control must show a microphone icon");
assert.match(html, /data-auto-speak-label>Falar respostas · desligada/);
assert.match(app, /mic: '<rect x="9" y="2" width="6" height="12" rx="3"/, "the microphone icon must be bundled locally");
assert.match(app, /paperclip: '<path d=/, "the attachment icon must be bundled locally");
assert.match(app, /function renderChatAttachments\(\)/);
assert.match(app, /attachmentSupportReady=data\.capabilities\?\.chat_attachments===true/, "the composer must negotiate attachment support with the running Agent");
assert.match(app, /attachmentGateBlocked=hasAttachments&&!attachmentSupportReady/, "an older Agent must not accept an unsupported attachment send");
assert.match(app, /chat_failed:"O Agent encontrou uma falha interna/, "unexpected Agent failures must have a visible explanation");
assert.match(app, /input\.value=content\|\|effectiveContent/, "attachment-only failed prompts must remain available for retry");
assert.match(app, /chat-message-error/, "failed sends must leave a visible error in the conversation");
assert.match(app, /pendingUserMessage=\{role:"user",content:effectiveContent\}/, "the current outgoing message must have a stable reference");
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
assert.match(app, /followLatestDuringGeneration=\(window\.scrollY\+window\.innerHeight\)>=documentHeight-180/);
assert.match(app, /generationActive=true;followLatestDuringGeneration=true;scrollChatToLatest\(true\)/);
assert.match(app, /generationActive=false;/);
assert.match(app, /scrollChatToLatest\(\);/);
assert.match(html, /id="chatAttachmentInput" type="file" multiple/);
assert.match(html, /id="chatAttachmentButton"/);
assert.match(html, /id="chatAttachmentList"/);
assert.match(app, /CHAT_ATTACHMENTS_INGEST_URL/);
assert.match(app, /CHAT_ATTACHMENTS_DELETE_URL/);
assert.match(app, /uploadStagedAttachments/);
assert.match(app, /requestPayload\.attachments=attachmentReferences\.map\(item=>item\.id\)/, "only normalized attachment IDs must be sent");
assert.match(app, /attachment_context_budget_exceeded/);
assert.match(app, /event\.error==="attachment_context_budget_exceeded"&&event\.details/, "context budget errors must expose the estimate and selected limit");
assert.match(app, /estimated_total_with_reserve/, "the UI must report the conservative prompt estimate");
assert.match(app, /context_window_tokens/, "the UI must report the selected context window");
assert.match(app, /Use um modelo com maior capacidade de contexto ou envie os arquivos em partes menores/, "budget errors must offer an actionable recovery path");
assert.match(app, /attachment_json_complexity_limit/);
assert.match(app, /attachment_csv_complexity_limit/);
assert.match(app, /event\.type==="attachment_context"/);
assert.match(app, /estimated_total_with_reserve/);
assert.match(app, /Proveniência dos anexos/);
assert.match(app, /normalizeChatAttachmentReferences\(item\.attachments\)/);
assert.match(css, /\.chat-attachment-chip/);
assert.match(css, /\.chat-attachment-list\[hidden\]/);
assert.match(css, /\.chat-messages/);
console.log("Chat UI regression checks passed.");
