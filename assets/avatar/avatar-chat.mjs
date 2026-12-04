/* SPDX-License-Identifier: GPL-2.0-only */
import { AvatarStore } from './avatar-store.mjs?v=0.3.1';
import { FACE_STATE_POSES, composeAvatarFacePose, resolveAvatarExpression, resolveAvatarPreviewStage, resolveAvatarFaceState, inspectAvatarFacePose, isAvatarEngaged, resolveAvatarGazeTarget, resolveAvatarDockPosition } from './avatar-state.mjs?v=0.4.0';

if (document.body.dataset.page === 'chat') {
  const $ = id => document.getElementById(id);
  const toggle = $('chatAvatarToggle');
  const dock = document.createElement('section');
  dock.id = 'ialocalAvatarDock';
  dock.setAttribute('aria-label', 'Avatar facial');
  const canvas = document.createElement('canvas');
  canvas.id = 'ialocalAvatarCanvas';
  canvas.setAttribute('aria-label', 'Rosto MetaHuman em tempo real');
  dock.appendChild(canvas);
  document.body.appendChild(dock);

  const DEFAULTS = Object.freeze({
    enabled: true, followCursor: false, voiceSync: true, aiControl: true,
    scale: 1, gazeSensitivity: 1, mouthGain: 1.25, frameRate: 30
  });

  let settings = { ...DEFAULTS };
  let renderer = null;
  let metadata = null;
  let knownChannels = new Set();
  let agentExpression = 'neutral';
  let generationState = 'idle';
  let speechState = 'idle';
  let audioQueue = [];
  let lastFaceVerification = 0;
  let lastFaceReport = '';
  let pointer = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };
  let hasPointerMoved = false;
  let pointerOverControls = false;
  let manualVisibility = null;
  let visible = false;
  let tickHandle = 0;

  function setToggleState() {
    if (!toggle) return;
    toggle.disabled = !renderer;
    toggle.setAttribute('aria-pressed', String(visible));
    toggle.title = renderer ? (visible ? 'Ocultar avatar facial' : 'Mostrar avatar facial') :
      'Importe o rosto em Configurações → Avatar facial';
    toggle.textContent = visible ? 'Avatar ativo' : 'Avatar';
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, Number.isFinite(value) ? value : 0));
  }

  function setVisible(next) {
    visible = Boolean(next && renderer);
    dock.classList.toggle('is-visible', visible);
    if (renderer) renderer.setVisible(visible);
    if (visible) {
      updateSize();
      updatePosition();
      startTick();
    } else if (tickHandle) {
      cancelAnimationFrame(tickHandle);
      tickHandle = 0;
    }
    setToggleState();
  }

  function updateSize() {
    const scale = clamp(Number(settings.scale) || 1, 0.65, 1.5);
    const compact = window.matchMedia && window.matchMedia('(max-width: 600px)').matches;
    const baseWidth = compact ? 138 : 160;
    const baseHeight = compact ? 160 : 184;
    dock.style.width = (baseWidth * scale) + 'px';
    dock.style.height = (baseHeight * scale) + 'px';
  }

  function isEngaged() {
    return isAvatarEngaged(generationState, speechState);
  }

  function collectDockObstacles() {
    const selectors = [
      '.topbar', '.page-head', '#chatNotice', '.chat-toolbar',
      '#chatForm', '.chat-footnote', '#chatInfo', 'footer', '.chat-runtime-dock'
    ];
    const obstacles = [];
    for (const selector of selectors) {
      for (const element of document.querySelectorAll(selector)) {
        const rect = element.getBoundingClientRect();
        if (rect.width < 1 || rect.height < 1) continue;
        const weight = selector === '#chatForm' ? 12 :
          selector === '.chat-footnote' || selector === 'footer' ? 8 : 4;
        obstacles.push({ left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom, weight });
      }
    }
    return obstacles;
  }

  function updatePosition() {
    const compact = window.matchMedia && window.matchMedia('(max-width: 600px)').matches;
    const width = dock.offsetWidth || (compact ? 138 : 160);
    const height = dock.offsetHeight || (compact ? 160 : 184);
    let x;
    let y;
    if (settings.followCursor && hasPointerMoved && !pointerOverControls && !isEngaged()) {
      x = pointer.x + 18;
      y = pointer.y + 16;
      if (x + width > window.innerWidth - 8) x = pointer.x - width - 18;
      if (y + height > window.innerHeight - 8) y = pointer.y - height - 16;
      x = clamp(x, 8, Math.max(8, window.innerWidth - width - 8));
      y = clamp(y, 8, Math.max(8, window.innerHeight - height - 8));
    } else {
      const mainColumn = document.querySelector('.chat-main-column');
      const bounds = mainColumn ? mainColumn.getBoundingClientRect() : {
        left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight
      };
      const safe = resolveAvatarDockPosition({
        viewportWidth: window.innerWidth, viewportHeight: window.innerHeight,
        width, height, bounds, obstacles: collectDockObstacles(), padding: 10, gap: 10
      });
      x = safe.x;
      y = safe.y;
      dock.dataset.position = safe.slot;
    }
    dock.style.transform = 'translate3d(' + Math.round(x) + 'px,' + Math.round(y) + 'px,0)';
    return { x, y, width, height };
  }

  function readAudioLevel(timestamp) {
    while (audioQueue.length) {
      const item = audioQueue[0];
      const end = item.start + item.frameDurationMs * item.levels.length;
      if (end < timestamp - 50) audioQueue.shift();
      else break;
    }
    let level = 0;
    for (const item of audioQueue) {
      if (timestamp < item.start) break;
      const index = Math.floor((timestamp - item.start) / item.frameDurationMs);
      if (index >= 0 && index < item.levels.length) {
        level = Math.max(level, item.levels[index]);
        break;
      }
    }
    return level;
  }

  function queueAudioEnvelope(envelope) {
    if (!settings.voiceSync || !envelope || !Array.isArray(envelope.levels)) return;
    const frameDurationMs = clamp(Number(envelope.frameDurationMs) || 20, 10, 100);
    const levels = envelope.levels.slice(0, 5000)
      .map(value => clamp(Number(value), 0, 1));
    if (!levels.length) return;
    const start = Number(envelope.scheduledAtMs);
    audioQueue.push({
      start: Number.isFinite(start) ? start : performance.now(),
      frameDurationMs,
      levels
    });
    if (audioQueue.length > 40) audioQueue.splice(0, audioQueue.length - 40);
  }

  function applyAgentEvent(event) {
    if (!event || typeof event !== 'object') return;
    if (event.type === 'avatar_expression') {
      agentExpression = resolveAvatarExpression(event.mode);
      return;
    }
    if (event.type === 'status') {
      if (generationState === 'idle' || generationState === 'error') agentExpression = 'neutral';
      if (event.phase === 'generating') generationState = 'generating';
      else if (['preparing', 'deep_inspection'].includes(event.phase)) generationState = 'thinking';
      return;
    }
    if (event.type === 'thinking') {
      generationState = 'thinking';
      agentExpression = 'neutral';
    } else if (event.type === 'delta') {
      if (generationState === 'idle' || generationState === 'error') agentExpression = 'neutral';
      generationState = 'generating';
    } else if (event.type === 'complete') {
      generationState = 'idle';
    } else if (event.type === 'error') {
      generationState = 'error';
      agentExpression = 'neutral';
    }
  }

  function setSpeechState(eventType) {
    if (eventType === 'ready' || eventType === 'preparing') speechState = 'preparing';
    else if (eventType === 'first_audio') speechState = 'speaking';
    else if (eventType === 'draining') speechState = 'draining';
    else if (eventType === 'complete' || eventType === 'cancelled') {
      speechState = 'idle';
      audioQueue = [];
    } else if (eventType === 'error') {
      speechState = 'error';
      audioQueue = [];
    }
  }

  function verifyFaceRuntime(timestamp, pose, audioLevel) {
    if (!renderer || timestamp - lastFaceVerification < 500) return;
    lastFaceVerification = timestamp;
    const faceState = resolveAvatarFaceState(generationState, speechState);
    const previewStage = resolveAvatarPreviewStage(generationState, speechState, agentExpression);
    const poseCheck = inspectAvatarFacePose(pose, knownChannels);
    const renderCheck = renderer.getPoseDiagnostics();
    const hasVoiceMorph = knownChannels.has('jawopen') || knownChannels.has('mouthfunnel');
    let health = 'ok';
    if (!renderCheck.loaded || renderCheck.morphMeshCount < 1 ||
        renderCheck.invalidPoseTargetCount > 0 ||
        renderCheck.nonFiniteInfluenceCount > 0 ||
        renderCheck.outOfRangeInfluenceCount > 0 || !poseCheck.valid) {
      health = 'degraded';
    } else if (settings.voiceSync && ['speaking', 'draining'].includes(speechState) &&
        audioLevel > 0.02 && !hasVoiceMorph) {
      health = 'voice-sync-unavailable';
    } else if (renderCheck.poseLagCount > 0) {
      health = 'settling';
    }
    const faceLabels = {
      thinking: 'Analisando',
      generating: 'Gerando resposta',
      thinking_and_preparing_speech: 'Analisando e preparando fala',
      thinking_and_speaking: 'Analisando e falando',
      generating_and_preparing_speech: 'Gerando resposta e preparando fala',
      preparing_speech: 'Preparando fala',
      speaking: 'Falando',
      generating_and_speaking: 'Gerando e falando',
      error: 'Falha',
      idle: 'Neutro'
    };
    const healthLabels = {
      ok: 'Rosto verificado',
      settling: 'Expressão ajustando',
      degraded: 'Verificar renderização facial',
      'voice-sync-unavailable': 'Sincronização oral indisponível'
    };
    dock.dataset.faceState = faceState;
    dock.dataset.faceHealth = health;
    dock.dataset.expressionMode = agentExpression;
    dock.dataset.previewMode = previewStage.id;
    dock.setAttribute('aria-label', 'Avatar facial · ' + (faceLabels[faceState] || faceState) +
      ' · ' + (healthLabels[health] || health));
    dock.title = 'Estado facial: ' + (faceLabels[faceState] || faceState) +
      ' · ' + (healthLabels[health] || health);
    const signature = [
      faceState, agentExpression, previewStage.id, health, renderCheck.morphMeshCount,
      renderCheck.morphChannelCount, renderCheck.invalidPoseTargetCount,
      renderCheck.nonFiniteInfluenceCount, renderCheck.outOfRangeInfluenceCount,
      renderCheck.poseLagCount
    ].join(':');
    if (signature !== lastFaceReport) {
      lastFaceReport = signature;
      const detail = {
        state: faceState,
        generation: generationState,
        speech: speechState,
        expression: agentExpression,
        previewMode: previewStage.id,
        health,
        loaded: renderCheck.loaded,
        morphMeshes: renderCheck.morphMeshCount,
        morphChannels: renderCheck.morphChannelCount,
        activeInfluences: renderCheck.activeInfluenceCount,
        invalidTargets: renderCheck.invalidPoseTargetCount,
        nonFiniteInfluences: renderCheck.nonFiniteInfluenceCount,
        outOfRangeInfluences: renderCheck.outOfRangeInfluenceCount,
        poseLagCount: renderCheck.poseLagCount,
        voiceSyncEnabled: settings.voiceSync,
        voiceSyncAvailable: hasVoiceMorph
      };
      window.dispatchEvent(new CustomEvent('ialocal-avatar-state', { detail }));
      if (health === 'degraded' || health === 'voice-sync-unavailable') {
        console.warn('Avatar facial state verification:', detail);
      } else {
        console.debug('Avatar facial state verified:', detail);
      }
    }
  }

  function watchAgentStream(response) {
    if (!response || !response.body || typeof response.body.getReader !== 'function') return;
    (async () => {
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let pending = '';
      try {
        while (true) {
          const result = await reader.read();
          if (result.done) break;
          pending += decoder.decode(result.value, { stream: true });
          const lines = pending.split('\n');
          pending = lines.pop() || '';
          for (const line of lines) {
            if (!line.trim()) continue;
            try { applyAgentEvent(JSON.parse(line)); } catch (error) {
              if (error instanceof SyntaxError) continue;
              throw error;
            }
          }
        }
        pending += decoder.decode();
        if (pending.trim()) {
          try { applyAgentEvent(JSON.parse(pending)); } catch {}
        }
      } catch (error) {
        console.debug('Avatar Agent stream observer:', error);
        generationState = 'error';
        agentPose = {};
      }
    })();
  }

  function observeChatStream() {
    const originalFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {
      let url = '';
      try { url = typeof input === 'string' ? input : String(input.url || ''); } catch {}
      let requestInit = init;
      if (url.includes('/v1/chat/stream') && !url.includes('/v1/chat/files/stream') &&
          init && typeof init.body === 'string') {
        try {
          const payload = JSON.parse(init.body);
          const canControl = settings.enabled === true && settings.aiControl === true &&
            visible === true;
          payload.avatar_control = canControl;
          requestInit = { ...init, body: JSON.stringify(payload) };
        } catch (error) {
          console.debug('Avatar control request metadata was not attached:', error);
        }
      }
      return originalFetch(input, requestInit).then(response => {
        if (url.includes('/v1/chat/stream') && !url.includes('/v1/chat/files/stream')) {
          try { watchAgentStream(response.clone()); } catch {}
        }
        return response;
      });
    };
  }

  function integrateLiveSpeech() {
    const speech = window.IAlocalLiveSpeech;
    if (!speech || typeof speech.createSession !== 'function' || speech.__avatarEnvelopeBridge) return;
    const originalCreate = speech.createSession.bind(speech);
    speech.createSession = options => {
      const cfg = options || {};
      return originalCreate({
        ...cfg,
        onAudioEnvelope(envelope) {
          if (typeof cfg.onAudioEnvelope === 'function') {
            try { cfg.onAudioEnvelope(envelope); } catch {}
          }
          queueAudioEnvelope(envelope);
        },
        onStatus(event) {
          if (typeof cfg.onStatus === 'function') {
            try { cfg.onStatus(event); } catch {}
          }
          if (event && typeof event.type === 'string') setSpeechState(event.type);
        }
      });
    };
    speech.__avatarEnvelopeBridge = true;
  }

  function startTick() {
    if (tickHandle || !visible) return;
    const frame = timestamp => {
      tickHandle = requestAnimationFrame(frame);
      if (!visible || !renderer || document.hidden) return;
      const position = updatePosition();
      const gaze = resolveAvatarGazeTarget({
        generationState, speechState, pointer,
        avatarRect: { left: position.x, top: position.y, width: position.width, height: position.height },
        followCursor: settings.followCursor,
        cursorEnabled: hasPointerMoved && !pointerOverControls,
        sensitivity: settings.gazeSensitivity
      });
      const previewStage = resolveAvatarPreviewStage(generationState, speechState, agentExpression);
      const composedSpeechState = speechState === 'draining' && previewStage.speechState === 'speaking'
        ? 'draining'
        : previewStage.speechState;
      const level = settings.voiceSync && ['speaking', 'draining'].includes(composedSpeechState)
        ? readAudioLevel(timestamp) : 0;
      const pose = composeAvatarFacePose({
        generationState: previewStage.generationState,
        speechState: composedSpeechState,
        agentPose: FACE_STATE_POSES[previewStage.expression] || FACE_STATE_POSES.neutral,
        audioLevel: level,
        voiceSync: settings.voiceSync,
        mouthGain: settings.mouthGain,
        availableChannels: knownChannels
      });
      const poseCheck = inspectAvatarFacePose(pose, knownChannels);
      if (poseCheck.valid) renderer.setPose(pose);
      else console.warn('Avatar pose rejected before render:', poseCheck);
      renderer.setGaze(gaze.x, gaze.y, 1);
      verifyFaceRuntime(timestamp, pose, level);
    };
    tickHandle = requestAnimationFrame(frame);
  }

  const protectedPointerSelector =
    'input, textarea, select, button, a, [contenteditable="true"], #chatForm, .chat-toolbar, .topbar, .page-head, .chat-model-picker-panel';
  window.addEventListener('pointermove', event => {
    pointer = { x: event.clientX, y: event.clientY };
    hasPointerMoved = true;
    pointerOverControls = event.target instanceof Element &&
      Boolean(event.target.closest(protectedPointerSelector));
    if (visible) updatePosition();
  }, { passive: true });
  document.addEventListener('focusin', event => {
    if (event.target instanceof Element && event.target.closest(protectedPointerSelector)) {
      pointerOverControls = true;
      if (visible) updatePosition();
    }
  });
  document.addEventListener('focusout', event => {
    if (event.target instanceof Element && event.target.closest(protectedPointerSelector)) {
      pointerOverControls = false;
      if (visible) updatePosition();
    }
  });
  window.addEventListener('resize', () => {
    if (visible) { updateSize(); updatePosition(); }
  }, { passive: true });
  window.addEventListener('scroll', () => {
    if (visible) updatePosition();
  }, { passive: true, capture: true });
  window.addEventListener('ialocal-avatar-pose', event => {
    if (event.detail && event.detail.pose) setAgentPose(event.detail.pose);
  });
  window.addEventListener('ialocal-speech-state', event => {
    if (event.detail && typeof event.detail.type === 'string') setSpeechState(event.detail.type);
  });
  window.addEventListener('ialocal-speech-envelope', event => {
    if (event.detail) queueAudioEnvelope(event.detail);
  });
  if (toggle) toggle.addEventListener('click', () => {
    manualVisibility = !visible;
    setVisible(manualVisibility);
  });

  async function initialize() {
    try {
      settings = { ...DEFAULTS, ...(await AvatarStore.getSettings()) };
      const migration = await AvatarStore.migrateLegacySource(async (source, onProgress) => {
        const { extractFaceFromHtml } = await import('./avatar-extractor.mjs?v=0.3.2');
        return extractFaceFromHtml(source, onProgress);
      }, message => console.info('Avatar migration:', message));
      if (migration.migrated) console.info('Avatar legado convertido para GLB compacto.');
      const blob = await AvatarStore.getModel();
      metadata = await AvatarStore.getMetadata();
      if (!blob) {
        if (toggle) {
          toggle.disabled = true;
          toggle.title = 'Importe o rosto em Configurações → Avatar facial';
        }
        return;
      }
      const { AvatarRenderer } = await import('./avatar-renderer.mjs?v=0.4.0');
      renderer = new AvatarRenderer(canvas, { fpsLimit: settings.frameRate });
      renderer.onStatus = message => console.debug(message);
      const loaded = await renderer.load(blob);
      knownChannels = new Set(renderer.availableMorphChannels);
      updateSize();
      renderer.setZoom(settings.scale);
      integrateLiveSpeech();
      observeChatStream();
      const initiallyVisible = settings.enabled && manualVisibility !== false;
      setVisible(initiallyVisible);
      if (toggle) toggle.textContent = initiallyVisible ? 'Avatar ativo' : 'Avatar';
      console.debug('Avatar facial carregado:', loaded.morphChannelCount, 'Morph Targets');
    } catch (error) {
      console.warn('Avatar facial indisponível:', error);
      if (toggle) {
        toggle.disabled = true;
        toggle.title = 'Falha ao carregar o rosto; confira Configurações → Avatar facial';
      }
    }
  }

  const initializeWhenReady = () => { void initialize(); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initializeWhenReady, { once: true });
  else initializeWhenReady();

  document.addEventListener('visibilitychange', () => {
    if (!renderer) return;
    renderer.setVisible(visible && !document.hidden);
    if (!document.hidden && visible) startTick();
  });
}
