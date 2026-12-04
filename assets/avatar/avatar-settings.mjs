/* SPDX-License-Identifier: GPL-2.0-only */
import { AvatarStore } from './avatar-store.mjs?v=0.3.1';
import {
  AVATAR_PREVIEW_STAGES, FACE_STATE_POSES, composeAvatarFacePose,
  inspectAvatarFacePose, resolveAvatarFaceState, resolveAvatarGazeTarget
} from './avatar-state.mjs?v=0.3.0';

const $ = id => document.getElementById(id);
const canvas = $('avatarPreviewCanvas');
if (!canvas) throw new Error('avatar_settings_canvas_missing');

const DEFAULTS = Object.freeze({
  enabled: true,
  followCursor: false,
  voiceSync: true,
  aiControl: true,
  scale: 1,
  gazeSensitivity: 1,
  mouthGain: 1.25,
  frameRate: 30
});
let settings = { ...DEFAULTS };
let renderer = null;
let AvatarRendererClass = null;
let extractFaceFromHtmlFn = null;
let modulesPromise = null;
let saveQueue = Promise.resolve();
let activePreviewStageId = 'idle';
let previewSpeechActive = false;
let previewAnimationFrame = 0;
let previewStartedAt = 0;
let previewPointer = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };
let previewPointerMoved = false;
let previewPointerOverControls = false;
const PREVIEW_AUDIO_FRAME_DURATION_MS = 20;
const PREVIEW_PROTECTED_POINTER_SELECTOR =
  'input, textarea, select, button, a, [contenteditable="true"], .topbar, .page-head, .settings-section, .avatar-preview-gallery';
const PREVIEW_AUDIO_LEVELS = Object.freeze([0.02, 0.12, 0.44, 0.72, 0.3, 0.08, 0.58, 0.9, 0.36, 0.04, 0.22, 0.66, 0.14, 0.02]);

async function ensureAvatarModules() {
  if (!modulesPromise) {
    modulesPromise = Promise.all([
      import('./avatar-renderer.mjs?v=0.4.0'),
      import('./avatar-extractor.mjs?v=0.3.2')
    ]).then(([rendererModule, extractorModule]) => {
      AvatarRendererClass = rendererModule.AvatarRenderer;
      extractFaceFromHtmlFn = extractorModule.extractFaceFromHtml;
    }).catch(error => {
      modulesPromise = null;
      throw error;
    });
  }
  return modulesPromise;
}

async function ensureRenderer() {
  await ensureAvatarModules();
  if (!renderer) {
    renderer = new AvatarRendererClass(canvas, { fpsLimit: settings.frameRate });
    renderer.setZoom(settings.scale);
    renderer.onStatus = message => console.debug('Avatar preview:', message);
  }
  return renderer;
}

function setStatus(message, state = '') {
  const node = $('avatarPreviewStatus');
  if (node) node.textContent = message;
  const badge = $('avatarPreviewBadge');
  if (badge) {
    badge.textContent = state || (renderer && renderer.loaded ? 'Rosto pronto' : 'Aguardando modelo');
    badge.classList.toggle('ok', Boolean(renderer && renderer.loaded));
  }
}

function formatBytes(value) {
  const bytes = Number(value) || 0;
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(2).replace('.', ',') + ' MB';
}

