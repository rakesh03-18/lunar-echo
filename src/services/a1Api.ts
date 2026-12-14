const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api';

export interface A1GeminiStatus {
  configured: boolean;
  provider: string;
  model: string;
  requires_internet: boolean;
  status: string;
  message: string;
}

export interface A1AiExplanationSections {
  visible_craters?: string;
  visible_boulders_and_rocks?: string;
  surface_irregularities?: string;
  potential_landing_concerns?: string;
  areas_for_further_inspection?: string;
  image_limitations?: string;
  candidate_regions_commentary?: string;
  summary_text?: string;
}

export interface GeminiHazardItem {
  category?: 'Crater' | 'Boulder' | 'Rock' | 'Surface Hazard' | string;
  type: string;
  description: string;
  severity: 'low' | 'medium' | 'high' | string;
  approximate_image_region: string;
  box_2d?: [number, number, number, number] | null;
  confidence: number | null;
}

export interface GeminiStructuredReport {
  is_lunar_surface?: boolean;
  terrain_summary: string;
  visible_features: string[];
  landing_suitability_insights?: string[];
  key_risks?: string[];
  hazards: GeminiHazardItem[];
  candidate_regions: string[];
  limitations: string[];
}

export interface A1ServiceStatuses {
  gemini_vision: 'Online' | 'Offline' | 'Error' | string;
  yolo_detector: 'Model Installed' | 'Model Missing' | 'Error' | string;
  combined_analysis: 'Ready' | 'Partial' | 'Failed' | string;
}

export interface A1PipelineStep {
  key: string;
  label: string;
  status: 'Pending' | 'Running' | 'Completed' | 'Failed' | 'Unavailable' | 'Ready' | 'Partial' | string;
}

export interface CombinedComparison {
  mode: string;
  yolo_total_boxes: number;
  gemini_hazard_notes: number;
  agreements: string[];
  gemini_only_observations: string[];
  yolo_only_detections: string[];
  summary: string;
}

export interface TrainingPipelineStatus {
  dataset_initialized: boolean;
  dataset_ready: boolean;
  verified_images: number;
  split_counts: { train: number; val: number; test: number };
  class_distribution: Record<string, number>;
  cli_entrypoint?: string;
  note?: string;
}

export interface A1AiExplanation {
  provider: 'gemini_cloud' | 'ollama_local' | string;
  available: boolean;
  status: string;
  model: string | null;
  requires_internet: boolean;
  duration_ms: number | null;
  error_code: string | null;
  message: string;
  structured_report?: GeminiStructuredReport | null;
  sections?: A1AiExplanationSections | null;
  explanation: string | null;
  used_offline_fallback?: boolean;
}

export interface A1HealthStatus {
  status: string;
  service_statuses?: A1ServiceStatuses;
  yolo_model: {
    status: string;
    model_available: boolean;
    compatible?: boolean;
    model_name: string | null;
    expected_path: string;
    expected_classes?: string[];
    detected_classes?: string[];
    architecture?: string | null;
    training_report_available?: boolean;
    note: string;
  };
  gemini_api?: A1GeminiStatus;
  training_pipeline?: TrainingPipelineStatus;
  ollama_vision: {
    ollama_running: boolean;
    vision_available: boolean;
    status: string;
    installed_models: string[];
    vision_models: string[];
    active_vision_model: string | null;
    text_model_available: boolean;
    disk_free_gb: number | null;
    recommended_vision_model: string;
    install_command: string | null;
    storage_requirement: string | null;
    message: string;
  };
  max_upload_mb: number;
  supported_formats: string[];
}

export interface A1CandidateRegion {
  name: string;
  center_px: [number, number];
  normalized_center?: [number, number];
  bbox_px: [number, number, number, number];
  radius_px: number;
  nearby_yolo_hazards?: number | null;
  nearby_hazard_count: number;
  inside_hazard_count: number;
  nearest_hazard_px: number;
  clearance_basis?: string;
  shadow_pct?: number;
  roughness_pct?: number;
  suitability_level?: 'High' | 'Moderate' | 'Low' | string;
  suitability_classification: string;
  status?: string;
  selection_reasons?: string[];
  missing_terrain_info?: string[];
  validation?: {
    candidate_id: string;
    checks: Record<string, boolean | null>;
    decision: string;
    reasons: string[];
  };
  note: string;
}

