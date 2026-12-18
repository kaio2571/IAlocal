"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const appSource = fs.readFileSync(path.join(__dirname, "..", "assets", "app.js"), "utf8");
const titleStart = appSource.indexOf("function truncateChatTitle");
const titleEnd = appSource.indexOf("\nfunction createChatConversation", titleStart);
assert.ok(titleStart >= 0 && titleEnd > titleStart, "chat title helpers must exist");
const deriveChatTitle = new Function(appSource.slice(titleStart, titleEnd) + ";return deriveChatTitle;")();
assert.equal(deriveChatTitle("Crie uma página de mídia social em HTML"), "Criar página de mídia social");
assert.equal(deriveChatTitle("Poderia fazer uma tela de login em HTML, por favor?"), "Criar tela de login");
assert.equal(deriveChatTitle("Corrija o erro de conexão do Ollama"), "Corrigir erro de conexão do Ollama");
assert.equal(deriveChatTitle("Como funciona a memória virtual?"), "Entender memória virtual");
assert.equal(deriveChatTitle("Compare Ollama e LM Studio"), "Comparar Ollama e LM Studio");
assert.equal(deriveChatTitle(""), "Nova conversa");
assert.ok(deriveChatTitle("Crie um sistema completo com muitos recursos e várias telas diferentes para administrar uma loja virtual").length <= 48);
assert.ok(appSource.includes('const CHAT_HISTORY_KEY="ialocal.chat.history.v1"'));
assert.ok(appSource.includes("function loadChatHistory()"));
assert.ok(appSource.includes("localStorage.getItem(CHAT_HISTORY_KEY)"));
assert.ok(appSource.includes("Migrate the previous single-chat sessionStorage state"));
assert.ok(appSource.includes("function saveChatHistory(history,activeId)"));
assert.ok(appSource.includes("function renderChatHistory()"));
assert.ok(/const CHAT_CONTEXT_FORGET_URL\s*=\s*"http:\/\/127\.0\.0\.1:47653\/v1\/chat\/context\/forget"/.test(appSource));
assert.ok(appSource.includes("async function forgetConversationContext(conversation)"));
assert.ok(appSource.includes("const contextForgotten=await forgetConversationContext(conversation)"),
  "deleting a conversation must also confirm removal of its adaptive memory");
assert.ok(appSource.includes("function openConversation(id)"));
assert.ok(appSource.includes("function showHistoryView()"));
assert.ok(appSource.includes("function showConversationView()"));
const autoSpeechStart = appSource.indexOf("function getChatSpeechText(");
const autoSpeechEnd = appSource.indexOf("\nfunction setupChat(", autoSpeechStart);
assert.ok(autoSpeechStart >= 0 && autoSpeechEnd > autoSpeechStart, "automatic speech eligibility helpers must exist");
const speechHelpers = new Function(appSource.slice(autoSpeechStart, autoSpeechEnd) + "\nreturn {getChatSpeechText,canAutoSpeakChatMessage};")();
const canAutoSpeak=speechHelpers.canAutoSpeakChatMessage;
const getChatSpeechText=speechHelpers.getChatSpeechText;
assert.equal(canAutoSpeak({role:"assistant",content:"Resposta local."}, true), true);
assert.equal(canAutoSpeak({role:"assistant",content:"Resposta local."}, false), false);
assert.equal(canAutoSpeak({role:"user",content:"Mensagem do usuário."}, true), false);
assert.equal(canAutoSpeak({role:"assistant",content:" "}, true), false);
assert.equal(getChatSpeechText({role:"assistant",content:"Resumo de dois arquivos.",summary:"Dois arquivos foram criados.",files:[{filename:"index.html"}]}),"Dois arquivos foram criados.");
assert.equal(canAutoSpeak({role:"assistant",content:"Resumo de dois arquivos.",summary:"Dois arquivos foram criados.",files:[{filename:"index.html"}]},true),true);
assert.ok(!getChatSpeechText({role:"assistant",content:"",files:[{filename:"index.html"}]}));
assert.ok(appSource.includes('saveLocalPreference("chat_auto_speak",true)'));
assert.ok(appSource.includes('saveLocalPreference("chat_auto_speak",false)'));
assert.ok(appSource.includes('playSpeech({...message,content:getChatSpeechText(message)},button,{automatic:true,contextPromise}'));
assert.ok(appSource.includes('if(item.role==="assistant"&&getChatSpeechText(item))'), "generated-file messages must expose summary playback");
assert.ok(appSource.includes('speakCompletedAssistantMessage(completedMessage,speechContextPromise)'), "both prose and generated-file replies must use automatic speech");

