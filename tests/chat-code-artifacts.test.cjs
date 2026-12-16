"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const appSource = fs.readFileSync(path.join(__dirname, "..", "assets", "app.js"), "utf8");
const fileCardsCss = fs.readFileSync(path.join(__dirname, "..", "assets", "chat-file-cards.css"), "utf8");
const appCss = fs.readFileSync(path.join(__dirname, "..", "assets", "app.css"), "utf8");
const start = appSource.indexOf("const CHAT_CODE_FORMATS");
const end = appSource.indexOf("// Chat response renderer", start);
assert.ok(start >= 0 && end > start, "chat code artifact helpers must exist");

const context = {};
vm.runInNewContext(
  appSource.slice(start, end) +
    "\n;globalThis.parseChatCodeInfo = parseChatCodeInfo;" +
    "\n;globalThis.inferChatCodeDetails = inferChatCodeDetails;" +
    "\n;globalThis.chatCodeLanguage = chatCodeLanguage;" +
    "\n;globalThis.extractChatCodeArtifacts = extractChatCodeArtifacts;" +
    "\n;globalThis.extractChatArtifactSummary = extractChatArtifactSummary;",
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






assert.match(appSource, /CHAT_FILES_URL/);
assert.match(appSource, /function renderGeneratedFiles/);
assert.match(appSource, /downloadChatCodeFile\(file\.content/);
assert.match(appSource, /if\(fileRequested\)/);

assert.ok(appSource.includes('fileMeta.className="chat-code-file-meta"'), "Markdown code cards must show a dedicated file metadata row");
assert.ok(appSource.includes('fileKind.className="chat-code-file-kind"'), "Markdown code cards must identify the extension with a compact badge");
assert.ok(appSource.includes('fileLanguage.className="chat-code-file-language"'), "Markdown code cards must show the language and line count");
assert.ok(appSource.includes('actions.className="chat-code-actions"'), "Markdown code card actions must use their own aligned action group");
assert.ok(appSource.includes("chat-code-action-preview"), "HTML Markdown cards must expose a consistently sized preview action");
assert.ok(appSource.includes("chat-code-action-download"), "Markdown cards must expose a consistently sized download action");
const lucideStart = appSource.indexOf("const LUCIDE_PATHS");
const lucideEnd = appSource.indexOf("const NAV_ICONS", lucideStart);
assert.ok(lucideStart >= 0 && lucideEnd > lucideStart, "the local Lucide icon source must be present");
const lucideContext = {};
vm.runInNewContext(appSource.slice(lucideStart, lucideEnd) + "\n;globalThis.renderLucideSvg = lucideSvg; globalThis.iconPaths = LUCIDE_PATHS;", lucideContext);
const eyeIcon = lucideContext.renderLucideSvg("eye", "chat-code-action-icon-svg");
const downloadIcon = lucideContext.renderLucideSvg("download", "chat-code-action-icon-svg");
assert.equal((eyeIcon.match(/<svg/g) || []).length, 1, "Visualizar must render exactly one Lucide SVG");
assert.equal((downloadIcon.match(/<svg/g) || []).length, 1, "Download must render exactly one Lucide SVG");
assert.ok(eyeIcon.includes('d="M2.062 12.348') && eyeIcon.includes('<circle cx="12" cy="12" r="3"/>'), "the eye icon must match the pinned Lucide 1.85.0 source");
assert.ok(appSource.includes('previewIcon.innerHTML=lucideSvg("eye","chat-code-action-icon-svg")'), "Markdown preview must use the local Lucide eye icon");
assert.ok(appSource.includes('downloadIcon.innerHTML=lucideSvg("download","chat-code-action-icon-svg")'), "Markdown download must use the local Lucide download icon");
assert.ok(appSource.includes('openIcon.innerHTML=lucideSvg("eye","chat-code-action-icon-svg")'), "Structured file actions must use the same local Lucide eye icon");
assert.ok(!appSource.includes('previewIcon.textContent="↗"') && !appSource.includes('downloadIcon.textContent="↓"'), "file action buttons must not use improvised Unicode icon glyphs");
assert.ok(!fileCardsCss.includes('content:"◉"'), "the preview button must not synthesize a second icon with a CSS pseudo-element");
assert.ok(!appCss.includes('.chat-generated-file-select::before{content:"↗"'), "the shared stylesheet must not inject a legacy diagonal arrow into generated-file action buttons");
assert.ok(fileCardsCss.includes(".chat-code-action-icon-svg{"), "Lucide SVGs must have one consistent icon sizing rule");

const extract = context.extractChatCodeArtifacts;
const extractSummary = context.extractChatArtifactSummary;
const fence = String.fromCharCode(96).repeat(3);
const calculatorResponse = [
  "Claro! Aqui está a calculadora solicitada em calculadora.html:",
  "",
  fence + 'html filename="calculadora.html"',
  "<!doctype html><html><body><main>Calculadora</main></body></html>",
  fence,
  "",
  "Salve o arquivo e abra no navegador."
].join("\n");
const calculatorFiles = extract(calculatorResponse);
assert.equal(calculatorFiles.length,1);
assert.equal(calculatorFiles[0].filename,"calculadora.html");
assert.equal(calculatorFiles[0].language,"html");
assert.match(calculatorFiles[0].content,/Calculadora/);
assert.equal(extractSummary(calculatorResponse),"Claro! Aqui está a calculadora solicitada em calculadora.html: Salve o arquivo e abra no navegador.");

const webProject = [
  "Arquivos do projeto:",
  fence + 'html filename="index.html"',
  '<link rel="stylesheet" href="styles.css"><script src="app.js"></script>',
  fence,
  fence + 'css filename="styles.css"',
  "body { margin: 0; }",
  fence,
  fence + 'javascript filename="app.js"',
  "document.body.dataset.ready = 'yes';",
  fence
].join("\n");
const webFiles=extract(webProject);
assert.equal(JSON.stringify(webFiles.map(file=>file.filename)),JSON.stringify(["index.html","styles.css","app.js"]));
assert.equal(JSON.stringify(webFiles.map(file=>file.language)),JSON.stringify(["html","css","javascript"]));

const inferred=extract("Crie a página calculadora.html agora.\n\n"+fence+"html\n<h1>Ok</h1>\n"+fence);
assert.equal(inferred[0].filename,"calculadora.html");
assert.equal(extract("Explicação de matemática:\n"+fence+"math\nx^2\n"+fence).length,0);
assert.equal(extract("Exemplo de texto:\n"+fence+"text\ntexto ilustrativo\n"+fence).length,0);
assert.equal(extract("Comando simples:\n"+fence+"bash\necho oi\n"+fence).length,1);
assert.equal(extract("Sem blocos de código.").length,0);
const duplicateFiles=extract([
  fence+'html filename="app.html"',
  "<h1>A</h1>",
  fence,
  fence+'html filename="app.html"',
  "<h1>B</h1>",
  fence
].join("\n"));
assert.equal(JSON.stringify(duplicateFiles.map(file=>file.filename)),JSON.stringify(["app.html","app-2.html"]));

console.log("Chat code artifact tests passed.");
