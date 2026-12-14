import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
} from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  Compass,
  Cpu,
  Download,
  Expand,
  Eye,
  FileText,
  Filter,
  History,
  Info,
  Layers,
  Loader2,
  MapPin,
  Minimize2,
  Mountain,
  PlusCircle,
  Radar,
  Save,
  Search,
  ShieldAlert,
  Sparkles,
  Upload,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type { ConsoleSectionId } from '../../data/consoleData';
import {
  a1Api,
  type A1CandidateRegion,
  type A1DetectionItem,
  type A1HealthStatus,
  type A1PipelineStep,
  type A1UnifiedResult,
} from '../../services/a1Api';
import type { A2ReconstructionModel } from '../../services/a2Api';
import type { SiteId } from '../../services/agentApi';
import type { ApiEvidenceCreate } from '../../services/apiClient';

export interface AgentPageProps {
  siteId: SiteId;
  onChangeSite: (site: SiteId) => void;
  onNavigateSection: (section: ConsoleSectionId) => void;
  onAddEvidence: (payload: ApiEvidenceCreate) => Promise<{ savedTo: 'sqlite' | 'indexeddb_queue' }>;
  onRefreshMissionData: () => Promise<void>;
  sharedResult?: A1UnifiedResult | null;
  onSharedResultChange?: (res: A1UnifiedResult | null) => void;
  sharedA2Result?: A2ReconstructionModel | null;
  onSharedA2ResultChange?: (res: A2ReconstructionModel | null) => void;
}

type A1TabId = 'terrain' | 'detections' | 'candidates' | 'report';

function categoryColorHex(label: string): string {
  const low = label.trim().toLowerCase().replace(/_/g, ' ');
  if (low.includes('crater')) return '#ef4444';   // RED
  if (low.includes('boulder')) return '#f97316';  // ORANGE
  if (low.includes('rock')) return '#eab308';     // YELLOW
  return '#a855f7';                               // PURPLE (Unknown / Irregular / Depression)
}

function formatNormalizedBbox(
  norm: A1DetectionItem['normalized_bbox'],
): string {
  if (!norm) return 'N/A';
  if (Array.isArray(norm)) {
    return `[${norm.map((v) => Number(v).toFixed(3)).join(', ')}]`;
  }
  return `[${norm.x_min.toFixed(3)}, ${norm.y_min.toFixed(3)}, ${norm.x_max.toFixed(3)}, ${norm.y_max.toFixed(3)}]`;
}

function getBoxPx(det: A1DetectionItem): [number, number, number, number] {
  if (det.bbox) {
    return [det.bbox.x_min, det.bbox.y_min, det.bbox.x_max, det.bbox.y_max];
  }
  return det.bbox_px;
}

function stepBadgeTone(status: string): string {
  const s = status.toLowerCase();
  if (s === 'completed' || s === 'complete' || s === 'ready') {
    return 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200';
  }
  if (s === 'partial' || s === 'running') {
    return 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200';
  }
  if (s === 'failed') {
    return 'border-rose-400/50 bg-rose-500/15 text-rose-200';
  }
  return 'border-amber-400/40 bg-amber-500/10 text-amber-200';
}

function headerPillDot(state: string): string {
  const s = state.toLowerCase();
  if (s === 'online' || s === 'model installed' || s === 'ready' || s === 'complete') {
    return 'bg-emerald-400 shadow-[0_0_8px_#34d399]';
  }
  if (s === 'partial') return 'bg-amber-400 shadow-[0_0_8px_#fbbf24]';
  return 'bg-rose-400 shadow-[0_0_8px_#f87171]';
}

