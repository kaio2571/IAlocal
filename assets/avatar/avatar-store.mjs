/* SPDX-License-Identifier: GPL-3.0-or-later */
const DB_NAME = 'ialocal-avatar-v1';
const STORE_NAME = 'assets';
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
  return openDatabase().then(database => new Promise((resolve, reject) => {
    const transaction = database.transaction(STORE_NAME, 'readwrite');
    transaction.objectStore(STORE_NAME).put(value, key);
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
export const AvatarStore = Object.freeze({
  async saveModel(blob, metadata) {
    if (!(blob instanceof Blob) || blob.size < 1024) throw new Error('avatar_model_blob_invalid');
    await write(KEYS.model, blob);
    await write(KEYS.meta, metadata || {});
  },
  getModel() { return read(KEYS.model); },
  async removeLegacySource() { await remove(['metahuman-v9']); },
  getMetadata() { return read(KEYS.meta); },
  async getSettings() { return (await read(KEYS.settings)) || {}; },
  saveSettings(settings) { return write(KEYS.settings, settings); },
  async removeModel() { await remove([KEYS.model, KEYS.meta]); }
});
