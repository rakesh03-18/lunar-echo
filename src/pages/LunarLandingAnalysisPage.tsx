import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  Eye,
  FolderOpen,
  Image as ImageIcon,
  Layers,
  Loader2,
  MapPin,
  Play,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import type { ConsoleSectionId } from '../data/consoleData';
import {
  a1Api,
  type A1HealthStatus,
  type A1UnifiedResult,
} from '../services/a1Api';

interface LunarLandingAnalysisPageProps {
  activeResult: A1UnifiedResult | null;
  onResultChange: (res: A1UnifiedResult | null) => void;
  onNavigateSection: (section: ConsoleSectionId) => void;
  onRefreshMissionData: () => Promise<void>;
}

interface StagedImage {
  file: File;
  previewUrl: string;
  width: number | null;
  height: number | null;
}

const PROGRESS_STEPS = [
  'Image uploaded',
  'A1 model loading',
  'Terrain analysis running',
  'Hazard detection completed',
  'Results ready',
] as const;

export function LunarLandingAnalysisPage({
  activeResult,
  onResultChange,
  onNavigateSection,
  onRefreshMissionData,
}: LunarLandingAnalysisPageProps) {
  const [staged, setStaged] = useState<StagedImage | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [minSeparationPx, setMinSeparationPx] = useState(16);
  const [aiProvider, setAiProvider] = useState<'gemini' | 'ollama'>('gemini');
  const [allowOllamaFallback, setAllowOllamaFallback] = useState(false);
  const [health, setHealth] = useState<A1HealthStatus | null>(null);

  const [analyzing, setAnalyzing] = useState(false);
  const [progressStep, setProgressStep] = useState<number>(-1);
  const [error, setError] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'side_by_side' | 'analysed' | 'original' | 'candidates'>('side_by_side');

  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    a1Api.getHealth().then(setHealth).catch(() => {});
  }, []);

  useEffect(() => {
    return () => {
      if (staged?.previewUrl) {
        URL.revokeObjectURL(staged.previewUrl);
      }
    };
  }, [staged]);

  const stageFile = (file: File) => {
    const ext = file.name.split('.').pop()?.toLowerCase() ?? '';
    if (!['jpg', 'jpeg', 'png', 'tif', 'tiff'].includes(ext)) {
      setError(`Unsupported format '.${ext}'. Supported formats: JPG, JPEG, PNG, and TIFF.`);
      return;
    }
    setError(null);
    onResultChange(null);
    setProgressStep(-1);

    const url = URL.createObjectURL(file);
    const probe = new window.Image();
    probe.onload = () => {
      setStaged({
        file,
        previewUrl: url,
        width: probe.naturalWidth,
        height: probe.naturalHeight,
      });
    };
    probe.onerror = () => {
      // TIFF may not render natively in Chrome preview; backend OpenCV still decodes it
      setStaged({
        file,
        previewUrl: url,
        width: null,
        height: null,
      });
    };
    probe.src = url;
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) stageFile(file);
    e.target.value = '';
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) stageFile(file);
  };

  const handleRemoveImage = () => {
    if (staged?.previewUrl) URL.revokeObjectURL(staged.previewUrl);
    setStaged(null);
    onResultChange(null);
    setProgressStep(-1);
    setError(null);
  };

  const handleAnalyse = async () => {
    if (!staged) return;
    setAnalyzing(true);
    setError(null);
    setProgressStep(0);

    const t1 = window.setTimeout(() => setProgressStep((s) => Math.max(s, 1)), 250);
    const t2 = window.setTimeout(() => setProgressStep((s) => Math.max(s, 2)), 700);

    try {
      const res = await a1Api.analyzeImageFile(staged.file, {
        minSeparationPx,
        aiProvider,
        allowOllamaFallback,
      });
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      setProgressStep(3);
      Promise.resolve(onRefreshMissionData()).catch(() => {});
      onResultChange(res);
      setProgressStep(4);
      setViewMode('side_by_side');
      a1Api.getHealth().then(setHealth).catch(() => {});
    } catch (err) {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      setProgressStep(-1);
      setError(err instanceof Error ? err.message : 'Failed to analyze lunar image.');
    } finally {
      setAnalyzing(false);
    }
  };

  const result = activeResult;

  return (
    <div className="space-y-6">
      {/* Main Mission Control Heading */}
      <section className="border border-slate-800 bg-[#060d1b] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="font-mono-tech text-[11px] tracking-[0.22em] text-cyan-300">
              MISSION CONTROL // A1 TERRAIN INTELLIGENCE ENTRYPOINT
            </p>
            <h2 className="font-display mt-1 text-2xl font-bold tracking-wide text-white sm:text-3xl">
              LUNAR SURFACE INTELLIGENCE
            </h2>
            <p className="mt-1.5 text-sm text-slate-300">
              Upload lunar imagery to detect surface hazards and identify potential landing zones.
            </p>
          </div>

          {health && (
            <div className="flex flex-col items-end gap-1.5 font-mono-tech text-[10px]">
              <span
                className={`border px-2.5 py-1 ${
                  health.yolo_model.model_available
                    ? 'border-cyan-400/50 bg-cyan-500/10 text-cyan-200'
                    : 'border-amber-400/50 bg-amber-500/10 text-amber-200'
                }`}
              >
                YOLO LUNAR MODEL: {health.yolo_model.status}
              </span>
              {health.gemini_api && (
                <span
                  className={`border px-2.5 py-1 ${
                    health.gemini_api.configured
                      ? 'border-emerald-400/50 bg-emerald-500/10 text-emerald-200'
                      : 'border-rose-400/50 bg-rose-500/10 text-rose-200'
                  }`}
                >
                  CLOUD GEMINI API: {health.gemini_api.status} · {health.gemini_api.model}
                </span>
              )}
              <span
                className={`border px-2.5 py-1 ${
                  health.ollama_vision.vision_available
                    ? 'border-violet-400/50 bg-violet-500/10 text-violet-200'
                    : 'border-slate-700 bg-[#040914] text-slate-300'
                }`}
              >
                OFFLINE OLLAMA VISION: {health.ollama_vision.status}
              </span>
            </div>
          )}
        </div>
      </section>

      {/* Large Central Upload Panel */}
      <section className="border border-cyan-500/35 bg-[#060d1b] p-5 sm:p-6">
        <input
          ref={fileInputRef}
          type="file"
          accept=".jpg,.jpeg,.png,.tif,.tiff"
          onChange={handleFileChange}
          className="hidden"
        />

        {!staged ? (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            className={`flex min-h-[290px] flex-col items-center justify-center border-2 border-dashed p-8 text-center transition ${
              dragActive
                ? 'border-cyan-400 bg-cyan-500/10'
                : 'border-slate-700 bg-[#040914] hover:border-cyan-500/50'
            }`}
          >
            <div className="flex h-14 w-14 items-center justify-center border border-cyan-400/40 bg-cyan-500/10">
              <Upload className="h-7 w-7 text-cyan-300" />
            </div>
            <h3 className="font-display mt-4 text-lg font-semibold text-white">
              Drag &amp; Drop Lunar Surface Imagery Here
            </h3>
            <p className="font-mono-tech mt-1 text-xs text-slate-400">
              SUPPORTED FORMATS: JPG, JPEG, PNG, AND TIFF (MAX {health?.max_upload_mb ?? 25} MB)
            </p>

            <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex cursor-pointer items-center gap-2 border border-slate-600 bg-[#060d1b] px-4 py-2.5 font-mono-tech text-xs font-semibold text-slate-100 transition hover:border-cyan-400"
              >
                <FolderOpen className="h-4 w-4 text-cyan-300" />
                Browse Files
              </button>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex cursor-pointer items-center gap-2 border border-cyan-400/60 bg-cyan-500/15 px-5 py-2.5 font-mono-tech text-xs font-semibold text-cyan-100 transition hover:bg-cyan-500/25"
              >
                <Upload className="h-4 w-4" />
                Upload Lunar Image
              </button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Image Preview */}
            <div className="border border-slate-800 bg-[#03060d] p-3 lg:col-span-7">
              <div className="mb-2 flex items-center justify-between font-mono-tech text-[10px] text-slate-400">
                <span>UPLOADED IMAGE PREVIEW</span>
                <span className="text-cyan-300">READY FOR A1 ANALYSIS</span>
              </div>
              <div className="flex min-h-[260px] items-center justify-center bg-[#02040a]">
                <img
                  src={staged.previewUrl}
                  alt={staged.file.name}
                  className="max-h-[360px] w-full object-contain"
                />
              </div>
            </div>

            {/* Metadata + Replace / Remove / Analyse Controls */}
            <div className="flex flex-col justify-between space-y-4 lg:col-span-5">
              <div className="space-y-3 border border-slate-800 bg-[#040914] p-4 font-mono-tech text-xs">
                <div className="text-[10px] tracking-wider text-cyan-300">
                  STAGED LUNAR IMAGERY DETAILS
                </div>
                <div className="space-y-1.5 text-[11px] text-slate-300">
                  <div>
                    FILE NAME: <strong className="break-all text-white">{staged.file.name}</strong>
                  </div>
                  <div>
                    FILE SIZE:{' '}
                    <strong className="text-cyan-200">
                      {(staged.file.size / 1024).toFixed(1)} KB
                    </strong>
                  </div>
                  <div>
                    DIMENSIONS:{' '}
                    <strong className="text-cyan-200">
                      {staged.width && staged.height
                        ? `${staged.width} × ${staged.height} px`
                        : 'Decoded on backend during analysis'}
                    </strong>
                  </div>
                </div>

                <div className="border-t border-slate-800 pt-3">
                  <div className="flex justify-between text-[10px] text-slate-400">
                    <span>CANDIDATE ZONE CLEARANCE</span>
                    <span className="text-cyan-300">{minSeparationPx} px</span>
                  </div>
                  <input
                    type="range"
                    min={4}
                    max={60}
                    step={2}
                    value={minSeparationPx}
                    onChange={(e) => setMinSeparationPx(Number(e.target.value))}
                    className="mt-1.5 w-full accent-cyan-400"
                  />
                </div>

                <div className="space-y-2 border-t border-slate-800 pt-3">
                  <div className="text-[10px] text-slate-400">TERRAIN EXPLANATION ENGINE</div>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      onClick={() => setAiProvider('gemini')}
                      className={`cursor-pointer border px-2.5 py-1.5 text-[10px] transition ${
                        aiProvider === 'gemini'
                          ? 'border-emerald-400 bg-emerald-500/15 text-emerald-100'
                          : 'border-slate-700 bg-[#060d1b] text-slate-400 hover:text-white'
                      }`}
                    >
                      CLOUD GEMINI API (DEMO)
                    </button>
                    <button
                      type="button"
                      onClick={() => setAiProvider('ollama')}
                      className={`cursor-pointer border px-2.5 py-1.5 text-[10px] transition ${
                        aiProvider === 'ollama'
                          ? 'border-violet-400 bg-violet-500/15 text-violet-100'
                          : 'border-slate-700 bg-[#060d1b] text-slate-400 hover:text-white'
                      }`}
                    >
                      LOCAL OLLAMA (OFFLINE)
                    </button>
                  </div>
                  {aiProvider === 'gemini' && (
                    <label className="flex cursor-pointer items-center gap-2 text-[10px] text-slate-300">
                      <input
                        type="checkbox"
                        checked={allowOllamaFallback}
                        onChange={(e) => setAllowOllamaFallback(e.target.checked)}
                        className="accent-cyan-400"
                      />
                      <span>Fall back to local Ollama if Gemini API is unreachable</span>
                    </label>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap gap-2.5">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={analyzing}
                  className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 border border-slate-700 bg-[#040914] px-3 py-2 font-mono-tech text-xs text-slate-200 hover:border-cyan-400 disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Replace Image
                </button>
                <button
                  type="button"
                  onClick={handleRemoveImage}
                  disabled={analyzing}
                  className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 border border-slate-700 bg-[#040914] px-3 py-2 font-mono-tech text-xs text-rose-300 hover:border-rose-400 disabled:opacity-50"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Remove Image
                </button>
              </div>

              <button
                type="button"
                disabled={analyzing}
                onClick={() => void handleAnalyse()}
                className="flex w-full cursor-pointer items-center justify-center gap-2 border border-violet-400/75 bg-violet-500/25 px-5 py-3.5 font-mono-tech text-sm font-bold tracking-wider text-white transition hover:bg-violet-500/35 disabled:opacity-50"
              >
                {analyzing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                <span>{analyzing ? 'ANALYSING LUNAR SURFACE...' : 'ANALYSE LUNAR SURFACE'}</span>
              </button>
            </div>
          </div>
        )}

        {/* Step-by-step Processing Indicator */}
        {(analyzing || progressStep >= 0) && (
          <div className="mt-5 grid grid-cols-2 gap-2 border-t border-slate-800 pt-4 sm:grid-cols-5">
            {PROGRESS_STEPS.map((label, idx) => {
              const done = progressStep > idx || (!analyzing && progressStep === 4);
              const active = analyzing && progressStep === idx;
              return (
                <div
                  key={label}
                  className={`flex items-center gap-2 border px-2.5 py-2 font-mono-tech text-[10px] ${
                    done
                      ? 'border-cyan-500/50 bg-cyan-500/10 text-cyan-200'
                      : active
                        ? 'border-violet-400 bg-violet-500/15 text-white'
                        : 'border-slate-800 bg-[#040914] text-slate-500'
                  }`}
                >
                  {active ? (
                    <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-violet-300" />
                  ) : (
                    <CheckCircle2
                      className={`h-3.5 w-3.5 shrink-0 ${done ? 'text-cyan-300' : 'text-slate-600'}`}
                    />
                  )}
                  <span>{label}</span>
                </div>
              );
            })}
          </div>
        )}

        {error && (
          <div className="mt-4 flex items-start gap-2.5 border border-rose-500/50 bg-rose-500/10 p-3 text-xs text-rose-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
            <span>{error}</span>
          </div>
        )}
      </section>

      {/* ANALYSIS RESULTS — ONLY DISPLAYED AFTER ACTUAL EXECUTION */}
      {result && (
        <>
          {/* Active Analysis Mode & Honest YOLO / Gemini Status Banner */}
          <div
            className={`border p-4 text-xs ${
              result.yolo_inference_ran
                ? 'border-cyan-500/45 bg-cyan-500/10 text-cyan-100'
                : 'border-amber-400/50 bg-amber-500/10 text-amber-100'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 font-mono-tech text-[11px] font-bold">
              <div className="flex flex-wrap items-center gap-2">
                <span className="border border-cyan-400/60 bg-cyan-500/20 px-2.5 py-0.5 text-cyan-100">
                  ACTIVE MODE: {result.analysis_mode || result.detection_mode}
                </span>
                <span>
                  YOLO DETECTOR: {result.yolo_model.status}
                  {result.yolo_inference_ran && result.yolo_model.model_name
                    ? ` (${result.yolo_model.model_name})`
                    : ''}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-slate-300">ID: {result.analysis_id}</span>
                <a
                  href={a1Api.getReportDownloadUrl(result.analysis_id, 'markdown')}
                  download
                  className="inline-flex items-center gap-1 border border-cyan-400/60 bg-cyan-500/20 px-2.5 py-1 text-[10px] text-cyan-100 hover:bg-cyan-500/30"
                >
                  <Download className="h-3 w-3" /> Download Report (.md)
                </a>
                <a
                  href={a1Api.getReportDownloadUrl(result.analysis_id, 'json')}
                  download
                  className="inline-flex items-center gap-1 border border-slate-600 bg-[#040914] px-2.5 py-1 text-[10px] text-slate-200 hover:border-cyan-400"
                >
                  <Download className="h-3 w-3" /> JSON
                </a>
              </div>
            </div>
            <p className="mt-1.5 opacity-90">{result.yolo_model.note}</p>
            {!result.yolo_inference_ran && (
              <p className="font-mono-tech mt-1 text-[10px] text-amber-200">
                Expected weights path: {result.yolo_model.expected_path} · Expected classes:{' '}
                {(result.yolo_model.expected_classes ?? ['Crater', 'Boulder', 'Rock', 'Surface Hazard']).join(', ')}
                {health?.training_pipeline && (
                  <>
                    {' '}
                    · Training dataset: {health.training_pipeline.verified_images} human-verified image(s)
                  </>
                )}
              </p>
            )}
          </div>

          {/* Original vs Analysed Image Display */}
          <section className="space-y-4 border border-slate-800 bg-[#060d1b] p-5 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
              <div>
                <h3 className="font-display text-xl font-bold text-white">
                  A1 VISUAL HAZARD OVERLAY &amp; CANDIDATE REGIONS
                </h3>
                <p className="font-mono-tech text-[11px] text-slate-400">
                  {result.image_info.filename} · {result.image_info.width} × {result.image_info.height} px
                </p>
              </div>

              <div className="flex flex-wrap gap-2">
                {(
                  [
                    ['side_by_side', 'Side by Side'],
                    ['analysed', 'Analysed Overlay'],
                    ['candidates', 'Candidate Map'],
                    ['original', 'Original Only'],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setViewMode(key)}
                    className={`inline-flex cursor-pointer items-center gap-1.5 border px-3 py-1.5 font-mono-tech text-[11px] ${
                      viewMode === key
                        ? 'border-cyan-400 bg-cyan-500/20 text-cyan-100'
                        : 'border-slate-700 bg-[#040914] text-slate-400 hover:text-white'
                    }`}
                  >
                    <Eye className="h-3 w-3" />
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {/* Visual Legend */}
            <div className="flex flex-wrap items-center gap-4 border border-slate-800 bg-[#040914] px-4 py-2.5 font-mono-tech text-[11px]">
              <span className="text-slate-400">ANNOTATION LEGEND:</span>
              <span className="inline-flex items-center gap-1.5 text-rose-300">
                <span className="h-3 w-3 bg-[#ef4444]" /> Red: High-Severity Hazard
              </span>
              <span className="inline-flex items-center gap-1.5 text-orange-300">
                <span className="h-3 w-3 bg-[#f97316]" /> Orange: Moderate Hazard
              </span>
              <span className="inline-flex items-center gap-1.5 text-yellow-300">
                <span className="h-3 w-3 bg-[#eab308]" /> Yellow: Low-Severity Concern
              </span>
              <span className="inline-flex items-center gap-1.5 text-emerald-300">
                <span className="h-3 w-3 bg-[#22c55e]" /> Green: Preliminary Candidate Regions
              </span>
              <span className="text-[10px] text-slate-400">
                (Dashed outlines = GEMINI VISUAL ESTIMATES · Solid boxes = YOLO Detections)
              </span>
            </div>

            {viewMode === 'side_by_side' ? (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="border border-slate-800 bg-[#03060d] p-3">
                  <div className="mb-2 font-mono-tech text-[10px] text-slate-400">
                    ORIGINAL UPLOADED IMAGE
                  </div>
                  <img
                    src={result.image_data_urls?.original ?? staged?.previewUrl ?? result.image_urls.original}
                    alt="Original uploaded lunar image"
                    className="max-h-[440px] w-full object-contain"
                  />
                </div>
                <div className="border border-cyan-500/35 bg-[#03060d] p-3">
                  <div className="mb-2 font-mono-tech text-[10px] text-cyan-300">
                    ANALYSED IMAGE (HAZARDS + CANDIDATE ZONES)
                  </div>
                  <img
                    src={
                      result.image_data_urls?.candidate_map ??
                      result.image_data_urls?.annotated ??
                      result.image_urls.candidate_map
                    }
                    alt="Analysed lunar image with bounding boxes and candidate zones"
                    className="max-h-[440px] w-full object-contain"
                  />
                </div>
              </div>
            ) : (
              <div className="border border-slate-800 bg-[#03060d] p-3">
                <img
                  src={
                    viewMode === 'original'
                      ? (result.image_data_urls?.original ?? staged?.previewUrl ?? result.image_urls.original)
                      : viewMode === 'analysed'
                        ? (result.image_data_urls?.hazard_overlay ?? result.image_urls.hazard_overlay)
                        : (result.image_data_urls?.candidate_map ??
                          result.image_data_urls?.annotated ??
                          result.image_urls.candidate_map)
                  }
                  alt="Lunar surface view"
                  className="mx-auto max-h-[520px] w-full object-contain"
                />
              </div>
            )}
          </section>

          {/* TERRAIN ANALYSIS SUMMARY + AI TERRAIN EXPLANATION */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* TERRAIN ANALYSIS SUMMARY */}
            <section className="space-y-4 border border-slate-800 bg-[#060d1b] p-5 lg:col-span-6">
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <h3 className="font-display text-lg font-bold text-white">
                  TERRAIN ANALYSIS SUMMARY
                </h3>
                <button
                  type="button"
                  onClick={() => onNavigateSection('a1')}
                  className="inline-flex cursor-pointer items-center gap-1 font-mono-tech text-[11px] text-cyan-300 hover:underline"
                >
                  Open Detailed A1 View <ArrowRight className="h-3 w-3" />
                </button>
              </div>

              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                <div className="border border-slate-800 bg-[#040914] p-3">
                  <span className="font-mono-tech block text-[10px] text-slate-400">
                    {result.yolo_inference_ran ? 'YOLO DETECTIONS' : 'GEMINI HAZARD NOTES'}
                  </span>
                  <span className="font-display text-2xl font-bold text-white">
                    {result.summary.total_hazards}
                  </span>
                </div>
                <div className="border border-slate-800 bg-[#040914] p-3">
                  <span className="font-mono-tech block text-[10px] text-slate-400">CRATERS</span>
                  <span className="font-display text-2xl font-bold text-rose-300">
                    {result.summary.crater_count}
                  </span>
                </div>
                <div className="border border-slate-800 bg-[#040914] p-3">
                  <span className="font-mono-tech block text-[10px] text-slate-400">BOULDERS &amp; ROCKS</span>
                  <span className="font-display text-2xl font-bold text-orange-300">
                    {result.summary.boulder_count + (result.summary.rock_count ?? 0)}
                  </span>
                </div>
                <div className="border border-slate-800 bg-[#040914] p-3">
                  <span className="font-mono-tech block text-[10px] text-slate-400">OTHER HAZARDS</span>
                  <span className="font-display text-2xl font-bold text-cyan-300">
                    {result.summary.other_hazard_count}
                  </span>
                </div>
                <div className="border border-slate-800 bg-[#040914] p-3">
                  <span className="font-mono-tech block text-[10px] text-slate-400">YOLO CONFIDENCE</span>
                  <span className="font-display text-lg font-bold text-violet-300">
                    {result.yolo_inference_ran && result.summary.detection_confidence !== null
                      ? `${Math.round(result.summary.detection_confidence * 100)}%`
                      : 'N/A (No YOLO)'}
                  </span>
                </div>
                <div className="border border-slate-800 bg-[#040914] p-3">
                  <span className="font-mono-tech block text-[10px] text-slate-400">PROCESSING TIME</span>
                  <span className="font-display text-2xl font-bold text-emerald-300">
                    {Math.round(result.summary.processing_time_ms)} <span className="text-xs">ms</span>
                  </span>
                </div>
              </div>

              <div>
                <h4 className="font-mono-tech text-[10px] tracking-wider text-cyan-300">
                  TERRAIN OBSERVATIONS
                </h4>
                <ul className="mt-1.5 space-y-1.5 text-xs text-slate-300">
                  {result.summary.terrain_observations.map((obs, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1 w-1 shrink-0 bg-cyan-400" />
                      <span>{obs}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <h4 className="font-mono-tech text-[10px] tracking-wider text-amber-300">
                  POTENTIAL LANDING CONCERNS
                </h4>
                <ul className="mt-1.5 space-y-1.5 text-xs text-slate-300">
                  {result.summary.landing_concerns.map((con, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1 w-1 shrink-0 bg-amber-400" />
                      <span>{con}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </section>

            {/* AI TERRAIN EXPLANATION (Cloud Gemini / Offline Ollama Fallback) */}
            <section className="space-y-4 border border-violet-500/35 bg-[#060d1b] p-5 lg:col-span-6">
              {(() => {
                const aiExp = result.ai_explanation;
                const isGemini = aiExp ? aiExp.provider === 'gemini_cloud' : false;
                const activeAvailable = aiExp
                  ? aiExp.available && Boolean(aiExp.explanation || aiExp.sections)
                  : Boolean(result.ollama_vision.vision_available && result.ollama_vision.explanation);
                const statusBadge = aiExp ? aiExp.status : result.ollama_vision.status;
                const sections = aiExp?.sections;

                const sectionRows: Array<[string, string | undefined]> = [
                  ['VISIBLE CRATERS', sections?.visible_craters],
                  ['VISIBLE BOULDERS & ROCKS', sections?.visible_boulders_and_rocks],
                  ['SURFACE IRREGULARITIES', sections?.surface_irregularities],
                  ['POTENTIAL LANDING CONCERNS', sections?.potential_landing_concerns],
                  ['AREAS FOR FURTHER INSPECTION', sections?.areas_for_further_inspection],
                  ['CANDIDATE REGIONS COMMENTARY', sections?.candidate_regions_commentary],
                  ['2D IMAGE LIMITATIONS', sections?.image_limitations],
                ];
                const populatedRows = sectionRows.filter(([, text]) => Boolean(text && text.trim()));

                return (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                      <div className="flex items-center gap-2">
                        <Sparkles className="h-4 w-4 text-violet-300" />
                        <h3 className="font-display text-lg font-bold text-white">
                          AI TERRAIN EXPLANATION
                        </h3>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 font-mono-tech text-[10px]">
                        {aiExp && (
                          <span
                            className={`border px-2 py-0.5 ${
                              isGemini
                                ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200'
                                : 'border-violet-400/50 bg-violet-500/15 text-violet-200'
                            }`}
                          >
                            {isGemini ? 'CLOUD GEMINI API (INTERNET)' : 'OFFLINE LOCAL OLLAMA'}
                          </span>
                        )}
                        <span
                          className={`border px-2.5 py-0.5 ${
                            activeAvailable
                              ? 'border-cyan-400/40 bg-cyan-500/10 text-cyan-200'
                              : 'border-rose-400/50 bg-rose-500/10 text-rose-200'
                          }`}
                        >
                          {statusBadge}
                        </span>
                      </div>
                    </div>

                    {activeAvailable ? (
                      <div className="space-y-3">
                        <div className="font-mono-tech flex flex-wrap items-center gap-3 text-[10px] text-cyan-300">
                          <span>
                            MODEL: {aiExp ? aiExp.model : result.ollama_vision.active_vision_model}
                          </span>
                          {(aiExp?.duration_ms ?? result.ollama_vision.duration_ms) !== null && (
                            <span>
                              LATENCY: {aiExp?.duration_ms ?? result.ollama_vision.duration_ms} ms
                            </span>
                          )}
                          <span>
                            YOLO INFERENCE: {result.yolo_inference_ran ? 'ACTIVE' : 'NOT INSTALLED (UNVALIDATED CV)'}
                          </span>
                        </div>

                        {aiExp?.used_offline_fallback && aiExp.message && (
                          <div className="border border-amber-400/40 bg-amber-500/10 px-3 py-2 font-mono-tech text-[10px] text-amber-200">
                            {aiExp.message}
                          </div>
                        )}

                        {(() => {
                          const gReport = aiExp?.structured_report;
                          if (gReport) {
                            return (
                              <div className="space-y-3">
                                <div className="border border-cyan-500/30 bg-[#040914] p-3.5 text-sm leading-relaxed text-slate-100">
                                  <div className="font-mono-tech mb-1 text-[10px] text-cyan-300">
                                    TERRAIN SUMMARY
                                  </div>
                                  {gReport.terrain_summary}
                                </div>

                                {gReport.visible_features.length > 0 && (
                                  <div className="border border-slate-800 bg-[#040914] p-3">
                                    <div className="font-mono-tech mb-1.5 text-[10px] text-violet-300">
                                      VISIBLE FEATURES
                                    </div>
                                    <div className="flex flex-wrap gap-1.5">
                                      {gReport.visible_features.map((feat, idx) => (
                                        <span
                                          key={idx}
                                          className="border border-slate-700 bg-[#060d1b] px-2 py-0.5 text-[11px] text-slate-200"
                                        >
                                          {feat}
                                        </span>
                                      ))}
                                    </div>
                                  </div>
                                )}

                                {gReport.hazards.length > 0 && (
                                  <div className="border border-slate-800 bg-[#040914] p-3">
                                    <div className="font-mono-tech mb-2 flex items-center justify-between text-[10px] text-amber-300">
                                      <span>GEMINI VISUAL ESTIMATES (APPROXIMATE REGIONS — NOT YOLO BOXES)</span>
                                      <span>{gReport.hazards.length} ITEM(S)</span>
                                    </div>
                                    <div className="space-y-2">
                                      {gReport.hazards.map((hz, idx) => (
                                        <div
                                          key={idx}
                                          className="border border-slate-800/90 bg-[#060d1b] p-2.5 text-xs"
                                        >
                                          <div className="flex flex-wrap items-center justify-between gap-2 font-mono-tech text-[10px]">
                                            <span className="font-bold uppercase text-white">
                                              {hz.type} · {hz.approximate_image_region}
                                            </span>
                                            <span
                                              className={`border px-1.5 py-0.5 uppercase ${
                                                hz.severity === 'high'
                                                  ? 'border-rose-400/60 bg-rose-500/15 text-rose-200'
                                                  : hz.severity === 'medium'
                                                    ? 'border-orange-400/60 bg-orange-500/15 text-orange-200'
                                                    : 'border-yellow-400/60 bg-yellow-500/15 text-yellow-200'
                                              }`}
                                            >
                                              {hz.severity}
                                              {hz.confidence !== null && hz.confidence !== undefined
                                                ? ` · ${Math.round(hz.confidence * 100)}%`
                                                : ''}
                                            </span>
                                          </div>
                                          <p className="mt-1 text-slate-300">{hz.description}</p>
                                        </div>
                                      ))}
                                    </div>
                                  </div>
                                )}

                                {gReport.candidate_regions.length > 0 && (
                                  <div className="border border-slate-800 bg-[#040914] p-3">
                                    <div className="font-mono-tech mb-1 text-[10px] text-emerald-300">
                                      GEMINI LESS-HAZARDOUS REGION NOTES
                                    </div>
                                    <ul className="space-y-1 text-xs text-slate-200">
                                      {gReport.candidate_regions.map((cr, idx) => (
                                        <li key={idx}>• {cr}</li>
                                      ))}
                                    </ul>
                                  </div>
                                )}
                              </div>
                            );
                          }
                          if (populatedRows.length > 0) {
                            return (
                              <div className="space-y-2.5">
                                {sections?.summary_text && (
                                  <div className="border border-cyan-500/30 bg-[#040914] p-3 text-sm leading-relaxed text-slate-100">
                                    {sections.summary_text}
                                  </div>
                                )}
                                <div className="grid grid-cols-1 gap-2.5">
                                  {populatedRows.map(([heading, content]) => (
                                    <div key={heading} className="border border-slate-800 bg-[#040914] p-3">
                                      <div className="font-mono-tech text-[10px] tracking-wider text-violet-300">
                                        {heading}
                                      </div>
                                      <p className="mt-1 text-xs leading-relaxed text-slate-200">
                                        {content}
                                      </p>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            );
                          }
                          return (
                            <div className="whitespace-pre-wrap border border-slate-800 bg-[#040914] p-4 text-sm leading-relaxed text-slate-100">
                              {aiExp?.explanation ?? result.ollama_vision.explanation}
                            </div>
                          );
                        })()}

                        {result.combined_comparison && (
                          <div className="space-y-2 border border-cyan-500/40 bg-cyan-500/5 p-3.5 text-xs">
                            <div className="font-mono-tech text-[10px] font-bold text-cyan-200">
                              COMBINED GEMINI + YOLO COMPARISON
                            </div>
                            <p className="text-slate-200">{result.combined_comparison.summary}</p>
                            {result.combined_comparison.agreements.length > 0 && (
                              <div className="text-[11px] text-emerald-200">
                                Agreements: {result.combined_comparison.agreements.join(' | ')}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="space-y-3 border border-amber-400/45 bg-amber-500/10 p-4 text-xs text-amber-100">
                        <div className="font-mono-tech text-[11px] font-bold">
                          AI TERRAIN EXPLANATION UNAVAILABLE ({aiExp?.error_code || statusBadge})
                        </div>
                        <p>{aiExp?.message || result.ollama_vision.message}</p>
                        <p className="font-mono-tech text-[10px] text-cyan-200">
                          Image detection metrics and preliminary candidate zones above remain preserved from local Python processing. No AI commentary was fabricated.
                        </p>
                        {!isGemini && (
                          <div className="space-y-1 border-t border-amber-400/30 pt-2.5 font-mono-tech text-[10px]">
                            <div>
                              INSTALLED OLLAMA MODELS:{' '}
                              <strong className="text-white">
                                {result.ollama_vision.installed_models.join(', ') || 'None'}
                              </strong>
                            </div>
                            {result.ollama_vision.disk_free_gb !== null && (
                              <div>
                                FREE DISK SPACE:{' '}
                                <strong className="text-cyan-200">{result.ollama_vision.disk_free_gb} GB</strong>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </>
                );
              })()}

              <div className="border border-slate-800 bg-[#040914] p-3 text-xs text-slate-400">
                <div className="font-mono-tech mb-1 text-[10px] text-slate-300">
                  ANALYSIS LIMITATIONS
                </div>
                <ul className="space-y-1">
                  {result.limitations.map((lim, i) => (
                    <li key={i}>• {lim}</li>
                  ))}
                </ul>
              </div>
            </section>
          </div>

          {/* INITIAL LANDING ZONE IDENTIFICATION */}
          <section className="space-y-4 border border-slate-800 bg-[#060d1b] p-5 sm:p-6">
            <div className="flex flex-wrap items-end justify-between gap-3 border-b border-slate-800 pb-4">
              <div>
                <p className="font-mono-tech text-[10px] tracking-[0.18em] text-emerald-300">
                  PRELIMINARY IMAGE-BASED CANDIDATE REGIONS // PIXEL COORDINATES ONLY
                </p>
                <h3 className="font-display mt-1 text-xl font-bold text-white">
                  INITIAL CANDIDATE LANDING ZONES
                </h3>
              </div>
              <button
                type="button"
                onClick={() => onNavigateSection('a2')}
                className="inline-flex cursor-pointer items-center gap-1.5 border border-cyan-400/50 bg-cyan-500/15 px-3.5 py-2 font-mono-tech text-xs text-cyan-200 hover:bg-cyan-500/25"
              >
                <Layers className="h-3.5 w-3.5" />
                Continue to Connected A2–A7 Workflow →
              </button>
            </div>

            {result.zone_search_meta.insufficiency_reason && (
              <div className="border border-amber-400/45 bg-amber-500/10 p-3 text-xs text-amber-200">
                {result.zone_search_meta.insufficiency_reason}
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {result.initial_candidates.map((cand) => (
                <article
                  key={cand.name}
                  className="flex flex-col justify-between border border-emerald-500/40 bg-[#040914] p-4"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <h4 className="font-display text-base font-bold text-white">{cand.name}</h4>
                      <span className="font-mono-tech border border-emerald-400/50 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-300">
                        {cand.suitability_classification}
                      </span>
                    </div>

                    <div className="space-y-1.5 font-mono-tech text-xs text-slate-300">
                      <div className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 text-emerald-400" />
                        <span>
                          Pixel Coords: ({cand.center_px[0]}, {cand.center_px[1]}) px · r={cand.radius_px}px
                        </span>
                      </div>
                      <div>
                        Nearby Hazards:{' '}
                        <strong className="text-amber-300">
                          {cand.nearby_yolo_hazards !== null && cand.nearby_yolo_hazards !== undefined
                            ? `${cand.nearby_yolo_hazards} YOLO detection(s)`
                            : `${cand.nearby_hazard_count} texture cluster(s) (YOLO not installed)`}
                        </strong>
                      </div>
                      <div>
                        Estimated Pixel Separation:{' '}
                        <strong className="text-cyan-300">{cand.nearest_hazard_px} px</strong>
                      </div>
                      {cand.selection_reasons && cand.selection_reasons.length > 0 && (
                        <div className="pt-1 font-sans text-[11px] text-slate-300">
                          <span className="font-mono-tech text-[10px] text-emerald-300">SELECTION REASONS:</span>
                          <ul className="mt-0.5 space-y-0.5">
                            {cand.selection_reasons.slice(0, 3).map((r, ri) => (
                              <li key={ri}>• {r}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {cand.missing_terrain_info && cand.missing_terrain_info.length > 0 && (
                        <div className="pt-1 font-sans text-[11px] text-amber-200/90">
                          <span className="font-mono-tech text-[10px] text-amber-300">MISSING DATA:</span>{' '}
                          {cand.missing_terrain_info.join('; ')}
                        </div>
                      )}
                    </div>
                  </div>

                  <p className="mt-3 border-t border-slate-800 pt-2.5 font-mono-tech text-[10px] text-slate-500">
                    {cand.note}
                  </p>
                </article>
              ))}
            </div>
          </section>
        </>
      )}

      {!staged && !result && (
        <div className="border border-slate-800/80 bg-[#040914] px-4 py-3 font-mono-tech text-[11px] text-slate-400">
          <ImageIcon className="mr-2 inline h-3.5 w-3.5 text-cyan-400" />
          Upload a lunar surface image above and click <strong className="text-white">ANALYSE LUNAR SURFACE</strong> to run A1 hazard detection and initial landing-zone identification.
        </div>
      )}
    </div>
  );
}
