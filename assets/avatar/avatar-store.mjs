/* SPDX-License-Identifier: GPL-2.0-only */
const DB_NAME = 'ialocal-avatar-v1';
const STORE_NAME = 'assets';
const LEGACY_KEY = 'metahuman-v9';
const KEYS = Object.freeze({
  model: 'face-glb-v1',
  meta: 'face-meta-v1',
  defaultModel: 'bundled-avatar-v1',
  defaultMeta: 'bundled-avatar-meta-v1',
  settings: 'avatar-settings-v1'
});
const DEFAULT_AVATAR_URL = new URL('./avatars/AvatarSample_C.vrm', import.meta.url);
let bundledDefaultPromise = null;
const MAX_GLB_BYTES = 80 * 1024 * 1024;

export async function isValidGlbContainer(blob) {
  if (!(blob instanceof Blob) || blob.size < 32 || blob.size > MAX_GLB_BYTES) return false;
  try {
    const headerBytes = await blob.slice(0, 20).arrayBuffer();
    if (headerBytes.byteLength !== 20) return false;
    const header = new DataView(headerBytes);
    if (header.getUint32(0, true) !== 0x46546c67) return false;
    if (header.getUint32(4, true) !== 2) return false;
    if (header.getUint32(8, true) !== blob.size) return false;
    const jsonLength = header.getUint32(12, true);
    if (header.getUint32(16, true) !== 0x4e4f534a) return false;
    if (jsonLength < 2 || jsonLength % 4 !== 0 || 20 + jsonLength + 8 > blob.size) return false;
    const jsonBytes = await blob.slice(20, 20 + jsonLength).arrayBuffer();
    const document = JSON.parse(new TextDecoder().decode(jsonBytes).trim());
    if (!document || document.asset?.version !== '2.0') return false;
    const requiredMeshes = new Set([
      'head_lod0_ORIGINAL', 'eyeLeft_ORIGINAL', 'eyeRight_ORIGINAL', 'teeth_ORIGINAL'
    ]);
    if (!Array.isArray(document.meshes) || document.meshes.length !== requiredMeshes.size) return false;

    // glTF stores object names on nodes. Three.js GLTFExporter deliberately
    // writes node.name and node.mesh, while mesh.name may be omitted.
    // Accept the canonical mesh.name form used by preconverted GLBs and the
    // node-to-mesh reference form emitted by GLTFExporter.
    const meshIndexByName = new Map();
    for (let index = 0; index < document.meshes.length; index += 1) {
      const name = document.meshes[index] && document.meshes[index].name;
      if (typeof name === 'string' && requiredMeshes.has(name)) {
        if (meshIndexByName.has(name)) return false;
        meshIndexByName.set(name, index);
      }
    }
    if (Array.isArray(document.nodes)) {
      for (const node of document.nodes) {
        if (!node || typeof node.name !== 'string' || !requiredMeshes.has(node.name)) continue;
        if (!Number.isInteger(node.mesh) || node.mesh < 0 || node.mesh >= document.meshes.length) return false;
        if (meshIndexByName.has(node.name) && meshIndexByName.get(node.name) !== node.mesh) return false;
        meshIndexByName.set(node.name, node.mesh);
      }
    }
    if (meshIndexByName.size !== requiredMeshes.size) return false;
    const referencedMeshIndices = [...meshIndexByName.values()];
    if (new Set(referencedMeshIndices).size !== requiredMeshes.size) return false;

    for (const meshIndex of referencedMeshIndices) {
      const mesh = document.meshes[meshIndex];
      if (!mesh || !Array.isArray(mesh.primitives) || mesh.primitives.length === 0) return false;
      if (!mesh.primitives.some(primitive =>
        Array.isArray(primitive.targets) && primitive.targets.length > 0
      )) return false;
    }
    const buffers = document.buffers;
    if (!Array.isArray(buffers) || buffers.length !== 1 || buffers[0].uri) return false;
    const jsonEnd = 20 + jsonLength;
    const binaryHeaderBytes = await blob.slice(jsonEnd, jsonEnd + 8).arrayBuffer();
    if (binaryHeaderBytes.byteLength !== 8) return false;
    const binaryHeader = new DataView(binaryHeaderBytes);
    const binaryLength = binaryHeader.getUint32(0, true);
    if (binaryHeader.getUint32(4, true) !== 0x004e4942) return false;
    if (binaryLength < 4 || binaryLength % 4 !== 0 || jsonEnd + 8 + binaryLength !== blob.size) return false;
    return Number.isInteger(buffers[0].byteLength) &&
      buffers[0].byteLength > 0 && buffers[0].byteLength <= binaryLength;
  } catch {
    return false;
  }
}


