import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react';
import {
  ArrowLeft,
  Cpu,
  Database,
  FileImage,
  History,
  Plus,
  RefreshCw,
  Settings as SettingsIcon,
  Trash2,
  Upload,
} from 'lucide-react';
import type { ConsoleSectionId } from '../../data/consoleData';
import type { LiveSystemState } from '../../hooks/useSystemHealth';
import type { DataSourceMode } from '../../hooks/useOfflineMissionData';
import {
  agentApi,
  type A1Output,
  type AnalysisRunSummary,
  type RunBundle,
  type UploadedArtifact,
} from '../../services/agentApi';
import type { ApiEvidenceCreate, ApiEvidenceEntry } from '../../services/apiClient';

interface AgentPlaceholderViewProps {
  sectionId: Exclude<ConsoleSectionId, 'mission-control'>;
  systemHealth: LiveSystemState;
  evidenceEntries: ApiEvidenceEntry[];
  pendingCount: number;
  dataSource: DataSourceMode;
  onAddEvidence: (payload: ApiEvidenceCreate) => Promise<{ savedTo: 'sqlite' | 'indexeddb_queue' }>;
  onDeleteEvidence: (id: number) => Promise<void>;
  onReturnToControl: () => void;
}

export function AgentPlaceholderView({
  sectionId,
  systemHealth,
  evidenceEntries,
  pendingCount,
  dataSource,
  onAddEvidence,
  onDeleteEvidence,
  onReturnToControl,
}: AgentPlaceholderViewProps) {
  const [agentCode, setAgentCode] = useState('OPERATOR');
  const [siteId, setSiteId] = useState('alpha');
  const [source, setSource] = useState('Local Operator Note');
  const [finding, setFinding] = useState('');
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);
  const [runs, setRuns] = useState<AnalysisRunSummary[]>([]);
  const [artifacts, setArtifacts] = useState<UploadedArtifact[]>([]);
  const [selectedBundle, setSelectedBundle] = useState<RunBundle | null>(null);
  const [filterAgent, setFilterAgent] = useState<string>('ALL');
  const [yoloInfo, setYoloInfo] = useState<A1Output['yolo_pipeline'] | null>(null);
  const [uploadingYolo, setUploadingYolo] = useState(false);
  const [yoloMsg, setYoloMsg] = useState<string | null>(null);

  useEffect(() => {
    if (sectionId === 'settings') {
      agentApi.getModelsStatus().then((res) => setYoloInfo(res.yolo)).catch(() => {});
    }
  }, [sectionId]);

  const handleYoloUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingYolo(true);
    setYoloMsg(null);
    try {
      const res = await agentApi.uploadYoloModel(file);
      setYoloInfo(res.yolo);
      setYoloMsg(`Installed local YOLO model: ${res.yolo.model_path}`);
    } catch (err) {
      setYoloMsg(err instanceof Error ? err.message : 'YOLO upload failed.');
    } finally {
      setUploadingYolo(false);
      e.target.value = '';
    }
  };

  useEffect(() => {
    if (sectionId !== 'evidence-centre') return;
    let active = true;
    Promise.all([agentApi.listRuns(20), agentApi.listArtifacts()])
      .then(([runRes, artRes]) => {
        if (!active) return;
        setRuns(runRes.runs);
        setArtifacts(artRes.artifacts);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [sectionId, evidenceEntries.length]);

  const inspectRun = async (runId: string) => {
    try {
      const bundle = await agentApi.getRunBundle(runId);
      setSelectedBundle(bundle);
    } catch {
      // ignore if offline
    }
  };

  const handleEvidenceSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmedFinding = finding.trim();
    if (!trimmedFinding) return;

    const result = await onAddEvidence({
      mission_id: 'LE-MISSION-001',
      site_id: siteId || null,
      agent_code: agentCode,
      source: source.trim() || 'Local Operator Note',
      finding: trimmedFinding,
      confidence: 'PHASE 1 ENTRY',
      assumption: 'Operator observation recorded via Phase 1 Offline Foundation.',
    });

    setFinding('');
    setSaveFeedback(
      result.savedTo === 'sqlite'
        ? 'Saved to persistent SQLite database (backend/data/lunar_echo.db).'
        : 'Backend unreachable — queued in IndexedDB and will sync to SQLite when local API reconnects.'
    );
  };

  if (sectionId === 'evidence-centre') {
    return (
      <div className="space-y-6">
        <button
          type="button"
          onClick={onReturnToControl}
          className="inline-flex cursor-pointer items-center gap-2 border border-slate-700 bg-[#080f1e] px-3.5 py-2 font-mono-tech text-xs text-cyan-300 transition hover:border-cyan-400/60"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          BACK TO MISSION CONTROL
        </button>

        <section className="border border-cyan-500/30 bg-[#060d1b] p-6 sm:p-8">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-5">
            <div className="flex items-start gap-4">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center border border-cyan-400/40 bg-cyan-500/10">
                <Database className="h-5 w-5 text-cyan-300" />
              </div>
              <div>
                <p className="font-mono-tech text-[11px] tracking-[0.18em] text-cyan-300">
                  PHASE 1 PERSISTENT LEDGER // SQLITE + INDEXEDDB
                </p>
                <h2 className="font-display mt-1 text-2xl font-bold text-white">
                  Mission Evidence Centre
                </h2>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`font-mono-tech border px-3 py-1 text-[11px] ${
                  dataSource === 'sqlite_live'
                    ? 'border-cyan-400/45 bg-cyan-500/10 text-cyan-300'
                    : 'border-amber-400/45 bg-amber-500/10 text-amber-300'
                }`}
              >
                {dataSource === 'sqlite_live'
                  ? 'SQLITE PERSISTENCE ACTIVE'
                  : dataSource === 'indexeddb_cache'
                    ? 'INDEXEDDB OFFLINE CACHE'
                    : 'SAMPLE FALLBACK'}
              </span>
              {pendingCount > 0 && (
                <span className="font-mono-tech border border-violet-400/45 bg-violet-500/10 px-2.5 py-1 text-[11px] text-violet-200">
                  {pendingCount} QUEUED FOR SYNC
                </span>
              )}
            </div>
          </div>

          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-slate-300">
            Persistent local evidence ledger backed by FastAPI + SQLite on localhost and mirrored
            into browser IndexedDB for offline access. Add an observation below to verify real
            persistence across page reloads and backend restarts.
          </p>

          {/* Add Evidence Entry Form */}
          <form
            onSubmit={handleEvidenceSubmit}
            className="mt-6 grid grid-cols-1 gap-3 border border-slate-800 bg-[#040914] p-4 md:grid-cols-12"
          >
            <div className="md:col-span-2">
              <label className="font-mono-tech mb-1 block text-[10px] text-slate-400">
                SITE
              </label>
              <select
                value={siteId}
                onChange={(e) => setSiteId(e.target.value)}
                className="w-full border border-slate-700 bg-[#060d1b] px-2.5 py-2 font-mono-tech text-xs text-white focus:border-cyan-400 focus:outline-none"
              >
                <option value="alpha">Site Alpha</option>
                <option value="beta">Site Beta</option>
                <option value="gamma">Site Gamma</option>
              </select>
            </div>

            <div className="md:col-span-2">
              <label className="font-mono-tech mb-1 block text-[10px] text-slate-400">
                AGENT / ROLE
              </label>
              <select
                value={agentCode}
                onChange={(e) => setAgentCode(e.target.value)}
                className="w-full border border-slate-700 bg-[#060d1b] px-2.5 py-2 font-mono-tech text-xs text-white focus:border-cyan-400 focus:outline-none"
              >
                <option value="OPERATOR">OPERATOR</option>
                <option value="A1">A1</option>
                <option value="A2">A2</option>
                <option value="A3">A3</option>
                <option value="A4">A4</option>
                <option value="A5">A5</option>
                <option value="A6">A6</option>
                <option value="A7">A7</option>
              </select>
            </div>

            <div className="md:col-span-3">
              <label className="font-mono-tech mb-1 block text-[10px] text-slate-400">
                DATA SOURCE
              </label>
              <input
                type="text"
                value={source}
                onChange={(e) => setSource(e.target.value)}
                className="w-full border border-slate-700 bg-[#060d1b] px-3 py-2 text-xs text-white focus:border-cyan-400 focus:outline-none"
              />
            </div>

            <div className="md:col-span-5">
              <label className="font-mono-tech mb-1 block text-[10px] text-slate-400">
                FINDING / OPERATOR NOTE
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={finding}
                  onChange={(e) => setFinding(e.target.value)}
                  placeholder="Record a finding to persist in SQLite..."
                  className="min-w-0 flex-1 border border-slate-700 bg-[#060d1b] px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                />
                <button
                  type="submit"
                  className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 border border-cyan-400/60 bg-cyan-500/15 px-3.5 py-2 font-mono-tech text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 hover:text-white"
                >
                  <Plus className="h-3.5 w-3.5" />
                  RECORD
                </button>
              </div>
            </div>
          </form>

          {saveFeedback && (
            <div className="mt-3 border border-cyan-500/35 bg-cyan-500/10 px-3.5 py-2 font-mono-tech text-xs text-cyan-200">
              {saveFeedback}
            </div>
          )}

          {/* Evidence Ledger Table */}
          <div className="mt-6 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-mono-tech text-[11px] tracking-wider text-slate-400">
                PERSISTED EVIDENCE RECORDS ({evidenceEntries.length})
              </div>
              <select
                value={filterAgent}
                onChange={(e) => setFilterAgent(e.target.value)}
                className="border border-slate-700 bg-[#040914] px-2.5 py-1 font-mono-tech text-[10px] text-cyan-200"
              >
                <option value="ALL">ALL AGENTS</option>
                {['A1', 'A2', 'A3', 'A4', 'A5', 'A6', 'A7', 'OPERATOR'].map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </select>
            </div>
            {evidenceEntries.length === 0 ? (
              <div className="border border-slate-800 bg-[#040914] p-4 font-mono-tech text-xs text-slate-400">
                No evidence records loaded yet. Start the FastAPI backend to load seeded SQLite
                records.
              </div>
            ) : (
              evidenceEntries
                .filter((e) => filterAgent === 'ALL' || e.agent_code === filterAgent)
                .map((entry) => (
                <div
                  key={entry.id}
                  className="flex flex-wrap items-start justify-between gap-3 border border-slate-800 bg-[#040914] p-3.5"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[10px]">
                      <span className="border border-violet-400/40 bg-violet-500/10 px-2 py-0.5 text-violet-300">
                        {entry.agent_code}
                      </span>
                      {entry.site_id && (
                        <span className="border border-slate-700 px-2 py-0.5 text-cyan-300 uppercase">
                          SITE {entry.site_id}
                        </span>
                      )}
                      <span className="text-slate-400">{entry.source}</span>
                      {entry.pendingOfflineSync ? (
                        <span className="text-amber-300">QUEUED IN INDEXEDDB</span>
                      ) : (
                        <span className="text-slate-500">{entry.created_at}</span>
                      )}
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-200">{entry.finding}</p>
                    <p className="font-mono-tech mt-1 text-[10px] text-slate-500">
                      {entry.confidence} · {entry.assumption}
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => void onDeleteEvidence(entry.id)}
                    aria-label="Delete evidence record"
                    className="cursor-pointer border border-slate-800 bg-[#060d1b] p-2 text-slate-400 transition hover:border-rose-500/50 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </section>

        {/* Stored Analysis Runs & Uploaded Artifacts */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="border border-slate-800 bg-[#060d1b] p-5 lg:col-span-7">
            <div className="flex items-center gap-2 font-mono-tech text-xs font-semibold tracking-wider text-cyan-300">
              <History className="h-4 w-4" />
              STORED ANALYSIS RUNS ({runs.length}) — CLICK TO REVIEW
            </div>
            <div className="mt-3 max-h-80 space-y-2 overflow-y-auto">
              {runs.length === 0 ? (
                <p className="font-mono-tech text-xs text-slate-500">
                  No agent analysis runs recorded yet. Run any A1–A7 agent or connected pipeline.
                </p>
              ) : (
                runs.map((r) => (
                  <button
                    key={r.run_id}
                    type="button"
                    onClick={() => void inspectRun(r.run_id)}
                    className={`block w-full cursor-pointer border p-3 text-left transition ${
                      selectedBundle?.run.run_id === r.run_id
                        ? 'border-cyan-400 bg-cyan-500/10'
                        : 'border-slate-800 bg-[#040914] hover:border-cyan-500/50'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono-tech text-[11px]">
                      <span className="font-semibold text-white">{r.run_id}</span>
                      <span className="text-cyan-300 uppercase">SITE {r.site_id} · {r.status}</span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1.5 font-mono-tech text-[10px]">
                      {Object.keys(r.agents).map((code) => (
                        <span key={code} className="border border-violet-400/35 bg-violet-500/10 px-1.5 py-0.5 text-violet-200">
                          {code}: {r.agents[code].status}
                        </span>
                      ))}
                      <span className="text-slate-500">{r.updated_at}</span>
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>

          <div className="border border-slate-800 bg-[#060d1b] p-5 lg:col-span-5">
            <div className="flex items-center gap-2 font-mono-tech text-xs font-semibold tracking-wider text-amber-300">
              <FileImage className="h-4 w-4" />
              UPLOADED IMAGES &amp; DEMS ({artifacts.length})
            </div>
            <div className="mt-3 max-h-80 space-y-2 overflow-y-auto">
              {artifacts.length === 0 ? (
                <p className="font-mono-tech text-xs text-slate-500">
                  No custom lunar images or DEM files uploaded yet.
                </p>
              ) : (
                artifacts.map((art) => (
                  <div key={art.artifact_id} className="border border-slate-800 bg-[#040914] p-2.5 font-mono-tech text-[10px]">
                    <div className="flex justify-between text-white">
                      <span className="truncate font-semibold">{art.filename}</span>
                      <span className="text-cyan-300 uppercase">{art.kind}</span>
                    </div>
                    <div className="mt-1 text-slate-400">
                      ID: {art.artifact_id} · SITE {art.site_id.toUpperCase()} · {art.width}×{art.height} · {(art.size_bytes / 1024).toFixed(1)} KB
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </section>

        {selectedBundle && (
          <section className="border border-cyan-500/35 bg-[#060d1b] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
              <div className="font-mono-tech text-xs font-semibold text-cyan-300">
                RUN INSPECTOR // {selectedBundle.run.run_id} ({selectedBundle.outputs.length} AGENT OUTPUTS, {selectedBundle.human_reviews.length} REVIEWS)
              </div>
              <button
                type="button"
                onClick={() => setSelectedBundle(null)}
                className="cursor-pointer font-mono-tech text-[10px] text-slate-400 hover:text-white"
              >
                CLOSE INSPECTOR
              </button>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
              {selectedBundle.outputs.map((out) => (
                <div key={out.id} className="border border-slate-800 bg-[#040914] p-3">
                  <div className="flex items-center justify-between font-mono-tech text-[11px]">
                    <span className="font-bold text-violet-300">
                      {out.agent_code} — {out.status}
                    </span>
                    <span className="text-cyan-300">CONF {Math.round(out.confidence * 100)}%</span>
                  </div>
                  <p className="font-mono-tech mt-1 text-[10px] text-slate-400">{out.model_info}</p>
                  <p className="mt-1.5 text-xs text-slate-300">
                    Assumptions: {out.assumptions.slice(0, 2).join(' | ')}
                  </p>
                  <p className="font-mono-tech mt-1 text-[10px] text-slate-500">{out.created_at}</p>
                </div>
              ))}
            </div>
            {selectedBundle.human_reviews.length > 0 && (
              <div className="mt-3 border border-amber-400/40 bg-amber-500/10 p-3 font-mono-tech text-xs text-amber-200">
                LATEST HUMAN REVIEW: {selectedBundle.human_reviews[0].decision} by {selectedBundle.human_reviews[0].reviewer} — {selectedBundle.human_reviews[0].notes}
              </div>
            )}
          </section>
        )}
      </div>
    );
  }

  if (sectionId === 'settings') {
    const h = systemHealth.health;
    return (
      <div className="space-y-6">
        <button
          type="button"
          onClick={onReturnToControl}
          className="inline-flex cursor-pointer items-center gap-2 border border-slate-700 bg-[#080f1e] px-3.5 py-2 font-mono-tech text-xs text-cyan-300 transition hover:border-cyan-400/60"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          BACK TO MISSION CONTROL
        </button>

        <section className="border border-slate-700/80 bg-[#060d1b] p-6 sm:p-8">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-5">
            <div className="flex items-start gap-4">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center border border-slate-700 bg-slate-900">
                <SettingsIcon className="h-5 w-5 text-cyan-300" />
              </div>
              <div>
                <p className="font-mono-tech text-[11px] tracking-[0.18em] text-cyan-300">
                  PHASE 1 LOCAL RUNTIME DIAGNOSTICS // NO CLOUD KEYS
                </p>
                <h2 className="font-display mt-1 text-2xl font-bold text-white">Settings &amp; Health</h2>
              </div>
            </div>

            <button
              type="button"
              onClick={() => {
                void systemHealth.refreshHealth(true);
                void systemHealth.refreshMicrophone();
              }}
              className="inline-flex cursor-pointer items-center gap-2 border border-cyan-400/50 bg-cyan-500/10 px-3.5 py-2 font-mono-tech text-xs text-cyan-200 hover:bg-cyan-500/20"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${systemHealth.checking ? 'animate-spin' : ''}`} />
              RE-CHECK HEALTH
            </button>
          </div>

          <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="border border-slate-800 bg-[#040914] p-4">
              <p className="font-mono-tech text-[10px] tracking-wider text-slate-400">
                LOCAL FASTAPI BACKEND
              </p>
              <p className="font-mono-tech mt-1 text-sm font-semibold text-white">
                {systemHealth.apiState}
                {h ? ` (${h.backend.version}, Python ${h.backend.python_version})` : ''}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {systemHealth.backendError ?? `Uptime: ${h?.backend.uptime_seconds ?? 0}s`}
              </p>
            </div>

            <div className="border border-slate-800 bg-[#040914] p-4">
              <p className="font-mono-tech text-[10px] tracking-wider text-slate-400">
                SQLITE PERSISTENCE
              </p>
              <p className="font-mono-tech mt-1 text-sm font-semibold text-white">
                {h?.database.status ?? systemHealth.apiState}
              </p>
              <p className="mt-1 break-all font-mono-tech text-[11px] text-slate-400">
                {h?.database.path ?? 'backend/data/lunar_echo.db'}
              </p>
            </div>

            <div className="border border-slate-800 bg-[#040914] p-4">
              <p className="font-mono-tech text-[10px] tracking-wider text-slate-400">
                LOCAL DATA DIR &amp; MICROPHONE
              </p>
              <p className="font-mono-tech mt-1 text-sm font-semibold text-white">
                Data: {h?.local_data_dir.status ?? systemHealth.apiState} · Mic:{' '}
                {systemHealth.microphoneState}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {h?.local_data_dir.detail ?? 'Start FastAPI backend to verify backend/data/.'} |{' '}
                {systemHealth.microphoneDetail}
              </p>
            </div>

            <div className="border border-slate-800 bg-[#040914] p-4">
              <p className="font-mono-tech text-[10px] tracking-wider text-slate-400">
                AI &amp; SPEECH RUNTIMES (OFFLINE PARI)
              </p>
              <p className="font-mono-tech mt-1 text-sm font-semibold text-amber-300">
                Ollama: {h?.ai_runtime.status ?? systemHealth.apiState} · Qwen3 4B:{' '}
                {h?.ai_runtime.required_model_state ?? systemHealth.apiState}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {h?.ai_runtime.detail ?? 'Probes http://127.0.0.1:11434/api/tags when backend runs.'}
              </p>
              {h && (
                <div className="font-mono-tech mt-2 space-y-1 text-[10px] text-slate-400">
                  <div>
                    Whisper: {h.speech_runtime.whisper_state} (fallback:{' '}
                    {h.speech_runtime.stt_fallback_state}, active: {h.speech_runtime.stt_active_engine})
                  </div>
                  <div>
                    Piper: {h.speech_runtime.piper_state} (fallback:{' '}
                    {h.speech_runtime.tts_fallback_state}, active: {h.speech_runtime.tts_active_engine})
                  </div>
                  <div>
                    WakeWord Runtime: {h.speech_runtime.wakeword_runtime_state} · WakeWord Model:{' '}
                    {h.speech_runtime.wakeword_model_state}
                  </div>
                </div>
              )}
            </div>

            <div className="border border-slate-800 bg-[#040914] p-4 md:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 font-mono-tech text-[10px] tracking-wider text-cyan-300">
                    <Cpu className="h-3.5 w-3.5" />
                    A1 LUNAR YOLO HAZARD DETECTION MODEL
                  </div>
                  <p className="font-mono-tech mt-1 text-sm font-semibold text-white">
                    STATUS: {yoloInfo?.status ?? 'CHECKING...'}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    {yoloInfo?.note ?? 'Probing backend/data/models/lunar_hazards_yolo.pt'}
                  </p>
                  {yoloInfo?.expected_path && (
                    <p className="font-mono-tech mt-1 break-all text-[10px] text-slate-500">
                      Integration path: {yoloInfo.expected_path}
                    </p>
                  )}
                </div>

                <label className="inline-flex cursor-pointer items-center gap-2 border border-cyan-400/50 bg-cyan-500/15 px-3.5 py-2 font-mono-tech text-xs text-cyan-200 hover:bg-cyan-500/25">
                  <Upload className="h-3.5 w-3.5" />
                  <span>{uploadingYolo ? 'UPLOADING...' : 'UPLOAD TRAINED YOLO (.PT / .ONNX)'}</span>
                  <input type="file" accept=".pt,.onnx" onChange={handleYoloUpload} className="hidden" />
                </label>
              </div>
              {yoloMsg && (
                <p className="font-mono-tech mt-2 text-xs text-cyan-300">{yoloMsg}</p>
              )}
            </div>
          </div>
        </section>
      </div>
    );
  }

  return null;
}
