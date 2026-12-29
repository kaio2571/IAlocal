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
  // Use the real renderer methods without allocating WebGL or loading a VRM.
  const fs = require("node:fs");
  const path = require("node:path");
  const vm = require("node:vm");
  const source = fs.readFileSync(path.join(__dirname, "../assets/avatar/avatar-renderer.mjs"), "utf8")
    .replace(/^import .*;$/gm, "").replace("export class AvatarRenderer", "class AvatarRenderer");
  const Renderer = vm.runInNewContext(source + "\nAvatarRenderer", {
    normalizeOpenAniFace, normalizeOpenAniRotations, mapOpenAniFaceToVrm
  });
  const renderer = Object.create(Renderer.prototype);
  const resets = [];
  const applied = [];
  Object.assign(renderer, {
    loaded: true, liveBonePose: new Map(), liveFacePose: new Map(),
    vrm: { humanoid: {
      getNormalizedBoneNode: name => name === "head" ? {} : null,
      resetNormalizedPose: () => resets.push(true),
      setNormalizedPose: pose => applied.push(pose)
    }},
    renderOnce() {}
  });
  assert.equal(renderer.setLivePose({ rotations: { head: [0, 0.6, 0, 0.8] } }).boneCount, 1);
  const valid = renderer.liveBonePose.get("head");
  assert.equal(renderer.setLivePose({ rotations: { head: [0, 0, 0, 0] },
    face: { jawOpen: 0.6 } }).boneCount, 0, "invalid frame must not satisfy readiness");
  assert.deepEqual(renderer.liveBonePose.get("head"), valid, "last valid body pose must survive invalid frame");
  assert.equal(renderer.liveFacePose.get("jawOpen"), 0.6);
  assert.equal(resets.length, 1, "invalid frame must not reset the humanoid to T-pose");
  assert.equal(applied.length, 1);
  renderer.clearLiveFacePose();
  assert.equal(renderer.liveFacePose.size, 0, "face overlay can be cleared on stream loss");
  assert.deepEqual(renderer.liveBonePose.get("head"), valid, "voice fallback must retain body pose");
  assert.equal(renderer.clearLivePose(), true);
  assert.equal(renderer.liveBonePose.size, 0, "explicit cleanup still clears the pose");

  console.log("OpenANI live-motion validation and ARKit-to-VRM mapping tests passed.");
}

main().catch(error => { console.error(error); process.exitCode = 1; });
