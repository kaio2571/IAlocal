/* SPDX-License-Identifier: GPL-2.0-only */
import { AvatarStore } from './avatar-store.mjs?v=0.4.1';
import { resolveAvatarGazeTarget } from './avatar-state.mjs?v=0.4.0';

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
let activeAnimationId = null;
let animationLoading = false;
let animationRequestId = 0;
const animationClipCache = new Map();
let previewPointer = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };
let previewPointerMoved = false;
let previewPointerOverControls = false;
const PREVIEW_PROTECTED_POINTER_SELECTOR =
  'input, textarea, select, button, a, [contenteditable="true"], .topbar, .page-head';

const AVATAR_ANIMATIONS = Object.freeze([
  { id: 'vrma-01', label: 'Rodar', file: 'VRMA_01.vrma', sizeBytes: 1348388, duration: 11.80, url: new URL('./animations/VRMA_01.vrma', import.meta.url) },
  { id: 'vrma-02', label: 'Sentar e dar um pulo surpreso', file: 'VRMA_02.vrma', sizeBytes: 854284, duration: 7.27, url: new URL('./animations/VRMA_02.vrma', import.meta.url) },
  { id: 'vrma-03', label: 'Apresentação com V', file: 'VRMA_03.vrma', sizeBytes: 1335704, duration: 11.68, url: new URL('./animations/VRMA_03.vrma', import.meta.url) },
  { id: 'vrma-04', label: 'Shot', file: 'VRMA_04.vrma', sizeBytes: 1108548, duration: 9.60, url: new URL('./animations/VRMA_04.vrma', import.meta.url) },
  { id: 'vrma-05', label: 'Rodar e abrir os braços', file: 'VRMA_05.vrma', sizeBytes: 632316, duration: 9.32, url: new URL('./animations/VRMA_05.vrma', import.meta.url) },
  { id: 'vrma-06', label: 'Espera', file: 'VRMA_06.vrma', sizeBytes: 518364, duration: 7.52, url: new URL('./animations/VRMA_06.vrma', import.meta.url) },
  { id: 'vrma-07', label: 'Espera ansioso', file: 'VRMA_07.vrma', sizeBytes: 771944, duration: 11.52, url: new URL('./animations/VRMA_07.vrma', import.meta.url) }
]);

async function ensureAvatarModules() {
  if (!modulesPromise) {
    modulesPromise = Promise.all([
      import('./avatar-renderer.mjs?v=0.5.4'),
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

function applyPreviewGaze() {
  if (!renderer || !renderer.loaded) return;
  const rect = canvas.getBoundingClientRect();
  const gaze = resolveAvatarGazeTarget({
    generationState: 'idle',
    speechState: 'idle',
    pointer: previewPointer,
    avatarRect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
    followCursor: settings.followCursor,
    cursorEnabled: previewPointerMoved && !previewPointerOverControls,
    sensitivity: settings.gazeSensitivity
  });
  renderer.setGaze(gaze.x, gaze.y, 1);
}

function setAnimationControlsEnabled(enabled = true) {
  const ready = Boolean(enabled && renderer && renderer.loaded && renderer.vrm);
  document.querySelectorAll('[data-avatar-animation]').forEach(button => {
    button.disabled = !ready || animationLoading;
    button.setAttribute('aria-pressed', String(button.dataset.avatarAnimation === activeAnimationId));
  });
  const loop = $('avatarAnimationLoop');
  const stop = $('avatarAnimationStopButton');
  if (loop) loop.disabled = !ready || animationLoading;
  if (stop) stop.disabled = !ready || (!activeAnimationId && !animationLoading);
  if (!ready && $('avatarAnimationDescription')) {
    $('avatarAnimationDescription').textContent = renderer && renderer.loaded
      ? 'Os clipes VRMA exigem um avatar humanoide VRM. Importe o AvatarSample_C ou outro VRM.'
      : 'Carregue um avatar VRM para habilitar os sete clipes corporais.';
  }
}

async function loadAnimationClip(item) {
  if (animationClipCache.has(item.id)) return animationClipCache.get(item.id);
  const task = (async () => {
    const response = await fetch(item.url, { cache: 'force-cache' });
    if (!response || !response.ok) throw new Error('avatar_vrma_download_failed:' + item.file);
    const blob = await response.blob();
    if (blob.size !== item.sizeBytes) throw new Error('avatar_vrma_size_mismatch:' + item.file);
    return renderer.loadAnimation(blob);
  })().catch(error => {
    animationClipCache.delete(item.id);
    throw error;
  });
  animationClipCache.set(item.id, task);
  return task;
}

async function previewAnimation(item) {
  if (!renderer || !renderer.loaded || !renderer.vrm) {
    setStatus('As animações VRMA exigem um avatar humanoide VRM.', 'VRM necessário');
    return;
  }
  const requestId = ++animationRequestId;
  animationLoading = true;
  setAnimationControlsEnabled(true);
  setStatus('Carregando ' + item.file + '…', 'Carregando animação');
  try {
    const result = await loadAnimationClip(item);
    if (requestId !== animationRequestId) return;
    const playback = renderer.playAnimation(result.clip, {
      loop: Boolean($('avatarAnimationLoop') && $('avatarAnimationLoop').checked),
      fadeSeconds: 0.22
    });
    activeAnimationId = item.id;
    document.querySelectorAll('[data-avatar-animation]').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.avatarAnimation === item.id));
    });
    if ($('avatarAnimationDescription')) {
      $('avatarAnimationDescription').textContent =
        item.label + ' (' + item.file + ') · ' + playback.duration.toFixed(2).replace('.', ',') +
        ' s · ' + playback.trackCount + ' tracks humanoides' +
        (playback.loop ? ' · repetição ativada' : ' · execução única');
    }
    setStatus('Reproduzindo ' + item.label + ' no avatar atual.', 'Animação ativa');
    renderer.onAnimationFinished = () => {
      if (activeAnimationId === item.id) setStatus(item.label + ' concluída.', 'Concluída');
    };
  } catch (error) {
    setStatus('Falha ao carregar ' + item.file + ': ' + String(error && error.message || error), 'Falha');
  } finally {
    if (requestId === animationRequestId) {
      animationLoading = false;
      setAnimationControlsEnabled(Boolean(renderer && renderer.loaded && renderer.vrm));
    }
  }
}

