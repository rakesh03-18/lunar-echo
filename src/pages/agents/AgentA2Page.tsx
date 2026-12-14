import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type MouseEvent as ReactMouseEvent,
} from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Box,
  CheckCircle2,
  Compass,
  Download,
  FileText,
  History,
  Info,
  Layers,
  Loader2,
  MapPin,
  Mountain,
  Printer,
  RefreshCw,
  Save,
  Sliders,
  Upload,
} from 'lucide-react';
import {
  A2DemTerrainViewer,
  type A2ColorMode,
  type A2InspectedCell,
} from '../../components/three/A2DemTerrainViewer';
import {
  a2Api,
  type A2ReconstructionModel,
  type A2StatusResponse,
} from '../../services/a2Api';
import type { AgentPageProps } from './AgentA1Page';

type A2TabId = 'model3d' | 'elev_slope' | 'metrics' | 'comparison' | 'report';

function statusDotClass(state: string): string {
  const s = state.toLowerCase();
  if (s === 'loaded' || s === 'ready' || s === 'complete') {
    return 'bg-emerald-400 shadow-[0_0_8px_#34d399]';
  }
  if (s === 'partial' || s === 'processing') {
    return 'bg-amber-400 shadow-[0_0_8px_#fbbf24]';
  }
  return 'bg-rose-400 shadow-[0_0_8px_#f87171]';
}

