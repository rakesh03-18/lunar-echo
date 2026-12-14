import type {
  ApiEvidenceCreate,
  ApiEvidenceEntry,
  ApiMissionOverview,
  ApiPariLogEntry,
} from './apiClient';

const DB_NAME = 'lunar-echo-offline-db';
const DB_VERSION = 1;

const STORE_SNAPSHOT = 'mission_snapshot';
const STORE_EVIDENCE = 'evidence_cache';
const STORE_PENDING_EVIDENCE = 'pending_evidence';
const STORE_PARI_HISTORY = 'pari_history';

export interface OfflinePendingEvidence extends ApiEvidenceCreate {
  localId?: number;
  createdAt: string;
}

function openOfflineDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof window === 'undefined' || !('indexedDB' in window)) {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const request = window.indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE_SNAPSHOT)) {
        db.createObjectStore(STORE_SNAPSHOT, { keyPath: 'key' });
      }
      if (!db.objectStoreNames.contains(STORE_EVIDENCE)) {
        db.createObjectStore(STORE_EVIDENCE, { keyPath: 'key' });
      }
      if (!db.objectStoreNames.contains(STORE_PENDING_EVIDENCE)) {
        db.createObjectStore(STORE_PENDING_EVIDENCE, { keyPath: 'localId', autoIncrement: true });
      }
      if (!db.objectStoreNames.contains(STORE_PARI_HISTORY)) {
        db.createObjectStore(STORE_PARI_HISTORY, { keyPath: 'key' });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('Failed to open IndexedDB'));
  });
}

async function putRecord<T>(storeName: string, value: T): Promise<void> {
  const db = await openOfflineDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readwrite');
    tx.objectStore(storeName).put(value);
    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      db.close();
      reject(tx.error);
    };
  });
}

async function getRecord<T>(storeName: string, key: string): Promise<T | null> {
  const db = await openOfflineDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readonly');
    const req = tx.objectStore(storeName).get(key);
    req.onsuccess = () => {
      db.close();
      resolve((req.result as T | undefined) ?? null);
    };
    req.onerror = () => {
      db.close();
      reject(req.error);
    };
  });
}

export const offlineDb = {
  async isAvailable(): Promise<boolean> {
    try {
      const db = await openOfflineDb();
      db.close();
      return true;
    } catch {
      return false;
    }
  },

  async saveMissionSnapshot(snapshot: ApiMissionOverview): Promise<void> {
    await putRecord(STORE_SNAPSHOT, {
      key: 'active-mission',
      savedAt: new Date().toISOString(),
      snapshot,
    });
  },

  async loadMissionSnapshot(): Promise<{ savedAt: string; snapshot: ApiMissionOverview } | null> {
    return getRecord<{ key: string; savedAt: string; snapshot: ApiMissionOverview }>(
      STORE_SNAPSHOT,
      'active-mission'
    );
  },

  async saveEvidenceList(entries: ApiEvidenceEntry[]): Promise<void> {
    await putRecord(STORE_EVIDENCE, {
      key: 'latest-evidence',
      savedAt: new Date().toISOString(),
      entries,
    });
  },

  async loadEvidenceList(): Promise<ApiEvidenceEntry[]> {
    const rec = await getRecord<{ key: string; entries: ApiEvidenceEntry[] }>(
      STORE_EVIDENCE,
      'latest-evidence'
    );
    return rec?.entries ?? [];
  },

  async queuePendingEvidence(payload: ApiEvidenceCreate): Promise<number> {
    const db = await openOfflineDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_PENDING_EVIDENCE, 'readwrite');
      const req = tx.objectStore(STORE_PENDING_EVIDENCE).add({
        ...payload,
        createdAt: new Date().toISOString(),
      });
      req.onsuccess = () => resolve(req.result as number);
      tx.oncomplete = () => db.close();
      tx.onerror = () => {
        db.close();
        reject(tx.error);
      };
    });
  },

  async listPendingEvidence(): Promise<OfflinePendingEvidence[]> {
    const db = await openOfflineDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_PENDING_EVIDENCE, 'readonly');
      const req = tx.objectStore(STORE_PENDING_EVIDENCE).getAll();
      req.onsuccess = () => {
        db.close();
        resolve((req.result as OfflinePendingEvidence[]) ?? []);
      };
      req.onerror = () => {
        db.close();
        reject(req.error);
      };
    });
  },

  async removePendingEvidence(localId: number): Promise<void> {
    const db = await openOfflineDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_PENDING_EVIDENCE, 'readwrite');
      tx.objectStore(STORE_PENDING_EVIDENCE).delete(localId);
      tx.oncomplete = () => {
        db.close();
        resolve();
      };
      tx.onerror = () => {
        db.close();
        reject(tx.error);
      };
    });
  },

  async savePariHistory(entries: ApiPariLogEntry[]): Promise<void> {
    await putRecord(STORE_PARI_HISTORY, {
      key: 'recent-pari',
      entries,
    });
  },

  async loadPariHistory(): Promise<ApiPariLogEntry[]> {
    const rec = await getRecord<{ key: string; entries: ApiPariLogEntry[] }>(
      STORE_PARI_HISTORY,
      'recent-pari'
    );
    return rec?.entries ?? [];
  },
};