function stopAnimationPreview(silent = false) {
  animationRequestId += 1;
  animationLoading = false;
  if (renderer && renderer.loaded) renderer.stopAnimation();
  activeAnimationId = null;
  document.querySelectorAll('[data-avatar-animation]').forEach(button => {
    button.setAttribute('aria-pressed', 'false');
  });
  setAnimationControlsEnabled(Boolean(renderer && renderer.loaded && renderer.vrm));
  if (!silent) setStatus('Animação interrompida.', 'Parada');
}

function buildAnimationButtons() {
  const root = $('avatarAnimationButtons');
  for (const item of AVATAR_ANIMATIONS) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'avatar-animation-button';
    button.textContent = item.label;
    button.dataset.avatarAnimation = item.id;
    button.title = item.file + ' · ' + item.label + ' · ' + item.duration.toFixed(2).replace('.', ',') + ' s';
    button.setAttribute('aria-label', item.file + ': ' + item.label);
    button.disabled = true;
    button.setAttribute('aria-pressed', 'false');
    button.addEventListener('click', () => { void previewAnimation(item); });
    root.appendChild(button);
  }
  $('avatarAnimationStopButton').addEventListener('click', () => stopAnimationPreview());
  $('avatarAnimationLoop').addEventListener('change', () => {
    setStatus($('avatarAnimationLoop').checked
      ? 'A repetição será aplicada ao próximo clipe iniciado.'
      : 'Os próximos clipes serão executados uma vez.');
  });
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
  if (renderer && renderer.loaded) applyPreviewGaze();
}

function persistSettings() {
  saveQueue = saveQueue.catch(() => {}).then(() => AvatarStore.saveSettings(settings));
  return saveQueue;
}

