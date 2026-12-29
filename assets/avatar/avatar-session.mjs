/* SPDX-License-Identifier: GPL-2.0-only */
/**
 * Owns one Chat + TTS + OpenANI avatar session and its shared browser clock.
 * Pose output is consumed through a single NDJSON stream; speech and semantic
 * state remain independent, bounded inputs to the same producer process.
 */

const API_HEADER = 'X-IAlocal-Client';
const MAX_PENDING_SPEECH = 8;
const MAX_SPEECH_BYTES = 8 * 1024 * 1024;
export const OPENANI_POSE_STARTUP_TIMEOUT_MS = 30000;
export const OPENANI_POSE_STALE_TIMEOUT_MS = 8000;

export const OPENANI_AUTO_GESTURES = Object.freeze([
  'wave', 'wave-high', 'wave-left', 'wave-both',
  'heart', 'heart-cheek', 'heart-send'
]);
const OPENANI_AUTO_GESTURE_SET = new Set(OPENANI_AUTO_GESTURES);
const OPENANI_MOTION_PRESETS = new Set(['calm', 'lively', 'weight-shift']);

export function sanitizeOpenAniGesture(value) {
  if (typeof value !== 'string') return null;
  const name = value.trim().toLowerCase();
  return OPENANI_AUTO_GESTURE_SET.has(name) ? name : null;
}

export function normalizeOpenAniReaction(value) {
  const key = String(value || '').trim().toLowerCase();
  if (['joy', 'happy'].includes(key)) return 'Happy';
  if (['curiosity', 'curious', 'puzzled', 'surprise', 'surprised'].includes(key)) return 'Puzzled';
  if (key === 'embarrassed') return 'Embarrassed';
  if (['sadness', 'sad', 'frustrated'].includes(key)) return 'Frustrated';
  if (['anger', 'angry', 'irritated'].includes(key)) return 'Irritated';
  return 'Neutral';
}

export function resolveOpenAniMotionPreset(expression, requestedPreset) {
  if (typeof requestedPreset === 'string' && OPENANI_MOTION_PRESETS.has(requestedPreset)) {
    return requestedPreset;
  }
  const key = String(expression || '').trim().toLowerCase();
  if (['joy', 'happy'].includes(key)) return 'lively';
  if (['curiosity', 'curious', 'surprise', 'surprised', 'anger', 'angry', 'irritated'].includes(key)) {
    return 'weight-shift';
  }
  return 'calm';
}

function safeActivity(generationState, speechState) {
  if (['speaking', 'draining'].includes(speechState)) return 'Speaking';
  if (['preparing', 'thinking'].includes(generationState) || speechState === 'preparing') return 'Thinking';
  if (generationState === 'generating') return 'Generating';
  if (generationState === 'error' || speechState === 'error') return 'Paused';
  return 'Idle';
}

function float32ToPcm16(samples) {
  if (!(samples instanceof Float32Array) || !samples.length) return null;
  const bytes = new Uint8Array(samples.length * 2);
  const view = new DataView(bytes.buffer);
  for (let index = 0; index < samples.length; index += 1) {
    const sample = Math.max(-1, Math.min(1, Number(samples[index]) || 0));
    view.setInt16(index * 2, sample < 0 ? Math.round(sample * 32768) : Math.round(sample * 32767), true);
  }
  return bytes;
}

export class AvatarSessionCoordinator {
  constructor({
    apiBase = 'http://127.0.0.1:47653/v1/avatar/openani',
    fetchImpl = globalThis.fetch,
    now = () => performance.now(),
    onPose = () => {},
    onStatus = () => {},
    onError = () => {},
    setTimer = (callback, delay) => globalThis.setTimeout(callback, delay),
    clearTimer = handle => globalThis.clearTimeout(handle)
  } = {}) {
    if (typeof fetchImpl !== 'function') throw new TypeError('avatar_session_fetch_unavailable');
    this.apiBase = String(apiBase).replace(/\/$/, '');
    this.fetchImpl = fetchImpl;
    this.now = now;
    this.onPose = onPose;
    this.onStatus = onStatus;
    this.onError = onError;
    this.setTimer = setTimer;
    this.clearTimer = clearTimer;
    this.starting = false;
    this.active = false;
    this.stopRequested = false;
    this.stopPromise = null;
    this.sessionId = null;
    this.startedAtMs = 0;
    this.latestTimeMs = 0;
    this.latestPoseTimeMs = -1;
    this.state = {
      pose: 'Front',
      activity: 'Idle',
      reaction: 'Neutral',
      contact: null,
      motion_preset: 'calm'
    };
    this.pendingState = null;
    this.stateFlushPromise = null;
    this.pendingSpeech = [];
    this.speechFlushPromise = null;
    this.streamController = null;
    this.streamReader = null;
    this.streamPromise = null;
    this.streamWatchdog = null;
    this.ready = null;
    this.availableGestures = new Set();
    this.devicePolicy = 'auto';
    this.firstPoseReceived = false;
  }

