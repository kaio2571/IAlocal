/* SPDX-License-Identifier: GPL-2.0-only */
import { AvatarStore } from './avatar-store.mjs?v=0.4.1';
import { resolveAvatarChatBodyAnimation } from './avatar-animation-controller.mjs?v=0.1.0';
import { AvatarSessionCoordinator, sanitizeOpenAniGesture } from './avatar-session.mjs?v=0.2.3';
import { FACE_STATE_POSES, composeAvatarFacePose, resolveAvatarExpression, resolveAvatarPreviewStage, resolveAvatarFaceState, inspectAvatarFacePose, isAvatarEngaged, resolveAvatarGazeTarget } from './avatar-state.mjs?v=0.4.0';

if (document.body.dataset.page === 'chat') {
  const $ = id => document.getElementById(id);
  const overlay = $('avatarConversationMode');
  const stage = $('avatarConversationStage');
  const statusNode = $('avatarConversationStatus');
  const closeButton = $('avatarConversationClose');
  const canvas = $('ialocalAvatarCanvas');
  const messagesNode = $('chatMessages');
  const composerNode = $('chatForm');
  const messagesHost = $('avatarConversationMessagesHost');
  const composerHost = $('avatarConversationComposerHost');
  const chatPanel = $('chatPanel');
  const appShell = document.querySelector('.app-shell');
  const runtimeDock = $('chatRuntimeDock');
  const api = { available: false, open: null, close: null, setLivePose: null, clearLivePose: null, get isOpen(){ return visible; } };
  window.IAlocalAvatar = api;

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
  let avatarBlob = null;
  let openAniActive = false;
  let openAniStarting = false;
  let openAniPendingSpeech = [];
  let openAniPendingGestures = [];
  let lastOpenAniGestureAt = Number.NEGATIVE_INFINITY;
  let avatarSessionCoordinator = null;
  const bodyAnimationCache = new Map();
  let activeBodyAnimationId = null;
  let pendingBodyAnimationId = null;
  let bodyAnimationRequestId = 0;
  let lastFaceVerification = 0;
  let lastFaceReport = '';
  let pointer = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };
  let hasPointerMoved = false;
  let pointerOverControls = false;
  let visible = false;
  let tickHandle = 0;
  let messagesPlaceholder = null;
  let composerPlaceholder = null;
  let previousFocus = null;
  let previousChatPanelHidden = false;
  let previousAppShellInert = false;
  let previousRuntimeDockInert = false;

  function publishAvailability(reason = '') {
    const available = Boolean(settings.enabled === true && renderer && renderer.loaded && overlay &&
      stage && canvas && messagesNode && composerNode && messagesHost && composerHost);
    api.available = available;
    api.open = openImmersive;
    api.close = closeImmersive;
    api.setLivePose = input => {
      if (!renderer || !renderer.loaded || !visible) {
        return { active: false, reason: 'avatar_not_visible', boneCount: 0, faceCount: 0 };
      }
      const result = renderer.setLivePose(input);
      if (result.boneCount > 0) stopChatBodyAnimation();
      return result;
    };
    api.clearLivePose = () => {
      if (!renderer || !renderer.loaded) return false;
      const cleared = renderer.clearLivePose();
      syncChatBodyAnimation();
      return cleared;
    };
    window.dispatchEvent(new CustomEvent('ialocal-avatar-availability', {
      detail: { available, reason: available ? '' : reason || 'Importe um rosto facial em Configurações para habilitar o modo.' }
    }));
    return available;
  }

  function setStatus(message) {
    if (statusNode && message) statusNode.textContent = String(message);
  }

  const OPENANI_API = 'http://127.0.0.1:47653/v1/avatar/openani';

  function syncAvatarSessionState() {
    avatarSessionCoordinator?.setConversationState({
      generationState,
      speechState,
      expression: agentExpression
    });
  }

  async function startOpenAni() {
    if (openAniActive || openAniStarting || !visible || !renderer || !renderer.loaded || !renderer.vrm) return;
    openAniStarting = true;
    openAniPendingSpeech = [];
    openAniPendingGestures = [];
    if (stage) stage.dataset.motionEngine = 'openani-loading';
    setStatus('Iniciando OpenANI generativo · verificando runtime e checkpoints; VRMA permanece como fallback.');
    try {
      const blob = avatarBlob || await AvatarStore.getModel();
      if (!(blob instanceof Blob) || blob.size < 1024 || blob.size > 80 * 1024 * 1024) {
        throw new Error('openani_avatar_unavailable');
      }
      const session = new AvatarSessionCoordinator({
        apiBase: OPENANI_API,
        onPose: pose => {
          if (!openAniActive || !visible || !renderer) return;
          const applied = renderer.setLivePose(pose);
          if (applied.boneCount > 0 && (activeBodyAnimationId || pendingBodyAnimationId)) {
            stopChatBodyAnimation();
          }
        },
        onStatus: message => setStatus(message),
        onError: error => {
          console.warn('OpenANI pose stream unavailable; restoring VRMA/RMS fallback:', error);
          openAniActive = false;
          if (stage) stage.dataset.motionEngine = 'vrma-fallback';
          if (renderer) renderer.clearLivePose();
          if (visible) syncChatBodyAnimation();
          setStatus('OpenANI perdeu conexão · retomando VRMA e sincronismo RMS.');
        }
      });
      avatarSessionCoordinator = session;
      session.setConversationState({
        generationState,
        speechState,
        expression: agentExpression
      });
      const ready = await session.start(blob, { device: 'auto' });
      if (ready.stopped || !ready.ready || !visible || avatarSessionCoordinator !== session) {
        await session.stop();
        throw new Error('openani_producer_not_ready');
      }
      openAniActive = true;
      if (stage) stage.dataset.motionEngine = 'openani';
      setStatus('OpenANI generativo ativo · dispositivo automático · ' + Number(ready.gestures?.length || 0) + ' gestos disponíveis.');
      for (const chunk of openAniPendingSpeech.splice(0)) session.queueSpeechChunk(chunk);
      for (const gesture of openAniPendingGestures.splice(0)) {
        scheduleOpenAniGesture(gesture.name, gesture.durationSec);
      }
      session.setConversationState({
        generationState,
        speechState,
        expression: agentExpression
      });
      return true;
    } catch (error) {
      openAniPendingSpeech = [];
      openAniPendingGestures = [];
      if (avatarSessionCoordinator) {
        const session = avatarSessionCoordinator;
        avatarSessionCoordinator = null;
        try { await session.stop(); } catch {}
      }
      console.warn('OpenANI runtime unavailable; preserving VRMA fallback:', error);
      if (stage) stage.dataset.motionEngine = 'vrma-fallback';
      const reason = String(error && error.message || 'falha desconhecida')
        .replace(/[^a-zA-Z0-9_.:-]/g, '_').slice(0, 100);
      setStatus('OpenANI indisponível (' + reason + ') · mantendo as animações VRMA.');
      return false;
    } finally {
      openAniStarting = false;
    }
  }

  async function stopOpenAni() {
    const wasActive = openAniActive || openAniStarting;
    openAniActive = false;
    openAniStarting = false;
    openAniPendingSpeech = [];
    openAniPendingGestures = [];
    const session = avatarSessionCoordinator;
    avatarSessionCoordinator = null;
    // Renderer pose cleanup is owned by closeImmersive so a renderer failure
    // cannot reject this async operation before the dialog has been restored.
    if (session) {
      try { await session.stop(); }
      catch (error) { console.debug('OpenANI stop cleanup:', error); }
    }
    if (visible) syncChatBodyAnimation();
    return wasActive;
  }

  function queueOpenAniSpeechChunk(chunk) {
    if (!chunk || !(chunk.samples instanceof Float32Array) ||
        !Number.isFinite(chunk.sampleRateHz) || !Number.isFinite(chunk.scheduledAtMs)) return;
    if (avatarSessionCoordinator) {
      avatarSessionCoordinator.queueSpeechChunk(chunk);
      return;
    }
    if (openAniStarting && openAniPendingSpeech.length < 12) openAniPendingSpeech.push(chunk);
  }

  function scheduleOpenAniGesture(name, durationSec = 3.6) {
    const gestureName = sanitizeOpenAniGesture(name);
    if (!gestureName) return false;
    if (openAniStarting && !openAniActive) {
      if (openAniPendingGestures.length >= 2) openAniPendingGestures.shift();
      openAniPendingGestures.push({ name: gestureName, durationSec });
      return true;
    }
    const session = avatarSessionCoordinator;
    if (!openAniActive || !session) return false;
    if (session.availableGestures instanceof Set && !session.availableGestures.has(gestureName)) {
      console.debug('OpenANI gesture is not present in the loaded checkpoint:', gestureName);
      return false;
    }
    const now = performance.now();
    if (now - lastOpenAniGestureAt < 6500) return false;
    lastOpenAniGestureAt = now;
    void session.gesture(gestureName, durationSec, now + 120).then(result => {
      if (result === false && visible && openAniActive) {
        console.debug('OpenANI did not queue gesture:', gestureName);
      }
    }).catch(error => {
      console.warn('OpenANI gesture request failed:', gestureName, error);
      if (visible && openAniActive) {
        setStatus('OpenANI não conseguiu executar o gesto ' + gestureName + '.');
      }
    });
    return true;
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, Number.isFinite(value) ? value : 0));
  }

  function setVisible(next) {
    visible = Boolean(next && renderer && renderer.loaded);
    if (renderer) renderer.setVisible(visible);
    if (visible) {
      renderer.resize();
      startTick();
    } else if (tickHandle) {
      cancelAnimationFrame(tickHandle);
      tickHandle = 0;
    }
  }

  function moveNodeToHost(node, host, label) {
    if (!node || !host || !node.parentNode) throw new Error('avatar_conversation_dom_unavailable');
    const placeholder = document.createComment(label);
    node.parentNode.insertBefore(placeholder, node);
    host.appendChild(node);
    return placeholder;
  }

  function restoreNode(node, placeholder, fallbackParent) {
    if (!node) return;
    if (placeholder && placeholder.parentNode) placeholder.replaceWith(node);
    else if (fallbackParent) fallbackParent.appendChild(node);
  }

  function focusableElements() {
    if (!overlay) return [];
    return [...overlay.querySelectorAll('button:not(:disabled),input:not(:disabled),textarea:not(:disabled),select:not(:disabled),a[href],[tabindex]:not([tabindex="-1"])')]
      .filter(node => !node.hidden && node.getClientRects().length);
  }

  function handleOverlayKeydown(event) {
    const overlayOpen = Boolean(overlay && !overlay.hidden && overlay.getAttribute('aria-hidden') === 'false');
    if (event.key === 'Escape' && overlayOpen) {
      event.preventDefault();
      event.stopPropagation();
      closeImmersive();
      return;
    }
    if (!visible || !overlayOpen) return;
    if (event.key !== 'Tab') return;
    const focusable = focusableElements();
    if (!focusable.length) {
      event.preventDefault();
      closeButton?.focus();
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  function openImmersive() {
    if (visible) return true;
    if (!publishAvailability()) {
      setStatus('Rosto indisponível · importe ou habilite o avatar em Configurações.');
      return false;
    }
    try {
      previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      previousChatPanelHidden = Boolean(chatPanel?.hidden);
      previousAppShellInert = Boolean(appShell?.inert);
      previousRuntimeDockInert = Boolean(runtimeDock?.inert);

      messagesPlaceholder = moveNodeToHost(messagesNode, messagesHost, 'chat-messages-return-point');
      composerPlaceholder = moveNodeToHost(composerNode, composerHost, 'chat-composer-return-point');
      if (chatPanel) chatPanel.hidden = true;

      if (overlay) {
        overlay.hidden = false;
        overlay.style.removeProperty('display');
        overlay.setAttribute('aria-hidden', 'false');
        overlay.setAttribute('data-open', 'true');
      }
      document.documentElement.classList.add('avatar-conversation-open');
      document.body.classList.add('avatar-conversation-open');
      if (appShell) appShell.inert = true;
      if (runtimeDock) runtimeDock.inert = true;

      setVisible(true);
      setStatus('Conversa conectada ao histórico do Chat.');
      syncChatBodyAnimation();
      void startOpenAni();
      requestAnimationFrame(() => {
        if (!visible) return;
        renderer?.resize();
        messagesNode.scrollTop = messagesNode.scrollHeight;
        closeButton?.focus();
        startTick();
      });
      window.dispatchEvent(new CustomEvent('ialocal-avatar-visibility', { detail: { visible: true } }));
      return true;
    } catch (error) {
      console.warn('Não foi possível abrir o modo de conversa facial:', error);
      closeImmersive({ restoreFocus: false });
      setStatus('Não foi possível abrir o modo facial. O Chat permanece disponível.');
      return false;
    }
  }

  function closeImmersive(options = {}) {
    if (!visible && overlay?.hidden !== false && !messagesPlaceholder && !composerPlaceholder) return false;

    // Commit the UI transition first. Runtime/renderer cleanup is best-effort
    // and must never leave the dialog open or the Chat nodes detached.
    visible = false;
    const runCleanup = (label, operation) => {
      try { operation(); }
      catch (error) { console.warn('Avatar close cleanup failed (' + label + '):', error); }
    };

    if (tickHandle) {
      const frame = tickHandle;
      tickHandle = 0;
      runCleanup('animation frame', () => cancelAnimationFrame(frame));
    }

    if (overlay) {
      runCleanup('dialog hidden state', () => { overlay.hidden = true; });
      runCleanup('dialog accessibility state', () => overlay.setAttribute('aria-hidden', 'true'));
      runCleanup('dialog display state', () => { overlay.style.display = 'none'; });
      runCleanup('dialog open marker', () => overlay.removeAttribute('data-open'));
    }
    runCleanup('document root class', () => document.documentElement.classList.remove('avatar-conversation-open'));
    runCleanup('document body class', () => document.body.classList.remove('avatar-conversation-open'));
    runCleanup('application inert state', () => { if (appShell) appShell.inert = previousAppShellInert; });
    runCleanup('runtime dock inert state', () => { if (runtimeDock) runtimeDock.inert = previousRuntimeDockInert; });

    const messagesReturnPoint = messagesPlaceholder;
    const composerReturnPoint = composerPlaceholder;
    messagesPlaceholder = null;
    composerPlaceholder = null;

    runCleanup('restore messages', () => restoreNode(messagesNode, messagesReturnPoint, chatPanel));
    if (messagesNode && chatPanel && messagesNode.parentNode !== chatPanel) {
      runCleanup('messages fallback', () => chatPanel.appendChild(messagesNode));
    }
    runCleanup('restore composer', () => restoreNode(composerNode, composerReturnPoint, chatPanel));
    if (composerNode && chatPanel && composerNode.parentNode !== chatPanel) {
      runCleanup('composer fallback', () => chatPanel.appendChild(composerNode));
    }
    runCleanup('chat panel visibility', () => {
      if (chatPanel) chatPanel.hidden = previousChatPanelHidden;
    });

    const focusTarget = previousFocus;
    previousFocus = null;
    if (options.restoreFocus !== false && focusTarget?.isConnected) {
      runCleanup('restore focus', () => focusTarget.focus());
    }

    // Stop producers before touching the renderer. Each teardown step is
    // isolated so a stale VRM pose or lost WebGL context cannot block closure.
    void stopOpenAni().catch(error => {
      console.warn('Avatar close cleanup failed (OpenANI session):', error);
    });
    runCleanup('body animation', () => stopChatBodyAnimation());
    runCleanup('live pose', () => renderer?.clearLivePose());
    runCleanup('renderer visibility', () => renderer?.setVisible(false));
    runCleanup('visibility event', () => {
      window.dispatchEvent(new CustomEvent('ialocal-avatar-visibility', { detail: { visible: false } }));
    });
    return true;
  }

  function isEngaged() {
    return isAvatarEngaged(generationState, speechState);
  }

  function getAvatarBounds() {
    const rect = stage?.getBoundingClientRect();
    if (!rect || rect.width < 1 || rect.height < 1) {
      return { left: window.innerWidth * .15, top: window.innerHeight * .08,
        width: window.innerWidth * .7, height: window.innerHeight * .6 };
    }
    return { left: rect.left, top: rect.top, width: rect.width, height: rect.height };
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

  function loadChatBodyAnimation(item) {
    if (bodyAnimationCache.has(item.id)) return bodyAnimationCache.get(item.id);
    const task = (async () => {
      const url = new URL('./animations/' + item.file, import.meta.url);
      const response = await fetch(url, { cache: 'force-cache' });
      if (!response || !response.ok) throw new Error('avatar_vrma_download_failed:' + item.file);
      const blob = await response.blob();
      if (blob.size !== item.sizeBytes) throw new Error('avatar_vrma_size_mismatch:' + item.file);
      return renderer.loadAnimation(blob);
    })().catch(error => {
      bodyAnimationCache.delete(item.id);
      throw error;
    });
    bodyAnimationCache.set(item.id, task);
    return task;
  }

  function stopChatBodyAnimation() {
    bodyAnimationRequestId += 1;
    pendingBodyAnimationId = null;
    const hadActiveAnimation = Boolean(activeBodyAnimationId);
    activeBodyAnimationId = null;
    if (renderer && hadActiveAnimation) renderer.stopAnimation();
  }

  function syncChatBodyAnimation() {
    if (!visible || !renderer || !renderer.loaded || !renderer.vrm) return;
    if (renderer.hasLiveBodyPose) {
      if (activeBodyAnimationId || pendingBodyAnimationId) stopChatBodyAnimation();
      return;
    }
    const item = resolveAvatarChatBodyAnimation(generationState, speechState, agentExpression);
    if (!item) {
      if (activeBodyAnimationId || pendingBodyAnimationId) stopChatBodyAnimation();
      return;
    }
    if (item.id === activeBodyAnimationId || item.id === pendingBodyAnimationId) return;

    const requestId = ++bodyAnimationRequestId;
    pendingBodyAnimationId = item.id;
    void loadChatBodyAnimation(item).then(result => {
      if (requestId !== bodyAnimationRequestId || !visible || !renderer || !renderer.vrm) return;
      if (renderer.hasLiveBodyPose) {
        if (pendingBodyAnimationId === item.id) pendingBodyAnimationId = null;
        return;
      }
      renderer.playAnimation(result.clip, { loop: item.loop, fadeSeconds: 0.28 });
      activeBodyAnimationId = item.id;
      pendingBodyAnimationId = null;
    }).catch(error => {
      if (requestId !== bodyAnimationRequestId) return;
      pendingBodyAnimationId = null;
      console.warn('Avatar body animation unavailable:', item.file, error);
    });
  }

  function applyAgentEvent(event) {
    if (!event || typeof event !== 'object') return;
    if (event.type === 'avatar_gesture') {
      scheduleOpenAniGesture(event.name, event.duration_sec);
      return;
    }
    if (event.type === 'avatar_expression') {
      agentExpression = resolveAvatarExpression(event.mode);
      syncChatBodyAnimation();
      syncAvatarSessionState();
      return;
    }
    if (event.type === 'status') {
      if (generationState === 'idle' || generationState === 'error') agentExpression = 'neutral';
      if (event.phase === 'generating') generationState = 'generating';
      else if (['preparing', 'deep_inspection'].includes(event.phase)) generationState = 'thinking';
      syncChatBodyAnimation();
      syncAvatarSessionState();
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
    syncChatBodyAnimation();
    syncAvatarSessionState();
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
    syncChatBodyAnimation();
    syncAvatarSessionState();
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
    if (stage) {
      stage.dataset.faceState = faceState;
      stage.dataset.faceHealth = health;
      stage.dataset.expressionMode = agentExpression;
      stage.dataset.previewMode = previewStage.id;
      stage.setAttribute('aria-label', 'Avatar facial · ' + (faceLabels[faceState] || faceState) +
        ' · ' + (healthLabels[health] || health));
    }
    setStatus((faceLabels[faceState] || faceState) + ' · ' + (healthLabels[health] || health));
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
        agentExpression = 'neutral';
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
        onAudioChunk(chunk) {
          if (typeof cfg.onAudioChunk === 'function') {
            try { cfg.onAudioChunk(chunk); } catch {}
          }
          queueOpenAniSpeechChunk(chunk);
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
    syncChatBodyAnimation();
    const frame = timestamp => {
      tickHandle = requestAnimationFrame(frame);
      if (!visible || !renderer || document.hidden) return;
      const bounds = getAvatarBounds();
      const gaze = resolveAvatarGazeTarget({
        generationState, speechState, pointer,
        avatarRect: bounds,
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
    
  }, { passive: true });
  document.addEventListener('focusin', event => {
    if (event.target instanceof Element && event.target.closest(protectedPointerSelector)) {
      pointerOverControls = true;
      
    }
  });
  document.addEventListener('focusout', event => {
    if (event.target instanceof Element && event.target.closest(protectedPointerSelector)) {
      pointerOverControls = false;
      
    }
  });
  window.addEventListener('resize', () => {
    if (visible) renderer?.resize();
  }, { passive: true });
  window.addEventListener('ialocal-speech-state', event => {
    if (event.detail && typeof event.detail.type === 'string') setSpeechState(event.detail.type);
  });
  window.addEventListener('ialocal-speech-envelope', event => {
    if (event.detail) queueAudioEnvelope(event.detail);
  });
  closeButton?.addEventListener('click', () => closeImmersive());
  // The close control is the deliberate focus target in immersive mode.
  // Handle Escape on the target itself as a fallback to document shortcuts.
  closeButton?.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || overlay?.hidden !== false) return;
    event.preventDefault();
    event.stopPropagation();
    closeImmersive();
  }, true);
  // Capture Escape before nested chat controls or popovers can stop propagation.
  // The modal owns Escape before document-level Chat popovers can process it.
  document.addEventListener('keydown', handleOverlayKeydown, true);
  window.addEventListener('ialocal-avatar-open', () => openImmersive());
  window.addEventListener('ialocal-avatar-close', () => closeImmersive());

  async function initialize() {
    try {
      settings = { ...DEFAULTS, ...(await AvatarStore.getSettings()) };
      const migration = await AvatarStore.migrateLegacySource(async (source, onProgress) => {
        const { extractFaceFromHtml } = await import('./avatar-extractor.mjs?v=0.3.2');
        return extractFaceFromHtml(source, onProgress);
      }, message => console.info('Avatar migration:', message));
      if (migration.migrated) console.info('Avatar legado convertido para GLB compacto.');
      const blob = await AvatarStore.getModel();
      avatarBlob = blob;
      metadata = await AvatarStore.getMetadata();
      if (settings.enabled !== true) {
        publishAvailability('O modo de conversa facial está desativado nas Configurações.');
        return;
      }
      if (!blob) {
        publishAvailability('Importe um rosto facial em Configurações para habilitar o modo.');
        return;
      }
      if (!overlay || !stage || !canvas || !messagesNode || !composerNode || !messagesHost || !composerHost) {
        publishAvailability('A estrutura do modo de conversa facial não está disponível nesta página.');
        return;
      }
      const { AvatarRenderer } = await import('./avatar-renderer.mjs?v=0.5.4');
      renderer = new AvatarRenderer(canvas, { fpsLimit: settings.frameRate });
      renderer.setVisible(false);
      renderer.onStatus = message => setStatus(message);
      const loaded = await renderer.load(blob);
      knownChannels = new Set(renderer.availableMorphChannels);
      renderer.setVisible(false);
      renderer.setZoom(settings.scale);
      integrateLiveSpeech();
      observeChatStream();
      setStatus(metadata && metadata.source === 'bundled-default'
        ? 'Avatar padrão do IAlocal pronto · abra o modo a partir de uma resposta do Chat.'
        : 'Rosto pronto · abra o modo a partir de uma resposta do Chat.');
      publishAvailability();
      console.debug('Avatar facial carregado:', loaded.morphChannelCount, 'Morph Targets');
    } catch (error) {
      console.warn('Avatar facial indisponível:', error);
      publishAvailability('Falha ao carregar o rosto. Confira Configurações → Avatar facial.');
    }
  }

  const initializeWhenReady = () => { void initialize(); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initializeWhenReady, { once: true });
  else initializeWhenReady();

  document.addEventListener('visibilitychange', () => {
    if (!renderer) return;
    renderer.setVisible(visible && !document.hidden);
    if (!document.hidden && visible) {
      renderer.resize();
      startTick();
    }
  });
}
