/* SPDX-License-Identifier: GPL-2.0-only */
import { AvatarStore } from './avatar-store.mjs?v=0.3.1';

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
const EXPRESSIONS = Object.freeze({
  neutral: {},
  joy: { mouthSmileLeft: 0.62, mouthSmileRight: 0.62, cheekSquintLeft: 0.22, cheekSquintRight: 0.22, eyeSquintLeft: 0.1, eyeSquintRight: 0.1 },
  curious: { browInnerUp: 0.38, browOuterUpLeft: 0.24, browOuterUpRight: 0.24, eyeWideLeft: 0.22, eyeWideRight: 0.22 },
  surprise: { browInnerUp: 0.68, browOuterUpLeft: 0.42, browOuterUpRight: 0.42, eyeWideLeft: 0.62, eyeWideRight: 0.62, jawOpen: 0.18 }
});

let settings = { ...DEFAULTS };
let renderer = null;
let AvatarRendererClass = null;
let extractFaceFromHtmlFn = null;
let modulesPromise = null;
let saveQueue = Promise.resolve();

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
}

function persistSettings() {
  saveQueue = saveQueue.catch(() => {}).then(() => AvatarStore.saveSettings(settings));
  return saveQueue;
}

async function loadStoredModel() {
  const blob = await AvatarStore.getModel();
  if (!blob) {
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
  } catch (error) {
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
    renderer.setPose(EXPRESSIONS.neutral);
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

document.querySelectorAll('[data-avatar-expression]').forEach(button => {
  button.addEventListener('click', () => {
    const expression = button.dataset.avatarExpression;
    if (renderer) renderer.setPose(EXPRESSIONS[expression] || EXPRESSIONS.neutral);
  });
});

canvas.addEventListener('pointermove', event => {
  const bounds = canvas.getBoundingClientRect();
  const x = ((event.clientX - bounds.left) / Math.max(1, bounds.width) - 0.5) * 2;
  const y = (0.5 - (event.clientY - bounds.top) / Math.max(1, bounds.height)) * 2;
  if (renderer) renderer.setGaze(x, y, settings.gazeSensitivity);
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
