"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const appSource = fs.readFileSync(path.join(__dirname, "..", "assets", "app.js"), "utf8");
const start = appSource.indexOf("const CHAT_CODE_FORMATS");
const end = appSource.indexOf("// Chat response renderer", start);
assert.ok(start >= 0 && end > start, "chat code artifact helpers must exist");

const context = {};
vm.runInNewContext(
  appSource.slice(start, end) +
    "\n;globalThis.parseChatCodeInfo = parseChatCodeInfo;" +
    "\n;globalThis.inferChatCodeDetails = inferChatCodeDetails;" +
    "\n;globalThis.chatCodeLanguage = chatCodeLanguage;",
  context
);
const parse = context.parseChatCodeInfo;
const infer = context.inferChatCodeDetails;

const chatCodeLanguage = context.chatCodeLanguage;
assert.equal(chatCodeLanguage({getAttribute: () => null, classList: ["language-math"]}), "math");
assert.equal(chatCodeLanguage({getAttribute: () => "html filename='index.html'", classList: ["language-html"]}), "html");

const html = parse('html filename="calculadora.html"', 0);
assert.equal(html.language, "html");
assert.equal(html.filename, "calculadora.html");
assert.equal(html.mimeType, "text/html;charset=utf-8");

const python = parse("python title='app.py'", 0);
assert.equal(python.filename, "app.py");
assert.equal(python.mimeType, "text/x-python;charset=utf-8");

const javascript = parse("javascript filename=main", 0);
assert.equal(javascript.filename, "main.js");

const rust = parse("rust", 1);
assert.equal(rust.filename, "codigo-2.rs");

const unknown = parse("brainfuck", 0);
assert.equal(unknown.filename, "codigo.txt");
assert.equal(unknown.mimeType, "text/plain;charset=utf-8");

const unsafeName = parse('html filename="../my:evil.html"', 0);
assert.equal(unsafeName.filename, "my_evil.html");
assert.ok(!unsafeName.filename.includes("/"));
assert.ok(!unsafeName.filename.includes(":"));

const paragraph = {
  textContent: "Basta salvar o código abaixo como calculadora.html e abrir no navegador.",
  matches: selector => selector.split(",").includes("p")
};
const htmlCode = {
  getAttribute: () => null,
  classList: ["language-html"]
};
const htmlPre = {previousElementSibling: paragraph};
assert.equal(infer(htmlCode, htmlPre, 0).filename, "calculadora.html");

const pythonHeading = {
  textContent: "Calculadora em Python (linha de comando)",
  matches: selector => selector.split(",").includes("h3")
};
const pythonCode = {
  getAttribute: () => null,
  classList: ["language-python"]
};
const pythonPre = {previousElementSibling: pythonHeading};
assert.equal(infer(pythonCode, pythonPre, 0).filename, "calculadora.py");

assert.match(appSource, /parser\.renderer\.rules\.fence/);
assert.match(appSource, /querySelectorAll\("pre > code"\)/);
assert.match(appSource, /CHAT_NON_FILE_CODE_LANGUAGES\.has\(chatCodeLanguage\(code\)\)/);
assert.match(appSource, /preview\.className="chat-code-preview"/);
assert.match(appSource, /previewLabel\.textContent="Mostrar código"/);
assert.match(appSource, /attachChatCodeDownloads\(target\)/);
assert.match(appSource, /downloadChatCodeFile\(code\.textContent/);
assert.match(appSource, /role:"system",content:CHAT_SYSTEM_PROMPT/);
assert.match(appSource, /filename=.*index\.html/);
assert.match(appSource, /try\{restoreChatMath\(target,equations\);\}catch/);





const retryStart = appSource.indexOf("const CHAT_FILE_REPAIR_PROMPT");
const retryEnd = appSource.indexOf("const CHAT_SYSTEM_PROMPT", retryStart);
assert.ok(retryStart >= 0 && retryEnd > retryStart, "automatic file retry helpers must exist");
const retryContext = {};
vm.runInNewContext(
  'const CHAT_NON_FILE_CODE_LANGUAGES = new Set(["math","latex","tex","formula"]);\n' +
  appSource.slice(retryStart, retryEnd) +
  "\n;globalThis.isChatFileCreationRequest = isChatFileCreationRequest;" +
  "\n;globalThis.hasChatDownloadableCodeBlock = hasChatDownloadableCodeBlock;" +
  "\n;globalThis.CHAT_FILE_REPAIR_PROMPT = CHAT_FILE_REPAIR_PROMPT;",
  retryContext
);
const isFileRequest = retryContext.isChatFileCreationRequest;
const hasFileBlock = retryContext.hasChatDownloadableCodeBlock;
const fenceForRetryTest = String.fromCharCode(96).repeat(3);
assert.equal(isFileRequest("crie um codigo de jogo da cobrinha"), true);
assert.equal(isFileRequest("gere uma calculadora em HTML"), true);
assert.equal(isFileRequest("explique como funciona a relatividade"), false);
assert.equal(hasFileBlock("Claro! Salve como snake_game.html."), false);
assert.equal(hasFileBlock(fenceForRetryTest+"math\nE=mc^2\n"+fenceForRetryTest), false);
assert.equal(hasFileBlock(fenceForRetryTest+"html filename=\"snake_game.html\"\n<!doctype html>\n"+fenceForRetryTest), true);
assert.equal(hasFileBlock("~~~python\ndef main(): pass\n~~~"), true);
assert.match(retryContext.CHAT_FILE_REPAIR_PROMPT, /conteúdo real, completo e funcional/);
assert.match(appSource, /Solicitando automaticamente o conteúdo completo/);
assert.match(appSource, /620000/);
const chatPage = fs.readFileSync(path.join(__dirname, "..", "pages", "chat.html"), "utf8");
assert.match(chatPage, /app\\.js\\?v=chat-files-4/);
assert.match(chatPage, /app\\.css\\?v=chat-files-4/);

console.log("Chat code artifact tests passed.");