export interface A1DetectionItem {
  id: string;
  detection_id?: string;
  class_id?: number;
  class_name?: string;
  kind: string;
  label: string;
  severity: string;
  bbox?: {
    x_min: number;
    y_min: number;
    x_max: number;
    y_max: number;
  };
  bbox_px: [number, number, number, number];
  normalized_bbox?:
    | [number, number, number, number]
    | { x_min: number; y_min: number; x_max: number; y_max: number };
  center_px: [number, number];
  normalized_center: [number, number];
  diameter_px: number;
  diameter_m: number | null;
  confidence: number | null;
  confidence_available?: boolean;
  source?: string;
  detection_source?: string;
  detector?: string;
  model_version?: string | null;
  tile_id?: string | null;
  scale?: number;
  scale_type?: string;
  image_width?: number;
  image_height?: number;
  segmentation_available?: boolean;
  segmentation_mask_ref?: string | null;
  segmentation_mask?: Array<[number, number]> | null;
  verification_status?: string;
  uncertain?: boolean;
  uncertainty_reasons?: string[];
  review_required?: boolean;
  human_review?: {
    review_status: string;
    reviewer_label?: string | null;
    corrected_bbox?: { x_min: number; y_min: number; x_max: number; y_max: number } | null;
    notes?: string;
    reviewer?: string;
    reviewed_at?: string;
  } | null;
  attributes?: Record<string, unknown>;
  approximate_image_region?: string;
  observation?: string;
}

export interface A1UnifiedResult {
  schema_version?: string;
  analysis_id: string;
  artifact_id: string;
  status: string;
  created_at: string;
  image?: {
    image_id: string;
    original_filename: string;
    width: number;
    height: number;
    format: string;
    orientation: string;
    channels: number;
    sha256: string;
  };
  model_status?: {
    yolo_available: boolean;
    yolo_model_name: string | null;
    yolo_model_version: string | null;
    lunar_trained: boolean;
    gemini_available: boolean;
    segmentation_available: boolean;
    device?: string;
  };
  inference?: {
    mode: 'standard' | 'high_recall' | string;
    tiling_enabled: boolean;
    tile_size: number;
    tile_overlap: number;
    multi_scale_enabled: boolean;
    preprocessing: string[];
    processing_time_ms: number;
    tiles_processed: number;
  };
  image_info: {
    filename: string;
    width: number;
    height: number;
    original_width: number;
    original_height: number;
    size_bytes: number;
    sha256?: string;
    format?: string;
  };
  image_urls: {
    original: string;
    hazard_overlay: string;
    candidate_map: string;
    annotated?: string;
    segmentation: string;
  };
  image_data_urls?: {
    original?: string | null;
    hazard_overlay?: string | null;
    candidate_map?: string | null;
    annotated?: string | null;
    segmentation?: string | null;
  };
  yolo_model: A1HealthStatus['yolo_model'];
  analysis_mode?: string;
  is_lunar_surface?: boolean;
  service_statuses?: A1ServiceStatuses;
  pipeline_steps?: A1PipelineStep[];
  yolo_inference_ran?: boolean;
  hazard_detection_validated?: boolean;
  detection_mode: string;
  gemini_hazards?: GeminiHazardItem[];
  combined_comparison?: CombinedComparison | null;
  summary: {
    total_detections?: number;
    total_major_hazards?: number;
    small_hazards?: number;
    total_hazards: number;
    yolo_total_hazards?: number | null;
    total_yolo_detections?: number;
    total_gemini_observations?: number;
    gemini_hazard_count?: number;
    crater_count: number;
    boulder_count: number;
    rock_count?: number;
    surface_hazard_count?: number;
    other_hazard_count: number;
    uncertain_count?: number;
    uncertain_features?: number;
    preliminary_candidate_regions?: number;
    rejected_candidate_regions?: number;
    high_confidence_count?: number;
    duplicate_count_removed?: number;
    tiles_processed?: number;
    detection_confidence: number | null;
    processing_time_ms: number;
    a1_inference_time_ms: number;
    terrain_observations: string[];
    landing_concerns: string[];
    by_class?: Record<string, number>;
    by_source?: Record<string, number>;
  };
  exclusion_zones?: Array<{
    detection_id?: string | null;
    class_name: string;
    label?: string;
    source: string;
    is_major?: boolean;
    hazard_bbox: { x_min: number; y_min: number; x_max: number; y_max: number };
    exclusion_bbox: { x_min: number; y_min: number; x_max: number; y_max: number };
    buffer_px: number;
    buffer_unit?: string;
    diameter_px?: number;
  }>;
  rejected_candidates?: Array<{
    candidate_id: string;
    display_name: string;
    bbox_px: [number, number, number, number];
    status: string;
    nearby_hazard_count: number;
    nearest_hazard_px: number;
    shadow_pct?: number;
    validation?: {
      candidate_id: string;
      checks: Record<string, boolean | null>;
      decision: string;
      reasons: string[];
    };
  }>;
  candidate_sites?: A1CandidateRegion[];
  observations?: {
    opencv?: Array<Record<string, unknown>>;
    verification?: {
      corroborated_count: number;
      disputed_count: number;
      disagreements: Array<{
        detection_id?: string | null;
        primary_class?: string | null;
        secondary_source?: string;
        secondary_class?: string | null;
        reason?: string;
      }>;
    };
  };
  warnings?: string[];
  report_urls?: {
    json: string;
    markdown: string;
  };
  detections: A1DetectionItem[];
  segmentation_stats: {
    nominal_pct: number;
    deep_shadow_pct: number;
    high_roughness_pct: number;
    hazard_footprint_pct: number;
  };
  ai_explanation?: A1AiExplanation;
  gemini_vision?: A1AiExplanation | null;
  used_offline_fallback?: boolean;
  ollama_vision: A1HealthStatus['ollama_vision'] & {
    explanation: string | null;
    duration_ms?: number | null;
  };
  initial_candidates: A1CandidateRegion[];
  zone_search_meta: {
    min_separation_px: number;
    zone_radius_px: number;
    insufficiency_reason: string | null;
  };
  limitations: string[];
}

