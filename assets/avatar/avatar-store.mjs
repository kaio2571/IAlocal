/* SPDX-License-Identifier: GPL-3.0-or-later */
const DB_NAME = 'ialocal-avatar-v1';
const STORE_NAME = 'assets';
const LEGACY_KEY = 'metahuman-v9';
const KEYS = Object.freeze({ model: 'face-glb-v1', meta: 'face-meta-v1', settings: 'avatar-settings-v1' });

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
  if (!(blob instanceof Blob) || blob.size < 1024) throw new Error('avatar_model_blob_invalid');
  await writeMany([[KEYS.model, blob], [KEYS.meta, metadata || {}]]);
}

export const AvatarStore = Object.freeze({
  saveModel,
  getModel() { return read(KEYS.model); },
  getMetadata() { return read(KEYS.meta); },
  async getSettings() { return (await read(KEYS.settings)) || {}; },
  saveSettings(settings) { return write(KEYS.settings, settings); },
  getLegacySource() { return read(LEGACY_KEY); },
  async removeLegacySource() { await remove([LEGACY_KEY]); },
  async migrateLegacySource(extractFace, onProgress = () => {}) {
    if (typeof extractFace !== 'function') throw new Error('avatar_migration_extractor_required');
    const existingModel = await read(KEYS.model);
    if (existingModel) {
      await remove([LEGACY_KEY]);
      return { migrated: false, existingModel: true };
    }
    const legacySource = await read(LEGACY_KEY);
    if (!legacySource) return { migrated: false, existingModel: false };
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
