/* SPDX-License-Identifier: GPL-2.0-only */
"use strict";

const assert = require("node:assert/strict");

async function main() {
  const {
    OPENANI_ARKIT_CHANNELS,
    normalizeOpenAniFace,
    mapOpenAniFaceToVrm,
    normalizeOpenAniRotations
  } = await import("../assets/avatar/avatar-live-motion.mjs");

  assert.equal(OPENANI_ARKIT_CHANNELS.length, 52);
  assert.equal(new Set(OPENANI_ARKIT_CHANNELS).size, 52);

  const face = normalizeOpenAniFace({
    jawOpen: 0.8, mouthFunnel: 0.9, mouthPucker: 0.4,
    mouthStretchLeft: 0.7, mouthSmileLeft: 0.8, mouthSmileRight: 0.6,
    eyeBlinkLeft: 0.5, eyeBlinkRight: 0.3, tongueOut: 2,
    notAnArkitChannel: 0.8, noseSneerLeft: Number.NaN
  });
  assert.equal(face.jawOpen, 0.8);
  assert.equal(face.tongueOut, 1);
  assert.equal("notAnArkitChannel" in face, false);
  assert.equal("noseSneerLeft" in face, false);

  const mapped = mapOpenAniFaceToVrm(face);
  assert.equal(mapped.blink, 0.3);
  assert.equal(mapped.blinkLeft, 0.5);
  assert.equal(mapped.blinkRight, 0.3);
  assert.ok(mapped.happy > 0);
  const activeVisemes = ["aa", "ih", "ou", "ee", "oh"].filter(name => (mapped[name] || 0) > 0);
  assert.ok(activeVisemes.length <= 2, "only the two strongest visemes may be active");
  assert.ok(activeVisemes.reduce((sum, name) => sum + mapped[name], 0) <= 1.000001);

  const empty = mapOpenAniFaceToVrm(null);
  assert.equal(empty.happy, 0);
  assert.equal(empty.blinkLeft, 0);
  assert.equal(["aa", "ih", "ou", "ee", "oh"].filter(name => (empty[name] || 0) > 0).length, 0);

  const rotations = normalizeOpenAniRotations({
    head: [0, 0, 0, 2], chest: [0, 0.6, 0, 0.8], hips: [0, 0, 0, 0],
    unknownBone: [0, 0, 0, 1], leftHand: [0, Infinity, 0, 1],
    neck: [0, 0, 0], rightHand: ["0", 0, 0, 1]
  }, name => ["head", "chest", "hips", "leftHand", "neck", "rightHand"].includes(name));

  assert.deepEqual([...rotations.keys()], ["head", "chest"]);
  assert.deepEqual(rotations.get("head"), [0, 0, 0, 1]);
  assert.ok(Math.abs(Math.hypot(...rotations.get("chest")) - 1) < 1e-12);
  assert.equal(normalizeOpenAniRotations({ head: [0, 0, 0, 1] }, null).size, 0);
  console.log("OpenANI live-motion validation and ARKit-to-VRM mapping tests passed.");
}

main().catch(error => { console.error(error); process.exitCode = 1; });
