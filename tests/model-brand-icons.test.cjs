const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const script = fs.readFileSync(path.join(root, "assets/model-brand-icons.js"), "utf8");
const page = fs.readFileSync(path.join(root, "pages/store.html"), "utf8");
const asset = fs.readFileSync(path.join(root, "assets/model-brands/black-forest-labs.webp"));

assert.match(script, /bfl:\s*new URL\("\.\/model-brands\/black-forest-labs\.webp", scriptUrl\)\.href/);
assert.match(script, /new MutationObserver/);
assert.match(page, /model-brand-icons\.js\?v=icons-v4-1/);
assert.equal(asset.subarray(0, 4).toString("ascii"), "RIFF");
assert.equal(asset.subarray(8, 12).toString("ascii"), "WEBP");

console.log("Model brand icon integration: OK");
