/* SPDX-License-Identifier: GPL-2.0-only */
"use strict";

const assert = require("node:assert/strict");

async function main() {
  const {
    OPENANI_AUTO_GESTURES,
    OPENANI_POSE_STARTUP_TIMEOUT_MS,
    OPENANI_POSE_STALE_TIMEOUT_MS,
    normalizeOpenAniReaction,
    resolveOpenAniMotionPreset,
    sanitizeOpenAniGesture,
    AvatarSessionCoordinator
  } = await import("../assets/avatar/avatar-session.mjs");

  assert.deepEqual(OPENANI_AUTO_GESTURES, [
    "wave", "wave-high", "wave-left", "wave-both",
    "heart", "heart-cheek", "heart-send"
  ]);

  assert.equal(OPENANI_POSE_STARTUP_TIMEOUT_MS, 30000);
  assert.equal(OPENANI_POSE_STALE_TIMEOUT_MS, 8000);
  const scheduledTimers = [];
  const clearedTimers = [];
  const watchdogSession = new AvatarSessionCoordinator({
    fetchImpl: async () => { throw new Error("unexpected network call"); },
    setTimer: (callback, delay) => {
      const timer = { callback, delay };
      scheduledTimers.push(timer);
      return timer;
    },
    clearTimer: timer => clearedTimers.push(timer)
  });
  watchdogSession.active = true;
  watchdogSession.resetStreamWatchdog();
  assert.equal(scheduledTimers[0].delay, OPENANI_POSE_STARTUP_TIMEOUT_MS,
    "initial prefetch must receive a startup grace period");
  watchdogSession.firstPoseReceived = true;
  watchdogSession.resetStreamWatchdog();
  assert.equal(scheduledTimers[1].delay, OPENANI_POSE_STALE_TIMEOUT_MS,
    "steady-state pose loss must use the shorter liveness deadline");
  assert.ok(clearedTimers.includes(scheduledTimers[0]),
    "resetting the watchdog must cancel the previous timer");


  const reactions = new Map([
    ["joy", "Happy"], ["happy", "Happy"],
    ["curiosity", "Puzzled"], ["curious", "Puzzled"],
    ["surprise", "Puzzled"], ["surprised", "Puzzled"],
    ["sadness", "Frustrated"], ["sad", "Frustrated"],
    ["anger", "Irritated"], ["angry", "Irritated"],
    ["neutral", "Neutral"], ["unknown", "Neutral"]
  ]);
  for (const [input, expected] of reactions) {
    assert.equal(normalizeOpenAniReaction(input), expected, "reaction mapping: " + input);
  }

  assert.equal(resolveOpenAniMotionPreset("joy"), "lively");
  assert.equal(resolveOpenAniMotionPreset("curiosity"), "weight-shift");
  assert.equal(resolveOpenAniMotionPreset("surprise"), "weight-shift");
  assert.equal(resolveOpenAniMotionPreset("anger"), "weight-shift");
  assert.equal(resolveOpenAniMotionPreset("sadness"), "calm");
  assert.equal(resolveOpenAniMotionPreset("neutral"), "calm");
  assert.equal(resolveOpenAniMotionPreset("joy", "calm"), "calm");
  assert.equal(resolveOpenAniMotionPreset("joy", "weight-shift"), "weight-shift");
  assert.equal(resolveOpenAniMotionPreset("joy", "invalid"), "lively");

  assert.equal(sanitizeOpenAniGesture("WAVE"), "wave");
  assert.equal(sanitizeOpenAniGesture("heart-send"), "heart-send");
  for (const value of ["hem", "walk", "wave;rm -rf", "", null, 1, {}]) {
    assert.equal(sanitizeOpenAniGesture(value), null, "gesture must be allowlisted");
  }

  const session = new AvatarSessionCoordinator({
    fetchImpl: async () => { throw new Error("unexpected network call"); },
    now: () => 500
  });
  session.active = true;
  session.sessionId = "a".repeat(32);
  session.startedAtMs = 100;
  session.availableGestures = new Set(["wave"]);
  const calls = [];
  session.request = async (path, options) => {
    calls.push({ path, options });
    return { queued: true, name: "wave" };
  };
  const queued = await session.gesture("wave", 3.6, 400);
  assert.deepEqual(queued, { queued: true, name: "wave" });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].path, "/gesture");
  assert.deepEqual(JSON.parse(calls[0].options.body), {
    session_id: "a".repeat(32),
    name: "wave",
    start_ms: 300,
    duration_sec: 3.6
  });
  assert.equal(await session.gesture("hem"), false);
  assert.equal(calls.length, 1, "unsupported gesture must not reach the endpoint");

  const stateSession = new AvatarSessionCoordinator({
    fetchImpl: async () => { throw new Error("unexpected network call"); }
  });
  stateSession.setConversationState({ expression: "joy" });
  assert.equal(stateSession.state.reaction, "Happy");
  assert.equal(stateSession.state.motion_preset, "lively");
  stateSession.setConversationState({ expression: "curiosity" });
  assert.equal(stateSession.state.reaction, "Puzzled");
  assert.equal(stateSession.state.motion_preset, "weight-shift");
  stateSession.setConversationState({ expression: "sadness" });
  assert.equal(stateSession.state.reaction, "Frustrated");
  assert.equal(stateSession.state.motion_preset, "calm");


  // Regression: native Window timers require the Window receiver. The
  // coordinator stores the defaults and later invokes them as instance methods.
  const originalGlobalSetTimeout = globalThis.setTimeout;
  const originalGlobalClearTimeout = globalThis.clearTimeout;
  const nativeTimerCalls = [];
  const nativeClearCalls = [];
  globalThis.setTimeout = function(callback, delay) {
    assert.equal(this, globalThis, "default setTimer must retain the global timer receiver");
    const handle = { callback, delay };
    nativeTimerCalls.push(handle);
    return handle;
  };
  globalThis.clearTimeout = function(handle) {
    assert.equal(this, globalThis, "default clearTimer must retain the global timer receiver");
    nativeClearCalls.push(handle);
  };
  try {
    const nativeTimerSession = new AvatarSessionCoordinator({
      fetchImpl: async () => { throw new Error("unexpected network call"); }
    });
    nativeTimerSession.active = true;
    nativeTimerSession.resetStreamWatchdog();
    assert.equal(nativeTimerCalls[0].delay, OPENANI_POSE_STARTUP_TIMEOUT_MS);
    nativeTimerSession.firstPoseReceived = true;
    nativeTimerSession.resetStreamWatchdog();
    assert.equal(nativeTimerCalls[1].delay, OPENANI_POSE_STALE_TIMEOUT_MS);
    assert.ok(nativeClearCalls.includes(nativeTimerCalls[0]),
      "watchdog reset must clear its previous native timer");
    nativeTimerSession.clearTimer(nativeTimerCalls[1]);
    assert.ok(nativeClearCalls.includes(nativeTimerCalls[1]));
  } finally {
    globalThis.setTimeout = originalGlobalSetTimeout;
    globalThis.clearTimeout = originalGlobalClearTimeout;
  }

  // Request deadlines and stream watchdogs share the same injectable timer API.
  const requestTimerCalls = [];
  const requestClearCalls = [];
  const requestTimerSession = new AvatarSessionCoordinator({
    fetchImpl: async () => ({
      ok: true,
      headers: { get: () => "" },
      json: async () => ({})
    }),
    setTimer: (callback, delay) => {
      const handle = { callback, delay };
      requestTimerCalls.push(handle);
      return handle;
    },
    clearTimer: handle => requestClearCalls.push(handle)
  });
  await requestTimerSession.request("/status", { timeoutMs: 321 });
  assert.equal(requestTimerCalls.length, 1, "request() must use the injected timer");
  assert.equal(requestTimerCalls[0].delay, 321);
  assert.deepEqual(requestClearCalls, [requestTimerCalls[0]]);


  // End-to-end session-stream boundary: the GET must deliver a pose before
  // the startup watchdog expires, and teardown must cancel the reader cleanly.
  const streamSessionId = "b".repeat(32);
  const streamPoses = [];
  const streamErrors = [];
  let streamController;
  const streamSession = new AvatarSessionCoordinator({
    apiBase: "http://127.0.0.1:47653/v1/avatar/openani",
    fetchImpl: async (url, init) => {
      assert.equal(
        url,
        "http://127.0.0.1:47653/v1/avatar/openani/stream?session_id=" + streamSessionId
      );
      assert.equal(init.method, "GET");
      assert.equal(init.headers["X-IAlocal-Client"], "web-v1");
      return new Response(new ReadableStream({
        start(controller) {
          streamController = controller;
          controller.enqueue(new TextEncoder().encode(
            JSON.stringify({ type: "pose", time_ms: 0, bones: {} }) + "\n"
          ));
        }
      }), { status: 200, headers: { "Content-Type": "application/x-ndjson" } });
    },
    now: () => 1000,
    onPose: pose => {
      streamPoses.push(pose);
      return Object.keys(pose.bones || {}).length > 0;
    },
    onError: error => streamErrors.push(error),
    setTimer: (callback, delay) => ({ callback, delay }),
    clearTimer: () => {}
  });
  streamSession.active = true;
  streamSession.sessionId = streamSessionId;
  streamSession.startedAtMs = 1000;
  const streamAbort = new AbortController();
  const streamTask = streamSession.consumePoseStream(streamSessionId, streamAbort.signal);
  for (let attempt = 0; attempt < 20 && streamPoses.length === 0; attempt += 1) {
    await new Promise(resolve => setImmediate(resolve));
  }
  assert.equal(streamPoses.length, 1, "an empty body sample must reach the consumer for validation");
  assert.equal(streamSession.firstPoseReceived, false,
    "an empty body sample must not satisfy first-pose readiness");
  streamController.enqueue(new TextEncoder().encode(
    JSON.stringify({ type: "pose", time_ms: 1, bones: { hips: { rotation: [0, 0, 0, 1] } } }) + "\n"
  ));
  for (let attempt = 0; attempt < 20 && streamPoses.length < 2; attempt += 1) {
    await new Promise(resolve => setImmediate(resolve));
  }
  assert.equal(streamPoses.length, 2, "a subsequent valid body pose must reach the consumer");
  assert.equal(streamSession.firstPoseReceived, true,
    "the first-pose gate must open only after the consumer accepts a body pose");
  assert.equal(streamErrors.length, 0, "a healthy stream must not trigger fallback");
  streamSession.active = false;
  streamSession.sessionId = null;
  await streamSession.streamReader.cancel();
  await streamTask;
  assert.ok(streamController, "the stream producer must have been attached");

  console.log("OpenANI semantic reaction, motion-style and gesture routing tests passed.");
}

main().catch(error => { console.error(error); process.exitCode = 1; });
