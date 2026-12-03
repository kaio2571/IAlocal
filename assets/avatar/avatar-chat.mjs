/* SPDX-License-Identifier: GPL-3.0-or-later */
import { AvatarStore } from './avatar-store.mjs?v=0.3.0';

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
    enabled: true, followCursor: true, voiceSync: true, aiControl: true,
    scale: 1, gazeSensitivity: 1, mouthGain: 1.25, frameRate: 30
  });
  const RESERVED_AGENT_CHANNELS = new Set([
    'jawopen', 'mouthfunnel',
    'eyelookoutleft', 'eyelookinright', 'eyelookinleft', 'eyelookoutright',
    'eyelookupleft', 'eyelookupright', 'eyelookdownleft', 'eyelookdownright'
  ]);

  const STATE_POSES = Object.freeze({
    thinking: { browDownLeft: 0.14, browDownRight: 0.14, eyeLookUpLeft: 0.16, eyeLookUpRight: 0.16 },
    generating: { browInnerUp: 0.12, eyeWideLeft: 0.08, eyeWideRight: 0.08 },
    error: { browInnerUp: 0.38, mouthFrownLeft: 0.24, mouthFrownRight: 0.24 },
    neutral: {},
    joy: { mouthSmileLeft: 0.58, mouthSmileRight: 0.58, cheekSquintLeft: 0.18, cheekSquintRight: 0.18 },
    sadness: { browInnerUp: 0.52, mouthFrownLeft: 0.32, mouthFrownRight: 0.32 },
    surprise: { browInnerUp: 0.68, eyeWideLeft: 0.58, eyeWideRight: 0.58, jawOpen: 0.16 },
    curiosity: { browInnerUp: 0.35, browOuterUpLeft: 0.2, browOuterUpRight: 0.2 },
    anger: { browDownLeft: 0.28, browDownRight: 0.28, noseSneerLeft: 0.18, noseSneerRight: 0.18, mouthPressLeft: 0.18, mouthPressRight: 0.18 }
  });

  let settings = { ...DEFAULTS };
  let renderer = null;
  let metadata = null;
  let knownChannels = new Set();
  let poseChannels = [];
  let agentPose = {};
  let audioQueue = [];
  let pointer = { x: window.innerWidth * 0.72, y: window.innerHeight * 0.58 };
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
    if (visible) startTick();
    else if (tickHandle) {
      cancelAnimationFrame(tickHandle);
      tickHandle = 0;
    }
    setToggleState();
  }

  function updateSize() {
    const scale = clamp(Number(settings.scale) || 1, 0.65, 1.5);
    dock.style.width = (190 * scale) + 'px';
    dock.style.height = (220 * scale) + 'px';
  }

  function updatePosition() {
    const width = dock.offsetWidth || 190;
    const height = dock.offsetHeight || 220;
    let x;
    let y;
    if (settings.followCursor) {
      x = pointer.x + 22;
      y = pointer.y + 18;
      if (x + width > window.innerWidth - 8) x = pointer.x - width - 22;
      if (y + height > window.innerHeight - 8) y = pointer.y - height - 18;
    } else {
      x = window.innerWidth - width - 20;
      y = window.innerHeight - height - 24;
    }
    x = clamp(x, 8, Math.max(8, window.innerWidth - width - 8));
    y = clamp(y, 8, Math.max(8, window.innerHeight - height - 8));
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

  function sanitizePose(pose) {
    if (!pose || typeof pose !== 'object' || Array.isArray(pose)) return {};
    const clean = {};
    for (const [name, raw] of Object.entries(pose)) {
      const normalized = name.toLowerCase().replace(/[^a-z0-9]/g, '');
      if (!knownChannels.has(normalized) || RESERVED_AGENT_CHANNELS.has(normalized)) continue;
      if (typeof raw !== 'number' || !Number.isFinite(raw)) continue;
      clean[normalized] = clamp(raw, 0, 1);
      if (Object.keys(clean).length >= 16) break;
    }
    return clean;
  }

  function setAgentPose(pose) {
    agentPose = sanitizePose(pose);
  }

  function applyAgentEvent(event) {
    if (!event || typeof event !== 'object') return;
    if (event.type === 'avatar_pose' && event.pose) {
      setAgentPose(event.pose);
      return;
    }
    if (event.type === 'avatar_emotion' && typeof event.emotion === 'string') {
      const emotion = event.emotion.toLowerCase();
      setAgentPose(STATE_POSES[emotion] || STATE_POSES.neutral);
      return;
    }
    if (event.type === 'thinking') {
      agentPose = STATE_POSES.thinking;
    } else if (event.type === 'delta') {
      if (!Object.keys(agentPose).length) agentPose = STATE_POSES.generating;
    } else if (event.type === 'metrics' || event.type === 'complete') {
      agentPose = STATE_POSES.neutral;
    } else if (event.type === 'error') {
      agentPose = STATE_POSES.error;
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
        agentPose = STATE_POSES.neutral;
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
            visible === true && poseChannels.length > 0;
          payload.avatar_control = canControl;
          if (canControl) payload.avatar_channels = poseChannels.slice(0, 128);
          else delete payload.avatar_channels;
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
          if (event && ['complete', 'cancelled', 'error'].includes(event.type)) {
            if (event.type !== 'complete') audioQueue = [];
          }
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
      const gazeX = ((pointer.x - (position.x + position.width * 0.5)) / Math.max(1, position.width * 0.5));
      const gazeY = ((position.y + position.height * 0.5 - pointer.y) / Math.max(1, position.height * 0.5));
      const pose = { ...agentPose };
      if (settings.voiceSync) {
        const level = readAudioLevel(timestamp);
        pose.jawOpen = Math.max(Number(pose.jawOpen) || 0, level * settings.mouthGain * 0.52);
        pose.mouthFunnel = Math.max(Number(pose.mouthFunnel) || 0, level * settings.mouthGain * 0.12);
      }
      renderer.setPose(pose);
      renderer.setGaze(gazeX, gazeY, settings.gazeSensitivity);
    };
    tickHandle = requestAnimationFrame(frame);
  }

  window.addEventListener('pointermove', event => {
    pointer = { x: event.clientX, y: event.clientY };
    if (visible) updatePosition();
  }, { passive: true });
  window.addEventListener('resize', () => {
    if (visible) updatePosition();
  }, { passive: true });
  window.addEventListener('ialocal-avatar-pose', event => {
    if (event.detail && event.detail.pose) setAgentPose(event.detail.pose);
  });
  if (toggle) toggle.addEventListener('click', () => {
    manualVisibility = !visible;
    setVisible(manualVisibility);
  });

  async function initialize() {
    try {
      settings = { ...DEFAULTS, ...(await AvatarStore.getSettings()) };
      const migration = await AvatarStore.migrateLegacySource(async (source, onProgress) => {
        const { extractFaceFromHtml } = await import('./avatar-extractor.mjs?v=0.3.0');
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
      const { AvatarRenderer } = await import('./avatar-renderer.mjs?v=0.3.0');
      renderer = new AvatarRenderer(canvas, { fpsLimit: settings.frameRate });
      renderer.onStatus = message => console.debug(message);
      const loaded = await renderer.load(blob);
      poseChannels = [...new Set(renderer.morphMeshes.flatMap(item =>
        item.channels.map(channel => String(channel.name || '').toLowerCase().replace(/[^a-z0-9]/g, ''))
      ))].filter(name => /^[a-z][a-z0-9]{0,63}$/.test(name)).slice(0, 128);
      knownChannels = new Set(poseChannels);
      updateSize();
      renderer.setZoom(1);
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
