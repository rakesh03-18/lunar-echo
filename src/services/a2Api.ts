const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api';

export interface A2ServiceStatuses {
  dem_data: 'Loaded' | 'Missing' | 'Invalid' | string;
  model_3d: 'Ready' | 'Processing' | 'Failed' | string;
  terrain_analysis: 'Complete' | 'Partial' | 'Failed' | string;
}

export interface A2DemSummary {
  artifact_id: string;
  filename: string;
  format: string;
  dtype: string;
  crs: string | null;
  transform: number[] | null;
  bounds: { left: number; bottom: number; right: number; top: number } | null;
  nodata_value: number | null;
  units: string;
  scale_known: boolean;
  scale_source: string;
}

export interface A2UploadedDemItem {
  artifact_id: string;
  filename: string;
  width: number;
  height: number;
  metadata: Record<string, unknown>;
  created_at: string;
  is_linked_to_active_image?: boolean;
  registration_status?: string;
}

export interface A2SourceImageSummary {
  a1_analysis_id: string;
  image_id: string | null;
  filename: string;
  width: number;
  height: number;
  georeferenced: boolean;
  image_url: string | null;
  annotated_url: string | null;
  image_data_url?: string | null;
  annotated_data_url?: string | null;
  hazard_count: number;
  candidate_count: number;
}

export interface A2StatusResponse {
  status: string;
  mission_id?: string;
  dem_available: boolean;
  any_dem_uploaded?: boolean;
  dem_count: number;
  total_uploaded_dems?: number;
  empty_state_message?: string | null;
  source_image?: A2SourceImageSummary | null;
  available_a1_uploads?: Array<{
    a1_analysis_id: string;
    image_id: string | null;
    filename: string;
    width: number;
    height: number;
    hazard_count: number;
    created_at: string;
  }>;
  matching_dems?: A2UploadedDemItem[];
  uploaded_dems: A2UploadedDemItem[];
  latest_a1_analysis_id: string | null;
  latest_a2_analysis_id: string | null;
  service_statuses: A2ServiceStatuses;
  supported_formats: string[];
}

export interface A2TerrainMetrics {
  raster_width: number;
  raster_height: number;
  mesh_width: number;
  mesh_height: number;
  is_low_resolution?: boolean;
  quality_tier?: string;
  valid_cells: number;
  nodata_cells: number;
  valid_pct: number;
  nodata_pct: number;
  min_elevation_m: number;
  max_elevation_m: number;
  mean_elevation_m: number;
  median_elevation_m?: number;
  elevation_range_m: number;
  roughness_window?: number;
  mean_roughness_m: number;
  max_roughness_m: number;
  roughness_method: string;
  dx_m: number | null;
  dy_m: number | null;
  span_x_m: number | null;
  span_y_m: number | null;
  area_covered_m2: number | null;
  scale_known: boolean;
  scale_source: string;
  units: string;
  calculable: boolean;
  valid_slope_cells: number;
  mean_slope_deg: number | null;
  median_slope_deg?: number | null;
  min_slope_deg: number | null;
  max_slope_deg: number | null;
  p95_slope_deg: number | null;
  pct_slope_gt_10deg: number | null;
  pct_slope_gt_15deg: number | null;
}

export interface A2ProjectedHazard {
  id: string;
  detection_id?: string;
  kind: string;
  class_name?: string;
  label: string;
  color_hex?: string;
  image_bbox_px?: { x_min: number; y_min: number; x_max: number; y_max: number };
  image_center_px?: [number, number];
  norm_x: number;
  norm_y: number;
  dem_row: number;
  dem_col: number;
  elevation_m: number;
  local_slope_deg: number | null;
  confidence: number | null;
  detection_source: string;
  mapping_status?: string;
}

export interface A2CandidateSite {
  candidate_id: string;
  display_name?: string;
  name?: string;
  source_a1_analysis: string;
  image_center_px?: [number, number];
  norm_x: number;
  norm_y: number;
  dem_col: number;
  dem_row: number;
  elevation_m: number;
  avg_local_slope_deg: number | null;
  max_local_slope_deg: number | null;
  surface_roughness_m: number | null;
  nearby_hazard_markers?: string[];
  nearby_hazard_evidence: string;
  data_quality: string;
  mapping_status?: string;
  marker_color: 'green' | 'emerald' | 'yellow' | 'red' | string;
  assessment: string;
  limitations: string[];
}

