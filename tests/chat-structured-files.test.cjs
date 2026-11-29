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

assert.match(appSource, /const CHAT_FILES_URL = "http:\/\/127\\.0\\.0\\.1:47653\/v1\/chat\/files"/);
assert.match(appSource, /fetch\\(CHAT_FILES_URL/);
assert.match(appSource, /function renderGeneratedFiles/);
assert.match(appSource, /renderGeneratedFiles\\(bubble,item\\.files/);
assert.match(appSource, /typeof file\\.content==="string"&&file\\.content\\.trim\\(\\)/);
assert.match(appSource, /normalized\\.files=files/);
assert.match(appSource, /new Blob\\(\\[String\\(content\\?\\?""\\)\\]/);
assert.match(appSource, /Baixar arquivo/);
assert.match(appSource, /Visualizar código/);

assert.match(agentSource, /FILE_OUTPUT_SCHEMA/);
assert.match(agentSource, /"required": \\["summary", "files"\\]/);
assert.match(agentSource, /"required": \\["filename", "language", "content"\\]/);
assert.match(agentSource, /"format": format_schema/);
assert.match(agentSource, /def ollama_chat_files\\(/);
assert.match(agentSource, /format_schema=FILE_OUTPUT_SCHEMA/);
assert.match(agentSource, /route == "\/v1\/chat\/files"/);

assert.match(cssSource, /\\.chat-generated-file\\{/);
assert.match(cssSource, /\\.chat-generated-file-head\\{/);
assert.match(pageSource, /app\\.js\\?v=structured-files-1/);
assert.match(pageSource, /app\\.css\\?v=structured-files-1/);

console.log("Structured file generation frontend contract tests passed.");