function getPreviewStage() {
  return AVATAR_PREVIEW_STAGES.find(stage => stage.id === activePreviewStageId) || AVATAR_PREVIEW_STAGES[0];
}
function setPreviewControlsEnabled(enabled) {
  const active = Boolean(enabled && renderer && renderer.loaded);
  document.querySelectorAll('[data-avatar-preview-stage]').forEach(button => { button.disabled = !active; });
  const speechButton = $('avatarSpeechPreviewToggle');
  if (speechButton) speechButton.disabled = !active;
  if (!active && $('avatarPreviewStageStatus')) $('avatarPreviewStageStatus').textContent = 'Importe um rosto facial para habilitar os previews.';
}
function updatePreviewStageReadout(stage) {
  const faceState = resolveAvatarFaceState(stage.generationState, stage.speechState);
  const status = $('avatarPreviewStageStatus');
  const description = $('avatarPreviewStageDescription');
  if (status) status.textContent = stage.label + ' · estado composto: ' + faceState.replaceAll('_', ' ');
  if (description) {
    description.textContent = stage.speechState === 'speaking'
      ? 'Expressão facial e movimento oral coexistem. A mandíbula e o funil vêm do envelope PCM, não da pose do Agent.'
      : stage.speechState === 'preparing'
        ? 'A fala está sendo preparada; a mandíbula permanece em repouso até existir áudio agendado.'
        : stage.generationState === 'thinking'
          ? 'Estado de análise com olhar frontal e expressão de atenção.'
          : stage.generationState === 'generating'
            ? 'Estado de geração; expressão, mandíbula e olhar são camadas independentes.'
            : 'Prévia do estado facial com os Morph Targets do GLB realmente carregado.';
  }
}
function renderPreviewStage(audioLevelOverride = null, fromSpeechAnimation = false) {function applyPreviewGaze(stage = getPreviewStage(), speechState = previewSpeechActive ? 'speaking' : stage.speechState) {
  if (!renderer || !renderer.loaded) return;
  const rect = canvas.getBoundingClientRect();
  const gaze = resolveAvatarGazeTarget({
    generationState: stage.generationState,
    speechState,
    pointer: previewPointer,
    avatarRect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
    followCursor: settings.followCursor,
    cursorEnabled: previewPointerMoved && !previewPointerOverControls,
    sensitivity: settings.gazeSensitivity
  });
  renderer.setGaze(gaze.x, gaze.y, 1);
}


  if (!renderer || !renderer.loaded) return;
  const stage = getPreviewStage();
  const speechState = previewSpeechActive ? 'speaking' : stage.speechState;
  const audioLevel = previewSpeechActive ? Math.max(0, Math.min(1, Number(audioLevelOverride) || 0)) : stage.audioLevel;
  const agentPose = stage.expression ? (FACE_STATE_POSES[stage.expression] || {}) : {};
  const pose = composeAvatarFacePose({
    generationState: stage.generationState, speechState, agentPose, audioLevel,
    voiceSync: settings.voiceSync, mouthGain: settings.mouthGain,
    availableChannels: renderer.availableMorphChannels
  });
  const check = inspectAvatarFacePose(pose, renderer.availableMorphChannels);
  if (!check.valid) {
    const status = $('avatarPreviewStageStatus');
    if (status) status.textContent = 'Prévia bloqueada: Morph Targets inválidos (' + check.unknownChannels.concat(check.invalidValues).join(', ') + ').';
    return;
  }
  renderer.setPose(pose);
  applyPreviewGaze(stage, speechState);
  if (!fromSpeechAnimation) updatePreviewStageReadout(stage);
  const speechButton = $('avatarSpeechPreviewToggle');
  if (speechButton) {
    speechButton.setAttribute('aria-pressed', String(previewSpeechActive));
    speechButton.textContent = previewSpeechActive ? 'Parar simulação de fala' : 'Simular envelope de fala';
  }
  if (previewSpeechActive && !settings.voiceSync && $('avatarPreviewStageDescription')) {
    $('avatarPreviewStageDescription').textContent = 'Sincronização oral desativada: o envelope é executado, mas a mandíbula permanece neutra.';
  }
}
function stopSpeechPreview(restoreStage = true) {
  previewSpeechActive = false;
  if (previewAnimationFrame) cancelAnimationFrame(previewAnimationFrame);
  previewAnimationFrame = 0;
  const button = $('avatarSpeechPreviewToggle');
  if (button) {
    button.setAttribute('aria-pressed', 'false');
    button.textContent = 'Simular envelope de fala';
  }
  if (restoreStage && renderer && renderer.loaded) renderPreviewStage();
}
function speechPreviewFrame(timestamp) {
  if (!previewSpeechActive || !renderer || !renderer.loaded) { previewAnimationFrame = 0; return; }
  const elapsed = Math.max(0, timestamp - previewStartedAt);
  const index = Math.floor(elapsed / PREVIEW_AUDIO_FRAME_DURATION_MS) % PREVIEW_AUDIO_LEVELS.length;
  renderPreviewStage(PREVIEW_AUDIO_LEVELS[index], true);
  previewAnimationFrame = requestAnimationFrame(speechPreviewFrame);
}
function selectPreviewStage(stageId) {
  const stage = AVATAR_PREVIEW_STAGES.find(item => item.id === stageId);
  if (!stage || !renderer || !renderer.loaded) return;
  activePreviewStageId = stage.id;
  document.querySelectorAll('[data-avatar-preview-stage]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.avatarPreviewStage === stage.id));
  });
  if (!previewSpeechActive) renderPreviewStage();
  else updatePreviewStageReadout(stage);
}
function toggleSpeechPreview() {
  if (!renderer || !renderer.loaded) return;
  if (previewSpeechActive) { stopSpeechPreview(); return; }
  previewSpeechActive = true;
  previewStartedAt = performance.now();
  updatePreviewStageReadout(getPreviewStage());
  previewAnimationFrame = requestAnimationFrame(speechPreviewFrame);
  renderPreviewStage(0, true);
}
function buildPreviewButtons() {
  const faceRoot = $('avatarFaceStageButtons');
  const speechRoot = $('avatarSpeechStageButtons');
  for (const stage of AVATAR_PREVIEW_STAGES) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'avatar-preview-stage-button';
    button.textContent = stage.label;
    button.dataset.avatarPreviewStage = stage.id;
    button.disabled = true;
    button.setAttribute('aria-pressed', 'false');
    button.addEventListener('click', () => selectPreviewStage(stage.id));
    (stage.group === 'face' ? faceRoot : speechRoot).appendChild(button);
  }
  $('avatarSpeechPreviewToggle').addEventListener('click', toggleSpeechPreview);
}

