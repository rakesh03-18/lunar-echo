import { useCallback, useEffect, useState } from 'react';
import { CONSOLE_CANDIDATE_SITES, type ConsoleCandidateSite } from '../data/consoleData';
import {
  apiClient,
  type ApiCandidateSite,
  type ApiEvidenceCreate,
  type ApiEvidenceEntry,
} from '../services/apiClient';
import { offlineDb } from '../services/offlineDb';

export type DataSourceMode = 'sqlite_live' | 'indexeddb_cache' | 'sample_fallback';

function mapApiSiteToConsoleSite(site: ApiCandidateSite): ConsoleCandidateSite {
  return {
    id: site.id,
    candidateId: site.candidate_id,
    name: site.name,
    coordinates: site.coordinates,
    previewImage: site.preview_image,
    riskClassification: site.risk_classification as ConsoleCandidateSite['riskClassification'],
    riskTone: site.risk_tone,
    meanSlope: site.mean_slope,
    detectedHazards: site.detected_hazards,
    plumeExposure: site.plume_exposure,
    uncertaintyRange: site.uncertainty_range,
    summary: site.summary,
  };
}

export function useOfflineMissionData(backendReachable: boolean) {
  const [missionId, setMissionId] = useState('LE-MISSION-001');
  const [missionMode, setMissionMode] = useState('OFFLINE PHASE 1');
  const [terrainPack, setTerrainPack] = useState('SAMPLE SOUTH POLE PACK');
  const [sites, setSites] = useState<ConsoleCandidateSite[]>(CONSOLE_CANDIDATE_SITES);
  const [selectedSiteId, setSelectedSiteId] = useState<'alpha' | 'beta' | 'gamma'>('alpha');
  const [evidenceEntries, setEvidenceEntries] = useState<ApiEvidenceEntry[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [dataSource, setDataSource] = useState<DataSourceMode>('sample_fallback');
  const [cachedAt, setCachedAt] = useState<string | null>(null);

  const flushPendingEvidence = useCallback(async () => {
    const pending = await offlineDb.listPendingEvidence().catch(() => []);
    setPendingCount(pending.length);
    if (pending.length === 0) return;

    for (const item of pending) {
      try {
        await apiClient.createEvidence({
          mission_id: item.mission_id ?? 'LE-MISSION-001',
          site_id: item.site_id ?? null,
          agent_code: item.agent_code,
          source: item.source,
          finding: item.finding,
          confidence: item.confidence,
          assumption: item.assumption,
        });
        if (item.localId !== undefined) {
          await offlineDb.removePendingEvidence(item.localId);
        }
      } catch {
        break;
      }
    }
    const remaining = await offlineDb.listPendingEvidence().catch(() => []);
    setPendingCount(remaining.length);
  }, []);

  const syncFromBackendOrCache = useCallback(async () => {
    try {
      await flushPendingEvidence();
      const [overview, evidence] = await Promise.all([
        apiClient.getMission(),
        apiClient.listEvidence(50),
      ]);

      setMissionId(overview.mission.mission_id);
      setMissionMode(overview.mission.mode);
      setTerrainPack(overview.mission.terrain_pack);
      setSelectedSiteId(overview.mission.selected_site_id);
      setSites(overview.candidate_sites.map(mapApiSiteToConsoleSite));
      setEvidenceEntries(evidence);
      setDataSource('sqlite_live');
      setCachedAt(new Date().toISOString());

      await Promise.all([
        offlineDb.saveMissionSnapshot(overview),
        offlineDb.saveEvidenceList(evidence),
      ]).catch(() => {});
    } catch {
      const [cachedMission, cachedEvidence, pending] = await Promise.all([
        offlineDb.loadMissionSnapshot().catch(() => null),
        offlineDb.loadEvidenceList().catch(() => []),
        offlineDb.listPendingEvidence().catch(() => []),
      ]);
      setPendingCount(pending.length);

      const pendingAsEntries: ApiEvidenceEntry[] = pending.map((item, idx) => ({
        id: -(idx + 1),
        mission_id: item.mission_id ?? 'LE-MISSION-001',
        site_id: item.site_id ?? null,
        agent_code: item.agent_code,
        source: item.source,
        finding: item.finding,
        confidence: item.confidence,
        assumption: item.assumption,
        created_at: item.createdAt,
        pendingOfflineSync: true,
      }));

      if (cachedMission) {
        const snap = cachedMission.snapshot;
        setMissionId(snap.mission.mission_id);
        setMissionMode(snap.mission.mode);
        setTerrainPack(snap.mission.terrain_pack);
        setSelectedSiteId(snap.mission.selected_site_id);
        setSites(snap.candidate_sites.map(mapApiSiteToConsoleSite));
        setEvidenceEntries([...pendingAsEntries, ...cachedEvidence]);
        setDataSource('indexeddb_cache');
        setCachedAt(cachedMission.savedAt);
      } else {
        setEvidenceEntries(pendingAsEntries);
        setDataSource(pendingAsEntries.length > 0 ? 'indexeddb_cache' : 'sample_fallback');
      }
    }
  }, [flushPendingEvidence]);

  useEffect(() => {
    syncFromBackendOrCache();
  }, [backendReachable, syncFromBackendOrCache]);

  const selectCandidateSite = useCallback(async (siteId: 'alpha' | 'beta' | 'gamma') => {
    setSelectedSiteId(siteId);
    try {
      await apiClient.selectSite(siteId);
      const updated = await apiClient.getMission();
      await offlineDb.saveMissionSnapshot(updated).catch(() => {});
    } catch {
      const cached = await offlineDb.loadMissionSnapshot().catch(() => null);
      if (cached) {
        cached.snapshot.mission.selected_site_id = siteId;
        await offlineDb.saveMissionSnapshot(cached.snapshot).catch(() => {});
      }
    }
  }, []);

  const addEvidenceEntry = useCallback(
    async (payload: ApiEvidenceCreate) => {
      try {
        const created = await apiClient.createEvidence(payload);
        setEvidenceEntries((prev) => {
          const next = [created, ...prev];
          offlineDb.saveEvidenceList(next).catch(() => {});
          return next;
        });
        return { savedTo: 'sqlite' as const };
      } catch {
        const localId = await offlineDb.queuePendingEvidence(payload);
        const queuedEntry: ApiEvidenceEntry = {
          id: -localId,
          mission_id: payload.mission_id ?? 'LE-MISSION-001',
          site_id: payload.site_id ?? null,
          agent_code: payload.agent_code,
          source: payload.source,
          finding: payload.finding,
          confidence: payload.confidence,
          assumption: payload.assumption,
          created_at: new Date().toISOString(),
          pendingOfflineSync: true,
        };
        setEvidenceEntries((prev) => [queuedEntry, ...prev]);
        setPendingCount((c) => c + 1);
        return { savedTo: 'indexeddb_queue' as const };
      }
    },
    []
  );

  const removeEvidenceEntry = useCallback(async (id: number) => {
    if (id < 0) {
      await offlineDb.removePendingEvidence(-id).catch(() => {});
      setEvidenceEntries((prev) => prev.filter((item) => item.id !== id));
      setPendingCount((c) => Math.max(0, c - 1));
      return;
    }
    await apiClient.deleteEvidence(id);
    setEvidenceEntries((prev) => {
      const next = prev.filter((item) => item.id !== id);
      offlineDb.saveEvidenceList(next).catch(() => {});
      return next;
    });
  }, []);

  return {
    missionId,
    missionMode,
    terrainPack,
    sites,
    selectedSiteId,
    evidenceEntries,
    pendingCount,
    dataSource,
    cachedAt,
    selectCandidateSite,
    addEvidenceEntry,
    removeEvidenceEntry,
    syncFromBackendOrCache,
  };
}
