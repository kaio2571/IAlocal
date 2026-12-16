/* SPDX-License-Identifier: GPL-2.0-only */

/**
 * Small state-to-body-motion policy for the immersive Chat avatar.
 * Facial expression, gaze and speech envelopes remain owned by avatar-state.mjs.
 */
export const AVATAR_CHAT_BODY_ANIMATIONS = Object.freeze([
  { id: 'vrma-01', file: 'VRMA_01.vrma', sizeBytes: 1348388, loop: false },
  { id: 'vrma-02', file: 'VRMA_02.vrma', sizeBytes: 854284, loop: false },
  { id: 'vrma-03', file: 'VRMA_03.vrma', sizeBytes: 1335704, loop: false },
  { id: 'vrma-04', file: 'VRMA_04.vrma', sizeBytes: 1108548, loop: false },
  { id: 'vrma-05', file: 'VRMA_05.vrma', sizeBytes: 632316, loop: true },
  { id: 'vrma-06', file: 'VRMA_06.vrma', sizeBytes: 518364, loop: true },
  { id: 'vrma-07', file: 'VRMA_07.vrma', sizeBytes: 771944, loop: true }
]);

const BY_ID = new Map(AVATAR_CHAT_BODY_ANIMATIONS.map(item => [item.id, item]));

export function resolveAvatarChatBodyAnimation(generationState = 'idle', speechState = 'idle', expression = 'neutral') {
  const generation = String(generationState || 'idle');
  const speech = String(speechState || 'idle');
  const mode = String(expression || 'neutral').toLowerCase();

  if (generation === 'error' || speech === 'error') return null;
  if (mode === 'surprise') return BY_ID.get('vrma-02');
  if (mode === 'joy') return BY_ID.get('vrma-03');
  if (speech === 'speaking' || speech === 'draining') return BY_ID.get('vrma-05');
  if (generation === 'generating') return BY_ID.get('vrma-07');
  if (generation === 'thinking' || speech === 'preparing' || speech === 'idle') {
    return BY_ID.get('vrma-06');
  }
  return null;
}
