// SPDX-License-Identifier: GPL-2.0-only
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const CHAT_SOURCE = fs.readFileSync(path.join(__dirname, "..", "assets", "avatar", "avatar-chat.mjs"), "utf8");

const ROOT = path.join(__dirname, "..", "assets", "avatar", "animations");
const EXPECTED = [
  { file: "VRMA_01.vrma", bytes: 1348388, channels: 91, duration: 11.800235748291016 },
  { file: "VRMA_02.vrma", bytes: 854284, channels: 91, duration: 7.266811847686768 },
  { file: "VRMA_03.vrma", bytes: 1335704, channels: 91, duration: 11.68356704711914 },
  { file: "VRMA_04.vrma", bytes: 1108548, channels: 91, duration: 9.600192070007324 },
  { file: "VRMA_05.vrma", bytes: 632316, channels: 53, duration: 9.316852569580078 },
  { file: "VRMA_06.vrma", bytes: 518364, channels: 53, duration: 7.516817092895508 },
  { file: "VRMA_07.vrma", bytes: 771944, channels: 53, duration: 11.516897201538086 }
];

const SETTINGS_SOURCE = fs.readFileSync(
  path.join(__dirname, "..", "assets", "avatar", "avatar-settings.mjs"),
  "utf8"
);
const EXPECTED_LABELS = [
  "Rodar",
  "Sentar e dar um pulo surpreso",
  "Apresentação com V",
  "Shot",
  "Rodar e abrir os braços",
  "Espera",
  "Espera ansioso"
];

function parseVrma(file) {
  const bytes = fs.readFileSync(path.join(ROOT, file));
  assert.ok(bytes.length >= 32, file + ": file must contain a GLB header");
  assert.equal(bytes.readUInt32LE(0), 0x46546c67, file + ": GLB magic is invalid");
  assert.equal(bytes.readUInt32LE(4), 2, file + ": only GLB 2.0 is supported");
  assert.equal(bytes.readUInt32LE(8), bytes.length, file + ": declared GLB length must match the file");

  const jsonLength = bytes.readUInt32LE(12);
  assert.ok(jsonLength > 1 && jsonLength % 4 === 0, file + ": JSON chunk length must be aligned");
  assert.equal(bytes.readUInt32LE(16), 0x4e4f534a, file + ": JSON chunk type is invalid");
  const jsonEnd = 20 + jsonLength;
  assert.ok(jsonEnd + 8 <= bytes.length, file + ": JSON chunk overruns the GLB");
  const document = JSON.parse(bytes.subarray(20, jsonEnd).toString("utf8").trim());

  const binLength = bytes.readUInt32LE(jsonEnd);
  assert.equal(bytes.readUInt32LE(jsonEnd + 4), 0x004e4942, file + ": BIN chunk type is invalid");
  assert.ok(binLength > 0 && binLength % 4 === 0, file + ": BIN chunk length must be aligned");
  assert.equal(jsonEnd + 8 + binLength, bytes.length, file + ": BIN chunk must end at EOF");
  assert.equal(document.asset && document.asset.version, "2.0", file + ": glTF asset version must be 2.0");

  const vrma = document.extensions && document.extensions.VRMC_vrm_animation;
  assert.ok(vrma, file + ": VRMC_vrm_animation extension is missing");
  assert.equal(vrma.specVersion, "1.0", file + ": VRMC_vrm_animation must be version 1.0");
  const humanBones = vrma.humanoid && vrma.humanoid.humanBones;
  assert.ok(humanBones && typeof humanBones === "object", file + ": humanoid rig is missing");
  assert.equal(Object.keys(humanBones).length, 52, file + ": expected 52 humanoid bone mappings");

  const animations = Array.isArray(document.animations) ? document.animations : [];
  assert.equal(animations.length, 1, file + ": expected exactly one animation clip");
  const animation = animations[0];
  assert.equal(animation.name, "animation", file + ": source clip name changed unexpectedly");
  assert.equal(animation.channels.length, EXPECTED.find(item => item.file === file).channels,
    file + ": source animation channel count changed unexpectedly");

  const humanoidNodes = new Set(Object.values(humanBones).map(bone => bone && bone.node));
  const humanoidChannels = animation.channels.filter(channel =>
    channel.target && humanoidNodes.has(channel.target.node)
  );
  assert.equal(humanoidChannels.length, 53, file + ": expected 53 humanoid body channels");
  assert.ok(humanoidChannels.every(channel =>
    channel.target.path === "rotation" ||
    (channel.target.node === humanBones.hips.node && channel.target.path === "translation")
  ), file + ": only humanoid rotations and hips translation are allowed");

  const expressions = vrma.expressions || {};
  assert.equal(Object.keys(expressions.preset || {}).length, 0, file + ": body clips must not replace VRM face expressions");
  assert.equal(Object.keys(expressions.custom || {}).length, 0, file + ": body clips must not replace custom face expressions");
  assert.equal(vrma.lookAt, undefined, file + ": body clips must not replace gaze control");

  const accessors = Array.isArray(document.accessors) ? document.accessors : [];
  const durations = animation.samplers.map(sampler => {
    const input = accessors[sampler.input];
    assert.ok(input && Array.isArray(input.min) && Array.isArray(input.max),
      file + ": animation input accessor must expose a time range");
    return Number(input.max[0]) - Number(input.min[0]);
  });
  const duration = Math.max(...durations);
  assert.ok(Number.isFinite(duration) && duration >= 7 && duration <= 12,
    file + ": duration is outside the expected 7–12 second range");
  assert.ok(Math.abs(duration - EXPECTED.find(item => item.file === file).duration) < 1e-5,
    file + ": duration changed unexpectedly");

  return { bytes: bytes.length, duration, channelCount: animation.channels.length, humanoidChannels: humanoidChannels.length };
}

