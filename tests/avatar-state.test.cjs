// SPDX-License-Identifier: GPL-2.0-only
"use strict";

const assert = require("node:assert/strict");

async function main() {
  const {
    sanitizeAgentFacePose,
    resolveAvatarFaceState,
    composeAvatarFacePose,
    inspectAvatarFacePose,
    isAvatarEngaged,
    resolveAvatarGazeTarget,
    resolveAvatarDockPosition
  } = await import("../assets/avatar/avatar-state.mjs");

  const available = new Set([
    "mouthsmileleft", "browinnerup", "jawopen", "mouthfunnel",
    "eyelookupleft", "eyelookupright", "mouthfrownleft", "mouthfrownright"
  ]);

  const clean = sanitizeAgentFacePose({
    mouthSmileLeft: 0.72,
    browInnerUp: 1.4,
    jawOpen: 0.9,
    eyeLookUpLeft: 0.8,
    unknownChannel: 0.5,
    mouthFrownLeft: "0.4"
  }, available);
  assert.deepEqual(clean, { mouthsmileleft: 0.72, browinnerup: 1 });

  assert.equal(resolveAvatarFaceState("thinking", "idle"), "thinking");
  assert.equal(resolveAvatarFaceState("generating", "speaking"), "generating_and_speaking");
  assert.equal(resolveAvatarFaceState("generating", "preparing"), "generating_and_preparing_speech");
  assert.equal(resolveAvatarFaceState("thinking", "preparing"), "thinking_and_preparing_speech");
  assert.equal(resolveAvatarFaceState("idle", "speaking"), "speaking");
  assert.equal(resolveAvatarFaceState("generating", "error"), "error");
  assert.equal(resolveAvatarFaceState("idle", "idle"), "idle");

  assert.equal(isAvatarEngaged("generating", "idle"), true);
  assert.equal(isAvatarEngaged("idle", "speaking"), true);
  assert.equal(isAvatarEngaged("idle", "idle"), false);
  assert.deepEqual(resolveAvatarGazeTarget({
    generationState: "generating", speechState: "idle",
    pointer: { x: 0, y: 0 }, avatarRect: { left: 100, top: 100, width: 160, height: 180 },
    followCursor: true, cursorEnabled: true
  }), { x: 0, y: 0, mode: "attentive" },
  "the avatar must look directly toward the viewer throughout generation");
  assert.deepEqual(resolveAvatarGazeTarget({
    generationState: "idle", speechState: "idle",
    pointer: { x: 180, y: 190 }, avatarRect: { left: 100, top: 100, width: 160, height: 180 },
    followCursor: true, cursorEnabled: true
  }), { x: 0, y: 0, mode: "cursor" },
  "a pointer at the face center should produce a centered gaze");
  assert.deepEqual(resolveAvatarGazeTarget({
    generationState: "idle", speechState: "idle",
    pointer: { x: 260, y: 280 }, avatarRect: { left: 100, top: 100, width: 160, height: 180 },
    followCursor: true, cursorEnabled: false
  }), { x: 0, y: 0, mode: "forward" },
  "controls focus must suppress cursor tracking");
  const safeDock = resolveAvatarDockPosition({
    viewportWidth: 800, viewportHeight: 600, width: 160, height: 180,
    bounds: { left: 200, top: 50, right: 790, bottom: 590 },
    obstacles: [{ left: 200, top: 400, right: 790, bottom: 500, weight: 12 }],
    padding: 8, gap: 8
  });
  assert.ok(safeDock.x >= 200 && safeDock.x + 160 <= 790);
  assert.ok(safeDock.y >= 50 && safeDock.y + 180 <= 590);
  assert.notEqual(safeDock.slot, "bottom-right",
    "the dock must move away from a blocked chat-composer area");
  assert.equal(safeDock.overlapArea, 0,
    "a clear position should be preferred over overlapping controls");

  const pose = composeAvatarFacePose({
    generationState: "generating",
    speechState: "speaking",
    agentPose: { mouthSmileLeft: 0.64, jawOpen: 0.95, unknown: 0.8 },
    audioLevel: 0.5,
    mouthGain: 1,
    voiceSync: true,
    availableChannels: available
  });
  assert.equal(pose.mouthsmileleft, 0.64, "Agent expression must coexist with speech motion");
  assert.equal(pose.jawopen, 0.26, "jaw motion must come from the PCM envelope, not the Agent pose");
  assert.equal(pose.mouthfunnel, 0.06);
  assert.equal(pose.browinnerup, 0.12, "generation state must remain visible during simultaneous speech");
  assert.equal("unknown" in pose, false);
  assert.equal(inspectAvatarFacePose(pose, available).valid, true);

  const invalid = inspectAvatarFacePose({ mouthsmileleft: 1.2, invented: 0.4 }, available);
  assert.equal(invalid.valid, false);
  assert.deepEqual(invalid.unknownChannels, ["invented"]);
  assert.deepEqual(invalid.invalidValues, ["mouthsmileleft"]);

  const speechFailurePose = composeAvatarFacePose({
    generationState: "idle",
    speechState: "error",
    availableChannels: available
  });
  assert.equal(speechFailurePose.browinnerup, 0.38, "speech errors should resolve to the explicit error face state");
  assert.equal(speechFailurePose.mouthfrownleft, 0.24);

  const withoutVoiceSync = composeAvatarFacePose({
    generationState: "idle",
    speechState: "speaking",
    audioLevel: 1,
    voiceSync: false,
    availableChannels: available
  });
  assert.equal("jawopen" in withoutVoiceSync, false);
  console.log("Avatar face-state and speech coordination tests passed.");
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
