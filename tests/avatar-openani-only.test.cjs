/* SPDX-License-Identifier: GPL-2.0-only */
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.join(__dirname, "..");
const AVATAR_ROOT = path.join(ROOT, "assets", "avatar");

function walk(directory) {
  if (!fs.existsSync(directory)) return [];
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    const target = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(target) : [target];
  });
}

function read(relativePath) {
  return fs.readFileSync(path.join(ROOT, relativePath), "utf8");
}

const avatarFiles = walk(AVATAR_ROOT);
const vrmaFiles = avatarFiles.filter(file => /\.vrma$/i.test(file));
assert.deepEqual(
  vrmaFiles.map(file => path.relative(ROOT, file)),
  [],
  "the seven bundled VRMA clips must be removed from the project"
);
assert.equal(
  fs.existsSync(path.join(AVATAR_ROOT, "avatar-animation-controller.mjs")),
  false,
  "the legacy seven-clip motion selector must be removed"
);

const setup = read("pages/setup.html");
const chat = read("pages/chat.html");
const settings = read("assets/avatar/avatar-settings.mjs");
const chatModule = read("assets/avatar/avatar-chat.mjs");
const renderer = read("assets/avatar/avatar-renderer.mjs");
const stylesheet = read("assets/avatar/avatar.css");
const docs = read("docs/floating-avatar-integration.md");
const notices = read("THIRD_PARTY_NOTICES.md");

for (const [label, source] of [
  ["setup page", setup],
  ["chat page", chat],
  ["avatar settings module", settings],
  ["avatar chat module", chatModule],
  ["avatar stylesheet", stylesheet]
]) {
  assert.doesNotMatch(source, /avatar-animation-library|avatarAnimationButtons|avatarAnimationLoop|avatarAnimationStopButton|avatarAnimationDescription/,
    label + " must not expose the seven-animation UI");
  assert.doesNotMatch(source, /@pixiv\/three-vrm-animation|avatar-animation-controller\.mjs|VRMA_0[1-7]/,
    label + " must not reference the removed VRMA assets or runtime");
}

assert.doesNotMatch(chatModule, /resolveAvatarChatBodyAnimation|loadChatBodyAnimation|syncChatBodyAnimation|stopChatBodyAnimation|bodyAnimationCache|vrma-fallback/,
  "Chat must not try to load a bundled body clip when OpenANI is unavailable");
assert.doesNotMatch(renderer, /VRMAnimationLoaderPlugin|createVRMAnimationClip|THREE\.AnimationMixer|vrmaRuntimePromise|loadAnimation\(|playAnimation\(|stopAnimation\(|clearAnimation\(/,
  "the renderer must not retain the removed VRMA loader/mixer pipeline");
assert.doesNotMatch(docs, /VRMA_0[1-7]|Biblioteca VRMA|fallback VRMA|seven VRMA/i,
  "documentation must describe the OpenANI-only motion path");
assert.doesNotMatch(notices, /@pixiv\/three-vrm-animation/,
  "the removed three-vrm-animation dependency notice must be removed");

assert.match(chatModule, /AvatarSessionCoordinator/,
  "OpenANI session coordination must remain enabled");
assert.match(chatModule, /renderer\.setLivePose\(pose\)/,
  "OpenANI body poses must still reach the VRM renderer");
assert.match(chatModule, /scheduleOpenAniGesture/,
  "semantic OpenANI gestures must remain routed");
assert.match(chatModule, /composeAvatarFacePose/,
  "facial expression composition must remain independent from body clips");
assert.match(chatModule, /OpenANI indisponível/,
  "the UI must report when the generative runtime cannot start");
assert.match(settings, /avatarVoiceSync/,
  "voice synchronization settings must remain available");

console.log("OpenANI-only avatar motion contract passed; bundled VRMA assets and UI are absent.");
