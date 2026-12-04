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
    resolveAvatarDockPosition,
    AVATAR_PREVIEW_STAGES,
    AVATAR_EXPRESSION_MODES,
    resolveAvatarExpression,
    resolveAvatarPreviewStage,
    FACE_STATE_POSES
  } = await import("../assets/avatar/avatar-state.mjs");

  const available = new Set([
    "mouthsmileleft", "browinnerup", "jawopen", "mouthfunnel",
    "eyelookupleft", "eyelookupright", "mouthfrownleft", "mouthfrownright",
    "mouthsmileright", "cheeksquintleft", "cheeksquintright",
    "browdownleft", "browdownright", "eyewideleft", "eyewideright",
    "browouterupleft", "browouterupright", "nosesneerleft", "nosesneerright",
    "mouthpressleft", "mouthpressright"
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
  assert.equal(resolveAvatarFaceState("thinking", "speaking"), "thinking_and_speaking");
  assert.equal(resolveAvatarFaceState("thinking", "draining"), "thinking_and_speaking");
  assert.equal(resolveAvatarFaceState("generating", "preparing"), "generating_and_preparing_speech");
  assert.equal(resolveAvatarFaceState("thinking", "preparing"), "thinking_and_preparing_speech");
  assert.equal(resolveAvatarFaceState("idle", "speaking"), "speaking");
  assert.equal(resolveAvatarFaceState("generating", "error"), "error");
  assert.equal(resolveAvatarFaceState("idle", "idle"), "idle");

  assert.deepEqual(AVATAR_EXPRESSION_MODES, ["neutral", "joy", "curiosity", "surprise", "sadness", "anger"]);
  for (const mode of AVATAR_EXPRESSION_MODES) {
    assert.ok(FACE_STATE_POSES[mode], "every Agent expression must resolve to an existing preset: " + mode);
  }
  assert.equal(resolveAvatarExpression("JOY"), "joy");
  assert.equal(resolveAvatarExpression("curiosity"), "curiosity");
  for (const invalid of ["mouthSmileLeft", "thinking", "generating", "joy_speaking", null, {}]) {
    assert.equal(resolveAvatarExpression(invalid), "neutral", "unapproved expression must fail closed");
  }

  assert.equal(resolveAvatarPreviewStage("idle", "idle", "joy").id, "joy");
  assert.equal(resolveAvatarPreviewStage("idle", "speaking", "joy").id, "joy_speaking");
  assert.equal(resolveAvatarPreviewStage("idle", "draining", "surprise").id, "surprise_speaking");
  assert.equal(resolveAvatarPreviewStage("thinking", "preparing", "sadness").id, "thinking_preparing");
  assert.equal(resolveAvatarPreviewStage("generating", "speaking", "anger").id, "generating_speaking");
  assert.equal(resolveAvatarPreviewStage("error", "idle", "joy").id, "error");
  assert.equal(resolveAvatarPreviewStage("idle", "error", "joy").id, "error");

  const previewIds = AVATAR_PREVIEW_STAGES.map(stage => stage.id);
  assert.equal(previewIds.length, 20, "all face and speech preview stages must be declared");
  assert.equal(new Set(previewIds).size, previewIds.length, "preview stage IDs must be unique");
  assert.equal(AVATAR_PREVIEW_STAGES.filter(stage => stage.group === "face").length, 9);
  assert.equal(AVATAR_PREVIEW_STAGES.filter(stage => stage.group === "speech").length, 11);
  for (const stage of AVATAR_PREVIEW_STAGES) {
    assert.ok(FACE_STATE_POSES[stage.expression], "preview stage must use a canonical expression: " + stage.id);
    const stagePose = composeAvatarFacePose({
      generationState: stage.generationState,
      speechState: stage.speechState,
      agentPose: FACE_STATE_POSES[stage.expression],
      audioLevel: stage.audioLevel,
      mouthGain: 1.25,
      voiceSync: true,
      availableChannels: available
    });
    assert.equal(inspectAvatarFacePose(stagePose, available).valid, true,
      "every configuration preview must compose into valid Morph Targets: " + stage.id);
    if (stage.speechState === "speaking") {
      assert.ok(stagePose.jawopen > 0, "speech preview must animate the jaw: " + stage.id);
      assert.ok(stagePose.mouthfunnel > 0, "speech preview must animate the funnel: " + stage.id);
    }
  }
  const smilingSpeech = AVATAR_PREVIEW_STAGES.find(stage => stage.id === "joy_speaking");
  const smilingSpeechPose = composeAvatarFacePose({
    generationState: smilingSpeech.generationState,
    speechState: smilingSpeech.speechState,
    agentPose: FACE_STATE_POSES[smilingSpeech.expression],
    audioLevel: smilingSpeech.audioLevel,
    mouthGain: 1,
    voiceSync: true,
    availableChannels: available
  });
  assert.equal(smilingSpeechPose.mouthsmileleft, 0.58,
    "the facial emotion must remain present while PCM controls articulation");
  assert.ok(smilingSpeechPose.jawopen > 0);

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

  assert.deepEqual(resolveAvatarGazeTarget({
    generationState: "idle", speechState: "speaking",
    pointer: { x: 500, y: 20 }, avatarRect: { left: 100, top: 100, width: 160, height: 180 },
    followCursor: true, cursorEnabled: true
  }), { x: 0, y: 0, mode: "attentive" },
  "speech must keep the viewer gaze frontal even when the cursor moves");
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
  assert.equal("mouthfunnel" in withoutVoiceSync, false);
  console.log("Avatar face-state and speech coordination tests passed.");
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
