"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const integration = fs.readFileSync(path.join(root, "assets/avatar/avatar-integration.js"), "utf8");
const stylesheet = fs.readFileSync(path.join(root, "assets/avatar/avatar.css"), "utf8");
const chat = fs.readFileSync(path.join(root, "pages/chat.html"), "utf8");

assert.match(integration, /document\.body\.dataset\.page!==\"chat\"/);
assert.match(integration, /sandbox=\"allow-scripts\"/);
assert.doesNotMatch(integration, /allow-same-origin/);
assert.match(integration, /indexedDB\.open/);
assert.match(integration, /f\.size>100\*1024\*1024/);
assert.match(integration, /response\.clone\(\)/);
assert.match(integration, /\/v1\/chat\/stream/);
assert.match(integration, /frame\.srcdoc=prepare\(s\)/);
assert.match(integration, /HTML V9 de origem confiável/);
assert.match(integration, /ialocal-avatar-jaw/);
assert.match(stylesheet, /#ialocalAvatarDock/);
assert.match(chat, /assets\/avatar\/avatar\.css/);
assert.match(chat, /assets\/avatar\/avatar-integration\.js/);

console.log("Floating avatar integration contract tests passed.");