export function AgentA2Page({
  siteId,
  onNavigateSection,
  onAddEvidence,
  onRefreshMissionData,
  sharedResult = null,
  sharedA2Result = null,
  onSharedA2ResultChange,
}: AgentPageProps) {
  const [selectedA1Id, setSelectedA1Id] = useState<string | null>(sharedResult?.analysis_id ?? null);
  const [statusInfo, setStatusInfo] = useState<A2StatusResponse | null>(null);
  const [history, setHistory] = useState<A2ReconstructionModel[]>([]);
  const [model, setModel] = useState<A2ReconstructionModel | null>(sharedA2Result);
  const [activeTab, setActiveTab] = useState<A2TabId>('model3d');

  // Viewer & comparison state
  const [colorMode, setColorMode] = useState<A2ColorMode>('elevation');
  const [showHazards, setShowHazards] = useState(true);
  const [showCandidates, setShowCandidates] = useState(true);
  const [selectedHazardId, setSelectedHazardId] = useState<string | null>(null);
  const [inspectedCell, setInspectedCell] = useState<A2InspectedCell | null>(null);
  const [compareLeft, setCompareLeft] = useState<'elevation' | 'slope' | 'dem' | 'a1'>('elevation');
  const [compareRight, setCompareRight] = useState<'elevation' | 'slope' | 'dem' | 'a1'>('slope');

  // Upload, reconstruction & registration workbench state
  const [cellsizeOverride, setCellsizeOverride] = useState<string>('');
  const [roughnessWindow, setRoughnessWindow] = useState<number>(3);
  const [uploading, setUploading] = useState(false);
  const [reconstructing, setReconstructing] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [showRegWorkbench, setShowRegWorkbench] = useState(false);
  const [pendingImgPt, setPendingImgPt] = useState<{ x: number; y: number } | null>(null);
  const [gcpList, setGcpList] = useState<
    Array<{ image_x: number; image_y: number; dem_col: number; dem_row: number }>
  >([]);
  const [demValidationError, setDemValidationError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [savingEvidence, setSavingEvidence] = useState(false);
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadState = useCallback(async (overrideA1Id?: string | null) => {
    try {
      const targetA1 = overrideA1Id !== undefined ? overrideA1Id : (sharedResult?.analysis_id ?? selectedA1Id);
      const st = await a2Api.getStatus({
        a1AnalysisId: targetA1,
        imageId: sharedResult?.artifact_id ?? null,
      });
      const resolvedA1 = targetA1 ?? st.latest_a1_analysis_id ?? null;
      const hist = await a2Api.listHistory(15, resolvedA1);
      setStatusInfo(st);
      setHistory(hist);
      if (!targetA1 && st.latest_a1_analysis_id) {
        setSelectedA1Id(st.latest_a1_analysis_id);
      }

      const activeSharedMatches =
        sharedA2Result &&
        sharedA2Result.mesh &&
        (!resolvedA1 || sharedA2Result.a1_integration.a1_analysis_id === resolvedA1);

      if (activeSharedMatches) {
        setModel(sharedA2Result);
      } else if (hist.length > 0) {
        const full = await a2Api.getModel(hist[0].analysis_id);
        setModel(full);
        onSharedA2ResultChange?.(full);
      } else {
        setModel(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to connect to A2 backend.');
    }
  }, [onSharedA2ResultChange, selectedA1Id, sharedA2Result, sharedResult?.analysis_id, sharedResult?.artifact_id]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  const handleSelectRun = async (analysisId: string) => {
    setError(null);
    setDemValidationError(null);
    setSaveFeedback(null);
    setInspectedCell(null);
    setSelectedHazardId(null);
    setReconstructing(true);
    try {
      const full = await a2Api.getModel(analysisId);
      setModel(full);
      onSharedA2ResultChange?.(full);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load reconstruction.');
    } finally {
      setReconstructing(false);
    }
  };

  // Seamless single workflow: upload DEM -> validate -> link to Mission Control A1 image -> reconstruct
  const handleDemUploadAndReconstruct = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    setUploading(true);
    setReconstructing(true);
    setError(null);
    setDemValidationError(null);
    setSaveFeedback(null);
    setInspectedCell(null);
    setSelectedHazardId(null);

    try {
      const linkedA1 = selectedA1Id ?? sharedResult?.analysis_id ?? statusInfo?.latest_a1_analysis_id ?? null;
      const linkedImgId = sharedResult?.artifact_id ?? statusInfo?.source_image?.image_id ?? null;
      const parsedCell = cellsizeOverride.trim() ? Number(cellsizeOverride.trim()) : null;
      const artifact = await a2Api.uploadDem(file, {
        siteId,
        runId: linkedA1,
        a1AnalysisId: linkedA1,
        imageId: linkedImgId,
        cellsizeM: parsedCell && Number.isFinite(parsedCell) && parsedCell > 0 ? parsedCell : null,
      });

      setUploading(false);
      const rec = await a2Api.reconstruct({
        dem_artifact_id: artifact.artifact_id,
        a1_analysis_id: linkedA1,
        site_id: siteId,
        roughness_window: roughnessWindow,
      });
      setModel(rec);
      onSharedA2ResultChange?.(rec);
      setColorMode(rec.model?.texture_aligned ? 'texture' : 'elevation');
      await onRefreshMissionData();
      const st = await a2Api.getStatus({ a1AnalysisId: linkedA1, imageId: linkedImgId });
      const hist = await a2Api.listHistory(15, linkedA1);
      setStatusInfo(st);
      setHistory(hist);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'DEM validation/reconstruction failed.';
      setDemValidationError(msg);
      setError(msg);
    } finally {
      setUploading(false);
      setReconstructing(false);
    }
  };

  const handleReconstructExistingDem = async (demArtifactId: string, overrideWindow?: number) => {
    setReconstructing(true);
    setError(null);
    setDemValidationError(null);
    setSaveFeedback(null);
    setSelectedHazardId(null);
    try {
      const linkedA1 = selectedA1Id ?? sharedResult?.analysis_id ?? statusInfo?.latest_a1_analysis_id ?? null;
      const rec = await a2Api.reconstruct({
        dem_artifact_id: demArtifactId,
        a1_analysis_id: linkedA1,
        site_id: siteId,
        roughness_window: overrideWindow ?? roughnessWindow,
      });
      setModel(rec);
      onSharedA2ResultChange?.(rec);
      setColorMode(rec.model?.texture_aligned ? 'texture' : 'elevation');
      await onRefreshMissionData();
      const st = await a2Api.getStatus({ a1AnalysisId: linkedA1 });
      const hist = await a2Api.listHistory(15, linkedA1);
      setStatusInfo(st);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reconstruction failed.');
    } finally {
      setReconstructing(false);
    }
  };

  const handleSubmitGcpRegistration = async () => {
    if (!model || !activeA1Id) return;
    setRegistering(true);
    setError(null);
    setSaveFeedback(null);
    try {
      const res = await a2Api.registerImageDem({
        a1_analysis_id: activeA1Id,
        dem_artifact_id: model.dem.artifact_id,
        mode: 'control_points',
        control_points: gcpList,
      });
      const rec = await a2Api.reconstruct({
        dem_artifact_id: model.dem.artifact_id,
        a1_analysis_id: activeA1Id,
        site_id: siteId,
        roughness_window: roughnessWindow,
      });
      setModel(rec);
      onSharedA2ResultChange?.(rec);
      if (rec.model?.texture_aligned) setColorMode('texture');
      setShowRegWorkbench(false);
      setSaveFeedback(
        `Registration ${res.registration.registration_status} (${res.registration.method}${
          res.registration.rms_error_px !== null ? `, RMS=${res.registration.rms_error_px} px` : ''
        }).`,
      );
      const st = await a2Api.getStatus({ a1AnalysisId: activeA1Id });
      setStatusInfo(st);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Image-to-DEM registration failed.');
    } finally {
      setRegistering(false);
    }
  };

  const handleConfirmExtentRegistration = async () => {
    if (!model || !activeA1Id) return;
    setRegistering(true);
    setError(null);
    setSaveFeedback(null);
    try {
      const res = await a2Api.registerImageDem({
        a1_analysis_id: activeA1Id,
        dem_artifact_id: model.dem.artifact_id,
        mode: 'extent_confirmation',
      });
      const rec = await a2Api.reconstruct({
        dem_artifact_id: model.dem.artifact_id,
        a1_analysis_id: activeA1Id,
        site_id: siteId,
        roughness_window: roughnessWindow,
      });
      setModel(rec);
      onSharedA2ResultChange?.(rec);
      if (rec.model?.texture_aligned) setColorMode('texture');
      setShowRegWorkbench(false);
      setSaveFeedback(`Extent registration stored (${res.registration.registration_status}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Extent confirmation failed.');
    } finally {
      setRegistering(false);
    }
  };

  const handleSaveAnalysis = async () => {
    if (!model) return;
    setSavingEvidence(true);
    setSaveFeedback(null);
    try {
      const m = model.metrics;
      const slopePart = m.calculable ? `mean slope ${m.mean_slope_deg}° (max ${m.max_slope_deg}°)` : 'slope unavailable';
      const res = await onAddEvidence({
        site_id: siteId,
        agent_code: 'A2',
        source: `A2 3D Reconstruction (${model.dem.filename})`,
        finding: `A2 ${model.analysis_id}: ${m.raster_width}×${m.raster_height} DEM (${m.valid_pct}% valid), elev ${m.min_elevation_m}..${m.max_elevation_m} ${m.units}, ${slopePart}, ${model.a1_integration.mapping_status}.`,
        confidence: `${model.service_statuses.terrain_analysis} (${model.dem.scale_known ? 'Scale Known' : 'Scale Unknown'})`,
        assumption: model.limitations[0] ?? 'Real DEM elevation reconstruction.',
      });
      setSaveFeedback(
        res.savedTo === 'sqlite'
          ? `Saved ${model.analysis_id} to SQLite Evidence Centre.`
          : 'Queued offline in IndexedDB.',
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save A2 analysis.');
    } finally {
      setSavingEvidence(false);
    }
  };

  const handleProceedToA3 = () => {
    if (model) onSharedA2ResultChange?.(model);
    onNavigateSection('a3');
  };

  const handleInspect2DRaster = (e: ReactMouseEvent<HTMLImageElement>) => {
    if (!model?.mesh) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
    const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height)));
    const col = Math.min(model.mesh.grid_w - 1, Math.max(0, Math.round(nx * (model.mesh.grid_w - 1))));
    const row = Math.min(model.mesh.grid_h - 1, Math.max(0, Math.round(ny * (model.mesh.grid_h - 1))));
    setInspectedCell({
      row,
      col,
      elevation: model.mesh.elevation_grid[row]?.[col] ?? null,
      slopeDeg: model.mesh.slope_grid_deg?.[row]?.[col] ?? null,
      roughness: model.mesh.roughness_grid_m?.[row]?.[col] ?? null,
    });
  };

  // Real dynamic header statuses
  const headerStatuses = useMemo(() => {
    if (demValidationError) {
      return { dem: 'Invalid', model3d: 'Failed', terrain: 'Failed' };
    }
    if (uploading || reconstructing) {
      return {
        dem: statusInfo?.dem_available ? 'Loaded' : 'Missing',
        model3d: 'Processing',
        terrain: 'Partial',
      };
    }
    if (model) {
      return {
        dem: model.service_statuses.dem_data,
        model3d: model.service_statuses.model_3d,
        terrain: model.service_statuses.terrain_analysis,
      };
    }
    return {
      dem: statusInfo?.service_statuses.dem_data ?? 'Missing',
      model3d: statusInfo?.service_statuses.model_3d ?? 'Failed',
      terrain: statusInfo?.service_statuses.terrain_analysis ?? 'Failed',
    };
  }, [demValidationError, model, reconstructing, statusInfo, uploading]);

  const activeA1Id =
    selectedA1Id ?? sharedResult?.analysis_id ?? model?.a1_integration.a1_analysis_id ?? statusInfo?.latest_a1_analysis_id ?? null;
  const activeSourceImage = statusInfo?.source_image ?? (
    sharedResult
      ? {
          a1_analysis_id: sharedResult.analysis_id,
          image_id: sharedResult.artifact_id,
          filename: sharedResult.image_info.filename,
          width: sharedResult.image_info.width,
          height: sharedResult.image_info.height,
          georeferenced: false,
          image_url: sharedResult.image_urls.original,
          annotated_url: sharedResult.image_urls.annotated ?? sharedResult.image_urls.hazard_overlay,
          image_data_url: sharedResult.image_data_urls?.original ?? null,
          annotated_data_url:
            sharedResult.image_data_urls?.annotated ??
            sharedResult.image_data_urls?.candidate_map ??
            sharedResult.image_data_urls?.hazard_overlay ??
            null,
          hazard_count: sharedResult.summary.total_hazards,
          candidate_count: sharedResult.initial_candidates.length,
        }
      : null
  );

  return (
    <div className="space-y-4">
      <input
        ref={fileInputRef}
        type="file"
        accept=".tif,.tiff,.asc,.csv,.xyz"
        onChange={handleDemUploadAndReconstruct}
        className="hidden"
      />

      {/* TOP HEADER BAR */}
      <header className="rounded-xl border border-cyan-500/30 bg-[#060d1e]/90 p-4 shadow-[0_0_24px_rgba(34,211,238,0.08)] backdrop-blur-md">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-cyan-400/50 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 shadow-[0_0_14px_rgba(34,211,238,0.2)]">
              <Box className="h-5 w-5 text-cyan-300" />
            </div>
            <div>
              <h2 className="font-display text-lg font-bold tracking-wide text-white sm:text-xl">
                A2 — 3D Reconstruction Agent
              </h2>
              <p className="font-mono-tech text-[11px] text-cyan-200/80">
                Terrain Modeling • Elevation Mapping • Slope Analysis • 3D Surface Reconstruction
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 font-mono-tech text-[11px]">
            <div className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#040916] px-3 py-1.5">
              <Mountain className="h-3.5 w-3.5 text-cyan-300" />
              <span className="text-slate-300">DEM Data</span>
              <span className={`h-2 w-2 rounded-full ${statusDotClass(headerStatuses.dem)}`} />
              <span className="font-semibold text-white">{headerStatuses.dem}</span>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#040916] px-3 py-1.5">
              <Box className="h-3.5 w-3.5 text-violet-300" />
              <span className="text-slate-300">3D Model</span>
              <span className={`h-2 w-2 rounded-full ${statusDotClass(headerStatuses.model3d)}`} />
              <span className="font-semibold text-white">{headerStatuses.model3d}</span>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#040916] px-3 py-1.5">
              <Layers className="h-3.5 w-3.5 text-emerald-300" />
              <span className="text-slate-300">Terrain Analysis</span>
              <span className={`h-2 w-2 rounded-full ${statusDotClass(headerStatuses.terrain)}`} />
              <span className="font-semibold text-white">{headerStatuses.terrain}</span>
            </div>
          </div>
        </div>
      </header>

      {/* TABS + MISSION IMAGE SELECTOR + UPLOAD DEM / RECONSTRUCT TOOLBAR */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/90 pb-3">
        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              ['model3d', '3D Terrain Model'],
              ['elev_slope', 'Elevation & Slope'],
              ['metrics', 'Terrain Metrics'],
              ['comparison', 'Model Comparison'],
              ['report', 'Analysis Report'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`cursor-pointer rounded-t-lg border px-3.5 py-2 font-mono-tech text-xs font-medium transition ${
                activeTab === id
                  ? 'border-cyan-400/70 bg-gradient-to-b from-cyan-500/20 to-[#060d1e] text-white shadow-[0_0_14px_rgba(34,211,238,0.18)]'
                  : 'border-slate-800 bg-[#050b18] text-slate-400 hover:border-slate-700 hover:text-slate-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(statusInfo?.available_a1_uploads?.length ?? 0) > 1 && (
            <div className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-[#040916] px-2.5 py-1.5">
              <span className="font-mono-tech text-[10px] text-cyan-300">Mission Image:</span>
              <select
                value={activeA1Id ?? ''}
                onChange={(e) => {
                  const nextId = e.target.value || null;
                  setSelectedA1Id(nextId);
                  setShowRegWorkbench(false);
                  setGcpList([]);
                  void loadState(nextId);
                }}
                aria-label="Select Mission Control image"
                className="bg-transparent font-mono-tech text-[11px] text-slate-200 focus:outline-none"
              >
                {statusInfo!.available_a1_uploads!.map((up) => (
                  <option key={up.a1_analysis_id} value={up.a1_analysis_id} className="bg-[#060d1e]">
                    {up.filename} ({up.a1_analysis_id})
                  </option>
                ))}
              </select>
            </div>
          )}

          {history.length > 0 && (
            <div className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-[#040916] px-2.5 py-1.5">
              <History className="h-3.5 w-3.5 text-cyan-300" />
              <select
                value={model?.analysis_id ?? ''}
                onChange={(e) => e.target.value && void handleSelectRun(e.target.value)}
                aria-label="Select A2 reconstruction"
                className="bg-transparent font-mono-tech text-[11px] text-slate-200 focus:outline-none"
              >
                {history.map((item) => (
                  <option key={item.analysis_id} value={item.analysis_id} className="bg-[#060d1e]">
                    {item.analysis_id} — {item.dem.filename}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-[#040916] px-2 py-1 font-mono-tech text-[10px]">
            <span className="text-slate-400">Roughness:</span>
            <select
              value={roughnessWindow}
              onChange={(e) => {
                const nw = Number(e.target.value);
                setRoughnessWindow(nw);
                if (model) {
                  void handleReconstructExistingDem(model.dem.artifact_id, nw);
                }
              }}
              aria-label="Roughness neighborhood window"
              className="bg-transparent text-cyan-200 focus:outline-none"
            >
              <option value={3} className="bg-[#060d1e]">3×3</option>
              <option value={5} className="bg-[#060d1e]">5×5</option>
              <option value={7} className="bg-[#060d1e]">7×7</option>
            </select>
          </div>

          <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-[#040916] px-2 py-1 font-mono-tech text-[10px]">
            <span className="text-slate-400">Cell (m):</span>
            <input
              type="number"
              min={0.01}
              step={0.5}
              placeholder="Auto"
              value={cellsizeOverride}
              onChange={(e) => setCellsizeOverride(e.target.value)}
              className="w-12 bg-transparent text-cyan-200 focus:outline-none"
            />
          </div>

          <button
            type="button"
            disabled={uploading || reconstructing}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-cyan-400/60 bg-gradient-to-r from-cyan-500/20 to-violet-500/20 px-3.5 py-2 font-mono-tech text-xs font-semibold text-white transition hover:border-cyan-300 disabled:opacity-50"
          >
            {uploading || reconstructing ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Upload className="h-3.5 w-3.5 text-cyan-300" />
            )}
            <span>
              {uploading ? 'Validating DEM...' : reconstructing ? 'Reconstructing...' : 'Upload DEM'}
            </span>
          </button>

          {model && (
            <button
              type="button"
              disabled={reconstructing}
              onClick={() => void handleReconstructExistingDem(model.dem.artifact_id)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-violet-400/60 bg-violet-500/15 px-3 py-2 font-mono-tech text-xs font-semibold text-violet-100 hover:bg-violet-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${reconstructing ? 'animate-spin' : ''}`} />
              Reconstruct Terrain
            </button>
          )}
        </div>
      </div>

      {/* UPSTREAM MISSION CONTROL -> A1 -> A2 LINK BANNER */}
      {!activeA1Id ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/45 bg-amber-500/10 px-4 py-2.5 font-mono-tech text-xs text-amber-200">
          <span>No A1 analysis available. Upload a lunar image in Mission Control first.</span>
          <button
            type="button"
            onClick={() => onNavigateSection('a1')}
            className="cursor-pointer rounded border border-amber-400/50 bg-[#040914] px-3 py-1 text-[10px] text-amber-100 hover:border-cyan-400"
          >
            Open Agent A1 →
          </button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-cyan-500/35 bg-cyan-500/10 px-4 py-2 font-mono-tech text-[11px] text-cyan-100">
          <span>
            MISSION CONTROL SOURCE: <strong className="text-white">{activeSourceImage?.filename ?? activeA1Id}</strong>
            {activeSourceImage ? ` (${activeSourceImage.width}×${activeSourceImage.height} px · ${activeSourceImage.hazard_count} A1 hazards)` : ''}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            {model && (
              <span
                className={`rounded border px-2 py-0.5 text-[10px] font-bold ${
                  model.registration_status === 'VERIFIED'
                    ? 'border-emerald-400/60 bg-emerald-500/15 text-emerald-200'
                    : model.registration_status === 'PARTIALLY MATCHED'
                      ? 'border-cyan-400/60 bg-cyan-500/15 text-cyan-200'
                      : 'border-amber-400/60 bg-amber-500/15 text-amber-200'
                }`}
              >
                REG: {model.registration_status ?? 'UNREGISTERED'}
              </span>
            )}
            {model && activeSourceImage?.image_url && (
              <button
                type="button"
                onClick={() => setShowRegWorkbench((v) => !v)}
                className="cursor-pointer rounded border border-cyan-400/60 bg-[#040914] px-2.5 py-0.5 text-[10px] text-cyan-200 hover:border-cyan-300"
              >
                {showRegWorkbench ? 'Close Registration' : 'Register Image ↔ DEM'}
              </button>
            )}
          </div>
        </div>
      )}

      {error && (
        <div className="flex items-start justify-between gap-3 rounded-xl border border-rose-500/50 bg-rose-500/10 p-3.5 text-xs text-rose-200">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
            <span>{error}</span>
          </div>
        </div>
      )}

      {saveFeedback && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/45 bg-emerald-500/10 px-3.5 py-2.5 font-mono-tech text-xs text-emerald-200">
          <CheckCircle2 className="h-4 w-4 text-emerald-300" />
          <span>{saveFeedback}</span>
        </div>
      )}

      {/* DEM MISSING HONEST EMPTY STATE (Never auto-loads sample ramps or invents heightfields!) */}
      {!model ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {activeSourceImage?.image_url && (
            <div className="rounded-xl border border-cyan-500/35 bg-[#060d1e]/95 p-4 lg:col-span-5 space-y-2">
              <div className="flex items-center justify-between font-mono-tech text-[11px] text-cyan-300">
                <span>UPLOADED MISSION CONTROL IMAGE</span>
                <span>{activeSourceImage.width}×{activeSourceImage.height} px</span>
              </div>
              <img
                src={
                  activeSourceImage.annotated_data_url ??
                  activeSourceImage.image_data_url ??
                  activeSourceImage.annotated_url ??
                  activeSourceImage.image_url
                }
                alt={activeSourceImage.filename}
                className="max-h-72 w-full rounded-lg border border-slate-800 bg-[#03060d] object-contain"
              />
              <p className="font-mono-tech text-[10px] text-slate-400">
                {activeSourceImage.hazard_count} A1 detection(s) and {activeSourceImage.candidate_count} candidate(s) await a matching DEM for 3D projection.
              </p>
            </div>
          )}

          <div className={`rounded-xl border border-amber-400/45 bg-[#060d1e]/95 p-8 text-center ${activeSourceImage?.image_url ? 'lg:col-span-7' : 'lg:col-span-12'}`}>
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl border border-amber-400/45 bg-amber-500/10">
              <Mountain className="h-7 w-7 text-amber-300" />
            </div>
            <h3 className="font-display mt-4 text-lg font-bold text-white">
              NO MATCHING ELEVATION DATA AVAILABLE
            </h3>
            <p className="mx-auto mt-1.5 max-w-lg text-xs text-slate-300">
              A matching elevation DEM is required for data-driven 3D reconstruction of {activeSourceImage?.filename ?? 'this lunar region'}. Ordinary 2D lunar images are never converted into synthetic heightfields, and unrelated test ramps are never loaded silently.
            </p>
            <p className="font-mono-tech mt-2 text-[10px] text-cyan-300">
              Supported DEM Formats: GeoTIFF (.tif, .tiff), Esri ASCII Grid (.asc), CSV / XYZ Elevation Grid (.csv, .xyz)
            </p>

            <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-cyan-400/70 bg-cyan-500/20 px-5 py-2.5 font-mono-tech text-xs font-semibold text-white hover:bg-cyan-500/30"
              >
                <Upload className="h-4 w-4" />
                Upload Matching DEM
              </button>

              {statusInfo && (statusInfo.matching_dems?.length ?? 0) > 0 && (
                <button
                  type="button"
                  onClick={() => void handleReconstructExistingDem(statusInfo.matching_dems![0].artifact_id)}
                  className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-violet-400/60 bg-violet-500/20 px-4 py-2.5 font-mono-tech text-xs font-semibold text-violet-100 hover:bg-violet-500/30"
                >
                  <Box className="h-4 w-4" />
                  Reconstruct Terrain ({statusInfo.matching_dems![0].filename})
                </button>
              )}

              <button
                type="button"
                disabled
                title="Proceed to A3 is disabled until a real DEM reconstruction completes"
                className="inline-flex cursor-not-allowed items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/60 px-4 py-2.5 font-mono-tech text-xs text-slate-500"
              >
                <span>Proceed to A3 (DEM Required)</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      ) : (
        <>
          {/* =================================================================
              TAB 1: 3D TERRAIN MODEL (REFERENCE DESIGN BENTO GRID)
          ================================================================== */}
          {activeTab === 'model3d' && (
            <div className="space-y-4">
              {/* HUMAN-ASSISTED IMAGE-TO-DEM REGISTRATION WORKBENCH (Part 4) */}
              {showRegWorkbench && activeSourceImage?.image_url && (
                <section className="rounded-xl border border-cyan-400/50 bg-[#060d1e]/95 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                    <div>
                      <h3 className="font-display text-sm font-bold text-white">
                        Human-Assisted Image ↔ DEM Registration ({activeSourceImage.filename} ↔ {model.dem.filename})
                      </h3>
                      <p className="font-mono-tech text-[10px] text-slate-300">
                        Click a landmark on the <strong>Mission Control Image</strong> (left), then click the matching spot on the <strong>DEM Elevation Map</strong> (right). Add 3+ points for affine verification, or confirm aligned extent.
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[10px]">
                      <button
                        type="button"
                        disabled={registering || gcpList.length < 2}
                        onClick={() => void handleSubmitGcpRegistration()}
                        className="cursor-pointer rounded border border-emerald-400/70 bg-emerald-500/20 px-3 py-1 font-bold text-emerald-100 hover:bg-emerald-500/30 disabled:opacity-40"
                      >
                        {registering ? 'Registering...' : `Verify & Register (${gcpList.length} GCPs)`}
                      </button>
                      <button
                        type="button"
                        disabled={registering}
                        onClick={() => void handleConfirmExtentRegistration()}
                        className="cursor-pointer rounded border border-cyan-400/60 bg-cyan-500/15 px-3 py-1 text-cyan-100 hover:bg-cyan-500/25 disabled:opacity-40"
                      >
                        Confirm Aligned Extent (Partial)
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setPendingImgPt(null);
                          setGcpList([]);
                        }}
                        className="cursor-pointer rounded border border-slate-700 bg-[#040914] px-2.5 py-1 text-slate-300 hover:text-white"
                      >
                        Clear Points
                      </button>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div className="space-y-1.5">
                      <div className="flex justify-between font-mono-tech text-[10px] text-cyan-300">
                        <span>1. CLICK MISSION CONTROL IMAGE ({activeSourceImage.width}×{activeSourceImage.height})</span>
                        {pendingImgPt && (
                          <span className="text-amber-300">
                            Selected ({pendingImgPt.x}, {pendingImgPt.y}) — now click DEM →
                          </span>
                        )}
                      </div>
                      <img
                        src={activeSourceImage.image_data_url ?? activeSourceImage.image_url}
                        alt="Click control point on Mission Control image"
                        onClick={(e) => {
                          const rect = e.currentTarget.getBoundingClientRect();
                          const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
                          const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height)));
                          setPendingImgPt({
                            x: Math.round(nx * (activeSourceImage.width - 1)),
                            y: Math.round(ny * (activeSourceImage.height - 1)),
                          });
                        }}
                        className="max-h-60 w-full cursor-crosshair rounded border border-slate-700 bg-[#03060d] object-contain"
                      />
                    </div>

                    <div className="space-y-1.5">
                      <div className="font-mono-tech text-[10px] text-violet-300">
                        2. CLICK MATCHING DEM RASTER LOCATION ({model.metrics.raster_width}×{model.metrics.raster_height})
                      </div>
                      <img
                        src={model.image_data_urls?.elevation_map ?? model.image_urls.elevation_map}
                        alt="Click control point on DEM"
                        onClick={(e) => {
                          if (!pendingImgPt) return;
                          const rect = e.currentTarget.getBoundingClientRect();
                          const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
                          const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height)));
                          const col = Math.round(nx * (model.metrics.raster_width - 1));
                          const row = Math.round(ny * (model.metrics.raster_height - 1));
                          setGcpList((prev) => [
                            ...prev,
                            { image_x: pendingImgPt.x, image_y: pendingImgPt.y, dem_col: col, dem_row: row },
                          ]);
                          setPendingImgPt(null);
                        }}
                        className="max-h-60 w-full cursor-crosshair rounded border border-slate-700 bg-[#03060d] object-contain"
                      />
                    </div>
                  </div>

                  {gcpList.length > 0 && (
                    <div className="flex flex-wrap gap-2 font-mono-tech text-[10px] text-slate-300">
                      {gcpList.map((pt, idx) => (
                        <span key={idx} className="rounded border border-slate-700 bg-[#040914] px-2 py-0.5">
                          GCP{idx + 1}: Img({pt.image_x},{pt.image_y}) → DEM({pt.dem_col},{pt.dem_row})
                        </span>
                      ))}
                    </div>
                  )}
                </section>
              )}

              {/* LOW-RESOLUTION DATA DISCLOSURE (Part 6 & 9) */}
              {model.metrics.is_low_resolution && (
                <div className="flex items-start gap-2.5 rounded-xl border border-amber-400/50 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-100">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
                  <div>
                    <strong className="font-mono-tech">LOW RESOLUTION DEM ({model.metrics.raster_width}×{model.metrics.raster_height} px):</strong>{' '}
                    Mesh interpolation smooths display geometry only and does not increase true terrain detail. Small craters and boulders are not resolved.
                  </div>
                </div>
              )}

              {/* TOP ROW: 3D Terrain Viewer (Left) + Reconstruction Quality & Linked A1 Hazards (Right) */}
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                <div className="space-y-2 xl:col-span-7">
                  <A2DemTerrainViewer
                    model={model}
                    colorMode={colorMode}
                    onChangeColorMode={setColorMode}
                    showHazards={showHazards}
                    onToggleHazards={() => setShowHazards((v) => !v)}
                    showCandidates={showCandidates}
                    onToggleCandidates={() => setShowCandidates((v) => !v)}
                    selectedHazardId={selectedHazardId}
                    onSelectHazard={(hz) => setSelectedHazardId(hz?.id ?? null)}
                    onInspectCell={setInspectedCell}
                  />

                  {inspectedCell && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-cyan-400/45 bg-[#040916] px-3.5 py-2 font-mono-tech text-[11px] text-cyan-200">
                      <span>
                        INSPECTED CELL (Row {inspectedCell.row}, Col {inspectedCell.col}):{' '}
                        Elev={inspectedCell.elevation !== null ? `${inspectedCell.elevation} ${model.metrics.units}` : 'NoData'} ·{' '}
                        Slope={inspectedCell.slopeDeg !== null ? `${inspectedCell.slopeDeg}°` : 'Unavailable'} ·{' '}
                        Roughness={inspectedCell.roughness !== null ? `${inspectedCell.roughness} ${model.metrics.units}` : 'N/A'}
                      </span>
                      <button
                        type="button"
                        onClick={() => setInspectedCell(null)}
                        className="cursor-pointer text-[10px] text-slate-400 hover:text-white"
                      >
                        CLEAR
                      </button>
                    </div>
                  )}
                </div>

                {/* RIGHT COLUMN: Terrain Reconstruction Summary + Key Terrain Insights */}
                <aside className="flex flex-col gap-4 xl:col-span-5">
                  <section className="rounded-xl border border-cyan-500/35 bg-[#060d1e]/95 p-4 shadow-[0_0_24px_rgba(34,211,238,0.08)]">
                    <div className="mb-3 flex items-center justify-between border-b border-slate-800 pb-2.5">
                      <div className="flex items-center gap-2">
                        <Sliders className="h-4 w-4 text-cyan-300" />
                        <h3 className="font-display text-sm font-bold text-white">
                          Terrain Reconstruction Summary
                        </h3>
                      </div>
                      <span className="font-mono-tech rounded border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 text-[10px] text-cyan-200">
                        {model.analysis_id}
                      </span>
                    </div>

                    <dl className="space-y-2 text-xs">
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">Source Image</dt>
                        <dd className="font-mono-tech truncate text-right text-white">
                          {model.source?.image_filename ?? 'None linked'}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">Source DEM</dt>
                        <dd className="font-mono-tech truncate text-right font-semibold text-white">{model.dem.filename}</dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">DEM Resolution / Tier</dt>
                        <dd className="font-mono-tech text-right text-cyan-300">
                          {model.metrics.raster_width}×{model.metrics.raster_height} px ({model.metrics.quality_tier ?? 'STANDARD'})
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">CRS / Units</dt>
                        <dd className="font-mono-tech text-right text-slate-200">
                          {model.dem.crs ?? 'None'} · {model.metrics.units}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">Valid / NoData Cells</dt>
                        <dd className="font-mono-tech text-right text-slate-200">
                          {model.metrics.valid_cells} valid ({model.metrics.nodata_pct}% NoData)
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">Registration / Texture</dt>
                        <dd className="font-mono-tech text-right text-amber-200">
                          {model.registration_status ?? 'UNREGISTERED'} · {model.model?.texture_aligned ? 'Textured' : 'Unaligned'}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">Elevation (Min..Max / Med)</dt>
                        <dd className="font-mono-tech text-right text-cyan-300">
                          {model.metrics.min_elevation_m}..{model.metrics.max_elevation_m} (Med {model.metrics.median_elevation_m ?? model.metrics.mean_elevation_m}) {model.metrics.units}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">Slope (Mean / Med / Max)</dt>
                        <dd className="font-mono-tech text-right text-amber-300">
                          {model.metrics.calculable && model.metrics.mean_slope_deg !== null
                            ? `${model.metrics.mean_slope_deg}° / ${model.metrics.median_slope_deg ?? model.metrics.mean_slope_deg}° / ${model.metrics.max_slope_deg}°`
                            : 'Unavailable'}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">Roughness ({model.metrics.roughness_window ?? 3}×{model.metrics.roughness_window ?? 3} σ)</dt>
                        <dd className="font-mono-tech text-right text-violet-300">
                          {model.metrics.mean_roughness_m} (max {model.metrics.max_roughness_m}) {model.metrics.units}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-400">A1 Hazard Mapping</dt>
                        <dd className="font-mono-tech text-right text-emerald-300">
                          {model.hazard_mapping
                            ? `${model.hazard_mapping.mapped_detections}/${model.hazard_mapping.total_a1_detections} mapped`
                            : model.a1_integration.mapping_status}
                        </dd>
                      </div>
                    </dl>
                  </section>

                  {/* SYNCHRONIZED SOURCE IMAGE + BIDIRECTIONAL HAZARD SELECTION (Part 7) */}
                  {model.source?.image_url && (
                    <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4 space-y-2.5">
                      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                        <h3 className="font-display text-sm font-bold text-white">
                          Source Image ↔ 3D Hazard Sync
                        </h3>
                        <span className="font-mono-tech text-[10px] text-cyan-300">
                          {model.a1_integration.a1_georeferenced
                            ? `${model.a1_integration.projected_hazards.length} mapped`
                            : 'HAZARD OVERLAY NOT SPATIALLY VERIFIED'}
                        </span>
                      </div>

                      <div className="relative overflow-hidden rounded-lg border border-slate-800 bg-[#03060d]">
                        <img
                          src={model.source.image_data_url ?? model.source.image_url}
                          alt={model.source.image_filename ?? 'Mission Control Source'}
                          className="max-h-48 w-full object-contain"
                        />
                        {model.a1_integration.a1_georeferenced && model.source.image_width && model.source.image_height && (
                          <svg
                            viewBox={`0 0 ${model.source.image_width} ${model.source.image_height}`}
                            className="pointer-events-auto absolute inset-0 h-full w-full"
                          >
                            {model.a1_integration.projected_hazards.map((hz) => {
                              const b = hz.image_bbox_px;
                              if (!b) return null;
                              const isSel = selectedHazardId === hz.id;
                              return (
                                <rect
                                  key={hz.id}
                                  x={b.x_min}
                                  y={b.y_min}
                                  width={Math.max(4, b.x_max - b.x_min)}
                                  height={Math.max(4, b.y_max - b.y_min)}
                                  fill={isSel ? 'rgba(34,211,238,0.22)' : 'transparent'}
                                  stroke={isSel ? '#22d3ee' : (hz.color_hex ?? '#ef4444')}
                                  strokeWidth={isSel ? 8 : 3}
                                  className="cursor-pointer"
                                  onClick={() => setSelectedHazardId(isSel ? null : hz.id)}
                                />
                              );
                            })}
                          </svg>
                        )}
                      </div>

                      {selectedHazardId && (() => {
                        const sel = model.a1_integration.projected_hazards.find((h) => h.id === selectedHazardId);
                        if (!sel) return null;
                        return (
                          <div className="rounded border border-cyan-400/50 bg-[#040916] px-2.5 py-1.5 font-mono-tech text-[10px] text-cyan-100">
                            <strong>{sel.id}</strong> ({sel.label}, source={sel.detection_source}) · Img({sel.image_center_px?.[0]}, {sel.image_center_px?.[1]}) → DEM(r={sel.dem_row}, c={sel.dem_col}) · Elev={sel.elevation_m} {model.metrics.units} · Slope={sel.local_slope_deg ?? 'N/A'}°
                          </div>
                        );
                      })()}
                    </section>
                  )}

                  <section className="flex-1 rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4">
                    <div className="mb-2.5 flex items-center gap-2 border-b border-slate-800 pb-2">
                      <Compass className="h-4 w-4 text-violet-300" />
                      <h3 className="font-display text-sm font-bold text-white">Key Terrain Insights</h3>
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-300">
                      {model.insights.map((ins, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />
                          <span>{ins}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                </aside>
              </div>

              {/* BOTTOM ROW: Elevation Map | Slope Map | Candidate Sites + Action Buttons */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                {/* Elevation Map (Top View) */}
                <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4 lg:col-span-4">
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="font-display text-sm font-bold text-white">Elevation Map (Top View)</h3>
                    <button
                      type="button"
                      onClick={() => setActiveTab('elev_slope')}
                      className="cursor-pointer font-mono-tech text-[10px] text-cyan-300 hover:underline"
                    >
                      Inspect →
                    </button>
                  </div>
                  <img
                    src={model.image_data_urls?.elevation_map ?? model.image_urls.elevation_map}
                    alt="DEM Elevation Top View"
                    onClick={handleInspect2DRaster}
                    className="h-44 w-full cursor-crosshair rounded border border-slate-800 bg-[#03060d] object-contain"
                  />
                  <div className="mt-2 flex items-center justify-between font-mono-tech text-[10px] text-slate-400">
                    <span>{model.metrics.min_elevation_m} {model.metrics.units}</span>
                    <span
                      className="h-2 w-28 rounded-sm"
                      style={{
                        background:
                          'linear-gradient(90deg, #1d4ed8 0%, #06b6d4 30%, #22c55e 58%, #f97316 80%, #ef4444 100%)',
                      }}
                    />
                    <span>{model.metrics.max_elevation_m} {model.metrics.units}</span>
                  </div>
                </section>

                {/* Slope Map Preview */}
                <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4 lg:col-span-4">
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="font-display text-sm font-bold text-white">Slope Map (Degrees)</h3>
                    <button
                      type="button"
                      onClick={() => setActiveTab('elev_slope')}
                      className="cursor-pointer font-mono-tech text-[10px] text-cyan-300 hover:underline"
                    >
                      Inspect →
                    </button>
                  </div>
                  {model.image_urls.slope_map && model.metrics.calculable ? (
                    <>
                      <img
                        src={model.image_data_urls?.slope_map ?? model.image_urls.slope_map}
                        alt="DEM Slope Map"
                        onClick={handleInspect2DRaster}
                        className="h-44 w-full cursor-crosshair rounded border border-slate-800 bg-[#03060d] object-contain"
                      />
                      <div className="mt-2 flex items-center justify-between font-mono-tech text-[10px] text-slate-400">
                        <span>{model.metrics.min_slope_deg}° (Gentle)</span>
                        <span
                          className="h-2 w-24 rounded-sm"
                          style={{
                            background:
                              'linear-gradient(90deg, #1d4ed8 0%, #06b6d4 30%, #22c55e 58%, #f97316 80%, #ef4444 100%)',
                          }}
                        />
                        <span>{model.metrics.max_slope_deg}° (Steep)</span>
                      </div>
                    </>
                  ) : (
                    <div className="flex h-48 items-center justify-center rounded border border-amber-400/35 bg-amber-500/10 p-4 text-center text-xs text-amber-200">
                      Slope cannot be calculated without horizontal pixel resolution and elevation units.
                    </div>
                  )}
                </section>

                {/* Candidate Landing Site Evaluation + Action Buttons */}
                <section className="flex flex-col justify-between rounded-xl border border-slate-800 bg-[#060d1e]/95 p-4 lg:col-span-4">
                  <div>
                    <div className="mb-2.5 flex items-center gap-2 border-b border-slate-800 pb-2">
                      <MapPin className="h-4 w-4 text-emerald-400" />
                      <h3 className="font-display text-sm font-bold text-white">
                        Candidate Site Terrain Evaluation
                      </h3>
                    </div>

                    {model.a1_integration.candidate_sites.length === 0 ? (
                      <div className="rounded-lg border border-amber-400/40 bg-amber-500/10 p-3 text-xs text-amber-100">
                        No candidate landing sites available for terrain evaluation. Run A1 analysis and provide compatible DEM data.
                      </div>
                    ) : (
                      <div className="max-h-40 space-y-2 overflow-y-auto pr-1">
                        {model.a1_integration.candidate_sites.map((cand) => (
                          <div
                            key={cand.candidate_id}
                            className="rounded-lg border border-slate-800 bg-[#040914] p-2.5 text-xs"
                          >
                            <div className="flex items-center justify-between font-mono-tech text-[11px]">
                              <span className="font-bold text-white">
                                {cand.display_name ?? cand.candidate_id} ({cand.candidate_id})
                              </span>
                              <span className="text-emerald-300">
                                {cand.avg_local_slope_deg !== null ? `${cand.avg_local_slope_deg}° avg` : 'Elev only'}
                              </span>
                            </div>
                            <div className="mt-0.5 font-mono-tech text-[10px] text-cyan-200">
                              Elev {cand.elevation_m} {model.metrics.units} · Roughness {cand.surface_roughness_m ?? 'N/A'} · {cand.data_quality}
                            </div>
                            <p className="mt-1 text-[11px] text-slate-400">{cand.assessment}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Action Buttons */}
                  <div className="mt-3 grid grid-cols-2 gap-2 border-t border-slate-800 pt-3">
                    <a
                      href={a2Api.getReportDownloadUrl(model.analysis_id, 'markdown')}
                      download
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-2.5 py-2 font-mono-tech text-[11px] text-slate-200 hover:border-cyan-400"
                    >
                      <Download className="h-3.5 w-3.5 text-cyan-300" /> Report (.md)
                    </a>
                    <a
                      href={a2Api.getObjDownloadUrl(model.analysis_id)}
                      download
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-2.5 py-2 font-mono-tech text-[11px] text-slate-200 hover:border-cyan-400"
                    >
                      <Box className="h-3.5 w-3.5 text-cyan-300" /> Export 3D (.obj)
                    </a>
                    <button
                      type="button"
                      disabled={savingEvidence}
                      onClick={() => void handleSaveAnalysis()}
                      className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-2.5 py-2 font-mono-tech text-[11px] text-slate-200 hover:border-cyan-400 disabled:opacity-50"
                    >
                      {savingEvidence ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5 text-cyan-300" />}
                      Save Analysis
                    </button>
                    <button
                      type="button"
                      onClick={handleProceedToA3}
                      title={
                        !model.a1_integration.a1_georeferenced || model.metrics.is_low_resolution
                          ? 'Next stage uses incomplete terrain evidence (unregistered image or low-res DEM)'
                          : 'Proceed to A3 Descent Simulation with registered terrain data'
                      }
                      className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-violet-400/70 bg-gradient-to-r from-violet-600/80 to-indigo-600/80 px-2.5 py-2 font-mono-tech text-[11px] font-bold text-white shadow-[0_0_16px_rgba(139,92,246,0.3)] hover:from-violet-500 hover:to-indigo-500"
                    >
                      <span>
                        {!model.a1_integration.a1_georeferenced || model.metrics.is_low_resolution
                          ? 'Proceed to A3 (Partial)'
                          : 'Proceed to A3'}
                      </span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </section>
              </div>
            </div>
          )}

          {/* =================================================================
              TAB 2: ELEVATION & SLOPE (Interactive Full Raster Maps)
          ================================================================== */}
          {activeTab === 'elev_slope' && (
            <div className="space-y-4">
              {inspectedCell && (
                <div className="rounded-xl border border-cyan-400/50 bg-[#040916] px-4 py-2.5 font-mono-tech text-xs text-cyan-200">
                  Selected Raster Position (Row {inspectedCell.row}, Col {inspectedCell.col}):{' '}
                  Elevation ={' '}
                  <strong>
                    {inspectedCell.elevation !== null ? `${inspectedCell.elevation} ${model.metrics.units}` : 'NoData'}
                  </strong>{' '}
                  · Slope ={' '}
                  <strong>{inspectedCell.slopeDeg !== null ? `${inspectedCell.slopeDeg}°` : 'Unavailable'}</strong> ·
                  Roughness (3×3 σ) ={' '}
                  <strong>{inspectedCell.roughness !== null ? `${inspectedCell.roughness} ${model.metrics.units}` : 'N/A'}</strong>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <section className="rounded-xl border border-cyan-500/35 bg-[#060d1e]/95 p-4 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                    <h3 className="font-display text-base font-bold text-white">Elevation Map (Top View)</h3>
                    <span className="font-mono-tech text-[10px] text-cyan-300">
                      Click raster to inspect elevation
                    </span>
                  </div>
                  <img
                    src={model.image_data_urls?.elevation_map ?? model.image_urls.elevation_map}
                    alt="Elevation raster top view"
                    onClick={handleInspect2DRaster}
                    className="max-h-[420px] w-full cursor-crosshair rounded-lg border border-slate-800 bg-[#03060d] object-contain"
                  />
                  <div className="flex items-center justify-between font-mono-tech text-[11px] text-slate-300">
                    <span>Min: {model.metrics.min_elevation_m} {model.metrics.units}</span>
                    <span
                      className="h-3 w-48 rounded border border-slate-700"
                      style={{
                        background:
                          'linear-gradient(90deg, #1d4ed8 0%, #06b6d4 30%, #22c55e 58%, #f97316 80%, #ef4444 100%)',
                      }}
                    />
                    <span>Max: {model.metrics.max_elevation_m} {model.metrics.units}</span>
                  </div>
                </section>

                <section className="rounded-xl border border-cyan-500/35 bg-[#060d1e]/95 p-4 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                    <h3 className="font-display text-base font-bold text-white">Slope Map (Gradient Degrees)</h3>
                    <span className="font-mono-tech text-[10px] text-amber-300">
                      {model.metrics.calculable ? `Mean ${model.metrics.mean_slope_deg}°` : 'Scale Required'}
                    </span>
                  </div>
                  {model.image_urls.slope_map && model.metrics.calculable ? (
                    <>
                      <img
                        src={model.image_data_urls?.slope_map ?? model.image_urls.slope_map}
                        alt="Slope raster top view"
                        onClick={handleInspect2DRaster}
                        className="max-h-[420px] w-full cursor-crosshair rounded-lg border border-slate-800 bg-[#03060d] object-contain"
                      />
                      <div className="flex items-center justify-between font-mono-tech text-[11px] text-slate-300">
                        <span>Min: {model.metrics.min_slope_deg}° (Gentle)</span>
                        <span
                          className="h-3 w-48 rounded border border-slate-700"
                          style={{
                            background:
                              'linear-gradient(90deg, #1d4ed8 0%, #06b6d4 30%, #22c55e 58%, #f97316 80%, #ef4444 100%)',
                          }}
                        />
                        <span>Max: {model.metrics.max_slope_deg}° (Steep)</span>
                      </div>
                    </>
                  ) : (
                    <div className="flex h-72 items-center justify-center rounded-lg border border-amber-400/40 bg-amber-500/10 p-6 text-center text-xs text-amber-100">
                      True terrain slope in degrees cannot be computed without known horizontal pixel resolution and vertical elevation units.
                    </div>
                  )}
                </section>
              </div>
            </div>
          )}

          {/* =================================================================
              TAB 3: TERRAIN METRICS
          ================================================================== */}
          {activeTab === 'metrics' && (
            <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-5 space-y-5">
              <div className="border-b border-slate-800 pb-3">
                <h3 className="font-display text-base font-bold text-white">
                  Computed DEM Terrain Metrics ({model.dem.filename})
                </h3>
                <p className="font-mono-tech text-[11px] text-slate-400">
                  Roughness Formula: {model.metrics.roughness_method} · Scale Source: {model.metrics.scale_source}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                {(
                  [
                    ['Raster Dimensions', `${model.metrics.raster_width} × ${model.metrics.raster_height} px`],
                    [
                      'Area Covered',
                      model.metrics.area_covered_m2 !== null
                        ? `${model.metrics.area_covered_m2} m² (${model.metrics.span_x_m}×${model.metrics.span_y_m} ${model.metrics.units})`
                        : 'Unavailable (scale unknown)',
                    ],
                    ['Elevation Minimum', `${model.metrics.min_elevation_m} ${model.metrics.units}`],
                    ['Elevation Maximum', `${model.metrics.max_elevation_m} ${model.metrics.units}`],
                    ['Mean / Median Elevation', `${model.metrics.mean_elevation_m} / ${model.metrics.median_elevation_m ?? model.metrics.mean_elevation_m} ${model.metrics.units}`],
                    ['Elevation Range', `${model.metrics.elevation_range_m} ${model.metrics.units}`],
                    [
                      'Mean / Median Slope',
                      model.metrics.calculable && model.metrics.mean_slope_deg !== null
                        ? `${model.metrics.mean_slope_deg}° / ${model.metrics.median_slope_deg ?? model.metrics.mean_slope_deg}°`
                        : 'Unavailable',
                    ],
                    [
                      'Max / p95 Slope',
                      model.metrics.calculable && model.metrics.max_slope_deg !== null
                        ? `${model.metrics.max_slope_deg}° / ${model.metrics.p95_slope_deg ?? model.metrics.max_slope_deg}°`
                        : 'Unavailable',
                    ],
                    [
                      `Roughness (${model.metrics.roughness_window ?? 3}×${model.metrics.roughness_window ?? 3} Mean/Max)`,
                      `${model.metrics.mean_roughness_m} / ${model.metrics.max_roughness_m} ${model.metrics.units}`,
                    ],
                    ['Terrain Quality Tier', model.metrics.quality_tier ?? 'STANDARD'],
                    ['Valid Raster Cells', `${model.metrics.valid_cells} cells (${model.metrics.valid_pct}% complete)`],
                    ['NoData %', `${model.metrics.nodata_pct}% (${model.metrics.nodata_cells} cells)`],
                    ['Registration Status', model.registration_status ?? 'UNREGISTERED'],
                    ['CRS / Units', `${model.dem.crs ?? 'None'} · ${model.metrics.units}`],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-slate-800 bg-[#040914] p-3.5">
                    <div className="font-mono-tech text-[10px] text-slate-400">{k}</div>
                    <div className="font-mono-tech mt-1 text-sm font-bold text-cyan-200">{v}</div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* =================================================================
              TAB 4: MODEL COMPARISON
          ================================================================== */}
          {activeTab === 'comparison' && (
            <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div>
                  <h3 className="font-display text-base font-bold text-white">Side-by-Side Terrain Comparison</h3>
                  <p className="font-mono-tech text-[11px] text-slate-400">
                    Compare DEM metadata, elevation map, slope map, and A1 hazard evidence honestly.
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2 font-mono-tech text-xs">
                  <select
                    value={compareLeft}
                    onChange={(e) => setCompareLeft(e.target.value as typeof compareLeft)}
                    className="rounded border border-slate-700 bg-[#040914] px-2.5 py-1.5 text-white"
                  >
                    <option value="elevation">Elevation Map</option>
                    <option value="slope">Slope Map</option>
                    <option value="dem">Original DEM Metadata</option>
                    <option value="a1">A1 Hazard Overlay</option>
                  </select>
                  <span className="text-slate-500">vs</span>
                  <select
                    value={compareRight}
                    onChange={(e) => setCompareRight(e.target.value as typeof compareRight)}
                    className="rounded border border-slate-700 bg-[#040914] px-2.5 py-1.5 text-white"
                  >
                    <option value="slope">Slope Map</option>
                    <option value="elevation">Elevation Map</option>
                    <option value="a1">A1 Hazard Overlay</option>
                    <option value="dem">Original DEM Metadata</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {[compareLeft, compareRight].map((pane, idx) => (
                  <div key={`${pane}-${idx}`} className="rounded-lg border border-slate-800 bg-[#03060d] p-4 space-y-2">
                    <div className="font-mono-tech text-xs font-bold uppercase text-cyan-300">
                      {pane === 'elevation'
                        ? 'Elevation Map'
                        : pane === 'slope'
                          ? 'Slope Map'
                          : pane === 'dem'
                            ? 'Source DEM Raster Metadata'
                            : 'A1 Hazard Overlay'}
                    </div>
                    {pane === 'elevation' && (
                      <img
                        src={model.image_data_urls?.elevation_map ?? model.image_urls.elevation_map}
                        alt="Elevation comparison"
                        className="max-h-80 w-full object-contain"
                      />
                    )}
                    {pane === 'slope' &&
                      (model.image_urls.slope_map ? (
                        <img
                          src={model.image_data_urls?.slope_map ?? model.image_urls.slope_map}
                          alt="Slope comparison"
                          className="max-h-80 w-full object-contain"
                        />
                      ) : (
                        <div className="rounded border border-amber-400/40 bg-amber-500/10 p-4 text-xs text-amber-200">
                          Slope map unavailable because horizontal pixel scale is unknown.
                        </div>
                      ))}
                    {pane === 'dem' && (
                      <pre className="overflow-auto font-mono-tech text-[11px] text-slate-300">
                        {JSON.stringify(model.dem, null, 2)}
                      </pre>
                    )}
                    {pane === 'a1' &&
                      (model.a1_integration.unaligned_a1_evidence ? (
                        <div className="space-y-2">
                          <img
                            src={
                              model.a1_integration.unaligned_a1_evidence.image_data_urls?.annotated ??
                              model.a1_integration.unaligned_a1_evidence.image_data_urls?.candidate_map ??
                              model.a1_integration.unaligned_a1_evidence.image_urls.annotated ??
                              model.a1_integration.unaligned_a1_evidence.image_urls.candidate_map
                            }
                            alt="A1 hazard overlay"
                            className="max-h-72 w-full object-contain"
                          />
                          <p className="font-mono-tech text-[10px] text-amber-300">
                            A1 hazard coordinates cannot currently be mapped to this DEM (uncalibrated 2D pixels).
                          </p>
                        </div>
                      ) : (
                        <div className="rounded border border-amber-400/40 bg-amber-500/10 p-4 text-xs text-amber-200">
                          {model.a1_integration.mapping_message}
                        </div>
                      ))}
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* =================================================================
              TAB 5: ANALYSIS REPORT
          ================================================================== */}
          {activeTab === 'report' && (
            <section className="rounded-xl border border-slate-800 bg-[#060d1e]/95 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div>
                  <h3 className="font-display text-base font-bold text-white">
                    A2 3D Terrain Reconstruction Report ({model.analysis_id})
                  </h3>
                  <p className="font-mono-tech text-[11px] text-slate-400">
                    Timestamp: {model.created_at} · Method: {model.reconstruction_method}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <a
                    href={a2Api.getReportDownloadUrl(model.analysis_id, 'markdown')}
                    download
                    className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/60 bg-cyan-500/15 px-3 py-1.5 font-mono-tech text-xs text-cyan-100 hover:bg-cyan-500/25"
                  >
                    <Download className="h-3.5 w-3.5" /> Markdown (.md)
                  </a>
                  <a
                    href={a2Api.getReportDownloadUrl(model.analysis_id, 'json')}
                    download
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-3 py-1.5 font-mono-tech text-xs text-slate-200 hover:border-cyan-400"
                  >
                    <Download className="h-3.5 w-3.5" /> JSON
                  </a>
                  <a
                    href={a2Api.getObjDownloadUrl(model.analysis_id)}
                    download
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#040914] px-3 py-1.5 font-mono-tech text-xs text-slate-200 hover:border-cyan-400"
                  >
                    <Box className="h-3.5 w-3.5" /> 3D Mesh (.obj)
                  </a>
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-violet-400/60 bg-violet-500/15 px-3 py-1.5 font-mono-tech text-xs text-violet-100 hover:bg-violet-500/25"
                  >
                    <Printer className="h-3.5 w-3.5" /> Export / Print PDF
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 text-xs lg:grid-cols-2">
                <div className="space-y-2.5 rounded-lg border border-slate-800 bg-[#03060d] p-4">
                  <div className="flex items-center gap-1.5 font-mono-tech text-[11px] font-bold text-cyan-300">
                    <FileText className="h-3.5 w-3.5" />
                    <span>RECONSTRUCTION, ELEVATION, SLOPE &amp; ROUGHNESS FINDINGS</span>
                  </div>
                  <div className="space-y-1 text-slate-300">
                    <div><strong>1. Analysis ID:</strong> {model.analysis_id} (Site {model.site_id})</div>
                    <div><strong>2. Source DEM:</strong> {model.dem.filename} ({model.dem.format}, CRS={model.dem.crs ?? 'None'})</div>
                    <div><strong>3. A1 Reference:</strong> {model.a1_integration.a1_analysis_id ?? 'None'} ({model.a1_integration.mapping_status})</div>
                    <div><strong>4. Dimensions:</strong> {model.metrics.raster_width}×{model.metrics.raster_height} px ({model.metrics.valid_pct}% valid)</div>
                    <div><strong>5. Elevation:</strong> {model.metrics.min_elevation_m} to {model.metrics.max_elevation_m} {model.metrics.units} (mean {model.metrics.mean_elevation_m})</div>
                    <div>
                      <strong>6. Slope:</strong>{' '}
                      {model.metrics.calculable
                        ? `Mean ${model.metrics.mean_slope_deg}°, Min ${model.metrics.min_slope_deg}°, Max ${model.metrics.max_slope_deg}°`
                        : 'Unavailable (scale unknown)'}
                    </div>
                    <div><strong>7. Surface Roughness:</strong> {model.metrics.mean_roughness_m} {model.metrics.units} ({model.metrics.roughness_method})</div>
                  </div>
                </div>

                <div className="space-y-2.5 rounded-lg border border-slate-800 bg-[#03060d] p-4">
                  <div className="flex items-center gap-1.5 font-mono-tech text-[11px] font-bold text-amber-300">
                    <Info className="h-3.5 w-3.5" />
                    <span>CANDIDATE SITES &amp; DATA LIMITATIONS</span>
                  </div>
                  <p className="text-slate-200">{model.a1_integration.mapping_message}</p>
                  <ul className="space-y-1 text-slate-400">
                    {model.limitations.map((lim, i) => (
                      <li key={i}>• {lim}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