async function main() {
  const { AVATAR_CHAT_BODY_ANIMATIONS, resolveAvatarChatBodyAnimation } = await import(
    "../assets/avatar/avatar-animation-controller.mjs"
  );
  assert.equal(AVATAR_CHAT_BODY_ANIMATIONS.length, 7);
  assert.equal(resolveAvatarChatBodyAnimation("idle", "idle", "neutral").id, "vrma-06");
  assert.equal(resolveAvatarChatBodyAnimation("thinking", "idle", "neutral").id, "vrma-06");
  assert.equal(resolveAvatarChatBodyAnimation("generating", "idle", "neutral").id, "vrma-07");
  assert.equal(resolveAvatarChatBodyAnimation("idle", "preparing", "neutral").id, "vrma-06");
  assert.equal(resolveAvatarChatBodyAnimation("idle", "speaking", "neutral").id, "vrma-05");
  assert.equal(resolveAvatarChatBodyAnimation("idle", "draining", "neutral").id, "vrma-05");
  assert.equal(resolveAvatarChatBodyAnimation("idle", "speaking", "surprise").id, "vrma-02");
  assert.equal(resolveAvatarChatBodyAnimation("idle", "idle", "surprise").id, "vrma-02");
  assert.equal(resolveAvatarChatBodyAnimation("idle", "speaking", "joy").id, "vrma-03");
  assert.equal(resolveAvatarChatBodyAnimation("error", "idle", "neutral"), null);
  assert.equal(resolveAvatarChatBodyAnimation("idle", "error", "neutral"), null);

  assert.ok(CHAT_SOURCE.includes("avatar-animation-controller.mjs?v=0.1.0"));
  assert.ok(CHAT_SOURCE.includes("function loadChatBodyAnimation"));
  assert.ok(CHAT_SOURCE.includes("function syncChatBodyAnimation"));
  assert.ok(CHAT_SOURCE.includes("renderer.playAnimation(result.clip"));
  assert.ok(CHAT_SOURCE.includes("syncChatBodyAnimation();"));
  assert.ok(CHAT_SOURCE.includes("stopChatBodyAnimation();"));

  const actualLabels = Array.from(
    SETTINGS_SOURCE.matchAll(/id: 'vrma-\d{2}', label: '([^']+)', file: 'VRMA_\d{2}\.vrma'/g),
    match => match[1]
  );
  assert.deepEqual(actualLabels, EXPECTED_LABELS,
    "the seven VRMA identifiers must keep the maintainer-confirmed action labels in order");

  const actual = fs.readdirSync(ROOT).filter(file => /\.vrma$/i.test(file)).sort();
  const expected = EXPECTED.map(item => item.file).sort();
  assert.deepEqual(actual, expected, "the bundled library must contain only the seven current VRMA uploads");

  let totalBytes = 0;
  for (const item of EXPECTED) {
    const result = parseVrma(item.file);
    assert.equal(result.bytes, item.bytes, item.file + ": upload bytes must be preserved");
    totalBytes += result.bytes;
  }
  assert.equal(totalBytes, 6569548, "the complete seven-clip library size must remain stable");
  console.log("Seven bundled VRMA clips passed GLB, version, humanoid, track, duration and integrity checks.");
}

main().catch(error => { console.error(error); process.exitCode = 1; });
