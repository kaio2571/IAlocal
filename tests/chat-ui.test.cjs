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
assert.match(app, /deleteConversationAttachments\(conversation\)/);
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
assert.match(app, /attachments:activeConversation\.attachments\.map\(item=>item\.id\)/);
assert.match(app, /attachment_context_budget_exceeded/);
assert.match(app, /event\.type==="attachment_context"/);
assert.match(app, /estimated_total_with_reserve/);
assert.match(app, /Proveniência dos anexos/);
assert.match(app, /normalizeChatAttachmentReferences\(item\.attachments\)/);
assert.match(css, /\.chat-attachment-chip/);
assert.match(css, /\.chat-attachment-list\[hidden\]/);
assert.match(css, /\.chat-messages/);
console.log("Chat UI regression checks passed.");
