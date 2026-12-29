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
  gestureControl: true,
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
let previewPointer = { x: window.innerWidth * 0.5, y: window.innerHeight * 0.5 };
let previewPointerMoved = false;
let previewPointerOverControls = false;
const PREVIEW_PROTECTED_POINTER_SELECTOR =
  'input, textarea, select, button, a, [contenteditable="true"], .topbar, .page-head';

async function ensureAvatarModules() {
  if (!modulesPromise) {
    modulesPromise = Promise.all([
      import('./avatar-renderer.mjs?v=0.5.6'),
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

function setAvatarSettingsFeedback(message, state = 'unknown') {
  const node = $('avatarSettingsFeedback');
  if (!node) return;
  node.textContent = message;
  node.dataset.state = state;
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
  $('avatarGestureControl').checked = Boolean(settings.gestureControl);
  $('avatarScale').value = String(settings.scale);
  $('avatarGazeSensitivity').value = String(settings.gazeSensitivity);
  $('avatarMouthGain').value = String(settings.mouthGain);
  $('avatarFrameRate').value = String(settings.frameRate);
  updateControlOutputs();
  if (renderer && renderer.loaded) applyPreviewGaze();
}

function persistSettings() {
  setAvatarSettingsFeedback('Salvando alterações no armazenamento local deste navegador…', 'saving');
  saveQueue = saveQueue.catch(() => {}).then(async () => {
    try {
      await AvatarStore.saveSettings(settings);
      setAvatarSettingsFeedback('Configurações do avatar salvas neste navegador.', 'saved');
    } catch (error) {
      setAvatarSettingsFeedback(
        'Não foi possível salvar as configurações do avatar: ' + String(error && error.message || error),
        'error'
      );
    }
  });
  return saveQueue;
}

async function loadStoredModel() {
  const blob = await AvatarStore.getModel();
  const metadata = await AvatarStore.getMetadata();
  const source = await AvatarStore.getModelSource();
  const isBundledDefault = source === 'bundled-default';
  const backupButton = $('avatarBackupButton');
  if (!blob) {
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
    const result = await (await ensureRenderer()).load(blob);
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
  } catch (error) {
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
    if (isVrm || isGlb) {
      blob = file.slice(0, file.size, 'model/gltf-binary');
      setStatus(isVrm ? 'Validando o VRM humanoide e suas expressões…' : 'Validando o GLB facial…', 'Validando');
      const inspection = await AvatarStore.inspectModel(blob);
      if (!inspection || !(await AvatarStore.isValidModel(blob))) {
        throw new Error('avatar_model_rig_or_expression_validation_failed');
      }
      result = await (await ensureRenderer()).load(blob);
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
    await loadStoredModel();
    setStatus('Avatar personalizado removido · avatar padrão do IAlocal restaurado.');
  } catch (error) {
    setStatus('Não foi possível restaurar o avatar padrão: ' + String(error && error.message || error), 'Falha');
    $('avatarRemoveButton').disabled = false;
  }
});

for (const id of ['avatarEnabled', 'avatarFollowCursor', 'avatarVoiceSync', 'avatarAiControl', 'avatarGestureControl']) {
  $(id).addEventListener('change', () => {
    settings.enabled = $('avatarEnabled').checked;
    settings.followCursor = $('avatarFollowCursor').checked;
    settings.voiceSync = $('avatarVoiceSync').checked;
    settings.aiControl = $('avatarAiControl').checked;
    settings.gestureControl = $('avatarGestureControl').checked;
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
    setAvatarSettingsFeedback('Preferências carregadas do armazenamento local deste navegador.', 'saved');
    await loadStoredModel();
  } catch (error) {
    setStatus('Falha ao inicializar o laboratório facial: ' + String(error && error.message || error), 'Falha');
    setAvatarSettingsFeedback('Não foi possível carregar as preferências do avatar: ' + String(error && error.message || error), 'error');
  }
})();