function updateControlOutputs() {
  $('avatarScaleValue').textContent = Number(settings.scale).toFixed(2).replace('.', ',') + '×';
  $('avatarGazeSensitivityValue').textContent = Number(settings.gazeSensitivity).toFixed(2).replace('.', ',') + '×';
  $('avatarMouthGainValue').textContent = Number(settings.mouthGain).toFixed(2).replace('.', ',') + '×';
  $('avatarFrameRateValue').textContent = Number(settings.frameRate) + ' FPS';
}

function applyControls() {
  if (renderer) {
    renderer.setZoom(settings.scale);
    renderer.setFrameRate(settings.frameRate);
  }
  $('avatarEnabled').checked = Boolean(settings.enabled);
  $('avatarFollowCursor').checked = Boolean(settings.followCursor);
  $('avatarVoiceSync').checked = Boolean(settings.voiceSync);
  $('avatarAiControl').checked = Boolean(settings.aiControl);
  $('avatarScale').value = String(settings.scale);
  $('avatarGazeSensitivity').value = String(settings.gazeSensitivity);
  $('avatarMouthGain').value = String(settings.mouthGain);
  $('avatarFrameRate').value = String(settings.frameRate);
  updateControlOutputs();
  if (renderer && renderer.loaded) renderPreviewStage();
}

function persistSettings() {
  saveQueue = saveQueue.catch(() => {}).then(() => AvatarStore.saveSettings(settings));
  return saveQueue;
}

async function loadStoredModel() {
  const blob = await AvatarStore.getModel();
  if (!blob) {
    stopSpeechPreview(false);
    setPreviewControlsEnabled(false);
    if (renderer) renderer.clearModel();
    $('avatarPreviewPlaceholder').hidden = false;
    $('avatarRemoveButton').disabled = true;
    $('avatarAssetDetails').textContent = 'Nenhum ativo facial armazenado neste navegador.';
    setStatus('Aguardando arquivo MetaHuman V9.');
    return;
  }
  $('avatarPreviewPlaceholder').hidden = true;
  $('avatarRemoveButton').disabled = false;
  setStatus('Carregando o rosto facial compacto…', 'Carregando');
  try {
    const result = await (await ensureRenderer()).load(blob);
    const meshCount = Number(result && result.morphMeshCount);
    const count = Number(result && result.morphChannelCount);
    if (!Number.isInteger(meshCount) || meshCount < 1 || !Number.isInteger(count) || count < 1) {
      throw new Error('avatar_preview_morph_metadata_invalid');
    }
    $('avatarAssetDetails').textContent =
      'Ativo facial independente · ' + formatBytes(blob.size) + ' · ' +
      meshCount + ' malhas com Morph Targets · ' + count + ' canais faciais. ' +
      'Contagem obtida do GLB carregado; o HTML completo não fica armazenado.';
    setStatus('Rosto pronto · ' + count + ' Morph Targets disponíveis.');
    $('avatarRemoveButton').disabled = false;
    setPreviewControlsEnabled(true);
    selectPreviewStage('idle');
  } catch (error) {
    stopSpeechPreview(false);
    setPreviewControlsEnabled(false);
    if (renderer) renderer.clearModel();
    $('avatarPreviewPlaceholder').hidden = false;
    $('avatarRemoveButton').disabled = false;
    $('avatarAssetDetails').textContent =
      'O ativo facial permanece no armazenamento local, mas não pôde ser renderizado. ' +
      'Importe novamente o HTML V9 ou um GLB facial válido; o ativo anterior permanece preservado.';
    setStatus('Não foi possível reabrir a prévia: ' +
      String(error && error.message || error), 'Falha');
  }
}