async function loadStoredModel() {
  const blob = await AvatarStore.getModel();
  const metadata = await AvatarStore.getMetadata();
  const source = await AvatarStore.getModelSource();
  const isBundledDefault = source === 'bundled-default';
  const backupButton = $('avatarBackupButton');
  if (!blob) {
    stopAnimationPreview(true);
    animationClipCache.clear();
    setAnimationControlsEnabled(false);
    if (renderer) renderer.clearModel();
    $('avatarPreviewPlaceholder').hidden = false;
    $('avatarRemoveButton').disabled = true;
    if (backupButton) backupButton.disabled = true;
    $('avatarAssetDetails').textContent = 'Nenhum avatar armazenado neste navegador.';
    setStatus('Aguardando um arquivo VRM, GLB facial ou HTML MetaHuman V9.');
    return;
  }
  $('avatarPreviewPlaceholder').hidden = true;
  $('avatarRemoveButton').disabled = isBundledDefault;
  $('avatarRemoveButton').title = isBundledDefault
    ? 'O avatar padrão do IAlocal é um ativo do aplicativo e não pode ser removido.'
    : 'Remover o avatar personalizado e restaurar o avatar padrão do IAlocal.';
  if (backupButton) backupButton.disabled = false;
  setStatus(isBundledDefault ? 'Carregando avatar padrão do IAlocal…' : 'Carregando avatar salvo localmente…', 'Carregando');
  try {
    stopAnimationPreview(true);
    const result = await (await ensureRenderer()).load(blob);
    animationClipCache.clear();
    activeAnimationId = null;
    const meshCount = Number(result && result.morphMeshCount);
    const count = Number(result && result.morphChannelCount);
    const expressionCount = Number(result && result.expressionCount);
    if (!Number.isInteger(meshCount) || meshCount < 1 ||
        !Number.isInteger(count) || count < 0 ||
        !(result && result.vrm) && count < 1) {
      throw new Error('avatar_preview_morph_metadata_invalid');
    }
    const format = String(metadata && metadata.format || (result.vrm ? 'VRM' : 'GLB facial'));
    const title = String(metadata && metadata.title || metadata && metadata.importedFile || 'Avatar local');
    const bones = Number(metadata && metadata.humanoidBoneCount) || 0;
    $('avatarAssetDetails').textContent = [
      title, format, formatBytes(blob.size),
      bones ? bones + ' ossos humanoides' : '',
      expressionCount ? expressionCount + ' expressões VRM' : count + ' canais Morph Target',
      (isBundledDefault ? 'Avatar padrão empacotado no IAlocal · cópia local disponível' : 'Avatar personalizado salvo no IndexedDB · backup disponível')
    ].filter(Boolean).join(' · ');
    setStatus((result.vrm ? 'Avatar VRM pronto' : 'Rosto pronto') +
      ' · ' + (expressionCount || count) + ' canais faciais disponíveis.');
    $('avatarRemoveButton').disabled = isBundledDefault;
    if (backupButton) backupButton.disabled = false;
    setAnimationControlsEnabled(Boolean(result.vrm));
  } catch (error) {
    stopAnimationPreview(true);
    setAnimationControlsEnabled(false);
    if (renderer) renderer.clearModel();
    $('avatarPreviewPlaceholder').hidden = false;
    $('avatarRemoveButton').disabled = isBundledDefault;
    $('avatarAssetDetails').textContent =
      'O arquivo permanece no armazenamento local, mas não pôde ser renderizado. ' +
      'O ativo não foi removido; importe novamente ou restaure seu backup.';
    setStatus('Não foi possível reabrir o avatar: ' +
      String(error && error.message || error), 'Falha');
  }
}

