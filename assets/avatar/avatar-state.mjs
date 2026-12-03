/* SPDX-License-Identifier: GPL-2.0-only */

export const RESERVED_AGENT_CHANNELS = new Set([
  'jawopen', 'mouthfunnel',
  'eyelookoutleft', 'eyelookinright', 'eyelookinleft', 'eyelookoutright',
  'eyelookupleft', 'eyelookupright', 'eyelookdownleft', 'eyelookdownright'
]);

export const FACE_STATE_POSES = Object.freeze({
  thinking: Object.freeze({
    browDownLeft: 0.14, browDownRight: 0.14,
    eyeLookUpLeft: 0.16, eyeLookUpRight: 0.16
  }),
  generating: Object.freeze({
    browInnerUp: 0.12, eyeWideLeft: 0.08, eyeWideRight: 0.08
  }),
  error: Object.freeze({
    browInnerUp: 0.38, mouthFrownLeft: 0.24, mouthFrownRight: 0.24
  }),
  neutral: Object.freeze({}),
  joy: Object.freeze({
    mouthSmileLeft: 0.58, mouthSmileRight: 0.58,
    cheekSquintLeft: 0.18, cheekSquintRight: 0.18
  }),
  sadness: Object.freeze({
    browInnerUp: 0.52, mouthFrownLeft: 0.32, mouthFrownRight: 0.32
  }),
  surprise: Object.freeze({
    browInnerUp: 0.68, eyeWideLeft: 0.58, eyeWideRight: 0.58
  }),
  curiosity: Object.freeze({
    browInnerUp: 0.35, browOuterUpLeft: 0.2, browOuterUpRight: 0.2
  }),
  anger: Object.freeze({
    browDownLeft: 0.28, browDownRight: 0.28,
    noseSneerLeft: 0.18, noseSneerRight: 0.18,
    mouthPressLeft: 0.18, mouthPressRight: 0.18
  })
});

const clamp = (value, min = 0, max = 1) =>
  Math.min(max, Math.max(min, Number.isFinite(value) ? value : 0));

export function normalizeMorphChannelName(value) {
  return String(value || '').toLowerCase().replace(/[^a-z0-9]/g, '');
}

export function sanitizeAgentFacePose(pose, availableChannels, maxActive = 16) {
  if (!pose || typeof pose !== 'object' || Array.isArray(pose)) return {};
  const available = availableChannels instanceof Set
    ? availableChannels
    : new Set(Array.from(availableChannels || [], normalizeMorphChannelName));
  const clean = {};
  for (const [rawName, rawValue] of Object.entries(pose)) {
    const name = normalizeMorphChannelName(rawName);
    if (!name || !available.has(name) || RESERVED_AGENT_CHANNELS.has(name)) continue;
    if (typeof rawValue !== 'number' || !Number.isFinite(rawValue)) continue;
    clean[name] = clamp(rawValue);
    if (Object.keys(clean).length >= Math.max(1, Math.min(16, Number(maxActive) || 16))) break;
  }
  return clean;
}

export function resolveAvatarFaceState(generationState = 'idle', speechState = 'idle') {
  const generation = String(generationState || 'idle');
  const speech = String(speechState || 'idle');
  if (generation === 'error' || speech === 'error') return 'error';
  if (speech === 'speaking' || speech === 'draining') {
    return generation === 'thinking' || generation === 'generating'
      ? 'generating_and_speaking' : 'speaking';
  }
  if (speech === 'preparing') {
    if (generation === 'generating') return 'generating_and_preparing_speech';
    if (generation === 'thinking') return 'thinking_and_preparing_speech';
    return 'preparing_speech';
  }
  if (generation === 'thinking') return 'thinking';
  if (generation === 'generating') return 'generating';
  return 'idle';
}

export function composeAvatarFacePose(options = {}) {
  const available = options.availableChannels instanceof Set
    ? options.availableChannels
    : new Set(Array.from(options.availableChannels || [], normalizeMorphChannelName));
  const generation = String(options.generationState || 'idle');
  const speech = String(options.speechState || 'idle');
  const phase = generation === 'error' || speech === 'error'
    ? FACE_STATE_POSES.error
    : generation === 'thinking'
      ? FACE_STATE_POSES.thinking
      : generation === 'generating'
        ? FACE_STATE_POSES.generating
        : FACE_STATE_POSES.neutral;
  const pose = { ...phase, ...sanitizeAgentFacePose(options.agentPose, available) };

  if (options.voiceSync === true && (speech === 'speaking' || speech === 'draining')) {
    const level = clamp(Number(options.audioLevel) || 0);
    const gain = clamp(Number(options.mouthGain) || 1, 0, 2);
    if (available.has('jawopen')) {
      pose.jawOpen = Math.max(Number(pose.jawOpen) || 0, level * gain * 0.52);
    }
    if (available.has('mouthfunnel')) {
      pose.mouthFunnel = Math.max(Number(pose.mouthFunnel) || 0, level * gain * 0.12);
    }
  }

  const clean = {};
  for (const [rawName, rawValue] of Object.entries(pose)) {
    const name = normalizeMorphChannelName(rawName);
    if (!available.has(name) || !Number.isFinite(rawValue)) continue;
    clean[name] = clamp(rawValue);
  }
  return clean;
}

export function inspectAvatarFacePose(pose, availableChannels) {
  const available = availableChannels instanceof Set
    ? availableChannels
    : new Set(Array.from(availableChannels || [], normalizeMorphChannelName));
  const unknownChannels = [];
  const invalidValues = [];
  if (pose && typeof pose === 'object' && !Array.isArray(pose)) {
    for (const [rawName, rawValue] of Object.entries(pose)) {
      const name = normalizeMorphChannelName(rawName);
      if (!available.has(name)) unknownChannels.push(name || String(rawName));
      if (typeof rawValue !== 'number' || !Number.isFinite(rawValue) || rawValue < 0 || rawValue > 1) {
        invalidValues.push(name || String(rawName));
      }
    }
  } else {
    invalidValues.push('__pose__');
  }
  return {
    valid: unknownChannels.length === 0 && invalidValues.length === 0,
    targetCount: pose && typeof pose === 'object' && !Array.isArray(pose) ? Object.keys(pose).length : 0,
    unknownChannels,
    invalidValues
  };
}