async function importFace(file) {
  if (!file) return;
  const isGlb = /\.glb$/i.test(file.name);
  const isHtml = /\.html?$/i.test(file.name);
  if ((!isGlb && !isHtml) || file.size > 100 * 1024 * 1024) {
    setStatus('Selecione o HTML MetaHuman V9 ou um GLB facial de até 100 MB.', 'Arquivo inválido');
    return;
  }
  $('avatarImportButton').disabled = true;
  $('avatarRemoveButton').disabled = true;
  $('avatarPreviewPlaceholder').hidden = true;
  try {
    let blob;
    let metadata;
    let result;
    if (isGlb) {
      setStatus('Validando o GLB facial preconvertido…', 'Validando');
      blob = file.slice(0, file.size, 'model/gltf-binary');
      if (!(await AvatarStore.isValidModel(blob))) {
        throw new Error('avatar_model_glb_invalid');
      }
      result = await (await ensureRenderer()).load(blob);
      metadata = {
        version: 1,
        source: 'MetaHuman Facial Lab V9 · GLB facial preconvertido',
        meshes: ['head_lod0_ORIGINAL', 'eyeLeft_ORIGINAL', 'eyeRight_ORIGINAL', 'teeth_ORIGINAL'],
        morphChannelCount: result.morphChannelCount,
        morphMeshCount: result.morphMeshCount,
        importedFile: String(file.name || 'MetaHuman_Face.glb').slice(0, 180),
        sizeBytes: blob.size,
        importedAt: new Date().toISOString()
      };
    } else {
      const source = await file.text();
      setStatus('Validando a estrutura e o FBX incorporado…', 'Validando');
      await ensureAvatarModules();
      const extracted = await extractFaceFromHtmlFn(
        source, message => setStatus(message, 'Extraindo')
      );
      blob = extracted.blob;
      result = await (await ensureRenderer()).load(blob);
      metadata = {
        ...extracted.metadata,
        morphChannelCount: result.morphChannelCount,
        uniqueMorphChannelCount: extracted.metadata.morphChannelCount,
        morphMeshCount: result.morphMeshCount,
        morphTargetAssignments: extracted.metadata.morphTargetAssignments,
        originalVertexCount: extracted.metadata.originalVertexCount,
        renderableVertexCount: extracted.metadata.renderableVertexCount,
        vertexReductionPercent: extracted.metadata.vertexReductionPercent,
        importedFile: String(file.name || 'MetaHuman_V9.html').slice(0, 180)
      };
    }
    setStatus('Gravando o ativo facial no armazenamento local…', 'Salvando');
    await AvatarStore.saveModel(blob, metadata);
    $('avatarAssetDetails').textContent =
      'Ativo facial independente · ' + formatBytes(blob.size) + ' · ' +
      result.morphMeshCount + ' malhas com Morph Targets · ' +
      result.morphChannelCount + ' atribuições faciais. ' +
      (isGlb ? 'GLB original importado diretamente; ' : 'FBX original extraído e topologia compactada localmente; ') +
      'cabeça, olhos e dentes preservados.' +
      (!isGlb && Number.isFinite(metadata.vertexReductionPercent)
        ? ' Redução de vértices: ' + metadata.vertexReductionPercent + '%.'
        : '');
    $('avatarRemoveButton').disabled = false;
    setStatus((isGlb ? 'GLB facial importado' : 'Extração concluída') +
      ' · rosto independente pronto para o Chat.');
    setPreviewControlsEnabled(true);
    selectPreviewStage('idle');
  } catch (error) {
    try { await loadStoredModel(); } catch {}
    $('avatarPreviewPlaceholder').hidden = Boolean(renderer && renderer.loaded);
    $('avatarRemoveButton').disabled = !(renderer && renderer.loaded);
    setStatus('Falha na importação facial: ' + String(error && error.message || error), 'Falha');
  } finally {
    $('avatarImportButton').disabled = false;
    $('avatarSourceInput').value = '';
  }
}