function isValidVrmDocument(document) {
  const extensions = document && document.extensions;
  const vrm0 = extensions && extensions.VRM;
  const vrm1 = extensions && extensions.VRMC_vrm;
  const meshes = Array.isArray(document && document.meshes) ? document.meshes : [];
  const nodes = Array.isArray(document && document.nodes) ? document.nodes : [];
  if (!meshes.length || !nodes.length) return false;

  const hasMorphTarget = (meshIndex, targetIndex) => {
    if (!Number.isInteger(meshIndex) || meshIndex < 0 || meshIndex >= meshes.length) return false;
    const primitives = Array.isArray(meshes[meshIndex].primitives) ? meshes[meshIndex].primitives : [];
    return primitives.some(primitive =>
      Array.isArray(primitive.targets) &&
      (targetIndex === undefined || (Number.isInteger(targetIndex) && targetIndex >= 0 && targetIndex < primitive.targets.length))
    );
  };

  if (vrm0) {
    const bones = vrm0.humanoid && vrm0.humanoid.humanBones;
    const boneList = Array.isArray(bones) ? bones : [];
    const requiredBones = new Set(boneList.map(item => item && item.bone).filter(Boolean));
    if (!["hips", "spine", "head"].every(name => requiredBones.has(name))) return false;
    if (boneList.some(item => !Number.isInteger(item.node) || item.node < 0 || item.node >= nodes.length)) return false;
    const groups = vrm0.blendShapeMaster && vrm0.blendShapeMaster.blendShapeGroups;
    if (!Array.isArray(groups) || groups.length === 0) return false;
    const validBindCount = groups.reduce((count, group) => {
      if (!group || !Array.isArray(group.binds)) return count;
      return count + group.binds.filter(bind => bind && hasMorphTarget(bind.mesh, bind.index)).length;
    }, 0);
    return validBindCount > 0;
  }

  if (vrm1) {
    const humanBones = vrm1.humanoid && vrm1.humanoid.humanBones;
    if (!humanBones || typeof humanBones !== "object") return false;
    for (const name of ["hips", "spine", "head"]) {
      const entry = humanBones[name];
      if (!entry || !Number.isInteger(entry.node) || entry.node < 0 || entry.node >= nodes.length) return false;
    }
    const preset = vrm1.expressions && vrm1.expressions.preset;
    const custom = vrm1.expressions && vrm1.expressions.custom;
    const expressionGroups = [...Object.values(preset || {}), ...Object.values(custom || {})];
    const nodeMeshIndices = new Map();
    nodes.forEach((node, nodeIndex) => {
      if (Number.isInteger(node && node.mesh)) nodeMeshIndices.set(nodeIndex, node.mesh);
    });
    const validBindCount = expressionGroups.reduce((count, expression) => {
      const binds = expression && expression.morphTargetBinds;
      if (!Array.isArray(binds)) return count;
      return count + binds.filter(bind => {
        if (!bind || !Number.isInteger(bind.node)) return false;
        const meshIndex = nodeMeshIndices.get(bind.node);
        return hasMorphTarget(meshIndex, bind.index);
      }).length;
    }, 0);
    return expressionGroups.length > 0 && validBindCount > 0;
  }
  return false;
}

function summarizeVrmDocument(document, byteLength) {
  const extensions = document.extensions || {};
  const vrm0 = extensions.VRM;
  const vrm1 = extensions.VRMC_vrm;
  const humanoid = vrm0 ? (vrm0.humanoid && vrm0.humanoid.humanBones) : vrm1 && vrm1.humanoid && vrm1.humanoid.humanBones;
  const bones = Array.isArray(humanoid) ? humanoid.length : humanoid && typeof humanoid === "object" ? Object.keys(humanoid).length : 0;
  const groups = vrm0
    ? (vrm0.blendShapeMaster && vrm0.blendShapeMaster.blendShapeGroups) || []
    : Object.values((vrm1 && vrm1.expressions && vrm1.expressions.preset) || {}).concat(
        Object.values((vrm1 && vrm1.expressions && vrm1.expressions.custom) || {})
      );
  const morphTargetCount = (document.meshes || []).reduce((total, mesh) =>
    total + (mesh.primitives || []).reduce((sum, primitive) =>
      sum + (Array.isArray(primitive.targets) ? primitive.targets.length : 0), 0), 0);
  const skins = Array.isArray(document.skins) ? document.skins : [];
  const joints = new Set(skins.flatMap(skin => Array.isArray(skin.joints) ? skin.joints : []));
  const meta = vrm0 ? vrm0.meta || {} : vrm1 && vrm1.meta || {};
  return {
    format: vrm0 ? "VRM 0.0" : "VRM 1.0",
    title: String(meta.title || "Avatar VRM").slice(0, 180),
    author: String(meta.author || "").slice(0, 180),
    licenseName: String(meta.licenseName || meta.licenseUrl || "").slice(0, 180),
    licenseUrl: String(meta.otherLicenseUrl || meta.licenseUrl || "").slice(0, 1000),
    permissionUrl: String(meta.otherPermissionUrl || "").slice(0, 1000),
    humanoidBoneCount: bones,
    expressionCount: groups.length,
    morphTargetCount,
    meshCount: (document.meshes || []).length,
    jointCount: joints.size,
    sizeBytes: byteLength
  };
}