function isLocalHostEnv(): boolean {
  if (typeof window === 'undefined') return true;
  const h = window.location.hostname;
  return h === 'localhost' || h === '127.0.0.1';
}

async function parseFetchError(res: Response): Promise<string> {
  if (res.status >= 502 && res.status <= 504) {
    return isLocalHostEnv()
      ? 'Local FastAPI backend (http://127.0.0.1:8000) is offline or unreachable. Start the backend server and retry.'
      : `Cloud API request timed out or returned HTTP ${res.status} while processing. Please retry.`;
  }
  const err = await res.json().catch(() => null);
  if (err && typeof (err as { detail?: string }).detail === 'string') {
    return (err as { detail: string }).detail;
  }
  return isLocalHostEnv()
    ? `HTTP ${res.status} — verify the FastAPI backend is running on http://127.0.0.1:8000.`
    : `HTTP ${res.status} — analysis backend error. Please retry.`;
}

function normalizeNetworkError(err: unknown): Error {
  if (err instanceof TypeError || (err instanceof Error && /failed to fetch|networkerror/i.test(err.message))) {
    return new Error(
      isLocalHostEnv()
        ? 'Cannot reach local LUNAR ECHO API (http://127.0.0.1:8000 or http://localhost:5173). Verify both backend and frontend servers are running.'
        : 'Connection interrupted while waiting for the cloud analysis API (cold start or timeout). Please click Analyse again.',
    );
  }
  return err instanceof Error ? err : new Error(String(err));
}

