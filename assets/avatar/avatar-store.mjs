/* SPDX-License-Identifier: GPL-2.0-only */
const DB_NAME = 'ialocal-avatar-v1';
const STORE_NAME = 'assets';
const LEGACY_KEY = 'metahuman-v9';
const KEYS = Object.freeze({ model: 'face-glb-v1', meta: 'face-meta-v1', settings: 'avatar-settings-v1' });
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
async function saveModel(blob, metadata) {
  if (!(await isValidGlbContainer(blob))) throw new Error('avatar_model_glb_invalid');
  await writeMany([[KEYS.model, blob], [KEYS.meta, metadata || {}]]);
}

export const AvatarStore = Object.freeze({
  isValidModel(blob) { return isValidGlbContainer(blob); },
  saveModel,
  getModel() { return read(KEYS.model); },
  getMetadata() { return read(KEYS.meta); },
  async getSettings() { return (await read(KEYS.settings)) || {}; },
  saveSettings(settings) { return write(KEYS.settings, settings); },
  async migrateLegacySource(extractFace, onProgress = () => {}) {
    if (typeof extractFace !== 'function') throw new Error('avatar_migration_extractor_required');
    const existingModel = await read(KEYS.model);
    if (await isValidGlbContainer(existingModel)) {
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
