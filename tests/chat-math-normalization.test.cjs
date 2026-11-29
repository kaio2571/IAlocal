"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const appSource = fs.readFileSync(path.join(__dirname, "..", "assets", "app.js"), "utf8");
const start = appSource.indexOf("function isChatMathExpression");
const end = appSource.indexOf("function restoreChatMath", start);
assert.ok(start >= 0 && end > start, "chat math normalization helpers must exist");

const context = {};
vm.runInNewContext(
  appSource.slice(start, end) + "\n;globalThis.normalizeChatMath = normalizeChatMath;",
  context
);
const normalize = context.normalizeChatMath;
const fence = String.fromCharCode(96).repeat(3);
const sample = [
  "- [ t' = \\\\gamma(t - \\\\frac{vx}{c^2}) ]",
  "- Where (\\\\gamma = \\\\frac{1}{\\\\sqrt{1 - v^2/c^2}})",
  "Inline: \\\\(E = mc^2\\\\)",
  "Display: $$G_{\\\\mu\\\\nu} = \\\\frac{8\\\\pi G}{c^4}T_{\\\\mu\\\\nu}$$",
  fence + "latex",
  "\\\\[this stays code\\\\]",
  fence
].join("\n");

const result = normalize(sample);
assert.equal(result.equations.length, 4, "four supported equation formats should be extracted");
const bracketEquation = result.equations.find(item => item.expression.startsWith("t' ="));
const parenthesizedEquation = result.equations.find(item => item.expression.startsWith("\\\\gamma ="));
const inlineEquation = result.equations.find(item => item.expression.startsWith("E ="));
const displayEquation = result.equations.find(item => item.expression.startsWith("G_{"));
assert.equal(bracketEquation?.display, true, "square-bracket equation in list should be display math");
assert.equal(parenthesizedEquation?.display, false, "math-like parentheses should become inline math");
assert.equal(inlineEquation?.display, false, "explicit inline delimiters should be inline");
assert.equal(displayEquation?.display, true, "double-dollar delimiters should be display math");
assert.match(result.text, new RegExp(fence + "latex\\\\n\\\\\\\\\\\\[this stays code\\\\\\\\\\\\]\\\\n" + fence), "code fences must remain untouched");

const prose = normalize("A relatividade (uma teoria física) e [uma referência] não são equações.");
assert.equal(prose.equations.length, 0, "ordinary prose and square-bracket text must remain unchanged");

const tick = String.fromCharCode(96);
const codeInline = normalize("Use " + tick + "\\\\(x^2\\\\)" + tick + " literalmente no código.");
assert.equal(codeInline.equations.length, 0, "inline code must not be transformed");

console.log("Chat math normalization tests passed.");