$('avatarImportButton').addEventListener('click', () => $('avatarSourceInput').click());
$('avatarSourceInput').addEventListener('change', event => {
  const file = event.target.files && event.target.files[0];
  void importFace(file);
});

$('avatarRemoveButton').addEventListener('click', async () => {
  $('avatarRemoveButton').disabled = true;
  try {
    await AvatarStore.removeModel();
    stopSpeechPreview(false);
    setPreviewControlsEnabled(false);
    if (renderer) renderer.clearModel();
    $('avatarPreviewPlaceholder').hidden = false;
    $('avatarAssetDetails').textContent = 'Nenhum ativo facial armazenado.';
    setStatus('Ativo facial removido deste navegador.');
  } catch (error) {
    setStatus('Não foi possível remover o ativo: ' + String(error && error.message || error), 'Falha');
    $('avatarRemoveButton').disabled = false;
  }
});

for (const id of ['avatarEnabled', 'avatarFollowCursor', 'avatarVoiceSync', 'avatarAiControl']) {
  $(id).addEventListener('change', () => {
    settings.enabled = $('avatarEnabled').checked;
    settings.followCursor = $('avatarFollowCursor').checked;
    settings.voiceSync = $('avatarVoiceSync').checked;
    settings.aiControl = $('avatarAiControl').checked;
    if (renderer && renderer.loaded) renderPreviewStage();
    void persistSettings();
  });
}
const rangeBindings = [
  ['avatarScale', 'scale'],
  ['avatarGazeSensitivity', 'gazeSensitivity'],
  ['avatarMouthGain', 'mouthGain'],
  ['avatarFrameRate', 'frameRate']
];
for (const [id, key] of rangeBindings) {
  $(id).addEventListener('input', () => {
    settings[key] = Number($(id).value);
    applyControls();
    void persistSettings();
  });
}

buildPreviewButtons();

window.addEventListener('pointermove', event => {
  previewPointer = { x: event.clientX, y: event.clientY };
  previewPointerMoved = true;
  previewPointerOverControls = event.target instanceof Element &&
    Boolean(event.target.closest(PREVIEW_PROTECTED_POINTER_SELECTOR));
  if (renderer && renderer.loaded) applyPreviewGaze();
}, { passive: true });
document.addEventListener('focusin', event => {
  if (event.target instanceof Element && event.target.closest(PREVIEW_PROTECTED_POINTER_SELECTOR)) {
    previewPointerOverControls = true;
    if (renderer && renderer.loaded) applyPreviewGaze();
  }
});
document.addEventListener('focusout', event => {
  if (event.target instanceof Element && event.target.closest(PREVIEW_PROTECTED_POINTER_SELECTOR)) {
    previewPointerOverControls = false;
    if (renderer && renderer.loaded) applyPreviewGaze();
  }
});

(async function initialize() {
  try {
    settings = { ...DEFAULTS, ...(await AvatarStore.getSettings()) };
    const migration = await AvatarStore.migrateLegacySource(async (source, onProgress) => {
      await ensureAvatarModules();
      return extractFaceFromHtmlFn(source, onProgress);
    }, message => setStatus(message, 'Migrando'));
    if (migration.migrated) setStatus('Avatar antigo migrado para o ativo facial compacto.');
    applyControls();
    await loadStoredModel();
  } catch (error) {
    setStatus('Falha ao inicializar o laboratório facial: ' + String(error && error.message || error), 'Falha');
  }
})();
