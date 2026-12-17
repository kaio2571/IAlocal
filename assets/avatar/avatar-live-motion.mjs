/* SPDX-License-Identifier: GPL-2.0-only */

const clamp01 = value => Math.min(1, Math.max(0, value));

export const OPENANI_ARKIT_CHANNELS = Object.freeze([
  "eyeBlinkLeft", "eyeLookDownLeft", "eyeLookInLeft", "eyeLookOutLeft",
  "eyeLookUpLeft", "eyeSquintLeft", "eyeWideLeft",
  "eyeBlinkRight", "eyeLookDownRight", "eyeLookInRight", "eyeLookOutRight",
  "eyeLookUpRight", "eyeSquintRight", "eyeWideRight",
  "jawForward", "jawLeft", "jawRight", "jawOpen",
  "mouthClose", "mouthFunnel", "mouthPucker", "mouthLeft", "mouthRight",
  "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight",
  "mouthDimpleLeft", "mouthDimpleRight", "mouthStretchLeft", "mouthStretchRight",
  "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper",
  "mouthPressLeft", "mouthPressRight", "mouthLowerDownLeft", "mouthLowerDownRight",
  "mouthUpperUpLeft", "mouthUpperUpRight",
  "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft",
  "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight",
  "noseSneerLeft", "noseSneerRight", "tongueOut"
]);

const ARKIT_CHANNEL_SET = new Set(OPENANI_ARKIT_CHANNELS);

export function normalizeOpenAniFace(face) {
  if (!face || typeof face !== "object" || Array.isArray(face)) return {};
  const normalized = {};
  for (const [name, raw] of Object.entries(face)) {
    if (!ARKIT_CHANNEL_SET.has(name) || typeof raw !== "number" || !Number.isFinite(raw)) continue;
    normalized[name] = clamp01(raw);
  }
  return normalized;
}

/**
 * Convert sparse ARKit weights into VRM 1.0 preset-expression weights.
 * Visemes are full-mouth poses: retain at most the two strongest and cap
 * their combined weight at 1.0 to avoid stacking incompatible mouth shapes.
 */
export function mapOpenAniFaceToVrm(face) {
  const source = normalizeOpenAniFace(face);
  const get = name => source[name] || 0;
  const average = (a, b) => (get(a) + get(b)) * 0.5;
  const jaw = get("jawOpen");
  const funnel = get("mouthFunnel");
  const pucker = get("mouthPucker");
  const stretch = Math.max(get("mouthStretchLeft"), get("mouthStretchRight"));
  const smile = average("mouthSmileLeft", "mouthSmileRight");
  const cheek = average("cheekSquintLeft", "cheekSquintRight");
  const frown = average("mouthFrownLeft", "mouthFrownRight");
  const browDown = average("browDownLeft", "browDownRight");
  const browOuter = average("browOuterUpLeft", "browOuterUpRight");
  const eyeWide = average("eyeWideLeft", "eyeWideRight");
  const noseSneer = average("noseSneerLeft", "noseSneerRight");
  const candidates = [
    ["aa", clamp01(jaw * 1.15)],
    ["ou", clamp01(Math.max(funnel, pucker) * 1.10)],
    ["ih", clamp01(stretch * 1.10)],
    ["oh", funnel > 0.08 ? clamp01(jaw * 0.55 + funnel * 0.65) : 0],
    ["ee", jaw > 0.08 && smile > 0.08 ? clamp01(smile * 0.55 + jaw * 0.35) : 0]
  ].sort((a, b) => b[1] - a[1]);
  const visemeSum = candidates[0][1] + candidates[1][1];
  const scale = visemeSum > 1 ? 1 / visemeSum : 1;
  const expressions = {
    blink: Math.min(get("eyeBlinkLeft"), get("eyeBlinkRight")),
    blinkLeft: get("eyeBlinkLeft"),
    blinkRight: get("eyeBlinkRight"),
    happy: clamp01(smile * 1.15 + cheek * 0.25),
    angry: clamp01(browDown * 1.25 + noseSneer * 0.35),
    sad: clamp01(Math.max(get("browInnerUp") * 1.20, frown * 1.20)),
    surprised: clamp01(Math.max(eyeWide * 1.25, browOuter * 1.05))
  };
  for (const [name, value] of candidates.slice(0, 2)) expressions[name] = value * scale;
  return expressions;
}

/**
 * Validate producer quaternions against the active VRM humanoid and return
 * normalized XYZW tuples. Unknown bones, zero-length values and malformed
 * entries are dropped rather than reaching Three.js.
 */
export function normalizeOpenAniRotations(rotations, hasBone) {
  if (!rotations || typeof rotations !== "object" || Array.isArray(rotations) ||
      typeof hasBone !== "function") return new Map();
  const normalized = new Map();
  for (const [name, raw] of Object.entries(rotations)) {
    if (!name || !hasBone(name) || !Array.isArray(raw) || raw.length !== 4 ||
        !raw.every(value => typeof value === "number" && Number.isFinite(value))) continue;
    const length = Math.hypot(raw[0], raw[1], raw[2], raw[3]);
    if (!Number.isFinite(length) || length < 1e-6 || length > 4) continue;
    normalized.set(name, raw.map(value => value / length));
  }
  return normalized;
}