export async function inspectAvatarContainer(blob) {
  if (!(blob instanceof Blob) || blob.size < 32 || blob.size > MAX_GLB_BYTES) return null;
  try {
    const headerBytes = await blob.slice(0, 20).arrayBuffer();
    if (headerBytes.byteLength !== 20) return null;
    const header = new DataView(headerBytes);
    if (header.getUint32(0, true) !== 0x46546c67 ||
        header.getUint32(4, true) !== 2 ||
        header.getUint32(8, true) !== blob.size ||
        header.getUint32(16, true) !== 0x4e4f534a) return null;
    const jsonLength = header.getUint32(12, true);
    if (jsonLength < 2 || jsonLength % 4 !== 0 || 20 + jsonLength + 8 > blob.size) return null;
    const jsonBytes = await blob.slice(20, 20 + jsonLength).arrayBuffer();
    const document = JSON.parse(new TextDecoder().decode(jsonBytes).trim());
    if (!document || document.asset?.version !== "2.0") return null;
    const jsonEnd = 20 + jsonLength;
    const binaryHeaderBytes = await blob.slice(jsonEnd, jsonEnd + 8).arrayBuffer();
    if (binaryHeaderBytes.byteLength !== 8) return null;
    const binaryHeader = new DataView(binaryHeaderBytes);
    const binaryLength = binaryHeader.getUint32(0, true);
    if (binaryHeader.getUint32(4, true) !== 0x004e4942 ||
        binaryLength < 4 || binaryLength % 4 !== 0 ||
        jsonEnd + 8 + binaryLength !== blob.size) return null;
    const buffers = document.buffers;
    if (!Array.isArray(buffers) || buffers.length !== 1 || buffers[0].uri ||
        !Number.isInteger(buffers[0].byteLength) || buffers[0].byteLength <= 0 ||
        buffers[0].byteLength > binaryLength) return null;

    if (isValidVrmDocument(document)) {
      return { kind: "vrm", ...summarizeVrmDocument(document, blob.size) };
    }
    if (await isValidGlbContainer(blob)) {
      return { kind: "facial-glb", format: "GLB facial", sizeBytes: blob.size };
    }
    return null;
  } catch {
    return null;
  }
}