export const a1Api = {
  async getHealth(): Promise<A1HealthStatus> {
    try {
      const res = await fetch(`${API_BASE}/a1/status`, { cache: 'no-store' });
      if (!res.ok) throw new Error(await parseFetchError(res));
      return (await res.json()) as A1HealthStatus;
    } catch (err) {
      throw normalizeNetworkError(err);
    }
  },

  getReportDownloadUrl(analysisId: string, format: 'json' | 'markdown' = 'markdown'): string {
    return `${API_BASE}/a1/results/${encodeURIComponent(analysisId)}/report?format=${format}`;
  },

  async analyzeImageFile(
    file: File,
    options?:
      | number
      | {
          minSeparationPx?: number;
          aiProvider?: 'gemini' | 'ollama' | 'auto';
          allowOllamaFallback?: boolean;
          mode?: 'standard' | 'high_recall';
        },
  ): Promise<A1UnifiedResult> {
    const form = new FormData();
    form.append('file', file);
    const minSeparationPx = typeof options === 'number' ? options : options?.minSeparationPx;
    const aiProvider = typeof options === 'number' ? 'gemini' : (options?.aiProvider ?? 'gemini');
    const allowFallback = typeof options === 'number' ? false : Boolean(options?.allowOllamaFallback);
    const mode = typeof options === 'number' ? 'standard' : (options?.mode ?? 'standard');

    if (minSeparationPx !== undefined) {
      form.append('min_separation_px', String(minSeparationPx));
    }
    form.append('ai_provider', aiProvider);
    form.append('allow_ollama_fallback', String(allowFallback));
    form.append('mode', mode);

    const endpoint = mode === 'high_recall' ? `${API_BASE}/a1/analyze/high-recall` : `${API_BASE}/a1/analyze`;

    for (let attempt = 0; attempt < 2; attempt += 1) {
      try {
        const res = await fetch(endpoint, {
          method: 'POST',
          body: form,
        });
        if (!res.ok) {
          if (attempt === 0 && res.status >= 502 && res.status <= 504) {
            await new Promise((r) => window.setTimeout(r, 600));
            continue;
          }
          throw new Error(await parseFetchError(res));
        }
        return (await res.json()) as A1UnifiedResult;
      } catch (err) {
        const isNetErr = err instanceof TypeError || (err instanceof Error && /failed to fetch|networkerror/i.test(err.message));
        if (attempt === 0 && isNetErr) {
          await new Promise((r) => window.setTimeout(r, 600));
          continue;
        }
        throw normalizeNetworkError(err);
      }
    }
    throw new Error('Analysis request failed after retry.');
  },

  async reviewDetection(
    detectionId: string,
    payload: {
      analysis_id: string;
      review_status: 'human_confirmed' | 'rejected' | 'disputed';
      reviewer_label?: string;
      notes?: string;
    },
  ): Promise<{ review_status: string; detection_id: string }> {
    try {
      const res = await fetch(`${API_BASE}/a1/detections/${encodeURIComponent(detectionId)}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(await parseFetchError(res));
      return (await res.json()) as { review_status: string; detection_id: string };
    } catch (err) {
      throw normalizeNetworkError(err);
    }
  },

  async correctDetection(
    detectionId: string,
    payload: {
      analysis_id: string;
      bbox: { x_min: number; y_min: number; x_max: number; y_max: number };
      reviewer_label?: string;
      notes?: string;
    },
  ): Promise<{ review_status: string; detection_id: string }> {
    try {
      const res = await fetch(`${API_BASE}/a1/detections/${encodeURIComponent(detectionId)}/correct`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(await parseFetchError(res));
      return (await res.json()) as { review_status: string; detection_id: string };
    } catch (err) {
      throw normalizeNetworkError(err);
    }
  },

  async markMissedHazard(
    analysisId: string,
    payload: {
      class_name: string;
      bbox: { x_min: number; y_min: number; x_max: number; y_max: number };
      notes?: string;
    },
  ): Promise<A1DetectionItem> {
    try {
      const res = await fetch(`${API_BASE}/a1/analyses/${encodeURIComponent(analysisId)}/missed-hazard`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(await parseFetchError(res));
      return (await res.json()) as A1DetectionItem;
    } catch (err) {
      throw normalizeNetworkError(err);
    }
  },

  getReviewedExportUrl(): string {
    return `${API_BASE}/a1/reviews/export`;
  },

  async listResults(limit = 15): Promise<A1UnifiedResult[]> {
    try {
      const res = await fetch(`${API_BASE}/a1/results?limit=${limit}`, { cache: 'no-store' });
      if (!res.ok) throw new Error(await parseFetchError(res));
      const data = (await res.json()) as { results: A1UnifiedResult[] };
      return data.results;
    } catch (err) {
      throw normalizeNetworkError(err);
    }
  },

  async getResult(analysisId: string): Promise<A1UnifiedResult> {
    try {
      const res = await fetch(`${API_BASE}/a1/results/${encodeURIComponent(analysisId)}`, {
        cache: 'no-store',
      });
      if (!res.ok) throw new Error(await parseFetchError(res));
      return (await res.json()) as A1UnifiedResult;
    } catch (err) {
      throw normalizeNetworkError(err);
    }
  },
};
