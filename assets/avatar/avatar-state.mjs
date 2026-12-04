/* SPDX-License-Identifier: GPL-2.0-only */

export const RESERVED_AGENT_CHANNELS = new Set([
  'jawopen', 'mouthfunnel',
  'eyelookoutleft', 'eyelookinright', 'eyelookinleft', 'eyelookoutright',
  'eyelookupleft', 'eyelookupright', 'eyelookdownleft', 'eyelookdownright'
]);

export const FACE_STATE_POSES = Object.freeze({
  thinking: Object.freeze({
    browDownLeft: 0.14, browDownRight: 0.14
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

export const AVATAR_EXPRESSION_MODES = Object.freeze([
  'neutral', 'joy', 'curiosity', 'surprise', 'sadness', 'anger'
]);
const AVATAR_EXPRESSION_MODE_SET = new Set(AVATAR_EXPRESSION_MODES);

export function resolveAvatarExpression(value) {
  const mode = typeof value === 'string' ? value.trim().toLowerCase() : '';
  return AVATAR_EXPRESSION_MODE_SET.has(mode) ? mode : 'neutral';
}


/** Shared preview matrix: Settings and Chat use the same face/speech contract. */
const previewStage = (id, label, group, generationState, speechState, expression = 'neutral', audioLevel = 0) =>
  Object.freeze({ id, label, group, generationState, speechState, expression, audioLevel });

export const AVATAR_PREVIEW_STAGES = Object.freeze([
  previewStage('idle', 'Neutro', 'face', 'idle', 'idle'),
  previewStage('thinking', 'Analisando', 'face', 'thinking', 'idle'),
  previewStage('generating', 'Gerando', 'face', 'generating', 'idle'),
  previewStage('joy', 'Alegria', 'face', 'idle', 'idle', 'joy'),
  previewStage('curiosity', 'Curiosidade', 'face', 'idle', 'idle', 'curiosity'),
  previewStage('surprise', 'Surpresa', 'face', 'idle', 'idle', 'surprise'),
  previewStage('sadness', 'Tristeza', 'face', 'idle', 'idle', 'sadness'),
  previewStage('anger', 'Raiva', 'face', 'idle', 'idle', 'anger'),
  previewStage('error', 'Erro', 'face', 'error', 'idle'),
  previewStage('preparing_speech', 'Preparando fala', 'speech', 'idle', 'preparing'),
  previewStage('speaking', 'Falando', 'speech', 'idle', 'speaking', 'neutral', 0.42),
  previewStage('thinking_preparing', 'Analisando + preparando', 'speech', 'thinking', 'preparing'),
  previewStage('thinking_speaking', 'Analisando + falando', 'speech', 'thinking', 'speaking', 'neutral', 0.42),
  previewStage('generating_preparing', 'Gerando + preparando', 'speech', 'generating', 'preparing'),
  previewStage('generating_speaking', 'Gerando + falando', 'speech', 'generating', 'speaking', 'neutral', 0.42),
  previewStage('joy_speaking', 'Alegria + falando', 'speech', 'idle', 'speaking', 'joy', 0.42),
  previewStage('curiosity_speaking', 'Curiosidade + falando', 'speech', 'idle', 'speaking', 'curiosity', 0.42),
  previewStage('surprise_speaking', 'Surpresa + falando', 'speech', 'idle', 'speaking', 'surprise', 0.42),
  previewStage('sadness_speaking', 'Tristeza + falando', 'speech', 'idle', 'speaking', 'sadness', 0.42),
  previewStage('anger_speaking', 'Raiva + falando', 'speech', 'idle', 'speaking', 'anger', 0.42)
]);

/**
 * Resolve every live Chat state to one of the exact Settings preview stages.
 * Runtime state has priority over the selected response expression.
 */
export function resolveAvatarPreviewStage(generationState = 'idle', speechState = 'idle', expression = 'neutral') {
  const generation = String(generationState || 'idle');
  const speech = String(speechState || 'idle');
  const mode = resolveAvatarExpression(expression);
  let stageId = 'idle';

  if (generation === 'error' || speech === 'error') {
    stageId = 'error';
  } else if (speech === 'preparing') {
    stageId = generation === 'thinking' ? 'thinking_preparing'
      : generation === 'generating' ? 'generating_preparing'
        : 'preparing_speech';
  } else if (speech === 'speaking' || speech === 'draining') {
    stageId = generation === 'thinking' ? 'thinking_speaking'
      : generation === 'generating' ? 'generating_speaking'
        : mode === 'neutral' ? 'speaking' : mode + '_speaking';
  } else {
    stageId = generation === 'thinking' ? 'thinking'
      : generation === 'generating' ? 'generating'
        : mode;
  }

  return AVATAR_PREVIEW_STAGES.find(stage => stage.id === stageId) || AVATAR_PREVIEW_STAGES[0];
}

const clamp = (value, min = 0, max = 1) =>
  Math.min(max, Math.max(min, Number.isFinite(value) ? value : 0));

/** A response is an attentive phase: address the viewer rather than the pointer. */
export function isAvatarEngaged(generationState = 'idle', speechState = 'idle') {
  const generation = String(generationState || 'idle');
  const speech = String(speechState || 'idle');
  return ['thinking', 'generating'].includes(generation) ||
    ['preparing', 'speaking', 'draining'].includes(speech);
}

export function resolveAvatarGazeTarget(options = {}) {
  if (isAvatarEngaged(options.generationState, options.speechState)) {
    return { x: 0, y: 0, mode: 'attentive' };
  }
  if (options.followCursor !== true || options.cursorEnabled !== true) {
    return { x: 0, y: 0, mode: 'forward' };
  }
  const pointer = options.pointer || {};
  const rect = options.avatarRect || {};
  const width = Math.max(1, Number(rect.width) || 1);
  const height = Math.max(1, Number(rect.height) || 1);
  const left = Number(rect.left ?? rect.x) || 0;
  const top = Number(rect.top ?? rect.y) || 0;
  const sensitivity = clamp(Number(options.sensitivity) || 1, 0, 2);
  const centerX = left + width * 0.5;
  const centerY = top + height * 0.5;
  return {
    x: clamp(((Number(pointer.x) - centerX) / (width * 0.5)) * sensitivity, -1, 1),
    y: clamp(((centerY - Number(pointer.y)) / (height * 0.5)) * sensitivity, -1, 1),
    mode: 'cursor'
  };
}

/** Pick a chat-column position that minimizes collisions with important controls. */
export function resolveAvatarDockPosition(options = {}) {
  const viewportWidth = Math.max(1, Number(options.viewportWidth) || 1);
  const viewportHeight = Math.max(1, Number(options.viewportHeight) || 1);
  const width = Math.max(1, Number(options.width) || 1);
  const height = Math.max(1, Number(options.height) || 1);
  const padding = Math.max(0, Number(options.padding ?? 8) || 0);
  const gap = Math.max(0, Number(options.gap ?? 8) || 0);
  const raw = options.bounds || { left: 0, top: 0, right: viewportWidth, bottom: viewportHeight };
  let bounds = {
    left: Math.max(padding, Number(raw.left) || 0),
    top: Math.max(padding, Number(raw.top) || 0),
    right: Math.min(viewportWidth - padding, Number(raw.right) || viewportWidth),
    bottom: Math.min(viewportHeight - padding, Number(raw.bottom) || viewportHeight)
  };
  if (bounds.right - bounds.left < width + padding ||
      bounds.bottom - bounds.top < height + padding) {
    bounds = { left: padding, top: padding,
      right: Math.max(padding + width, viewportWidth - padding),
      bottom: Math.max(padding + height, viewportHeight - padding) };
  }
  const minX = Math.min(bounds.right - width, bounds.left + padding);
  const maxX = Math.max(minX, bounds.right - width - padding);
  const minY = Math.min(bounds.bottom - height, bounds.top + padding);
  const maxY = Math.max(minY, bounds.bottom - height - padding);
  const midY = minY + Math.max(0, maxY - minY) * 0.5;
  const candidates = [
    { x: maxX, y: maxY, slot: 'bottom-right' },
    { x: maxX, y: minY, slot: 'top-right' },
    { x: minX, y: maxY, slot: 'bottom-left' },
    { x: minX, y: minY, slot: 'top-left' },
    { x: maxX, y: midY, slot: 'center-right' },
    { x: minX, y: midY, slot: 'center-left' }
  ];
  const obstacles = (Array.isArray(options.obstacles) ? options.obstacles : [])
    .filter(item => item && Number.isFinite(Number(item.left)) &&
      Number.isFinite(Number(item.top)) && Number.isFinite(Number(item.right)) &&
      Number.isFinite(Number(item.bottom)));
  const score = candidate => obstacles.reduce((total, obstacle) => {
    const overlapX = Math.max(0,
      Math.min(candidate.x + width, Number(obstacle.right) + gap) -
      Math.max(candidate.x, Number(obstacle.left) - gap));
    const overlapY = Math.max(0,
      Math.min(candidate.y + height, Number(obstacle.bottom) + gap) -
      Math.max(candidate.y, Number(obstacle.top) - gap));
    return total + overlapX * overlapY * Math.max(1, Number(obstacle.weight) || 1);
  }, 0);
  let best = candidates[0];
  let bestScore = score(best);
  for (const candidate of candidates.slice(1)) {
    const candidateScore = score(candidate);
    if (candidateScore < bestScore) { best = candidate; bestScore = candidateScore; }
  }
  return {
    x: Math.round(clamp(best.x, padding, Math.max(padding, viewportWidth - width - padding))),
    y: Math.round(clamp(best.y, padding, Math.max(padding, viewportHeight - height - padding))),
    slot: best.slot, overlapArea: bestScore
  };
}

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
    if (generation === 'thinking') return 'thinking_and_speaking';
    if (generation === 'generating') return 'generating_and_speaking';
    return 'speaking';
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