let dbPromise = null;
function openDatabase() {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains(STORE_NAME)) database.createObjectStore(STORE_NAME);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => { dbPromise = null; reject(request.error || new Error('avatar_database_open_failed')); };
    request.onblocked = () => reject(new Error('avatar_database_blocked'));
  });
  return dbPromise;
}
function read(key) {
  return openDatabase().then(database => new Promise((resolve, reject) => {
    const request = database.transaction(STORE_NAME, 'readonly').objectStore(STORE_NAME).get(key);
    request.onsuccess = () => resolve(request.result === undefined ? null : request.result);
    request.onerror = () => reject(request.error || new Error('avatar_database_read_failed'));
  }));
}
function write(key, value) {
  return writeMany([[key, value]]);
}
function writeMany(entries) {
  return openDatabase().then(database => new Promise((resolve, reject) => {
    const transaction = database.transaction(STORE_NAME, 'readwrite');
    const store = transaction.objectStore(STORE_NAME);
    for (const [key, value] of entries) store.put(value, key);
    transaction.oncomplete = () => resolve(true);
    transaction.onerror = () => reject(transaction.error || new Error('avatar_database_write_failed'));
    transaction.onabort = () => reject(transaction.error || new Error('avatar_database_write_aborted'));
  }));
}
function remove(keys) {
  return openDatabase().then(database => new Promise((resolve, reject) => {
    const transaction = database.transaction(STORE_NAME, 'readwrite');
    const store = transaction.objectStore(STORE_NAME);
    for (const key of keys) store.delete(key);
    transaction.oncomplete = () => resolve(true);
    transaction.onerror = () => reject(transaction.error || new Error('avatar_database_remove_failed'));
  }));
}
async function loadBundledDefault() {
  if (!bundledDefaultPromise) {
    bundledDefaultPromise = (async () => {
      const cachedBlob = await read(KEYS.defaultModel);
      const cachedMetadata = await read(KEYS.defaultMeta);
      const cachedInspection = cachedBlob ? await inspectAvatarContainer(cachedBlob) : null;
      if (cachedInspection && cachedInspection.kind === 'vrm') {
        const metadata = cachedMetadata || {
          ...cachedInspection,
          importedFile: 'AvatarSample_C.vrm',
          source: 'bundled-default'
        };
        if (!cachedMetadata) await write(KEYS.defaultMeta, metadata);
        return { blob: cachedBlob, metadata };
      }
      if (cachedBlob || cachedMetadata) await remove([KEYS.defaultModel, KEYS.defaultMeta]);

      const response = await fetch(DEFAULT_AVATAR_URL, { cache: 'force-cache' });
      if (!response || !response.ok) throw new Error('avatar_default_asset_fetch_failed');
      const blob = await response.blob();
      const inspection = await inspectAvatarContainer(blob);
      if (!inspection || inspection.kind !== 'vrm') {
        throw new Error('avatar_default_asset_validation_failed');
      }
      const metadata = {
        ...inspection,
        importedFile: 'AvatarSample_C.vrm',
        source: 'bundled-default'
      };
      await writeMany([
        [KEYS.defaultModel, blob],
        [KEYS.defaultMeta, metadata]
      ]);
      return { blob, metadata };
    })().catch(error => {
      bundledDefaultPromise = null;
      throw error;
    });
  }
  return bundledDefaultPromise;
}

async function saveModel(blob, metadata) {
  const inspection = await inspectAvatarContainer(blob);
  if (!inspection) throw new Error('avatar_model_format_invalid');
  await writeMany([[KEYS.model, blob], [KEYS.meta, { ...inspection, ...(metadata || {}), source: 'imported' }]]);
}

export const AvatarStore = Object.freeze({
  isValidModel(blob) { return inspectAvatarContainer(blob).then(Boolean); },
  inspectModel(blob) { return inspectAvatarContainer(blob); },
  saveModel,
  async getModel() {
    const importedModel = await read(KEYS.model);
    if (importedModel) return importedModel;
    return (await loadBundledDefault()).blob;
  },
  async getMetadata() {
    const importedModel = await read(KEYS.model);
    if (importedModel) {
      const metadata = await read(KEYS.meta);
      return metadata || await inspectAvatarContainer(importedModel);
    }
    return (await loadBundledDefault()).metadata;
  },
  async getModelSource() {
    return (await read(KEYS.model)) ? 'imported' : 'bundled-default';
  },
  async getSettings() { return (await read(KEYS.settings)) || {}; },
  saveSettings(settings) { return write(KEYS.settings, settings); },
  async migrateLegacySource(extractFace, onProgress = () => {}) {
    if (typeof extractFace !== 'function') throw new Error('avatar_migration_extractor_required');
    const existingModel = await read(KEYS.model);
    if (await inspectAvatarContainer(existingModel)) {
      await remove([LEGACY_KEY]);
      return { migrated: false, existingModel: true };
    }
    const legacySource = await read(LEGACY_KEY);
    if (!legacySource) {
      if (existingModel) throw new Error('avatar_stored_model_invalid');
      return { migrated: false, existingModel: false };
    }
    if (!(legacySource instanceof Blob) || typeof legacySource.text !== 'function') {
      throw new Error('avatar_legacy_source_invalid');
    }
    if (legacySource.size > 100 * 1024 * 1024) throw new Error('avatar_legacy_source_too_large');
    onProgress('Migrando o MetaHuman salvo anteriormente para o ativo facial compacto…');
    const source = await legacySource.text();
    const extracted = await extractFace(source, onProgress);
    await saveModel(extracted.blob, extracted.metadata);
    await remove([LEGACY_KEY]);
    return { ...extracted, migrated: true, existingModel: false };
  },
  async removeModel() { await remove([KEYS.model, KEYS.meta]); }
});