assert.ok(appSource.includes('activeConversation.title=deriveChatTitle(firstUser.content)'));
assert.ok(appSource.includes("As conversas anteriores continuam salvas no histórico."));
assert.ok(appSource.includes("MAX_CHAT_HISTORY_CONVERSATIONS=30"));
const helperStart = appSource.indexOf("function normalizeChatMessages");
const helperEnd = appSource.indexOf("\nconst CHAT_CODE_FORMATS", helperStart);
assert.ok(helperStart >= 0 && helperEnd > helperStart, "chat history storage helpers must exist");
let storedHistory = null;
let generatedId = 0;
const localStorageMock = {
  getItem(key) { return key === "ialocal.chat.history.v1" ? storedHistory : null; },
  setItem(key, value) { if (key === "ialocal.chat.history.v1") storedHistory = value; }
};
const safeGetLegacy = key => key === "ialocal.chat.v1" ? JSON.stringify({
  model: "qwen3.5:9b",
  messages: [{ role: "user", content: "Crie um plano cartesiano em HTML" }]
}) : null;
const historyApi = new Function("window", "localStorage", "safeGet",
  'const CHAT_STATE_KEY = "ialocal.chat.v1";' +
  appSource.slice(helperStart, helperEnd) +
  ";return {loadChatHistory,saveChatHistory,createChatConversation,normalizeChatMessages,getChatConversationAttachmentReferences};"
)({ crypto: { randomUUID: () => "migrated-" + (++generatedId) } }, localStorageMock, safeGetLegacy);

const sentAttachment = {
  id: "0123456789abcdef0123456789abcdef",
  filename: "jogo.html",
  sizeBytes: 3357,
  sha256: "d".repeat(64),
  expiresAt: "2026-12-17T00:00:00Z"
};
const sentMessage = historyApi.normalizeChatMessages([{
  role: "user",
  content: "complete por favor",
  attachments: [sentAttachment],
  attachmentContext: {
    mode: "full_context", coverage: "full", source_bytes: 3357,
    estimated_total_with_reserve: 6236, context_window_tokens: 14336,
    sources: [{
      attachment_id: sentAttachment.id, filename: sentAttachment.filename,
      processor: "stdlib-utf8", sha256: sentAttachment.sha256, coverage: "full",
      locator: {kind: "whole_file", start_byte: 0, end_byte: 3357}
    }]
  }
}])[0];
assert.equal(sentMessage.attachments.length, 1, "sent file references must survive message normalization");
assert.equal(sentMessage.attachments[0].filename, "jogo.html");
assert.equal(sentMessage.attachmentContext.sources[0].processor, "stdlib-utf8",
  "per-message provenance must survive history persistence");
assert.equal(sentMessage.attachmentContext.sources[0].locator.kind, "whole_file");
assert.equal(historyApi.normalizeChatMessages([{role:"user",content:"legacy"}])[0].attachments, undefined,
  "legacy messages without attachments must remain valid");


const collectedReferences = historyApi.getChatConversationAttachmentReferences({
  attachments: [sentAttachment],
  messages: [sentMessage,{role:"user",content:"second",attachments:[sentAttachment]}]
});
assert.equal(collectedReferences.length, 1,
  "conversation attachment cleanup and quotas must include message-owned files without duplicating references");

const migratedHistory = historyApi.loadChatHistory();
assert.equal(migratedHistory.conversations.length, 1);
assert.equal(migratedHistory.conversations[0].title, "Criar plano cartesiano");
assert.equal(migratedHistory.conversations[0].model, "qwen3.5:9b");
assert.ok(storedHistory, "legacy conversation should be written to the persistent store");
const secondConversation = historyApi.createChatConversation("qwen3.5:9b", [
  { role: "user", content: "Compare Ollama e LM Studio" },
  { role: "assistant", content: "Comparação local." }
]);
migratedHistory.conversations.push(secondConversation);
historyApi.saveChatHistory(migratedHistory, secondConversation.id);
const restoredHistory = historyApi.loadChatHistory();
assert.equal(restoredHistory.conversations.length, 2);
assert.equal(restoredHistory.activeId, secondConversation.id);
assert.ok(restoredHistory.conversations.some(item => item.title === "Comparar Ollama e LM Studio"));

const pageSource = fs.readFileSync(path.join(__dirname, "..", "pages", "chat.html"), "utf8");
assert.ok(pageSource.includes('id="chatHistoryButton"'));
assert.ok(pageSource.includes('id="chatHistoryView"'));
assert.ok(pageSource.includes('id="chatHistoryList"'));
assert.ok(pageSource.includes('id="chatHistorySearch"'));
assert.ok(pageSource.includes('id="chatAutoSpeakToggle"'), "chat must expose an automatic speech toggle");
assert.ok(pageSource.includes("Voz desligada"));

const cssSource = fs.readFileSync(path.join(__dirname, "..", "assets", "app.css"), "utf8");
assert.ok(cssSource.includes(".chat-history-entry{"));
assert.ok(cssSource.includes(".chat-history-search{"));
assert.ok(cssSource.includes(".chat-auto-speak-toggle.is-active"), "automatic speech state must be visually distinguishable");

console.log("Local chat history and intent-title tests passed.");
