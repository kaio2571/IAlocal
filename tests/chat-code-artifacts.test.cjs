"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const appSource = fs.readFileSync(path.join(__dirname, "..", "assets", "app.js"), "utf8");
const start = appSource.indexOf("const CHAT_CODE_FORMATS");
const end = appSource.indexOf("function downloadChatCodeFile", start);
assert.ok(start >= 0 && end > start, "chat code artifact helpers must exist");

const context = {};
vm.runInNewContext(
  appSource.slice(start, end) +
    "\n;globalThis.parseChatCodeInfo = parseChatCodeInfo;" +
    "\n;globalThis.sanitizeChatFilename = sanitizeChatFilename;",
  context
);
const parse = context.parseChatCodeInfo;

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

assert.match(appSource, /parser\.renderer\.rules\.fence/);
assert.match(appSource, /attachChatCodeDownloads\(target\)/);
assert.match(appSource, /downloadChatCodeFile\(code\.textContent/);
assert.match(appSource, /role:"system",content:CHAT_SYSTEM_PROMPT/);
assert.match(appSource, /filename=.*index\.html/);

console.log("Chat code artifact tests passed.");