export function AgentA1Page({
  siteId,
  onNavigateSection,
  onAddEvidence,
  onRefreshMissionData,
  sharedResult = null,
  onSharedResultChange,
}: AgentPageProps) {
  const [health, setHealth] = useState<A1HealthStatus | null>(null);
  const [history, setHistory] = useState<A1UnifiedResult[]>([]);
  const [active, setActive] = useState<A1UnifiedResult | null>(sharedResult);
  const [activeTab, setActiveTab] = useState<A1TabId>('terrain');

  // Interactive image viewer state
  const [imageMode, setImageMode] = useState<'annotated' | 'original'>('annotated');
  const [showHazards, setShowHazards] = useState(true);
  const [showExclusionZones, setShowExclusionZones] = useState(true);
  const [showCandidates, setShowCandidates] = useState(true);
  const [showUncertain, setShowUncertain] = useState(true);
  const [showSegMasks, setShowSegMasks] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [selectedDetection, setSelectedDetection] = useState<A1DetectionItem | null>(null);
  const [selectedCandidate, setSelectedCandidate] = useState<A1CandidateRegion | null>(null);

  // Inference mode & Detection filters & Human Review state
  const [inferenceMode, setInferenceMode] = useState<'standard' | 'high_recall'>('high_recall');
  const [searchQuery, setSearchQuery] = useState('');
  const [classFilter, setClassFilter] = useState<string>('all');
  const [sourceFilter, setSourceFilter] = useState<string>('all');
  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [reviewNote, setReviewNote] = useState('');
  const [correctionDraft, setCorrectionDraft] = useState<{
    label: string;
    x_min: string;
    y_min: string;
    x_max: string;
    y_max: string;
  } | null>(null);
  const [showMissedForm, setShowMissedForm] = useState(false);
  const [missedDraft, setMissedDraft] = useState({
    class_name: 'crater',
    x_min: '100',
    y_min: '100',
    x_max: '180',
    y_max: '180',
    notes: '',
  });

  // Upload & live execution tracking state
  const [analyzing, setAnalyzing] = useState(false);
  const [livePhase, setLivePhase] = useState<number>(-1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savingEvidence, setSavingEvidence] = useState(false);
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const viewportRef = useRef<HTMLDivElement>(null);

  const loadHealthAndHistory = useCallback(async () => {
    setLoading(true);
    try {
      const [statusData, list] = await Promise.all([a1Api.getHealth(), a1Api.listResults(15)]);
      setHealth(statusData);
      setHistory(list);
      if (sharedResult) {
        setActive(sharedResult);
      } else if (list.length > 0) {
        setActive(list[0]);
        onSharedResultChange?.(list[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reach A1 Terrain Intelligence backend.');
    } finally {
      setLoading(false);
    }
  }, [onSharedResultChange, sharedResult]);

  useEffect(() => {
    void loadHealthAndHistory();
  }, [loadHealthAndHistory]);

  const handleSelectRun = async (analysisId: string) => {
    setLoading(true);
    setError(null);
    setSaveFeedback(null);
    setSelectedDetection(null);
    setSelectedCandidate(null);
    try {
      const res = await a1Api.getResult(analysisId);
      setActive(res);
      onSharedResultChange?.(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load analysis record.');
    } finally {
      setLoading(false);
    }
  };

  const handleUploadAndAnalyze = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    const ext = file.name.split('.').pop()?.toLowerCase() ?? '';
    if (!['jpg', 'jpeg', 'png', 'tif', 'tiff'].includes(ext)) {
      setError(`Unsupported format '.${ext}'. Supported formats: JPG, JPEG, PNG, TIFF.`);
      return;
    }

    setAnalyzing(true);
    setError(null);
    setSaveFeedback(null);
    setSelectedDetection(null);
    setSelectedCandidate(null);
    setLivePhase(1);

    const t1 = window.setTimeout(() => setLivePhase(2), 400);
    const t2 = window.setTimeout(() => setLivePhase(3), 1100);

    try {
      const res = await a1Api.analyzeImageFile(file, {
        aiProvider: 'gemini',
        mode: inferenceMode,
      });
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      setActive(res);
      onSharedResultChange?.(res);
      setImageMode('annotated');
      setShowHazards(true);
      setShowCandidates(true);
      setZoom(1);
      await onRefreshMissionData();
      const [statusData, list] = await Promise.all([a1Api.getHealth(), a1Api.listResults(15)]);
      setHealth(statusData);
      setHistory(list);
      setLivePhase(5);
    } catch (err) {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      setError(err instanceof Error ? err.message : 'A1 terrain analysis failed.');
    } finally {
      setAnalyzing(false);
      setLivePhase(-1);
    }
  };

  const handleSaveAnalysis = async () => {
    if (!active) return;
    setSavingEvidence(true);
    setSaveFeedback(null);
    try {
      const res = await onAddEvidence({
        site_id: siteId,
        agent_code: 'A1',
        source: `A1 Terrain Intelligence (${active.image_info.filename})`,
        finding: `Analysis ${active.analysis_id} [${active.analysis_mode ?? active.detection_mode}]: ${active.summary.total_hazards} hazard(s) (${active.summary.crater_count} craters, ${active.summary.boulder_count} boulders, ${active.summary.rock_count ?? 0} rocks), ${active.initial_candidates.length} candidate site(s).`,
        confidence:
          active.yolo_inference_ran && active.summary.detection_confidence !== null
            ? `YOLO avg conf ${active.summary.detection_confidence.toFixed(2)}`
            : `${active.analysis_mode ?? 'GEMINI VISION'} (YOLO Missing)`,
        assumption: active.limitations[0] ?? '2D optical image analysis.',
      });
      setSaveFeedback(
        res.savedTo === 'sqlite'
          ? `Saved ${active.analysis_id} to SQLite Evidence Centre.`
          : 'Queued in IndexedDB offline cache.',
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to persist analysis snapshot.');
    } finally {
      setSavingEvidence(false);
    }
  };

  const handleProceedToA2 = () => {
    if (active) {
      onSharedResultChange?.(active);
    }
    onNavigateSection('a2');
  };

  const selectDetectionForInspect = (det: A1DetectionItem) => {
    const [x1, y1, x2, y2] = getBoxPx(det);
    setSelectedDetection(det);
    setSelectedCandidate(null);
    setReviewNote(det.human_review?.notes ?? '');
    setCorrectionDraft({
      label: det.human_review?.reviewer_label ?? det.class_name ?? det.label,
      x_min: String(det.human_review?.corrected_bbox?.x_min ?? x1),
      y_min: String(det.human_review?.corrected_bbox?.y_min ?? y1),
      x_max: String(det.human_review?.corrected_bbox?.x_max ?? x2),
      y_max: String(det.human_review?.corrected_bbox?.y_max ?? y2),
    });
  };

  const handleReviewAction = async (status: 'human_confirmed' | 'rejected' | 'disputed') => {
    if (!active || !selectedDetection) return;
    const detId = selectedDetection.detection_id ?? selectedDetection.id;
    setReviewingId(detId);
    setError(null);
    try {
      await a1Api.reviewDetection(detId, {
        analysis_id: active.analysis_id,
        review_status: status,
        reviewer_label: correctionDraft?.label,
        notes: reviewNote,
      });
      const updated = await a1Api.getResult(active.analysis_id);
      setActive(updated);
      onSharedResultChange?.(updated);
      const refreshedDet = updated.detections.find((d) => (d.detection_id ?? d.id) === detId) ?? null;
      if (refreshedDet) selectDetectionForInspect(refreshedDet);
      setSaveFeedback(`Recorded review '${status}' for ${detId} (original prediction preserved).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save detection review.');
    } finally {
      setReviewingId(null);
    }
  };

  const handleCorrectBox = async () => {
    if (!active || !selectedDetection || !correctionDraft) return;
    const detId = selectedDetection.detection_id ?? selectedDetection.id;
    setReviewingId(detId);
    setError(null);
    try {
      await a1Api.correctDetection(detId, {
        analysis_id: active.analysis_id,
        bbox: {
          x_min: Number(correctionDraft.x_min),
          y_min: Number(correctionDraft.y_min),
          x_max: Number(correctionDraft.x_max),
          y_max: Number(correctionDraft.y_max),
        },
        reviewer_label: correctionDraft.label,
        notes: reviewNote || 'Corrected bounding box in A1 inspector.',
      });
      const updated = await a1Api.getResult(active.analysis_id);
      setActive(updated);
      onSharedResultChange?.(updated);
      const refreshedDet = updated.detections.find((d) => (d.detection_id ?? d.id) === detId) ?? null;
      if (refreshedDet) selectDetectionForInspect(refreshedDet);
      setSaveFeedback(`Saved corrected bounding box for ${detId} in SQLite.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save bounding-box correction.');
    } finally {
      setReviewingId(null);
    }
  };

  const handleAddMissedHazard = async () => {
    if (!active) return;
    setReviewingId('missed');
    setError(null);
    try {
      const added = await a1Api.markMissedHazard(active.analysis_id, {
        class_name: missedDraft.class_name,
        bbox: {
          x_min: Number(missedDraft.x_min),
          y_min: Number(missedDraft.y_min),
          x_max: Number(missedDraft.x_max),
          y_max: Number(missedDraft.y_max),
        },
        notes: missedDraft.notes,
      });
      const updated = await a1Api.getResult(active.analysis_id);
      setActive(updated);
      onSharedResultChange?.(updated);
      setShowMissedForm(false);
      selectDetectionForInspect(added);
      setSaveFeedback(`Added missed hazard ${added.detection_id ?? added.id} as human_review.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to record missed hazard.');
    } finally {
      setReviewingId(null);
    }
  };

  const filteredDetections = useMemo(() => {
    const dets = active?.detections ?? [];
    const q = searchQuery.trim().toLowerCase();
    return dets.filter((d) => {
      const cls = (d.class_name ?? d.label).toLowerCase();
      const src = (d.source ?? d.detection_source ?? '').toLowerCase();
      if (classFilter !== 'all' && cls !== classFilter) return false;
      if (sourceFilter !== 'all' && src !== sourceFilter) return false;
      if (!q) return true;
      return (
        (d.detection_id ?? d.id).toLowerCase().includes(q) ||
        d.label.toLowerCase().includes(q) ||
        cls.includes(q) ||
        (d.observation ?? '').toLowerCase().includes(q)
      );
    });
  }, [active?.detections, classFilter, searchQuery, sourceFilter]);

  const availableClasses = useMemo(() => {
    const s = new Set<string>();
    for (const d of active?.detections ?? []) {
      s.add((d.class_name ?? d.label).toLowerCase());
    }
    return Array.from(s).sort();
  }, [active?.detections]);

  const availableSources = useMemo(() => {
    const s = new Set<string>();
    for (const d of active?.detections ?? []) {
      if (d.source) s.add(d.source.toLowerCase());
    }
    return Array.from(s).sort();
  }, [active?.detections]);

  const toggleFullscreen = () => {
    if (!viewportRef.current) return;
    if (!document.fullscreenElement) {
      void viewportRef.current.requestFullscreen().then(() => setIsFullscreen(true)).catch(() => {});
    } else {
      void document.exitFullscreen().then(() => setIsFullscreen(false)).catch(() => {});
    }
  };

  useEffect(() => {
    const onFsChange = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', onFsChange);
    return () => document.removeEventListener('fullscreenchange', onFsChange);
  }, []);

  // Derive top-right backend service statuses strictly from health / active run
  const headerStatuses = useMemo(() => {
    const base = health?.service_statuses;
    const runSt = active?.service_statuses;
    return {
      gemini: runSt?.gemini_vision ?? base?.gemini_vision ?? 'Offline',
      yolo: runSt?.yolo_detector ?? base?.yolo_detector ?? 'Model Missing',
      combined: runSt?.combined_analysis ?? base?.combined_analysis ?? 'Partial',
    };
  }, [active, health]);

  // Real Analysis Status list (live while analyzing, else actual backend statuses)
  const pipelineSteps: A1PipelineStep[] = useMemo(() => {
    if (analyzing) {
      return [
        { key: 'image_upload', label: 'Image Upload', status: 'Completed' },
        { key: 'image_preprocessing', label: 'Image Preprocessing', status: livePhase >= 2 ? 'Completed' : 'Running' },
        { key: 'gemini_vision_analysis', label: 'Gemini Vision Analysis', status: livePhase >= 2 ? 'Running' : 'Pending' },
        { key: 'yolo_hazard_detection', label: 'YOLO Hazard Detection', status: livePhase >= 3 ? 'Running' : 'Pending' },
        { key: 'candidate_region_identification', label: 'Candidate Site Identification', status: 'Pending' },
        { key: 'combined_analysis', label: 'Combined Analysis', status: 'Pending' },
      ];
    }
    if (active?.pipeline_steps && active.pipeline_steps.length > 0) {
      return active.pipeline_steps;
    }
    return [
      { key: 'image_upload', label: 'Image Upload', status: 'Pending' },
      { key: 'image_preprocessing', label: 'Image Preprocessing', status: 'Pending' },
      { key: 'gemini_vision_analysis', label: 'Gemini Vision Analysis', status: 'Pending' },
      { key: 'yolo_hazard_detection', label: 'YOLO Hazard Detection', status: headerStatuses.yolo === 'Model Installed' ? 'Pending' : 'Unavailable' },
      { key: 'candidate_region_identification', label: 'Candidate Site Identification', status: 'Pending' },
      { key: 'combined_analysis', label: 'Combined Analysis', status: 'Pending' },
    ];
  }, [active, analyzing, headerStatuses.yolo, livePhase]);

  const gReport = active?.gemini_vision?.structured_report ?? active?.ai_explanation?.structured_report ?? null;

  return (
    <div className="space-y-4">
      <input
        ref={fileInputRef}
        type="file"
        accept=".jpg,.jpeg,.png,.tif,.tiff"
        onChange={handleUploadAndAnalyze}
        className="hidden"
      />

      {/* TOP HEADER BAR (Reference Design 1) */}
      <header className="rounded-xl border border-cyan-500/30 bg-[#060d1e]/90 p-4 shadow-[0_0_24px_rgba(34,211,238,0.08)] backdrop-blur-md">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-cyan-400/50 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 shadow-[0_0_14px_rgba(34,211,238,0.2)]">
              <Mountain className="h-5 w-5 text-cyan-300" />
            </div>
            <div>
              <h2 className="font-display text-lg font-bold tracking-wide text-white sm:text-xl">
                A1 — Terrain Intelligence Agent
              </h2>
              <p className="font-mono-tech text-[11px] text-cyan-200/80">
                Lunar Surface Analysis • Hazard Detection • Candidate Landing Zones
              </p>
            </div>
          </div>

          {/* Real Service Status Pills (from /api/a1/status & active analysis) */}
          <div className="flex flex-wrap items-center gap-2.5 font-mono-tech text-[11px]">
            <div className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#040916] px-3 py-1.5">
              <Sparkles className="h-3.5 w-3.5 text-cyan-300" />
              <span className="text-slate-300">Gemini Vision</span>
              <span className={`h-2 w-2 rounded-full ${headerPillDot(headerStatuses.gemini)}`} />
              <span className="font-semibold text-white">{headerStatuses.gemini}</span>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#040916] px-3 py-1.5">
              <Cpu className="h-3.5 w-3.5 text-violet-300" />
              <span className="text-slate-300">YOLO Detector</span>
              <span className={`h-2 w-2 rounded-full ${headerPillDot(headerStatuses.yolo)}`} />
              <span className="font-semibold text-white">{headerStatuses.yolo}</span>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#040916] px-3 py-1.5">
              <Layers className="h-3.5 w-3.5 text-emerald-300" />
              <span className="text-slate-300">Combined Analysis</span>
              <span className={`h-2 w-2 rounded-full ${headerPillDot(headerStatuses.combined)}`} />
              <span className="font-semibold text-white">{headerStatuses.combined}</span>
            </div>
          </div>
        </div>
      </header>

      {/* DASHBOARD TABS + UPLOAD / HISTORY ACTION BAR */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/90 pb-3">
        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              ['terrain', 'Terrain Analysis'],
              ['detections', `Detection Results (${active?.detections.length ?? 0})`],
              ['candidates', `Candidate Sites (${active?.initial_candidates.length ?? 0})`],
              ['report', 'Analysis Report'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`cursor-pointer rounded-t-lg border px-4 py-2 font-mono-tech text-xs font-medium transition ${
                activeTab === id
                  ? 'border-cyan-400/70 bg-gradient-to-b from-cyan-500/20 to-[#060d1e] text-white shadow-[0_0_14px_rgba(34,211,238,0.18)]'
                  : 'border-slate-800 bg-[#050b18] text-slate-400 hover:border-slate-700 hover:text-slate-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {history.length > 0 && (
            <div className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-[#040916] px-2.5 py-1.5">
              <History className="h-3.5 w-3.5 text-cyan-300" />
              <select
                value={active?.analysis_id ?? ''}
                onChange={(e) => e.target.value && void handleSelectRun(e.target.value)}
                aria-label="Select previous A1 analysis"
                className="bg-transparent font-mono-tech text-[11px] text-slate-200 focus:outline-none"
              >
                {history.map((item) => (
                  <option key={item.analysis_id} value={item.analysis_id} className="bg-[#060d1e]">
                    {item.analysis_id} — {item.image_info.filename}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex items-center rounded-lg border border-slate-800 bg-[#040916] p-0.5 font-mono-tech text-[10px]">
            <button
              type="button"
              onClick={() => setInferenceMode('standard')}
              className={`cursor-pointer rounded px-2.5 py-1 transition ${
                inferenceMode === 'standard'
                  ? 'bg-cyan-500/25 text-cyan-100'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Standard
            </button>
            <button
              type="button"
              onClick={() => setInferenceMode('high_recall')}
              className={`cursor-pointer rounded px-2.5 py-1 transition ${
                inferenceMode === 'high_recall'
                  ? 'bg-violet-500/30 text-violet-100'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              High Recall (Tiled)
            </button>
          </div>

          <button
            type="button"
            disabled={analyzing}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-cyan-400/60 bg-gradient-to-r from-cyan-500/20 to-violet-500/20 px-3.5 py-2 font-mono-tech text-xs font-semibold text-white transition hover:border-cyan-300 hover:shadow-[0_0_15px_rgba(34,211,238,0.25)] disabled:opacity-50"
          >
            {analyzing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5 text-cyan-300" />}
            <span>{analyzing ? 'Analysing Lunar Surface...' : 'Upload & Analyse Image'}</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-rose-500/50 bg-rose-500/10 p-3.5 text-xs text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <span>{error}</span>
        </div>
      )}

      {saveFeedback && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/45 bg-emerald-500/10 px-3.5 py-2.5 font-mono-tech text-xs text-emerald-200">
          <CheckCircle2 className="h-4 w-4 text-emerald-300" />
          <span>{saveFeedback}</span>
        </div>
      )}

      {!active && !loading && !analyzing ? (
        <div className="rounded-xl border border-cyan-500/30 bg-[#060d1e]/90 p-10 text-center">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl border border-cyan-400/40 bg-cyan-500/10">
            <Mountain className="h-7 w-7 text-cyan-300" />
          </div>
          <h3 className="font-display mt-4 text-lg font-bold text-white">
            No Lunar Terrain Analysis Loaded
          </h3>
          <p className="mx-auto mt-1.5 max-w-md text-xs text-slate-400">
            Upload a lunar surface image (JPG, JPEG, PNG, TIFF) to run Gemini Vision localization, YOLO checks (when installed), and candidate site clearance.
          </p>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="mt-5 inline-flex cursor-pointer items-center gap-2 rounded-lg border border-cyan-400/70 bg-cyan-500/20 px-5 py-2.5 font-mono-tech text-xs font-semibold text-white hover:bg-cyan-500/30"
          >
            <Upload className="h-4 w-4" />
            Upload Lunar Surface Image
          </button>
        </div>
      ) : active && (
        <>
          {/* =================================================================
              TAB 1: TERRAIN ANALYSIS (EXACT REFERENCE DESIGN 1 BENTO GRID)
          ================================================================== */}
          {activeTab === 'terrain' && (
            <div className="space-y-4">
              {/* TOP ROW: Analysed Image Panel (Left) + Gemini Explanation (Right) */}
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                {/* MAIN ANALYSED IMAGE PANEL */}
                <section
                  ref={viewportRef}
                  className="flex flex-col justify-between rounded-xl border border-cyan-500/35 bg-[#060d1e]/95 p-3.5 shadow-[0_0_24px_rgba(34,211,238,0.08)] xl:col-span-7"
                >
                  {/* Image Panel Top Toolbar */}
                  <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="inline-flex items-center gap-1.5 rounded-md border border-cyan-400/40 bg-cyan-500/10 px-2.5 py-1 font-mono-tech text-[11px] font-semibold text-cyan-200">
                        <Radar className="h-3.5 w-3.5" />
                        {imageMode === 'annotated'
                          ? `Analysed Image (${active.analysis_mode ?? 'GEMINI VISION'})`
                          : 'Original Uploaded Image'}
                      </span>
                      <span className="font-mono-tech text-[10px] text-slate-400">
                        {active.image_info.width}×{active.image_info.height} px
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 font-mono-tech text-[10px]">
                      <button
                        type="button"
                        onClick={() => setImageMode((m) => (m === 'annotated' ? 'original' : 'annotated'))}
                        className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2.5 py-1 transition ${
                          imageMode === 'annotated'
                            ? 'border-cyan-400/70 bg-cyan-500/20 text-cyan-100'
                            : 'border-slate-700 bg-[#040914] text-slate-300'
                        }`}
                      >
                        <Eye className="h-3 w-3" />
                        {imageMode === 'annotated' ? 'Annotated' : 'Original'}
                      </button>

                      {imageMode === 'annotated' && (
                        <>
                          <button
                            type="button"
                            onClick={() => setShowHazards((v) => !v)}
                            className={`cursor-pointer rounded border px-2 py-1 transition ${
                              showHazards
                                ? 'border-rose-400/60 bg-rose-500/15 text-rose-200'
                                : 'border-slate-700 bg-[#040914] text-slate-500'
                            }`}
                          >
                            Hazards ({active.detections.length})
                          </button>
                          <button
                            type="button"
                            onClick={() => setShowExclusionZones((v) => !v)}
                            className={`cursor-pointer rounded border px-2 py-1 transition ${
                              showExclusionZones
                                ? 'border-rose-500/60 bg-rose-600/20 text-rose-100'
                                : 'border-slate-700 bg-[#040914] text-slate-500'
                            }`}
                          >
                            Exclusions ({active.exclusion_zones?.filter((z) => z.is_major).length ?? 0})
                          </button>
                          <button
                            type="button"
                            onClick={() => setShowUncertain((v) => !v)}
                            className={`cursor-pointer rounded border px-2 py-1 transition ${
                              showUncertain
                                ? 'border-amber-400/60 bg-amber-500/15 text-amber-200'
                                : 'border-slate-700 bg-[#040914] text-slate-500'
                            }`}
                          >
                            Uncertain ({active.summary.uncertain_count ?? 0})
                          </button>
                          <button
                            type="button"
                            onClick={() => setShowCandidates((v) => !v)}
                            className={`cursor-pointer rounded border px-2 py-1 transition ${
                              showCandidates
                                ? 'border-emerald-400/60 bg-emerald-500/15 text-emerald-200'
                                : 'border-slate-700 bg-[#040914] text-slate-500'
                            }`}
                          >
                            Candidates ({active.initial_candidates.length})
                          </button>
                          <button
                            type="button"
                            disabled={!active.model_status?.segmentation_available}
                            onClick={() => setShowSegMasks((v) => !v)}
                            title={
                              active.model_status?.segmentation_available
                                ? 'Toggle real segmentation polygon masks'
                                : 'Segmentation model unavailable (no fake masks)'
                            }
                            className={`rounded border px-2 py-1 transition ${
                              !active.model_status?.segmentation_available
                                ? 'cursor-not-allowed border-slate-800 bg-[#040914] text-slate-600'
                                : showSegMasks
                                  ? 'cursor-pointer border-cyan-400/60 bg-cyan-500/20 text-cyan-100'
                                  : 'cursor-pointer border-slate-700 bg-[#040914] text-slate-400'
                            }`}
                          >
                            {active.model_status?.segmentation_available ? 'Seg Masks' : 'Seg N/A'}
                          </button>
                        </>
                      )}
                    </div>
                  </div>

                  {/* Interactive Viewport with SVG Exact Bounding Boxes */}
                  <div className="relative flex min-h-[380px] flex-1 items-center justify-center overflow-auto rounded-lg border border-slate-800 bg-[#02050d] p-2">
                    <div
                      className="relative inline-block transition-transform duration-150"
                      style={{
                        width: `${Math.round(zoom * 100)}%`,
                        maxWidth: zoom <= 1 ? '100%' : 'none',
                      }}
                    >
                      <img
                        src={active.image_data_urls?.original ?? active.image_urls.original}
                        alt={active.image_info.filename}
                        className="block h-auto w-full select-none rounded"
                      />

                      {imageMode === 'annotated' && (
                        <svg
                          viewBox={`0 0 ${active.image_info.width} ${active.image_info.height}`}
                          className="absolute inset-0 h-full w-full"
                          preserveAspectRatio="none"
                        >
                          {/* 1. Red Translucent Major Hazard Exclusion Buffers (Part 8B) */}
                          {showExclusionZones &&
                            (active.exclusion_zones ?? [])
                              .filter((ez) => ez.is_major)
                              .map((ez, ezi) => {
                                const eb = ez.exclusion_bbox;
                                return (
                                  <rect
                                    key={`ez-${ez.detection_id ?? ezi}`}
                                    x={eb.x_min}
                                    y={eb.y_min}
                                    width={Math.max(4, eb.x_max - eb.x_min)}
                                    height={Math.max(4, eb.y_max - eb.y_min)}
                                    fill="rgba(239, 68, 68, 0.14)"
                                    stroke="rgba(239, 68, 68, 0.48)"
                                    strokeWidth={Math.max(1.5, active.image_info.width * 0.0018)}
                                    strokeDasharray="6 4"
                                    rx={4}
                                  />
                                );
                              })}

                          {/* 2. Blocked / High-Concern Evaluated Patches (Yellow dashed warning — NEVER green!) */}
                          {showExclusionZones &&
                            (active.rejected_candidates ?? []).map((rc) => {
                              const [rx1, ry1, rx2, ry2] = rc.bbox_px;
                              return (
                                <g key={rc.candidate_id}>
                                  <rect
                                    x={rx1}
                                    y={ry1}
                                    width={Math.max(4, rx2 - rx1)}
                                    height={Math.max(4, ry2 - ry1)}
                                    fill="rgba(234, 179, 8, 0.08)"
                                    stroke="#eab308"
                                    strokeWidth={Math.max(2, active.image_info.width * 0.0025)}
                                    strokeDasharray="6 4"
                                    rx={4}
                                  />
                                </g>
                              );
                            })}

                          {/* 3. Passing Preliminary Candidate Regions (GREEN dashed rectangles ONLY!) */}
                          {showCandidates &&
                            active.initial_candidates.map((cand) => {
                              const [x1, y1, x2, y2] = cand.bbox_px;
                              const w = x2 - x1;
                              const h = y2 - y1;
                              const isSel = selectedCandidate?.name === cand.name;
                              return (
                                <g
                                  key={cand.name}
                                  className="cursor-pointer"
                                  onClick={() => {
                                    setSelectedCandidate(cand);
                                    setSelectedDetection(null);
                                  }}
                                >
                                  <rect
                                    x={x1}
                                    y={y1}
                                    width={w}
                                    height={h}
                                    fill="rgba(34, 197, 94, 0.16)"
                                    stroke={isSel ? '#ffffff' : '#22c55e'}
                                    strokeWidth={Math.max(2, active.image_info.width * 0.0035)}
                                    strokeDasharray="8 6"
                                    rx={4}
                                  />
                                  <rect
                                    x={x1}
                                    y={Math.max(0, y1 - 24)}
                                    width={Math.min(w + 55, 190)}
                                    height={22}
                                    fill="#16a34a"
                                    rx={3}
                                  />
                                  <text
                                    x={x1 + 6}
                                    y={Math.max(15, y1 - 8)}
                                    fill="#ffffff"
                                    fontSize="12"
                                    fontWeight="700"
                                    fontFamily="monospace"
                                  >
                                    {cand.name} (Candidate)
                                  </text>
                                </g>
                              );
                            })}

                          {/* 4. Real Segmentation Polygon Masks (ONLY when real segmentation model installed) */}
                          {showSegMasks &&
                            active.model_status?.segmentation_available &&
                            active.detections.map((det) => {
                              if (!det.segmentation_mask || det.segmentation_mask.length < 3) return null;
                              const pts = det.segmentation_mask.map((p) => `${p[0]},${p[1]}`).join(' ');
                              return (
                                <polygon
                                  key={`seg-${det.detection_id ?? det.id}`}
                                  points={pts}
                                  fill="rgba(34, 211, 238, 0.22)"
                                  stroke="#22d3ee"
                                  strokeWidth={Math.max(1.5, active.image_info.width * 0.002)}
                                />
                              );
                            })}

                          {/* 5. Authoritative Hazard Bounding Boxes in Original Image Coordinates */}
                          {showHazards &&
                            active.detections
                              .filter((det) => showUncertain || !det.uncertain)
                              .map((det, idx) => {
                              const [x1, y1, x2, y2] = getBoxPx(det);
                              const w = Math.max(4, x2 - x1);
                              const h = Math.max(4, y2 - y1);
                              const color = categoryColorHex(det.class_name ?? det.label);
                              const detKey = det.detection_id ?? det.id;
                              const isSel = (selectedDetection?.detection_id ?? selectedDetection?.id) === detKey;
                              const labelText =
                                det.confidence !== null && det.confidence !== undefined
                                  ? `${detKey} ${det.label} ${det.confidence.toFixed(2)}`
                                  : `${detKey} ${det.label}`;
                              const compactFont = Math.max(10, Math.round(active.image_info.width * 0.010));
                              const pillH = compactFont + 6;
                              const pillW = Math.max(60, Math.round(labelText.length * compactFont * 0.60 + 8));
                              // Stagger label placement smoothly above vs inside bottom edge to curb adjacent overlap
                              const preferBottom = idx % 3 === 2 || y1 < pillH + 4;
                              const labelY = preferBottom
                                ? Math.min(active.image_info.height - pillH - 1, y2 + 2)
                                : y1 - pillH;
                              return (
                                <g
                                  key={detKey}
                                  className="cursor-pointer"
                                  onClick={() => selectDetectionForInspect(det)}
                                >
                                  <rect
                                    x={x1}
                                    y={y1}
                                    width={w}
                                    height={h}
                                    fill={isSel ? 'rgba(255,255,255,0.14)' : 'transparent'}
                                    stroke={isSel ? '#ffffff' : color}
                                    strokeDasharray={det.uncertain && !isSel ? '6 4' : undefined}
                                    strokeWidth={isSel ? Math.max(3, active.image_info.width * 0.0045) : Math.max(2, active.image_info.width * 0.0028)}
                                    rx={3}
                                  />
                                  <rect
                                    x={Math.min(Math.max(0, x1), Math.max(0, active.image_info.width - pillW))}
                                    y={labelY}
                                    width={pillW}
                                    height={pillH}
                                    fill={color}
                                    fillOpacity={0.92}
                                    rx={3}
                                  />
                                  <text
                                    x={Math.min(Math.max(0, x1), Math.max(0, active.image_info.width - pillW)) + 5}
                                    y={labelY + compactFont + 1}
                                    fill={color === '#eab308' ? '#090d16' : '#ffffff'}
                                    fontSize={compactFont}
                                    fontWeight="700"
                                    fontFamily="monospace"
                                  >
                                    {labelText}
                                  </text>
                                </g>
                              );
                            })}
                        </svg>
                      )}
                    </div>
                  </div>

                  {/* Interactive Clicked Box / Candidate Inspector + Human Review Controls */}
                  {(selectedDetection || selectedCandidate) && (
                    <div className="mt-2.5 space-y-2.5 rounded-lg border border-cyan-400/50 bg-[#040a18] p-3 text-xs">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        {selectedDetection ? (
                          <div className="space-y-1.5">
                            <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[11px]">
                              <span
                                className="rounded px-2 py-0.5 font-bold uppercase text-white"
                                style={{ backgroundColor: categoryColorHex(selectedDetection.class_name ?? selectedDetection.label) }}
                              >
                                {selectedDetection.label}
                              </span>
                              <span className="text-cyan-200">ID: {selectedDetection.detection_id ?? selectedDetection.id}</span>
                              <span className="text-slate-300">
                                Orig BBox: [{getBoxPx(selectedDetection).join(', ')}] px
                              </span>
                              <span className="text-slate-400">
                                Norm: {formatNormalizedBbox(selectedDetection.normalized_bbox)}
                              </span>
                              <span className="text-violet-300">
                                Source: {selectedDetection.source ?? selectedDetection.detection_source ?? 'Backend'}
                              </span>
                              {selectedDetection.model_version && (
                                <span className="text-slate-400">Model: {selectedDetection.model_version}</span>
                              )}
                              {selectedDetection.tile_id && (
                                <span className="text-cyan-300/80">
                                  Tile: {selectedDetection.tile_id} ({selectedDetection.scale ?? 1.0}x)
                                </span>
                              )}
                              <span className="text-amber-200">
                                Conf:{' '}
                                {selectedDetection.confidence !== null && selectedDetection.confidence !== undefined
                                  ? selectedDetection.confidence.toFixed(2)
                                  : 'N/A'}
                              </span>
                              <span className="rounded border border-cyan-500/40 bg-cyan-500/10 px-1.5 py-0.5 text-[10px] text-cyan-200">
                                Status: {selectedDetection.verification_status ?? 'unverified'}
                              </span>
                            </div>
                            {selectedDetection.observation && (
                              <p className="text-slate-200">{selectedDetection.observation}</p>
                            )}
                          </div>
                        ) : (
                          selectedCandidate && (
                            <div className="space-y-1">
                              <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[11px]">
                                <span className="rounded bg-emerald-600 px-2 py-0.5 font-bold text-white">
                                  {selectedCandidate.name}
                                </span>
                                <span className="text-cyan-200">
                                  Coords: [{selectedCandidate.bbox_px.join(', ')}] px
                                </span>
                                <span className="text-slate-300">
                                  Nearby Hazards: {selectedCandidate.nearby_hazard_count}
                                </span>
                                <span className="text-emerald-300">
                                  Suitability: {selectedCandidate.suitability_level ?? selectedCandidate.suitability_classification}
                                </span>
                              </div>
                              <p className="text-slate-200">
                                {selectedCandidate.selection_reasons?.join(' ') || selectedCandidate.note}
                              </p>
                            </div>
                          )
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedDetection(null);
                            setSelectedCandidate(null);
                          }}
                          className="cursor-pointer font-mono-tech text-[10px] text-slate-400 hover:text-white"
                        >
                          CLEAR
                        </button>
                      </div>

                      {selectedDetection && correctionDraft && (
                        <div className="flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-2 font-mono-tech text-[10px]">
                          <input
                            type="text"
                            value={reviewNote}
                            onChange={(e) => setReviewNote(e.target.value)}
                            placeholder="Operator review note..."
                            className="min-w-[160px] flex-1 rounded border border-slate-700 bg-[#060d1e] px-2 py-1 text-slate-200"
                          />
                          <button
                            type="button"
                            disabled={reviewingId !== null}
                            onClick={() => void handleReviewAction('human_confirmed')}
                            className="inline-flex cursor-pointer items-center gap-1 rounded border border-emerald-500/50 bg-emerald-500/15 px-2 py-1 text-emerald-200 hover:bg-emerald-500/25"
                          >
                            <Check className="h-3 w-3" /> Confirm
                          </button>
                          <button
                            type="button"
                            disabled={reviewingId !== null}
                            onClick={() => void handleReviewAction('rejected')}
                            className="inline-flex cursor-pointer items-center gap-1 rounded border border-rose-500/50 bg-rose-500/15 px-2 py-1 text-rose-200 hover:bg-rose-500/25"
                          >
                            <X className="h-3 w-3" /> Reject
                          </button>
                          <input
                            type="text"
                            value={correctionDraft.label}
                            onChange={(e) => setCorrectionDraft({ ...correctionDraft, label: e.target.value })}
                            title="Corrected class label"
                            className="w-28 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200"
                          />
                          <input
                            type="number"
                            value={correctionDraft.x_min}
                            onChange={(e) => setCorrectionDraft({ ...correctionDraft, x_min: e.target.value })}
                            title="x_min"
                            className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200"
                          />
                          <input
                            type="number"
                            value={correctionDraft.y_min}
                            onChange={(e) => setCorrectionDraft({ ...correctionDraft, y_min: e.target.value })}
                            title="y_min"
                            className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200"
                          />
                          <input
                            type="number"
                            value={correctionDraft.x_max}
                            onChange={(e) => setCorrectionDraft({ ...correctionDraft, x_max: e.target.value })}
                            title="x_max"
                            className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200"
                          />
                          <input
                            type="number"
                            value={correctionDraft.y_max}
                            onChange={(e) => setCorrectionDraft({ ...correctionDraft, y_max: e.target.value })}
                            title="y_max"
                            className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200"
                          />
                          <button
                            type="button"
                            disabled={reviewingId !== null}
                            onClick={() => void handleCorrectBox()}
                            className="cursor-pointer rounded border border-cyan-500/50 bg-cyan-500/15 px-2 py-1 text-cyan-200 hover:bg-cyan-500/25"
                          >
                            Save BBox Fix
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Image Panel Bottom Bar (Detection/Explanation Pills + Mark Missed Hazard + Zoom Controls) */}
                  <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[10px]">
                      <span className="rounded border border-cyan-500/40 bg-[#040914] px-2.5 py-1 text-cyan-200">
                        Detection:{' '}
                        {active.yolo_inference_ran
                          ? `YOLO (${active.yolo_model.model_name})`
                          : active.detections.length > 0
                            ? 'Gemini Localization (YOLO Missing)'
                            : 'No Detections'}
                      </span>
                      <span className="rounded border border-violet-500/40 bg-[#040914] px-2.5 py-1 text-violet-200">
                        Mode: {active.inference?.mode ?? 'standard'} · Tiles: {active.inference?.tiles_processed ?? 1}
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowMissedForm((v) => !v)}
                        className="inline-flex cursor-pointer items-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-emerald-200 hover:bg-emerald-500/20"
                      >
                        <PlusCircle className="h-3 w-3" /> Mark Missed Hazard
                      </button>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))))}
                        title="Zoom in"
                        className="cursor-pointer rounded border border-slate-700 bg-[#040914] p-1.5 text-slate-200 hover:border-cyan-400"
                      >
                        <ZoomIn className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                        title="Zoom out"
                        className="cursor-pointer rounded border border-slate-700 bg-[#040914] p-1.5 text-slate-200 hover:border-cyan-400"
                      >
                        <ZoomOut className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setZoom(1)}
                        title="Fit to screen"
                        className="cursor-pointer rounded border border-slate-700 bg-[#040914] px-2 py-1 font-mono-tech text-[10px] text-slate-200 hover:border-cyan-400"
                      >
                        FIT
                      </button>
                      <button
                        type="button"
                        onClick={toggleFullscreen}
                        title="Fullscreen"
                        className="cursor-pointer rounded border border-slate-700 bg-[#040914] p-1.5 text-slate-200 hover:border-cyan-400"
                      >
                        {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Expand className="h-3.5 w-3.5" />}
                      </button>
                    </div>
                  </div>

                  {/* Overlay Legend (Part 8B) */}
                  <div className="mt-2 flex flex-wrap items-center gap-3 rounded-lg border border-slate-800/80 bg-[#040914] px-3 py-1.5 font-mono-tech text-[10px] text-slate-300">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 border-2 border-[#ef4444]" /> Major Crater
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 bg-[#ef4444]/25 border border-dashed border-[#ef4444]/70" /> Exclusion Zone
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 border-2 border-[#f97316]" /> Boulder
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 border-2 border-dashed border-[#eab308]" /> High Concern / Uncertain / Rock
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 border-2 border-[#a855f7]" /> Unknown Feature
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 border-2 border-dashed border-[#22c55e] bg-[#22c55e]/20" /> Preliminary Candidate
                    </span>
                  </div>

                  {showMissedForm && (
                    <div className="mt-2.5 flex flex-wrap items-center gap-2 rounded-lg border border-emerald-500/40 bg-[#040a18] p-2.5 font-mono-tech text-[10px]">
                      <span className="text-emerald-300">Add Missed Hazard:</span>
                      <select
                        value={missedDraft.class_name}
                        onChange={(e) => setMissedDraft({ ...missedDraft, class_name: e.target.value })}
                        className="rounded border border-slate-700 bg-[#060d1e] px-2 py-1 text-slate-200"
                      >
                        <option value="crater">crater</option>
                        <option value="boulder">boulder</option>
                        <option value="rock">rock</option>
                        <option value="unknown_terrain_feature">unknown_terrain_feature</option>
                      </select>
                      <input type="number" value={missedDraft.x_min} onChange={(e) => setMissedDraft({ ...missedDraft, x_min: e.target.value })} placeholder="x_min" className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200" />
                      <input type="number" value={missedDraft.y_min} onChange={(e) => setMissedDraft({ ...missedDraft, y_min: e.target.value })} placeholder="y_min" className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200" />
                      <input type="number" value={missedDraft.x_max} onChange={(e) => setMissedDraft({ ...missedDraft, x_max: e.target.value })} placeholder="x_max" className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200" />
                      <input type="number" value={missedDraft.y_max} onChange={(e) => setMissedDraft({ ...missedDraft, y_max: e.target.value })} placeholder="y_max" className="w-14 rounded border border-slate-700 bg-[#060d1e] px-1.5 py-1 text-slate-200" />
                      <input type="text" value={missedDraft.notes} onChange={(e) => setMissedDraft({ ...missedDraft, notes: e.target.value })} placeholder="Notes..." className="min-w-[120px] flex-1 rounded border border-slate-700 bg-[#060d1e] px-2 py-1 text-slate-200" />
                      <button
                        type="button"
                        disabled={reviewingId !== null}
                        onClick={() => void handleAddMissedHazard()}
                        className="cursor-pointer rounded border border-emerald-400/60 bg-emerald-500/20 px-2.5 py-1 text-emerald-100 hover:bg-emerald-500/30"
                      >
                        Save Hazard
                      </button>
                    </div>
                  )}
                </section>

                {/* GEMINI VISION — TERRAIN EXPLANATION PANEL */}
                <section className="flex flex-col rounded-xl border border-cyan-500/35 bg-[#060d1e]/95 p-4 shadow-[0_0_24px_rgba(34,211,238,0.08)] xl:col-span-5">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                    <div className="flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-cyan-300" />
                      <h3 className="font-display text-base font-bold text-white">
                        Gemini Vision <span className="font-normal text-slate-300">– Terrain Explanation</span>
                      </h3>
                    </div>
                    <span className="font-mono-tech rounded border border-slate-700 bg-[#040914] px-2.5 py-0.5 text-[10px] text-cyan-200">
                      {active.ai_explanation?.available
                        ? `Powered by ${active.ai_explanation.model}`
                        : `Status: ${active.ai_explanation?.status ?? 'Unavailable'}`}
                    </span>
                  </div>

                  {active.ai_explanation?.available && gReport ? (
                    <div className="max-h-[455px] space-y-3.5 overflow-y-auto pr-1 text-xs">
                      {/* 1. Overall Terrain Summary */}
                      <div className="space-y-1">
                        <div className="flex items-center gap-1.5 font-mono-tech text-[11px] font-bold text-cyan-300">
                          <FileText className="h-3.5 w-3.5" />
                          <span>Overall Terrain Summary</span>
                        </div>
                        <p className="leading-relaxed text-slate-200">{gReport.terrain_summary}</p>
                      </div>

                      {/* 2. Detected & Observed Features */}
                      <div className="space-y-1 border-t border-slate-800/80 pt-3">
                        <div className="flex items-center gap-1.5 font-mono-tech text-[11px] font-bold text-cyan-300">
                          <Layers className="h-3.5 w-3.5" />
                          <span>Detected &amp; Observed Features</span>
                        </div>
                        <ul className="space-y-1 text-slate-300">
                          {gReport.visible_features.length > 0 ? (
                            gReport.visible_features.map((feat, i) => (
                              <li key={i} className="flex items-start gap-2">
                                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-cyan-400" />
                                <span>{feat}</span>
                              </li>
                            ))
                          ) : (
                            <li className="text-slate-400">No terrain features listed.</li>
                          )}
                        </ul>
                      </div>

                      {/* 3. Landing Suitability Insights */}
                      <div className="space-y-1 border-t border-slate-800/80 pt-3">
                        <div className="flex items-center gap-1.5 font-mono-tech text-[11px] font-bold text-emerald-300">
                          <Compass className="h-3.5 w-3.5" />
                          <span>Landing Suitability Insights</span>
                        </div>
                        <ul className="space-y-1 text-slate-300">
                          {(gReport.landing_suitability_insights?.length
                            ? gReport.landing_suitability_insights
                            : gReport.candidate_regions
                          ).length > 0 ? (
                            (gReport.landing_suitability_insights?.length
                              ? gReport.landing_suitability_insights
                              : gReport.candidate_regions
                            ).map((ins, i) => (
                              <li key={i} className="flex items-start gap-2">
                                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-emerald-400" />
                                <span>{ins}</span>
                              </li>
                            ))
                          ) : (
                            <li className="text-slate-400">
                              No suitability insights identified for this image.
                            </li>
                          )}
                        </ul>
                      </div>

                      {/* 4. Key Risks */}
                      <div className="space-y-1 border-t border-slate-800/80 pt-3">
                        <div className="flex items-center gap-1.5 font-mono-tech text-[11px] font-bold text-amber-300">
                          <ShieldAlert className="h-3.5 w-3.5" />
                          <span>Key Risks</span>
                        </div>
                        <ul className="space-y-1 text-slate-300">
                          {(gReport.key_risks?.length ? gReport.key_risks : active.summary.landing_concerns).map(
                            (risk, i) => (
                              <li key={i} className="flex items-start gap-2">
                                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-400" />
                                <span>{risk}</span>
                              </li>
                            ),
                          )}
                        </ul>
                      </div>

                      {/* 5. Limitations */}
                      <div className="space-y-1 border-t border-slate-800/80 pt-3">
                        <div className="flex items-center gap-1.5 font-mono-tech text-[11px] font-bold text-slate-300">
                          <Info className="h-3.5 w-3.5 text-violet-300" />
                          <span>Limitations</span>
                        </div>
                        <ul className="space-y-1 text-slate-400">
                          {active.limitations.map((lim, i) => (
                            <li key={i} className="flex items-start gap-2">
                              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-violet-400" />
                              <span>{lim}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3 rounded-lg border border-amber-400/45 bg-amber-500/10 p-4 text-xs text-amber-100">
                      <div className="font-mono-tech font-bold">
                        GEMINI EXPLANATION UNAVAILABLE ({active.ai_explanation?.error_code ?? active.ai_explanation?.status})
                      </div>
                      <p>{active.ai_explanation?.message || 'Gemini Vision did not return an explanation.'}</p>
                      {active.yolo_inference_ran && (
                        <p className="text-cyan-200">
                          Supervised YOLO detections ({active.detections.length}) remain preserved on the left panel.
                        </p>
                      )}
                    </div>
                  )}
                </section>
              </div>

              {/* BOTTOM ROW: Analysis Summary | Candidate Landing Sites | Analysis Status + Buttons */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                {/* 1. ANALYSIS SUMMARY (A1) + DETECTION QUALITY STATUS */}
                <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4 lg:col-span-4">
                  <div className="mb-3 flex items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                    <div className="flex items-center gap-2">
                      <Layers className="h-4 w-4 text-cyan-300" />
                      <h3 className="font-display text-sm font-bold text-white">Analysis Summary &amp; Quality (A1)</h3>
                    </div>
                    <a
                      href={a1Api.getReviewedExportUrl()}
                      download="lunar_echo_human_reviewed.json"
                      className="font-mono-tech text-[10px] text-cyan-300 hover:underline"
                    >
                      Export Reviews
                    </a>
                  </div>

                  <dl className="space-y-1.5 text-xs">
                    <div className="flex items-center justify-between">
                      <dt className="text-slate-400">Total Major Hazards</dt>
                      <dd className="font-mono-tech font-bold text-rose-300">
                        {active.summary.total_major_hazards ?? active.summary.crater_count}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-slate-400">Small Hazards</dt>
                      <dd className="font-mono-tech font-bold text-cyan-200">
                        {active.summary.small_hazards ?? 0}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="flex items-center gap-2 text-slate-400">
                        <span className="h-2 w-2 rounded-full bg-[#ef4444]" /> Craters (Total)
                      </dt>
                      <dd className="font-mono-tech font-bold text-white">{active.summary.crater_count}</dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="flex items-center gap-2 text-slate-400">
                        <span className="h-2 w-2 rounded-full bg-[#f97316]" /> Boulders
                      </dt>
                      <dd className="font-mono-tech font-bold text-white">{active.summary.boulder_count}</dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="flex items-center gap-2 text-slate-400">
                        <span className="h-2 w-2 rounded-full bg-[#eab308]" /> Rocks
                      </dt>
                      <dd className="font-mono-tech font-bold text-white">
                        {active.summary.rock_count ?? 0}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="flex items-center gap-2 text-slate-400">
                        <span className="h-2 w-2 rounded-full bg-[#a855f7]" /> Uncertain / Unknown
                      </dt>
                      <dd className="font-mono-tech font-bold text-amber-300">
                        {active.summary.uncertain_features ?? active.summary.uncertain_count ?? 0}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between border-t border-slate-800/80 pt-1.5">
                      <dt className="text-slate-400">Preliminary / Rejected Regions</dt>
                      <dd className="font-mono-tech text-slate-200">
                        <span className="text-emerald-300 font-bold">
                          {active.summary.preliminary_candidate_regions ?? active.initial_candidates.length}
                        </span>{' '}
                        /{' '}
                        <span className="text-amber-300 font-bold">
                          {active.summary.rejected_candidate_regions ?? active.rejected_candidates?.length ?? 0}
                        </span>
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-slate-400">Tiles Processed / Dupes Removed</dt>
                      <dd className="font-mono-tech text-slate-200">
                        {active.inference?.tiles_processed ?? 1} / {active.summary.duplicate_count_removed ?? 0}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-slate-400">YOLO / Gemini Observations</dt>
                      <dd className="font-mono-tech text-slate-200">
                        {active.yolo_inference_ran ? `${active.summary.yolo_total_hazards ?? active.summary.total_hazards} YOLO` : '0 YOLO'} ·{' '}
                        {active.summary.gemini_hazard_count ?? 0} Gemini
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-slate-400">YOLO Lunar Training</dt>
                      <dd className={`font-mono-tech ${active.model_status?.lunar_trained ? 'text-emerald-300' : 'text-rose-300'}`}>
                        {active.model_status?.lunar_trained
                          ? `Trained (${active.yolo_model.model_name ?? 'Lunar YOLO'})`
                          : 'Not Installed / Pending Dataset'}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-slate-400">Avg. Confidence</dt>
                      <dd className="font-mono-tech font-bold text-violet-300">
                        {active.yolo_inference_ran && active.summary.detection_confidence !== null
                          ? active.summary.detection_confidence.toFixed(2)
                          : 'N/A (No YOLO)'}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-slate-400">Processing Time</dt>
                      <dd className="font-mono-tech font-bold text-cyan-200">
                        {(active.summary.processing_time_ms / 1000).toFixed(1)} s
                      </dd>
                    </div>
                  </dl>
                </section>

                {/* 2. CANDIDATE LANDING SITES (PRELIMINARY) */}
                <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4 lg:col-span-4">
                  <div className="mb-3 flex items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                    <div className="flex items-center gap-2">
                      <MapPin className="h-4 w-4 text-emerald-400" />
                      <h3 className="font-display text-sm font-bold text-white">
                        Candidate Landing Sites <span className="text-xs font-normal text-slate-400">(Preliminary)</span>
                      </h3>
                    </div>
                  </div>

                  {active.initial_candidates.length === 0 ? (
                    <div className="space-y-2 rounded-lg border border-amber-400/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                      <div className="font-mono-tech font-bold">NO PRELIMINARY CANDIDATE REGION IDENTIFIED</div>
                      <p>
                        All evaluated terrain regions overlapped major hazard boxes, exclusion buffers, or deep shadow occlusion.
                      </p>
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {active.initial_candidates.map((cand, idx) => {
                        const suit = cand.suitability_level ?? 'Moderate';
                        return (
                          <button
                            key={cand.name}
                            type="button"
                            onClick={() => {
                              setSelectedCandidate(cand);
                              setSelectedDetection(null);
                            }}
                            className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-800 bg-[#040914] px-3 py-2 text-left transition hover:border-emerald-400/50"
                          >
                            <div className="flex items-center gap-2.5">
                              <span
                                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono-tech text-xs font-bold ${
                                  idx === 0
                                    ? 'border border-emerald-400/60 bg-emerald-500/20 text-emerald-300'
                                    : 'border border-amber-400/50 bg-amber-500/15 text-amber-200'
                                }`}
                              >
                                {idx + 1}
                              </span>
                              <div>
                                <div className="flex items-center gap-2">
                                  <span className="text-xs font-semibold text-white">{cand.name}</span>
                                  {idx === 0 && (
                                    <span className="rounded border border-emerald-400/40 bg-emerald-500/15 px-1.5 py-0.5 font-mono-tech text-[9px] text-emerald-200">
                                      Best Candidate
                                    </span>
                                  )}
                                </div>
                                <span className="font-mono-tech text-[10px] text-slate-400">
                                  [{cand.bbox_px[0]}, {cand.bbox_px[1]}] px · Clear {cand.nearest_hazard_px} px
                                </span>
                              </div>
                            </div>

                            <div className="text-right font-mono-tech text-[10px]">
                              <div className="text-slate-300">
                                Hazards Nearby:{' '}
                                <strong className="text-cyan-300">{cand.nearby_hazard_count}</strong>
                              </div>
                              <div>
                                Suitability:{' '}
                                <strong
                                  className={
                                    suit === 'High'
                                      ? 'text-emerald-300'
                                      : suit === 'Moderate'
                                        ? 'text-amber-300'
                                        : 'text-rose-300'
                                  }
                                >
                                  {suit}
                                </strong>
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </section>

                {/* 3. ANALYSIS STATUS + BOTTOM ACTION BUTTONS */}
                <section className="flex flex-col justify-between rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4 lg:col-span-4">
                  <div>
                    <div className="mb-3 flex items-center gap-2 border-b border-slate-800 pb-2.5">
                      <CheckCircle2 className="h-4 w-4 text-cyan-300" />
                      <h3 className="font-display text-sm font-bold text-white">Analysis Status</h3>
                    </div>

                    <div className="space-y-1.5 text-xs">
                      {pipelineSteps.map((st) => (
                        <div key={st.key} className="flex items-center justify-between gap-2">
                          <span className="flex items-center gap-2 text-slate-300">
                            <CheckCircle2
                              className={`h-3.5 w-3.5 ${
                                st.status === 'Completed' || st.status === 'Ready'
                                  ? 'text-emerald-400'
                                  : st.status === 'Failed'
                                    ? 'text-rose-400'
                                    : 'text-amber-300'
                              }`}
                            />
                            {st.label}
                          </span>
                          <span className={`rounded border px-2 py-0.5 font-mono-tech text-[10px] ${stepBadgeTone(st.status)}`}>
                            {st.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Bottom 3 Action Buttons matching Reference Image 1 */}
                  <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-800 pt-3">
                    <a
                      href={a1Api.getReportDownloadUrl(active.analysis_id, 'markdown')}
                      download
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-2.5 py-2 font-mono-tech text-[11px] font-medium text-slate-200 transition hover:border-cyan-400"
                    >
                      <Download className="h-3.5 w-3.5 text-cyan-300" />
                      <span className="truncate">Download Report</span>
                    </a>

                    <button
                      type="button"
                      disabled={savingEvidence}
                      onClick={() => void handleSaveAnalysis()}
                      className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-2.5 py-2 font-mono-tech text-[11px] font-medium text-slate-200 transition hover:border-cyan-400 disabled:opacity-50"
                    >
                      {savingEvidence ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5 text-cyan-300" />}
                      <span className="truncate">Save Analysis</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleProceedToA2}
                      className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-violet-400/70 bg-gradient-to-r from-violet-600/80 to-indigo-600/80 px-2.5 py-2 font-mono-tech text-[11px] font-bold text-white shadow-[0_0_16px_rgba(139,92,246,0.3)] transition hover:from-violet-500 hover:to-indigo-500"
                    >
                      <span className="truncate">Proceed to A2</span>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0" />
                    </button>
                  </div>
                </section>
              </div>
            </div>
          )}

          {/* =================================================================
              TAB 2: DETECTION RESULTS (Searchable, Filterable, Click-to-Highlight)
          ================================================================== */}
          {activeTab === 'detections' && (
            <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div>
                  <h3 className="font-display text-base font-bold text-white">
                    Detected Surface Hazards ({filteredDetections.length} / {active.detections.length})
                  </h3>
                  <p className="font-mono-tech text-[11px] text-slate-400">
                    YOLO Detector: {active.yolo_model.status} · Mode: {active.inference?.mode ?? 'standard'} · Tiles: {active.inference?.tiles_processed ?? 1}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[11px]">
                  <div className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-[#040914] px-2.5 py-1.5">
                    <Search className="h-3.5 w-3.5 text-cyan-300" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Search ID, class, notes..."
                      className="w-40 bg-transparent text-slate-200 placeholder-slate-500 focus:outline-none"
                    />
                  </div>
                  <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-[#040914] px-2 py-1.5">
                    <Filter className="h-3 w-3 text-violet-300" />
                    <select
                      value={classFilter}
                      onChange={(e) => setClassFilter(e.target.value)}
                      className="bg-transparent text-slate-200 focus:outline-none"
                    >
                      <option value="all" className="bg-[#060d1e]">All Classes</option>
                      {availableClasses.map((c) => (
                        <option key={c} value={c} className="bg-[#060d1e]">{c}</option>
                      ))}
                    </select>
                  </div>
                  <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-[#040914] px-2 py-1.5">
                    <select
                      value={sourceFilter}
                      onChange={(e) => setSourceFilter(e.target.value)}
                      className="bg-transparent text-slate-200 focus:outline-none"
                    >
                      <option value="all" className="bg-[#060d1e]">All Sources</option>
                      {availableSources.map((s) => (
                        <option key={s} value={s} className="bg-[#060d1e]">{s}</option>
                      ))}
                    </select>
                  </div>
                  <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 text-cyan-200">
                    Run ID: {active.analysis_id}
                  </span>
                </div>
              </div>

              {filteredDetections.length === 0 ? (
                <div className="rounded-lg border border-amber-400/40 bg-amber-500/10 p-4 text-xs text-amber-100">
                  No matching hazard detections ({active.yolo_model.status}).
                </div>
              ) : (
                <div className="max-h-[520px] overflow-auto rounded-lg border border-slate-800 bg-[#03060d]">
                  <table className="w-full text-left font-mono-tech text-[11px]">
                    <thead className="sticky top-0 border-b border-slate-800 bg-[#060d1e] text-slate-400">
                      <tr>
                        <th className="px-3 py-2.5">DET ID</th>
                        <th className="px-3 py-2.5">HAZARD CLASS</th>
                        <th className="px-3 py-2.5">IMAGE POSITION [x1,y1,x2,y2]</th>
                        <th className="px-3 py-2.5">SOURCE</th>
                        <th className="px-3 py-2.5">CONFIDENCE</th>
                        <th className="px-3 py-2.5">VERIFICATION</th>
                        <th className="px-3 py-2.5">OBSERVATION</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70 text-slate-200">
                      {filteredDetections.map((d) => {
                        const detId = d.detection_id ?? d.id;
                        const box = getBoxPx(d);
                        return (
                          <tr
                            key={detId}
                            onClick={() => {
                              selectDetectionForInspect(d);
                              setActiveTab('terrain');
                            }}
                            className="cursor-pointer transition hover:bg-cyan-500/10"
                          >
                            <td className="px-3 py-2.5 text-cyan-300">{detId}</td>
                            <td className="px-3 py-2.5">
                              <span
                                className="inline-block rounded px-2 py-0.5 text-[10px] font-bold text-white"
                                style={{ backgroundColor: categoryColorHex(d.class_name ?? d.label) }}
                              >
                                {d.label}
                              </span>
                            </td>
                            <td className="px-3 py-2.5">[{box.join(', ')}]</td>
                            <td className="px-3 py-2.5 text-violet-200">
                              {d.source ?? d.detection_source ?? 'Backend'}
                            </td>
                            <td className="px-3 py-2.5">
                              {d.confidence !== null && d.confidence !== undefined
                                ? d.confidence.toFixed(2)
                                : 'N/A'}
                            </td>
                            <td className="px-3 py-2.5 text-cyan-200">
                              {d.verification_status ?? 'unverified'}
                            </td>
                            <td className="max-w-xs truncate px-3 py-2.5 font-sans text-slate-300">
                              {d.observation || d.approximate_image_region || '—'}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          {/* =================================================================
              TAB 3: CANDIDATE SITES
          ================================================================== */}
          {activeTab === 'candidates' && (
            <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-5 space-y-4">
              <div className="border-b border-slate-800 pb-3">
                <h3 className="font-display text-base font-bold text-white">
                  Candidate Landing Regions (Preliminary)
                </h3>
                <p className="font-mono-tech text-[11px] text-slate-400">
                  Pixel-coordinate hazard-clearance regions derived strictly from actual detections. Not DEM-verified landing sites.
                </p>
              </div>

              {active.initial_candidates.length === 0 ? (
                <div className="rounded-lg border border-amber-400/45 bg-amber-500/10 p-5 text-sm text-amber-100">
                  <div className="font-mono-tech font-bold text-amber-200">
                    NO PRELIMINARY CANDIDATE REGION IDENTIFIED
                  </div>
                  <p className="mt-1 text-xs text-amber-100/90">
                    {active.zone_search_meta?.insufficiency_reason ??
                      'All inspected image regions intersected detected major hazards, exclusion buffers, or unvalidated terrain. Further orbital/DEM verification is required.'}
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  {active.initial_candidates.map((cand, idx) => (
                    <article
                      key={cand.name}
                      className="flex flex-col justify-between rounded-xl border border-emerald-500/40 bg-[#040914] p-4 space-y-3"
                    >
                      <div className="space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <h4 className="font-display text-base font-bold text-white">
                            {idx + 1}. {cand.name}
                          </h4>
                          <span className="rounded border border-emerald-400/50 bg-emerald-500/15 px-2 py-0.5 font-mono-tech text-[10px] text-emerald-200">
                            {cand.status === 'requires_human_review'
                              ? 'Requires Human Review'
                              : 'Preliminary Candidate'}
                          </span>
                        </div>

                        <div className="space-y-1 font-mono-tech text-[11px] text-slate-300">
                          <div>BBox: [{cand.bbox_px.join(', ')}] px</div>
                          <div>Center: ({cand.center_px[0]}, {cand.center_px[1]}) px</div>
                          <div>Nearby Hazards: {cand.nearby_hazard_count} · Separation: {cand.nearest_hazard_px} px</div>
                        </div>

                        {cand.validation?.checks && (
                          <div>
                            <div className="font-mono-tech text-[10px] text-cyan-300">VERIFICATION CHECKS</div>
                            <div className="mt-1 flex flex-wrap gap-1 font-mono-tech text-[9px]">
                              {Object.entries(cand.validation.checks).map(([ck, val]) => {
                                const isPass =
                                  ck === 'major_hazard_overlap' || ck === 'small_hazard_overlap'
                                    ? val === false
                                    : val === true;
                                const isUnknown = val === null || val === undefined;
                                return (
                                  <span
                                    key={ck}
                                    className={`rounded border px-1.5 py-0.5 ${
                                      isUnknown
                                        ? 'border-slate-700 bg-slate-900/60 text-slate-400'
                                        : isPass
                                          ? 'border-emerald-400/40 bg-emerald-500/10 text-emerald-200'
                                          : 'border-rose-400/45 bg-rose-500/15 text-rose-200'
                                    }`}
                                  >
                                    {ck.replace(/_/g, ' ')}: {isUnknown ? 'unknown' : val ? 'yes' : 'no'}
                                  </span>
                                );
                              })}
                            </div>
                          </div>
                        )}

                        {cand.selection_reasons && (
                          <div>
                            <div className="font-mono-tech text-[10px] text-emerald-300">SELECTION EVIDENCE</div>
                            <ul className="mt-1 space-y-1 text-xs text-slate-300">
                              {cand.selection_reasons.map((r, ri) => (
                                <li key={ri}>• {r}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {cand.missing_terrain_info && (
                          <div>
                            <div className="font-mono-tech text-[10px] text-amber-300">UNCERTAINTY / MISSING DATA</div>
                            <ul className="mt-1 space-y-1 text-xs text-amber-200/85">
                              {cand.missing_terrain_info.map((m, mi) => (
                                <li key={mi}>• {m}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>

                      <p className="border-t border-slate-800 pt-2 font-mono-tech text-[10px] text-slate-500">
                        {cand.note}
                      </p>
                    </article>
                  ))}
                </div>
              )}

              {(active.rejected_candidates?.length ?? 0) > 0 && (
                <div className="border-t border-slate-800 pt-4 space-y-3">
                  <div>
                    <h4 className="font-display text-sm font-bold text-amber-200">
                      Excluded / High-Concern Regions ({active.rejected_candidates!.length})
                    </h4>
                    <p className="font-mono-tech text-[11px] text-slate-400">
                      Regions flagged during hazard exclusion checks so unsafe crater interiors or rim buffers are never marked preliminary candidates.
                    </p>
                  </div>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {active.rejected_candidates!.map((rej) => (
                      <article
                        key={rej.candidate_id}
                        className="rounded-xl border border-amber-500/40 bg-[#040914] p-3.5 space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono-tech text-xs font-bold text-white">
                            {rej.display_name} ({rej.candidate_id})
                          </span>
                          <span className="rounded border border-rose-400/50 bg-rose-500/15 px-2 py-0.5 font-mono-tech text-[10px] uppercase text-rose-200">
                            {rej.status.replace(/_/g, ' ')}
                          </span>
                        </div>
                        <div className="font-mono-tech text-[11px] text-slate-300">
                          BBox: [{rej.bbox_px.join(', ')}] px · Nearby Hazards: {rej.nearby_hazard_count} · Separation: {rej.nearest_hazard_px} px
                        </div>
                        {rej.validation?.reasons && rej.validation.reasons.length > 0 && (
                          <ul className="space-y-1 text-xs text-amber-100/90">
                            {rej.validation.reasons.map((reason, rIdx) => (
                              <li key={rIdx}>• {reason}</li>
                            ))}
                          </ul>
                        )}
                      </article>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}

          {/* =================================================================
              TAB 4: ANALYSIS REPORT
          ================================================================== */}
          {activeTab === 'report' && (
            <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div>
                  <h3 className="font-display text-base font-bold text-white">
                    A1 Mission Analysis Report ({active.analysis_id})
                  </h3>
                  <p className="font-mono-tech text-[11px] text-slate-400">
                    Generated {active.created_at} · Mode: {active.analysis_mode}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <a
                    href={a1Api.getReportDownloadUrl(active.analysis_id, 'markdown')}
                    download
                    className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/60 bg-cyan-500/15 px-3 py-1.5 font-mono-tech text-xs text-cyan-100 hover:bg-cyan-500/25"
                  >
                    <Download className="h-3.5 w-3.5" /> Download Markdown (.md)
                  </a>
                  <a
                    href={a1Api.getReportDownloadUrl(active.analysis_id, 'json')}
                    download
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-3 py-1.5 font-mono-tech text-xs text-slate-200 hover:border-cyan-400"
                  >
                    <Download className="h-3.5 w-3.5" /> Download JSON
                  </a>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="rounded-lg border border-slate-800 bg-[#03060d] p-4 space-y-2">
                  <div className="font-mono-tech text-[11px] font-bold text-cyan-300">
                    BACKEND ANNOTATED IMAGE
                  </div>
                  <img
                    src={
                      active.image_data_urls?.annotated ??
                      active.image_data_urls?.candidate_map ??
                      active.image_urls.annotated ??
                      active.image_urls.candidate_map
                    }
                    alt="Backend annotated image"
                    className="max-h-[360px] w-full rounded object-contain"
                  />
                </div>

                <div className="rounded-lg border border-slate-800 bg-[#03060d] p-4 space-y-3 text-xs">
                  <div className="font-mono-tech text-[11px] font-bold text-violet-300">
                    METADATA &amp; AUDIT RECORD
                  </div>
                  <div className="space-y-1 font-mono-tech text-[11px] text-slate-300">
                    <div>Image: {active.image_info.filename} ({active.image_info.width}×{active.image_info.height} px)</div>
                    <div>YOLO Model: {active.yolo_model.status}</div>
                    <div>Gemini Model: {active.ai_explanation?.model ?? 'N/A'}</div>
                    <div>Hazards: {active.summary.total_hazards} (Crater={active.summary.crater_count}, Boulder={active.summary.boulder_count}, Rock={active.summary.rock_count ?? 0})</div>
                    <div>Candidates Found: {active.initial_candidates.length}</div>
                  </div>

                  {active.combined_comparison && (
                    <div className="border-t border-slate-800 pt-2">
                      <div className="font-mono-tech text-[10px] text-cyan-300">COMBINED COMPARISON</div>
                      <p className="mt-1 text-slate-200">{active.combined_comparison.summary}</p>
                    </div>
                  )}

                  <div className="border-t border-slate-800 pt-2">
                    <div className="font-mono-tech text-[10px] text-amber-300">LIMITATIONS</div>
                    <ul className="mt-1 space-y-1 text-slate-400">
                      {active.limitations.map((lim, i) => (
                        <li key={i}>• {lim}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