  async request(path, {
    method = 'GET',
    body,
    contentType,
    timeoutMs = 15000,
    signal
  } = {}) {
    const controller = new AbortController();
    const timeout = this.setTimer(() => controller.abort(), timeoutMs);
    const relayAbort = () => controller.abort();
    if (signal) {
      if (signal.aborted) controller.abort();
      else signal.addEventListener('abort', relayAbort, { once: true });
    }
    const headers = { [API_HEADER]: 'web-v1' };
    if (contentType) headers['Content-Type'] = contentType;
    try {
      const response = await this.fetchImpl(this.apiBase + path, {
        method,
        mode: 'cors',
        credentials: 'omit',
        cache: 'no-store',
        targetAddressSpace: 'loopback',
        headers,
        body,
        signal: controller.signal
      });
      const contentTypeHeader = response.headers?.get?.('Content-Type') || '';
      const payload = contentTypeHeader.includes('application/json')
        ? await response.json().catch(() => ({}))
        : {};
      if (!response.ok) {
        throw new Error(String(payload.error || 'openani_http_' + response.status));
      }
      return payload;
    } finally {
      this.clearTimer(timeout);
      if (signal) signal.removeEventListener('abort', relayAbort);
    }
  }

  setConversationState({
    generationState = 'idle',
    speechState = 'idle',
    expression = 'neutral',
    motionPreset
  } = {}) {
    const next = {
      pose: 'Front',
      activity: safeActivity(generationState, speechState),
      reaction: normalizeOpenAniReaction(expression),
      contact: null,
      motion_preset: resolveOpenAniMotionPreset(expression, motionPreset)
    };
    if (JSON.stringify(next) === JSON.stringify(this.state)) return;
    this.state = next;
    if (!this.active || !this.sessionId) return;
    this.pendingState = next;
    void this.flushState();
  }

  async flushState() {
    if (this.stateFlushPromise || !this.active || !this.sessionId) return this.stateFlushPromise;
    this.stateFlushPromise = (async () => {
      while (this.pendingState && this.active && this.sessionId) {
        const state = this.pendingState;
        this.pendingState = null;
        const timeMs = Math.max(this.latestTimeMs, Math.round(this.now() - this.startedAtMs));
        this.latestTimeMs = timeMs;
        try {
          await this.request('/state', {
            method: 'POST',
            contentType: 'application/json',
            body: JSON.stringify({ session_id: this.sessionId, time_ms: timeMs, state }),
            timeoutMs: 5000
          });
        } catch (error) {
          if (this.active) this.fail(error);
          break;
        }
      }
    })().finally(() => {
      this.stateFlushPromise = null;
      if (this.pendingState && this.active) void this.flushState();
    });
    return this.stateFlushPromise;
  }

  async start(avatarBlob, { device = 'auto' } = {}) {
    if (this.active && this.ready) return this.ready;
    if (this.starting) throw new Error('openani_session_starting');
    if (!(avatarBlob instanceof Blob) || avatarBlob.size < 1024 || avatarBlob.size > 80 * 1024 * 1024) {
      throw new Error('openani_avatar_unavailable');
    }
    this.starting = true;
    this.stopRequested = false;
    this.devicePolicy = device;
    this.pendingSpeech = [];
    try {
      const status = await this.request('/status', { timeoutMs: 5000 });
      if (this.stopRequested) return { ready: false, stopped: true };
      if (!status.available) throw new Error('openani_runtime_not_installed');
      await this.request('/avatar', {
        method: 'POST',
        contentType: 'application/octet-stream',
        body: avatarBlob,
        timeoutMs: 30000
      });
      if (this.stopRequested) return { ready: false, stopped: true };
      const ready = await this.request('/start', {
        method: 'POST',
        contentType: 'application/json',
        body: JSON.stringify({ device }),
        timeoutMs: 240000
      });
      if (!ready.ready || typeof ready.session_id !== 'string' || !/^[a-f0-9]{32}$/.test(ready.session_id)) {
        throw new Error('openani_session_handshake_invalid');
      }
      this.sessionId = ready.session_id;
      this.availableGestures = new Set(
        (Array.isArray(ready.gestures) ? ready.gestures : [])
          .map(sanitizeOpenAniGesture)
          .filter(Boolean)
      );
      if (this.stopRequested) {
        await this.stop();
        return { ...ready, stopped: true };
      }
      this.startedAtMs = this.now();
      this.latestTimeMs = 0;
      this.latestPoseTimeMs = -1;
      this.firstPoseReceived = false;
      this.active = true;
      await this.request('/state', {
        method: 'POST',
        contentType: 'application/json',
        body: JSON.stringify({
          session_id: this.sessionId,
          time_ms: 0,
          state: this.state
        }),
        timeoutMs: 5000
      });
      if (this.stopRequested || !this.active || this.sessionId !== ready.session_id) {
        await this.stop();
        return { ...ready, stopped: true };
      }
      this.streamController = new AbortController();
      this.streamPromise = this.consumePoseStream(this.sessionId, this.streamController.signal);
      this.ready = ready;
      const deviceLabel = device === 'auto' ? 'seleção automática de dispositivo' : device.toUpperCase();
      this.onStatus('OpenANI conectado · ' + deviceLabel + ' · ' + Number(ready.gestures?.length || 0) + ' gestos disponíveis.');
      void this.flushSpeech();
      return ready;
    } catch (error) {
      const sessionId = this.sessionId;
      this.active = false;
      this.sessionId = null;
      this.availableGestures.clear();
      this.ready = null;
      this.pendingSpeech = [];
      if (sessionId) {
        try {
          await this.stopProducer(sessionId);
        } catch {}
      }
      throw error;
    } finally {
      this.starting = false;
    }
  }

