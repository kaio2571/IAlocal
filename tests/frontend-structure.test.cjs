"use strict";
// Limites da estrutura modular: imports válidos, sem ciclos, e cada página só com o que usa.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { SCRIPTS } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const assets = path.join(root, "assets");
const graph = new Map();
const exportsOf = new Map();

for (const file of SCRIPTS) {
  const source = fs.readFileSync(path.join(assets, file), "utf8");
  exportsOf.set(file, new Set([...source.matchAll(/^export (?:async )?(?:function|const|let|class) ([\w$]+)/gm)].map(match => match[1])));
  graph.set(file, [...source.matchAll(/^import\s*\{([^}]*)\}\s*from\s*"([^"]+)";/gm)].map(match => ({
    names: match[1].split(",").map(name => name.trim()).filter(Boolean),
    target: path.posix.join(path.posix.dirname(file), match[2])
  })));
  assert.match(source, /^\/\/ \S/, file + " must start with a one-line description of its responsibility");
}

for (const [file, imports] of graph) {
  for (const { names, target } of imports) {
    assert.ok(exportsOf.has(target), file + " imports a missing module: " + target);
    for (const name of names) assert.ok(exportsOf.get(target).has(name), file + " imports " + name + ", not exported by " + target);
    assert.ok(!target.startsWith("js/pages/"), file + " must not depend on a page entry: " + target);
    if (file.startsWith("js/core/")) assert.ok(target.startsWith("js/core/"), "core modules must not depend on features: " + file + " -> " + target);
  }
}

const finished = new Set();
for (const file of SCRIPTS) {
  (function visit(current, trail) {
    assert.ok(!trail.includes(current), "circular import: " + [...trail, current].join(" -> "));
    if (finished.has(current)) return;
    for (const { target } of graph.get(current)) visit(target, [...trail, current]);
    finished.add(current);
  })(file, []);
}

const entry = fs.readFileSync(path.join(assets, "app.js"), "utf8");
const loaders = new Map([...entry.matchAll(/^\s*(\w+):\(\)=>import\("\.\/([^"]+)"\)/gm)].map(match => [match[1], match[2]]));
assert.equal(loaders.size, 14, "every page mounted by the shared entry point must have a loader");
for (const [page, file] of loaders) assert.ok(exportsOf.get(file)?.has("mountPage"), page + " loader must export mountPage");

const pages = ["index.html", ...fs.readdirSync(path.join(root, "pages")).map(name => "pages/" + name)];
for (const file of pages) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  for (const match of html.matchAll(/(?:href|src)="((?:\.\.\/)?assets\/[^"?]+)/g)) {
    assert.ok(fs.existsSync(path.join(root, path.dirname(file), match[1])), file + " references a missing asset: " + match[1]);
  }
}

execFileSync(process.execPath, [path.join(root, "scripts", "sync-frontend.mjs"), "--check"], { stdio: "pipe" });
console.log("Frontend module structure tests passed.");
