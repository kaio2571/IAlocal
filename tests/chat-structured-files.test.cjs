"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const appSource = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const agentSource = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const cssSource = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const pageSource = fs.readFileSync(path.join(root, "pages", "chat.html"), "utf8");

const start = appSource.indexOf("function isChatFileCreationRequest");
const end = appSource.indexOf("const CHAT_SYSTEM_PROMPT", start);
assert.ok(start >= 0 && end > start, "file request classifier must exist");
const classifier = new Function(appSource.slice(start, end) + ";return isChatFileCreationRequest;")();

assert.equal(classifier("me gere uma calculadora"), true);
assert.equal(classifier("me crie um jogo da cobrinha"), true);
assert.equal(classifier("crie um arquivo HTML para mim"), true);
assert.equal(classifier("gere um script Python"), true);
assert.equal(classifier("explique como funciona uma calculadora"), false);
assert.equal(classifier("qual é a fórmula da relatividade?"), false);

assert.ok(appSource.includes('const CHAT_FILES_URL = "http://127.0.0.1:47653/v1/chat/files"'));
assert.ok(appSource.includes("fetch(CHAT_FILES_URL"));
assert.ok(appSource.includes("function renderGeneratedFiles"));
assert.ok(appSource.includes("renderGeneratedFiles(bubble,item.files"));
assert.ok(appSource.includes('typeof file.content==="string"&&file.content.trim()'));
assert.ok(appSource.includes("normalized.files=files"));
assert.ok(appSource.includes('new Blob([String(content??"")],{type:'));
assert.ok(appSource.includes("Baixar arquivo"));
assert.ok(appSource.includes("Visualizar código"));

assert.ok(appSource.includes("function buildGeneratedPreviewDocument"));
assert.ok(appSource.includes("function findGeneratedAsset"));
assert.ok(appSource.includes('setAttribute("sandbox","allow-scripts")'));
assert.ok(appSource.includes('frame.srcdoc=buildGeneratedPreviewDocument(selected,files)'));
assert.ok(appSource.includes('script-src \'unsafe-inline\'; style-src \'unsafe-inline\''));
assert.ok(appSource.includes("connect-src 'none'"));
assert.ok(appSource.includes("form-action 'none'"));
assert.ok(appSource.includes('querySelectorAll("script[src]")'));
assert.ok(appSource.includes('querySelectorAll('link[rel~="stylesheet"][href]')'));
assert.ok(appSource.includes('chat-message-generated-files'));
assert.ok(appSource.includes('chat-live-preview-pane'));
assert.ok(appSource.includes('Pré-visualização'));


assert.ok(agentSource.includes("FILE_OUTPUT_SCHEMA"));
assert.ok(agentSource.includes('"required": ["summary", "files"]'));
assert.ok(agentSource.includes('"required": ["filename", "language", "content"]'));
assert.ok(agentSource.includes('request_body["format"] = format_schema'));
assert.ok(agentSource.includes("def ollama_chat_files("));
assert.ok(agentSource.includes("format_schema=FILE_OUTPUT_SCHEMA"));
assert.ok(agentSource.includes('route == "/v1/chat/files"'));

assert.ok(cssSource.includes(".chat-generated-file{"));
assert.ok(cssSource.includes(".chat-generated-file-head{"));
assert.ok(pageSource.includes("app.js?v=structured-files-1"));
assert.ok(pageSource.includes("app.css?v=structured-files-1"));

console.log("Structured file generation frontend contract tests passed.");