export interface A2UnalignedA1Evidence {
  a1_analysis_id: string;
  filename: string;
  image_dimensions_px: { width: number; height: number };
  image_urls: {
    original: string;
    hazard_overlay: string;
    annotated?: string;
    candidate_map: string;
  };
  image_data_urls?: {
    original?: string | null;
    hazard_overlay?: string | null;
    annotated?: string | null;
    candidate_map?: string | null;
  };
  analysis_mode?: string;
  hazard_count: number;
  detections: Array<{
    id: string;
    label: string;
    bbox_px: number[];
    confidence: number | null;
    detection_source?: string;
    observation?: string;
  }>;
  preliminary_candidates: Array<{
    name: string;
    center_px: [number, number];
    nearby_hazard_count: number;
    suitability_level?: string;
  }>;
  note: string;
}

export interface A2MeshData {
  analysis_id: string;
  grid_w: number;
  grid_h: number;
  raster_width?: number;
  raster_height?: number;
  dx_m: number | null;
  dy_m: number | null;
  span_x_m: number | null;
  span_y_m: number | null;
  min_elevation_m: number;
  max_elevation_m: number;
  mean_elevation_m: number;
  units: string;
  texture_aligned?: boolean;
  dem_to_img_inverse?: number[][] | null;
  source_image_width?: number | null;
  source_image_height?: number | null;
  elevation_grid: Array<Array<number | null>>;
  valid_grid: boolean[][];
  slope_grid_deg: Array<Array<number | null>> | null;
  roughness_grid_m: Array<Array<number | null>>;
}

export interface A2ReconstructionModel {
  reconstruction_id?: string;
  analysis_id: string;
  mission_id?: string;
  image_id?: string | null;
  a1_analysis_id?: string | null;
  dem_id?: string;
  site_id: string;
  status: string;
  registration_status?: string;
  quality_status?: string;
  service_statuses: A2ServiceStatuses;
  source?: {
    image_filename: string | null;
    image_width: number | null;
    image_height: number | null;
    image_url: string | null;
    annotated_image_url: string | null;
    image_data_url?: string | null;
    annotated_data_url?: string | null;
    dem_filename: string;
  };
  grid?: {
    width: number;
    height: number;
    valid_cells: number;
    nodata_cells: number;
  };
  spatial?: {
    crs: string | null;
    pixel_resolution_x: number | null;
    pixel_resolution_y: number | null;
    coverage_width: number | null;
    coverage_height: number | null;
    elevation_unit: string | null;
  };
  hazard_mapping?: {
    total_a1_detections: number;
    mapped_detections: number;
    unmapped_detections: number;
    mapping_status: string;
  };
  model?: {
    mesh_generated: boolean;
    mesh_file: string | null;
    texture_aligned: boolean;
  };
  created_at: string;
  processing_time_ms: number;
  reconstruction_method: string;
  dem: A2DemSummary;
  metrics: A2TerrainMetrics;
  a1_integration: {
    a1_available: boolean;
    a1_analysis_id: string | null;
    a1_georeferenced: boolean;
    registration_status?: string;
    registration_method?: string;
    rms_error_px?: number | null;
    overlap_pct?: number | null;
    texture_aligned?: boolean;
    mapping_status: 'ALIGNED' | 'PARTIAL_ALIGNMENT' | 'NOT_GEOREFERENCED' | 'MISMATCHED' | 'NO_A1_ANALYSIS' | string;
    mapping_message: string;
    projected_hazards: A2ProjectedHazard[];
    unmapped_hazards?: Array<{
      id: string;
      kind?: string;
      label?: string;
      reason?: string;
      mapping_status?: string;
    }>;
    candidate_sites: A2CandidateSite[];
    unaligned_a1_evidence: A2UnalignedA1Evidence | null;
  };
  insights: string[];
  limitations: string[];
  image_urls: {
    elevation_map: string;
    slope_map: string | null;
  };
  image_data_urls?: {
    elevation_map?: string | null;
    slope_map?: string | null;
  };
  endpoints: {
    model: string;
    reconstruction?: string;
    model_obj: string;
    elevation: string;
    slope: string;
    metrics: string;
    hazards?: string;
    candidates: string;
    report_json: string;
    report_markdown: string;
  };
  mesh: A2MeshData | null;
}

