/* SPDX-License-Identifier: GPL-2.0-only */
import { AvatarStore } from './avatar-store.mjs?v=0.4.2';
import { AvatarSessionCoordinator, sanitizeOpenAniGesture } from './avatar-session.mjs?v=0.2.4';
import { FACE_STATE_POSES, composeAvatarFacePose, resolveAvatarExpression, resolveAvatarPreviewStage, resolveAvatarFaceState, inspectAvatarFacePose, isAvatarEngaged, resolveAvatarGazeTarget } from './avatar-state.mjs?v=0.4.0';

if (document.body.dataset.page === 'chat') {
  const $ = id => document.getElementById(id);
  const overlay = $('avatarConversationMode');
  const stage = $('avatarConversationStage');
  const statusNode = $('avatarConversationStatus');
  const closeButton = $('avatarConversationClose');
  const canvas = $('ialocalAvatarCanvas');
  const api = { available: false, open: null, close: null, setLivePose: null, clearLivePose: null, get isOpen(){ return visible; } };
  window.IAlocalAvatar = api;

  const DEFAULTS = Object.freeze({
    enabled: true, followCursor: false, voiceSync: true, aiControl: true, gestureControl: true,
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
  let openAniGeneration = 0;
  let openAniTransition = Promise.resolve();
  let openAniPendingSpeech = [];
  let openAniPendingGestures = [];
  let lastOpenAniGestureAt = Number.NEGATIVE_INFINITY;
  let avatarSessionCoordinator = null;
  let cancelOpenAniFirstPoseWait = null;
  let lastFaceVerification = 0;
  let lastFaceReport = '';
  let pointer = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };
  let hasPointerMoved = false;
  let pointerOverControls = false;
  let visible = false;
  let tickHandle = 0;
  let previousFocus = null;

  function publishAvailability(reason = '') {
    const available = Boolean(settings.enabled === true && renderer && renderer.loaded && overlay &&
      stage && canvas);
    api.available = available;
    api.open = openImmersive;
    api.close = closeImmersive;
    api.setLivePose = input => {
      if (!renderer || !renderer.loaded || !visible) {
        return { active: false, reason: 'avatar_not_visible', boneCount: 0, faceCount: 0 };
      }
      return renderer.setLivePose(input);
    };
    api.clearLivePose = () => {
      if (!renderer || !renderer.loaded || typeof renderer.clearLivePose !== 'function') return false;
      return renderer.clearLivePose();
    };
    window.dispatchEvent(new CustomEvent('ialocal-avatar-availability', {
      detail: { available, reason: available ? '' : reason || 'Importe um rosto facial em Configurações para habilitar o modo.' }
    }));
    return available;
  }

  function setStatus(message) {
    if (statusNode && message) statusNode.textContent = String(message);
  }

  function setPanelLoadState(state, title = '', message = '') {
    if (!stage) return;
    const loadingNode = $('avatarConversationLoading');
    const titleNode = $('avatarConversationLoadingTitle');
    const messageNode = $('avatarConversationLoadingText');
    const loading = state !== 'ready';
    stage.dataset.loading = String(loading);
    stage.dataset.loadState = state;
    stage.setAttribute('aria-busy', String(state === 'loading'));
    if (loadingNode) {
      loadingNode.hidden = !loading;
      loadingNode.dataset.state = state;
    }
    if (titleNode && title) titleNode.textContent = String(title);
    if (messageNode && message) messageNode.textContent = String(message);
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
    if (openAniActive) return true;
    if (openAniStarting || !visible || !renderer || !renderer.loaded) return false;
    const generation = ++openAniGeneration;
    openAniStarting = true;
    openAniPendingSpeech = [];
    openAniPendingGestures = [];
    // The Agent owns a singleton producer. A reopened panel must wait for the
    // previous startup/teardown, even if that startup has not received its ID.
    const attempt = openAniTransition.then(() => {
      if (generation !== openAniGeneration || !visible) return false;
      return startOpenAniAttempt(generation);
    });
    openAniTransition = attempt.catch(() => {});
    return attempt;
  }

  async function startOpenAniAttempt(generation) {
    const isCurrent = () => generation === openAniGeneration && visible;
    if (!renderer.vrm || !renderer.vrm.humanoid) {
      setPanelLoadState('error', 'Movimento corporal indisponível',
        'Este avatar não expõe um rig VRM humanoide compatível com o OpenANI.');
      setStatus('OpenANI requer um avatar VRM humanoide para controlar o corpo.');
      openAniStarting = false;
      return false;
    }

    setPanelLoadState('loading', 'Preparando o avatar',
      'Carregando o movimento corporal e aguardando a primeira pose válida.');
    if (stage) stage.dataset.motionEngine = 'openani-loading';
    setStatus('Iniciando OpenANI generativo · verificando runtime e checkpoints.');

    let resolveFirstPose;
    let firstPoseOutcome = null;
    const firstPosePromise = new Promise(resolve => {
      resolveFirstPose = outcome => {
        if (firstPoseOutcome) return;
        firstPoseOutcome = outcome;
        resolve(outcome);
      };
    });
    const cancelFirstPoseWait = () => resolveFirstPose({ state: 'cancelled' });
    cancelOpenAniFirstPoseWait = cancelFirstPoseWait;

    let session = null;
    try {
      const blob = avatarBlob || await AvatarStore.getModel();
      if (!isCurrent()) return false;
      if (!(blob instanceof Blob) || blob.size < 1024 || blob.size > 80 * 1024 * 1024) {
        throw new Error('openani_avatar_unavailable');
      }
      session = new AvatarSessionCoordinator({
        apiBase: OPENANI_API,
        onPose: pose => {
          if (!isCurrent() || !renderer || avatarSessionCoordinator !== session) return false;
          const applied = renderer.setLivePose(pose);
          // Do not expose the canvas until at least one humanoid bone rotation
          // has been applied to the actual VRM renderer.
          if (!applied || Number(applied.boneCount) < 1) return false;
          resolveFirstPose({ state: 'ready', result: applied });
          return true;
        },
        onStatus: message => {
          if (isCurrent() && avatarSessionCoordinator === session) setStatus(message);
        },
        onError: error => {
          if (!isCurrent() || avatarSessionCoordinator !== session) return;
          console.warn('OpenANI pose stream unavailable:', error);
          openAniActive = false;
          if (stage) stage.dataset.motionEngine = 'idle';
          if (firstPoseOutcome?.state === 'ready') {
            renderer?.clearLiveFacePose?.();
            // Preserve the last valid body pose instead of resetting the visible
            // character to the VRM reference T-pose when the stream drops.
            setStatus('OpenANI perdeu conexão · última pose válida preservada; voz e expressões faciais continuam disponíveis.');
          } else {
            resolveFirstPose({ state: 'error', error });
            if (visible) {
              setPanelLoadState('error', 'Não foi possível preparar o avatar',
                'O OpenANI não entregou uma pose corporal válida. O modelo foi ocultado para evitar a pose de referência.');
              setStatus('OpenANI não recebeu uma pose corporal válida · verifique o runtime e os checkpoints.');
            }
          }
        }
      });
      avatarSessionCoordinator = session;
      session.setConversationState({
        generationState,
        speechState,
        expression: agentExpression
      });
      const ready = await session.start(blob, { device: 'auto' });
      if (ready.stopped || !ready.ready || !isCurrent() || avatarSessionCoordinator !== session || !session.active) {
        await session.stop();
        throw new Error('openani_producer_not_ready');
      }

      const firstPose = await firstPosePromise;
      if (firstPose.state !== 'ready' || !isCurrent() ||
          avatarSessionCoordinator !== session || !session.active) {
        await session.stop();
        if (firstPose.state === 'error' && firstPose.error instanceof Error) throw firstPose.error;
        throw new Error(firstPose.state === 'cancelled'
          ? 'openani_pose_wait_cancelled'
          : 'openani_first_body_pose_unavailable');
      }

      openAniActive = true;
      if (stage) stage.dataset.motionEngine = 'openani';
      setPanelLoadState('ready');
      const rigCheck = ready.rig_diagnostics;
      if (rigCheck && rigCheck.state !== 'contract_verified') {
        console.warn('OpenANI rig.py contract not verified:', rigCheck);
      }
      setStatus('OpenANI generativo ativo · ' +
        (rigCheck?.state === 'contract_verified' ? 'rig.py verificado' : 'rig.py externo não verificado') +
        ' · ' + Number(ready.gestures?.length || 0) + ' gestos disponíveis.');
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
      if (session) {
        if (avatarSessionCoordinator === session) avatarSessionCoordinator = null;
        try { await session.stop(); } catch {}
      }
      if (!isCurrent()) return false;
      openAniPendingSpeech = [];
      openAniPendingGestures = [];
      console.warn('OpenANI runtime unavailable; keeping the reference pose hidden:', error);
      if (stage) stage.dataset.motionEngine = 'idle';
      const reason = String(error && error.message || 'falha desconhecida')
        .replace(/[^a-zA-Z0-9_.:-]/g, '_').slice(0, 100);
      if (visible) {
        setPanelLoadState('error', 'Avatar aguardando correção do movimento',
          'Nenhuma pose corporal válida foi recebida. A pose de referência permanece oculta.');
        setStatus('OpenANI indisponível (' + reason + ') · o modelo foi ocultado para não exibir a T-pose.');
      }
      return false;
    } finally {
      if (generation === openAniGeneration) openAniStarting = false;
      if (cancelOpenAniFirstPoseWait === cancelFirstPoseWait) {
        cancelOpenAniFirstPoseWait = null;
      }
    }
  }

  async function stopOpenAni() {
    const wasActive = openAniActive || openAniStarting;
    ++openAniGeneration;
    openAniActive = false;
    openAniStarting = false;
    openAniPendingSpeech = [];
    openAniPendingGestures = [];
    const cancelFirstPoseWait = cancelOpenAniFirstPoseWait;
    cancelOpenAniFirstPoseWait = null;
    cancelFirstPoseWait?.();
    const session = avatarSessionCoordinator;
    avatarSessionCoordinator = null;
    // Renderer pose cleanup is owned by closeImmersive so a renderer failure
    // cannot reject this async operation before the dialog has been restored.
    const stopping = (async () => {
      if (session) {
        try { await session.stop(); }
        catch (error) { console.debug('OpenANI stop cleanup:', error); }
      }
    })();
    openAniTransition = Promise.all([openAniTransition, stopping]).then(() => {});
    await openAniTransition;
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
    if (settings.gestureControl !== true) return false;
    const gestureName = sanitizeOpenAniGesture(name);
    if (!gestureName) return false;
    if (openAniStarting && !openAniActive) {
      if (openAniPendingGestures.some(item => item.name === gestureName)) return false;
      if (openAniPendingGestures.length >= 1) return false;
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
      if (result === false && visible && openAniActive && avatarSessionCoordinator === session) {
        console.debug('OpenANI did not queue gesture:', gestureName);
      }
    }).catch(error => {
      console.warn('OpenANI gesture request failed:', gestureName, error);
      if (visible && openAniActive && avatarSessionCoordinator === session) {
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

  let resourceMonitorMutationObserver = null;
  let resourceMonitorResizeObserver = null;
  let panelGeometryFrame = 0;

  function syncAvatarPanelToResourceMonitor() {
    if (!visible || !overlay || overlay.hidden) return false;
    const monitor = $('ialocalResourceMonitor');
    if (!monitor) return false;
    const monitorRect = monitor.getBoundingClientRect();
    if (!(monitorRect.width > 0)) return false;

    const sidePlacement = monitor.dataset.placement === 'side';
    // Use the live preview rectangle instead of duplicating its CSS width rules.
    // The dock changes from 400px/500px previews to viewport-relative mobile
    // widths, and can expand while hovered; its actual rectangle is canonical.
    const panelWidth = monitorRect.width;
    const panelLeft = monitorRect.left;
    overlay.style.width = panelWidth + 'px';
    overlay.style.left = panelLeft + 'px';
    overlay.style.right = 'auto';
    overlay.style.transform = 'none';

    const compactFan = monitor.querySelector('[data-resource-fan-compact]');
    const compactFanTop = compactFan && getComputedStyle(compactFan).visibility !== 'hidden'
      ? compactFan.getBoundingClientRect().top
      : Number.POSITIVE_INFINITY;
    const referenceTop = Math.min(
      Number.isFinite(compactFanTop) ? compactFanTop : monitorRect.top,
      monitor.classList.contains('is-expanded') ? monitorRect.top : Number.POSITIVE_INFINITY
    );
    const safeTop = sidePlacement ? Math.max(108, Math.min(184, window.innerHeight * 0.2)) : 88;
    const preferredHeight = sidePlacement
      ? Math.min(480, window.innerHeight * 0.44)
      : window.innerWidth <= 480
        ? Math.min(300, window.innerHeight * 0.36)
        : window.innerWidth <= 850
          ? Math.min(320, window.innerHeight * 0.40)
          : Math.min(370, window.innerHeight * 0.42);
    const minimumHeight = sidePlacement ? 280 : window.innerWidth <= 480 ? 210 : window.innerWidth <= 850 ? 220 : 230;
    const availableHeight = Math.max(minimumHeight, referenceTop - safeTop - 12);
    const panelHeight = Math.max(minimumHeight, Math.min(preferredHeight, availableHeight));
    const panelTop = sidePlacement ? safeTop : Math.max(safeTop, referenceTop - panelHeight - 12);

    overlay.style.top = panelTop + 'px';
    overlay.style.bottom = 'auto';
    overlay.style.height = panelHeight + 'px';
    overlay.style.maxHeight = panelHeight + 'px';
    return true;
  }

  function queueAvatarPanelGeometrySync() {
    if (!visible || panelGeometryFrame) return;
    panelGeometryFrame = requestAnimationFrame(() => {
      panelGeometryFrame = 0;
      if (syncAvatarPanelToResourceMonitor()) renderer?.resize();
    });
  }

  function observeResourceMonitorGeometry() {
    const monitor = $('ialocalResourceMonitor');
    if (!monitor) return;
    resourceMonitorMutationObserver?.disconnect();
    resourceMonitorResizeObserver?.disconnect();
    if (typeof MutationObserver === 'function') {
      resourceMonitorMutationObserver = new MutationObserver(queueAvatarPanelGeometrySync);
      resourceMonitorMutationObserver.observe(monitor, {
        attributes: true,
        attributeFilter: ['class', 'style', 'data-placement']
      });
    }
    if (typeof ResizeObserver === 'function') {
      resourceMonitorResizeObserver = new ResizeObserver(queueAvatarPanelGeometrySync);
      resourceMonitorResizeObserver.observe(monitor);
    }
  }

  function disconnectResourceMonitorGeometry() {
    resourceMonitorMutationObserver?.disconnect();
    resourceMonitorMutationObserver = null;
    resourceMonitorResizeObserver?.disconnect();
    resourceMonitorResizeObserver = null;
    if (panelGeometryFrame) {
      cancelAnimationFrame(panelGeometryFrame);
      panelGeometryFrame = 0;
    }
    if (overlay) {
      for (const property of ['width','left','right','transform','top','bottom','height','max-height']) {
        overlay.style.removeProperty(property);
      }
    }
  }

  function openImmersive() {
    if (visible) return true;
    if (!publishAvailability()) {
      setStatus('Avatar indisponível · importe ou habilite o avatar em Configurações.');
      return false;
    }
    try {
      previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      if (overlay) {
        overlay.hidden = false;
        overlay.style.removeProperty('display');
        overlay.setAttribute('aria-hidden', 'false');
        overlay.setAttribute('data-open', 'true');
      }

      setPanelLoadState('loading', 'Preparando o avatar',
        'Aguardando o modelo e a primeira pose corporal válida.');
      setVisible(true);
      syncAvatarPanelToResourceMonitor();
      observeResourceMonitorGeometry();
      setStatus('Preparando avatar · a pose será exibida após a inicialização do movimento.');
      void startOpenAni();
      requestAnimationFrame(() => {
        if (!visible) return;
        syncAvatarPanelToResourceMonitor();
        renderer?.resize();
        startTick();
      });
      window.dispatchEvent(new CustomEvent('ialocal-avatar-visibility', { detail: { visible: true } }));
      return true;
    } catch (error) {
      console.warn('Não foi possível abrir o painel do avatar:', error);
      closeImmersive({ restoreFocus: false });
      setStatus('Não foi possível abrir o avatar. O Chat permanece disponível.');
      return false;
    }
  }

  function closeImmersive(options = {}) {
    if (!visible && overlay?.hidden !== false) return false;

    // Hide the visual panel first. Runtime/renderer cleanup remains best-effort.
    visible = false;
    disconnectResourceMonitorGeometry();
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
      runCleanup('panel hidden state', () => { overlay.hidden = true; });
      runCleanup('panel accessibility state', () => overlay.setAttribute('aria-hidden', 'true'));
      runCleanup('panel display state', () => { overlay.style.display = 'none'; });
      runCleanup('panel open marker', () => overlay.removeAttribute('data-open'));
    }

    const focusTarget = previousFocus;
    previousFocus = null;
    if (options.restoreFocus !== false && focusTarget?.isConnected) {
      runCleanup('restore focus', () => focusTarget.focus());
    }

    // Stop the OpenANI producer and clear the live pose without touching Chat DOM.
    void stopOpenAni().catch(error => {
      console.warn('Avatar close cleanup failed (OpenANI session):', error);
    });
    runCleanup('live pose', () => renderer?.clearLivePose?.());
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

  function applyAgentEvent(event) {
    if (!event || typeof event !== 'object') return;
    if (event.type === 'avatar_gesture') {
      if (settings.gestureControl === true) {
        scheduleOpenAniGesture(event.name, event.duration_sec);
      }
      return;
    }
    if (event.type === 'avatar_expression') {
      agentExpression = resolveAvatarExpression(event.mode);
      syncAvatarSessionState();
      return;
    }
    if (event.type === 'status') {
      if (generationState === 'idle' || generationState === 'error') agentExpression = 'neutral';
      if (event.phase === 'generating') generationState = 'generating';
      else if (['preparing', 'deep_inspection'].includes(event.phase)) generationState = 'thinking';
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
          const canControlGestures = settings.enabled === true && settings.gestureControl === true &&
            visible === true;
          payload.avatar_control = canControl;
          payload.avatar_gesture_control = canControlGestures;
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
    'input, textarea, select, button, a, [contenteditable="true"], .chat-composer, .chat-toolbar, .topbar, .page-head, .chat-model-picker-panel';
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
    if (visible) {
      syncAvatarPanelToResourceMonitor();
      renderer?.resize();
    }
  }, { passive: true });
  window.addEventListener('ialocal-speech-state', event => {
    if (event.detail && typeof event.detail.type === 'string') setSpeechState(event.detail.type);
  });
  window.addEventListener('ialocal-speech-envelope', event => {
    if (event.detail) queueAudioEnvelope(event.detail);
  });
  closeButton?.addEventListener('click', () => closeImmersive());
  // The avatar panel is non-modal: it does not trap focus or intercept Chat shortcuts.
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
      if (!overlay || !stage || !canvas) {
        publishAvailability('A estrutura do painel do avatar não está disponível nesta página.');
        return;
      }
      const { AvatarRenderer } = await import('./avatar-renderer.mjs?v=0.5.7');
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
        ? 'Avatar padrão do IAlocal pronto · clique em Mostrar avatar.'
        : 'Rosto pronto · clique em Mostrar avatar.');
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