async function importFace(file) {
  if (!file) return;
  const isVrm = /\.vrm$/i.test(file.name);
  const isGlb = /\.glb$/i.test(file.name);
  const isHtml = /\.html?$/i.test(file.name);
  if ((!isVrm && !isGlb && !isHtml) || file.size > 80 * 1024 * 1024) {
    setStatus('Selecione um VRM, GLB facial ou HTML MetaHuman V9 de até 80 MiB.', 'Arquivo inválido');
    return;
  }
  $('avatarImportButton').disabled = true;
  $('avatarRemoveButton').disabled = true;
  if ($('avatarBackupButton')) $('avatarBackupButton').disabled = true;
  $('avatarPreviewPlaceholder').hidden = true;
  try {
    let blob;
    let metadata;
    let result;
    stopAnimationPreview(true);
    animationClipCache.clear();
    if (isVrm || isGlb) {
      blob = file.slice(0, file.size, 'model/gltf-binary');
      setStatus(isVrm ? 'Validando o VRM humanoide e suas expressões…' : 'Validando o GLB facial…', 'Validando');
      const inspection = await AvatarStore.inspectModel(blob);
      if (!inspection || !(await AvatarStore.isValidModel(blob))) {
        throw new Error('avatar_model_rig_or_expression_validation_failed');
      }
      result = await (await ensureRenderer()).load(blob);
      animationClipCache.clear();
      activeAnimationId = null;
      if (isVrm && !result.vrm) throw new Error('vrm_runtime_plugin_not_initialized');
      if (!isVrm && !result.morphChannelCount) throw new Error('avatar_glb_has_no_morph_targets');
      metadata = {
        ...inspection,
        version: 2,
        source: isVrm ? 'VRM local importado pelo usuário' : 'GLB facial preconvertido',
        importedFile: String(file.name || (isVrm ? 'avatar.vrm' : 'avatar.glb')).slice(0, 180),
        sizeBytes: blob.size,
        importedAt: new Date().toISOString(),
        runtime: result.vrm ? '@pixiv/three-vrm 3.5.0' : 'Three.js GLTFLoader'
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
      animationClipCache.clear();
      activeAnimationId = null;
      metadata = {
        ...extracted.metadata,
        version: 1,
        format: 'GLB facial',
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
    setStatus('Gravando o avatar no armazenamento local…', 'Salvando');
    await AvatarStore.saveModel(blob, metadata);
    $('avatarAssetDetails').textContent = [
      String(metadata.title || metadata.importedFile || 'Avatar local'),
      String(metadata.format || (result.vrm ? 'VRM' : 'GLB facial')),
      formatBytes(blob.size),
      metadata.humanoidBoneCount ? metadata.humanoidBoneCount + ' ossos humanoides' : '',
      result.expressionCount ? result.expressionCount + ' expressões VRM' : result.morphChannelCount + ' Morph Targets',
      'Arquivo original preservado no IndexedDB'
    ].filter(Boolean).join(' · ');
    $('avatarRemoveButton').disabled = false;
    $('avatarRemoveButton').title = 'Remover o avatar personalizado e restaurar o avatar padrão do IAlocal.';
    if ($('avatarBackupButton')) $('avatarBackupButton').disabled = false;
    setStatus((result.vrm ? 'VRM importado' : isHtml ? 'Extração concluída' : 'GLB facial importado') +
      ' · avatar pronto para o Chat.');
    setAnimationControlsEnabled(Boolean(result.vrm));
  } catch (error) {
    try { await loadStoredModel(); } catch {}
    $('avatarPreviewPlaceholder').hidden = Boolean(renderer && renderer.loaded);
    $('avatarRemoveButton').disabled = !(renderer && renderer.loaded);
    setStatus('Falha na importação do avatar: ' + String(error && error.message || error), 'Falha');
  } finally {
    $('avatarImportButton').disabled = false;
    $('avatarSourceInput').value = '';
  }
}

async function exportAvatarBackup() {
  const button = $('avatarBackupButton');
  if (button) button.disabled = true;
  try {
    const blob = await AvatarStore.getModel();
    const metadata = await AvatarStore.getMetadata();
    if (!blob) throw new Error('avatar_backup_model_missing');
    const candidate = String(metadata && metadata.importedFile || '');
    const safeName = candidate.replace(/^.*[\\/]/, '').replace(/[^a-zA-Z0-9._-]/g, '_');
    const extension = metadata && metadata.kind === 'vrm' ? '.vrm' : '.glb';
    const filename = safeName && /\.(vrm|glb)$/i.test(safeName)
      ? safeName
      : 'ialocal-avatar-backup' + extension;
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.hidden = true;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);
    setStatus('Backup do avatar exportado para seus arquivos locais.');
  } catch (error) {
    setStatus('Não foi possível exportar o backup: ' + String(error && error.message || error), 'Falha');
  } finally {
    if (button) button.disabled = false;
  }
}

$('avatarImportButton').addEventListener('click', () => $('avatarSourceInput').click());
$('avatarBackupButton')?.addEventListener('click', () => { void exportAvatarBackup(); });
$('avatarSourceInput').addEventListener('change', event => {
  const file = event.target.files && event.target.files[0];
  void importFace(file);
});

$('avatarRemoveButton').addEventListener('click', async () => {
  $('avatarRemoveButton').disabled = true;
  try {
    await AvatarStore.removeModel();
    stopAnimationPreview(true);
    await loadStoredModel();
    setStatus('Avatar personalizado removido · avatar padrão do IAlocal restaurado.');
  } catch (error) {
    setStatus('Não foi possível restaurar o avatar padrão: ' + String(error && error.message || error), 'Falha');
    $('avatarRemoveButton').disabled = false;
  }
});

for (const id of ['avatarEnabled', 'avatarFollowCursor', 'avatarVoiceSync', 'avatarAiControl']) {
  $(id).addEventListener('change', () => {
    settings.enabled = $('avatarEnabled').checked;
    settings.followCursor = $('avatarFollowCursor').checked;
    settings.voiceSync = $('avatarVoiceSync').checked;
    settings.aiControl = $('avatarAiControl').checked;
    if (renderer && renderer.loaded) applyPreviewGaze();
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

buildAnimationButtons();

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