  queueSpeechChunk(chunk) {
    if (!chunk || !(chunk.samples instanceof Float32Array) ||
        !Number.isFinite(chunk.sampleRateHz) || !Number.isFinite(chunk.scheduledAtMs)) return false;
    if (!this.active) {
      if (this.starting && this.pendingSpeech.length < MAX_PENDING_SPEECH) {
        this.pendingSpeech.push(chunk);
        return true;
      }
      return false;
    }
    if (this.pendingSpeech.length >= MAX_PENDING_SPEECH) {
      // Drop the oldest unsent audio segment instead of growing latency without bound.
      this.pendingSpeech.shift();
    }
    this.pendingSpeech.push(chunk);
    void this.flushSpeech();
    return true;
  }

  async flushSpeech() {
    if (this.speechFlushPromise || !this.active || !this.sessionId) return this.speechFlushPromise;
    this.speechFlushPromise = (async () => {
      while (this.pendingSpeech.length && this.active && this.sessionId) {
        const chunk = this.pendingSpeech.shift();
        const pcm = float32ToPcm16(chunk.samples);
        if (!pcm || pcm.byteLength > MAX_SPEECH_BYTES) continue;
        const sampleRateHz = Math.round(chunk.sampleRateHz);
        if (!Number.isFinite(sampleRateHz) || sampleRateHz < 8000 || sampleRateHz > 96000) continue;
        const startMs = Math.max(0, Math.round(chunk.scheduledAtMs - this.startedAtMs));
        const query = '?session_id=' + encodeURIComponent(this.sessionId) +
          '&sample_rate_hz=' + encodeURIComponent(sampleRateHz) +
          '&start_ms=' + encodeURIComponent(startMs);
        try {
          await this.request('/speech' + query, {
            method: 'POST',
            contentType: 'application/octet-stream',
            body: pcm,
            timeoutMs: 15000
          });
        } catch (error) {
          if (this.active) this.onStatus('Um segmento de voz não foi encaminhado ao OpenANI.');
          if (!this.active) break;
        }
      }
    })().finally(() => {
      this.speechFlushPromise = null;
      if (this.pendingSpeech.length && this.active) void this.flushSpeech();
    });
    return this.speechFlushPromise;
  }

  async gesture(name, durationSec = 3.6, scheduledAtMs = this.now()) {
    const safeName = sanitizeOpenAniGesture(name);
    if (!this.active || !this.sessionId || !safeName ||
        !this.availableGestures.has(safeName)) return false;
    const requestedDuration = Number(durationSec);
    const duration = Math.min(8, Math.max(2,
      Number.isFinite(requestedDuration) ? requestedDuration : 3.6));
    const scheduledTime = Number(scheduledAtMs);
    const startMs = Math.max(0, Math.round(
      (Number.isFinite(scheduledTime) ? scheduledTime : this.now()) - this.startedAtMs
    ));
    return this.request('/gesture', {
      method: 'POST',
      contentType: 'application/json',
      body: JSON.stringify({
        session_id: this.sessionId,
        name: safeName,
        start_ms: startMs,
        duration_sec: duration
      }),
      timeoutMs: 5000
    });
  }

  resetStreamWatchdog() {
    if (this.streamWatchdog) this.clearTimer(this.streamWatchdog);
    const timeoutMs = this.firstPoseReceived
      ? OPENANI_POSE_STALE_TIMEOUT_MS
      : OPENANI_POSE_STARTUP_TIMEOUT_MS;
    this.streamWatchdog = this.setTimer(() => {
      if (this.active) {
        this.fail(new Error(this.firstPoseReceived
          ? 'openani_pose_stream_timeout'
          : 'openani_pose_startup_timeout'));
      }
    }, timeoutMs);
  }