async function parseError(res: Response): Promise<string> {
  if (res.status >= 502 && res.status <= 504) {
    const isLocal =
      typeof window === 'undefined' ||
      window.location.hostname === 'localhost' ||
      window.location.hostname === '127.0.0.1';
    return isLocal
      ? 'Local FastAPI backend (http://127.0.0.1:8000) is unreachable.'
      : `Cloud API request timed out or returned HTTP ${res.status}. Please retry.`;
  }
  const body = await res.json().catch(() => null);
  if (body && typeof (body as { detail?: string }).detail === 'string') {
    return (body as { detail: string }).detail;
  }
  return `HTTP ${res.status}`;
}

export const a2Api = {
  async getStatus(opts?: { a1AnalysisId?: string | null; imageId?: string | null }): Promise<A2StatusResponse> {
    const q = new URLSearchParams();
    if (opts?.a1AnalysisId) q.set('a1_analysis_id', opts.a1AnalysisId);
    if (opts?.imageId) q.set('image_id', opts.imageId);
    const qs = q.toString();
    const res = await fetch(`${API_BASE}/a2/status${qs ? `?${qs}` : ''}`, { cache: 'no-store' });
    if (!res.ok) throw new Error(await parseError(res));
    return (await res.json()) as A2StatusResponse;
  },

  async uploadDem(
    file: File,
    opts?: {
      siteId?: string;
      runId?: string | null;
      a1AnalysisId?: string | null;
      imageId?: string | null;
      cellsizeM?: number | null;
    },
  ): Promise<A2UploadedDemItem> {
    const form = new FormData();
    form.append('file', file);
    form.append('site_id', opts?.siteId ?? 'alpha');
    if (opts?.runId) form.append('run_id', opts.runId);
    if (opts?.a1AnalysisId) form.append('a1_analysis_id', opts.a1AnalysisId);
    if (opts?.imageId) form.append('image_id', opts.imageId);
    if (opts?.cellsizeM && opts.cellsizeM > 0) form.append('cellsize_m', String(opts.cellsizeM));
    const res = await fetch(`${API_BASE}/a2/upload-dem`, { method: 'POST', body: form });
    if (!res.ok) throw new Error(await parseError(res));
    const data = (await res.json()) as { artifact: A2UploadedDemItem };
    return data.artifact;
  },

  async reconstruct(payload: {
    dem_artifact_id: string;
    a1_analysis_id?: string | null;
    site_id?: string;
    roughness_window?: number;
  }): Promise<A2ReconstructionModel> {
    const res = await fetch(`${API_BASE}/a2/reconstruct`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(await parseError(res));
    return (await res.json()) as A2ReconstructionModel;
  },

  async registerImageDem(payload: {
    a1_analysis_id: string;
    dem_artifact_id: string;
    mode: 'control_points' | 'extent_confirmation';
    control_points?: Array<{ image_x: number; image_y: number; dem_col: number; dem_row: number }>;
    sub_bounds_norm?: [number, number, number, number];
    notes?: string;
  }): Promise<{
    registration: {
      registration_status: string;
      method: string;
      rms_error_px: number | null;
      overlap_pct: number | null;
      notes: string;
    };
  }> {
    const res = await fetch(`${API_BASE}/a2/register-image-dem`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(await parseError(res));
    return (await res.json()) as {
      registration: {
        registration_status: string;
        method: string;
        rms_error_px: number | null;
        overlap_pct: number | null;
        notes: string;
      };
    };
  },

  async getModel(analysisId: string): Promise<A2ReconstructionModel> {
    const res = await fetch(`${API_BASE}/a2/model/${encodeURIComponent(analysisId)}`, { cache: 'no-store' });
    if (!res.ok) throw new Error(await parseError(res));
    return (await res.json()) as A2ReconstructionModel;
  },

  async listHistory(limit = 15, a1AnalysisId?: string | null): Promise<A2ReconstructionModel[]> {
    const q = new URLSearchParams({ limit: String(limit) });
    if (a1AnalysisId) q.set('a1_analysis_id', a1AnalysisId);
    const res = await fetch(`${API_BASE}/a2/history?${q.toString()}`, { cache: 'no-store' });
    if (!res.ok) throw new Error(await parseError(res));
    const data = (await res.json()) as { history: A2ReconstructionModel[] };
    return data.history;
  },

  getObjDownloadUrl(analysisId: string): string {
    return `${API_BASE}/a2/model/${encodeURIComponent(analysisId)}?format=obj`;
  },

  getReportDownloadUrl(analysisId: string, format: 'json' | 'markdown' = 'markdown'): string {
    return `${API_BASE}/a2/report/${encodeURIComponent(analysisId)}?format=${format}`;
  },
};
