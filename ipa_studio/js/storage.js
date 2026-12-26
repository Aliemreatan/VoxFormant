/**
 * IndexedDB (ses kayıtları + tam formant/kas hafızası) ve localStorage (özel ses profilleri).
 */

const DB_NAME = "TurkishIpaStudioDB";
const DB_VERSION = 1;
const STORE_REC = "recordings";
const PRESETS_KEY = "ipa_studio_custom_presets_v1";

function openDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_REC)) {
        db.createObjectStore(STORE_REC, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function saveRecording(record) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_REC, "readwrite");
    tx.objectStore(STORE_REC).put(record);
    tx.oncomplete = () => resolve(record.id);
    tx.onerror = () => reject(tx.error);
  });
}

export async function listRecordings() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_REC, "readonly");
    const req = tx.objectStore(STORE_REC).getAll();
    req.onsuccess = () => {
      const rows = req.result || [];
      rows.sort((a, b) => (b.createdAt || "").localeCompare(a.createdAt || ""));
      resolve(rows);
    };
    req.onerror = () => reject(req.error);
  });
}

export async function deleteRecording(id) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_REC, "readwrite");
    tx.objectStore(STORE_REC).delete(id);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export function loadCustomPresets() {
  try {
    const raw = localStorage.getItem(PRESETS_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

export function saveCustomPreset(preset) {
  const all = loadCustomPresets();
  all[preset.id] = preset;
  localStorage.setItem(PRESETS_KEY, JSON.stringify(all));
  return all;
}

export function deleteCustomPreset(id) {
  const all = loadCustomPresets();
  delete all[id];
  localStorage.setItem(PRESETS_KEY, JSON.stringify(all));
  return all;
}