  async consumePoseStream(sessionId, signal) {
    let reader = null;
    try {
      // Include the HTTP handshake in the first-pose deadline.
      this.resetStreamWatchdog();
      const response = await this.fetchImpl(
        this.apiBase + '/stream?session_id=' + encodeURIComponent(sessionId),
        {
          method: 'GET',
          mode: 'cors',
          credentials: 'omit',
          cache: 'no-store',
          targetAddressSpace: 'loopback',
          headers: { [API_HEADER]: 'web-v1' },
          signal
        }
      );
      if (!this.active || this.sessionId !== sessionId || signal.aborted) {
        try { await response.body?.cancel(); } catch {}
        return;
      }
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(String(payload.error || 'openani_stream_http_' + response.status));
      }
      if (!response.body || typeof response.body.getReader !== 'function') {
        throw new Error('openani_stream_body_unavailable');
      }
      reader = response.body.getReader();
      this.streamReader = reader;
      const decoder = new TextDecoder();
      let pending = '';
      while (this.active && this.sessionId === sessionId) {
        const result = await reader.read();
        if (result.done || !this.active || this.sessionId !== sessionId || signal.aborted) break;
        pending += decoder.decode(result.value, { stream: true });
        const rows = pending.split('\n');
        pending = rows.pop() || '';
        for (const row of rows) {
          if (!row.trim()) continue;
          let message;
          try { message = JSON.parse(row); }
          catch { throw new Error('openani_stream_json_invalid'); }
          if (message.type === 'error') throw new Error(String(message.error || 'openani_pose_stream_failed'));
          if (message.type !== 'pose') continue;
          const nowMs = Math.max(0, Math.round(this.now() - this.startedAtMs));
          if (!Number.isFinite(message.time_ms) || message.time_ms <= this.latestPoseTimeMs ||
              nowMs - message.time_ms > 500) continue;
          this.latestPoseTimeMs = message.time_ms;
          // A consumer may reject an empty/unsupported sample. Keep the longer
          // startup watchdog until a usable first pose is actually applied.
          if (this.onPose(message) === false) continue;
          this.firstPoseReceived = true;
          this.resetStreamWatchdog();
        }
      }
      if (this.active && this.sessionId === sessionId && !signal.aborted) {
        throw new Error('openani_pose_stream_ended');
      }
    } catch (error) {
      if (this.active && this.sessionId === sessionId && !signal.aborted) this.fail(error);
    } finally {
      if (this.streamWatchdog) this.clearTimer(this.streamWatchdog);
      this.streamWatchdog = null;
      if (reader && this.streamReader === reader) this.streamReader = null;
      try { await reader?.cancel(); } catch {}
    }
  }

  fail(error) {
    if (!this.active) return;
    const sessionId = this.sessionId;
    this.active = false;
    this.sessionId = null;
    this.availableGestures.clear();
    this.pendingSpeech = [];
    this.pendingState = null;
    try { this.streamController?.abort(); } catch {}
    this.streamController = null;
    this.streamReader = null;
    if (this.streamWatchdog) this.clearTimer(this.streamWatchdog);
    this.streamWatchdog = null;
    this.firstPoseReceived = false;
    this.ready = null;
    if (sessionId) void this.stopProducer(sessionId).catch(() => {});
    this.onError(error);
  }

  stopProducer(sessionId) {
    if (!this.stopPromise) {
      this.stopPromise = this.request('/stop', {
        method: 'POST',
        contentType: 'application/json',
        body: JSON.stringify({ session_id: sessionId }),
        timeoutMs: 8000
      }).finally(() => { this.stopPromise = null; });
    }
    return this.stopPromise;
  }

  async stop() {
    this.stopRequested = true;
    const sessionId = this.sessionId;
    this.active = false;
    this.sessionId = null;
    this.availableGestures.clear();
    this.pendingSpeech = [];
    this.pendingState = null;
    try { this.streamController?.abort(); } catch {}
    this.streamController = null;
    const reader = this.streamReader;
    this.streamReader = null;
    if (this.streamWatchdog) this.clearTimer(this.streamWatchdog);
    this.streamWatchdog = null;
    this.ready = null;
    const stopping = sessionId ? this.stopProducer(sessionId) : this.stopPromise;
    // Attach the error handler before awaiting reader cancellation.
    const completion = stopping?.catch(() => {
      this.onStatus('OpenANI encerrou a sessão com uma resposta parcial.');
    });
    try { await reader?.cancel(); } catch {}
    if (!completion) return false;
    await completion;
    return true;
  }
}
