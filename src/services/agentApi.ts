const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api';

export type SiteId = 'alpha' | 'beta' | 'gamma';

export interface UploadedArtifact {
  artifact_id: string;
  run_id: string | null;
  mission_id: string;
  site_id: SiteId;
  kind: 'lunar_image' | 'dem_grid';
  filename: string;
  stored_path: string;
  mime_type: string;
  size_bytes: number;
  width: number | null;
  height: number | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface RankedLandingSite {
  rank: number;
  site_label: string;
  site_id: SiteId;
  center_px: [number, number];
  normalized_center: [number, number];
  radius_px: number;
  bbox_px: [number, number, number, number];
  mesh_coords_m: [number, number];
  nearest_hazard_edge_px: number;
  inside_hazard_count: number;
  nearby_hazard_count: number;
  shadow_pct: number;
  roughness_pct: number;
  terrain_slope_deg: number | null;
  terrain_slope_label: string;
  descent_suitability: string;
  plume_exposure: 'LOW' | 'MODERATE' | 'HIGH';
  plume_zones_m: {
    scour_radius_m: number;
    high_ejecta_radius_m: number;
    moderate_dust_radius_m: number;
    outer_dispersion_radius_m: number;
  };
  risk_score: number;
  risk_category: 'LOW RISK' | 'MODERATE RISK' | 'HIGH RISK';
  confidence: number;
  score_components: Array<{
    factor: string;
    weight: number;
    raw_score: number;
    weighted_pts: number;
    detail: string;
  }>;
  advantages: string[];
  concerns: string[];
  limitations: string[];
}

export interface IntegratedAnalysisResponse {
  run_id: string;
  total_processing_time_ms: number;
  original_image_url: string | null;
  hazard_overlay_url: string;
  segmentation_image_url: string;
  landing_map_url: string;
  a1: A1Output & {
    other_hazard_count: number;
    total_hazards: number;
    processing_time_ms: number;
    detection_mode: string;
    all_detections: Array<A1Detection & { label: string; severity: 'high' | 'medium' | 'info' }>;
  };
  a2: A2Output & {
    is_estimated_from_2d_image: boolean;
    terrain_slope_available: boolean;
  };
  zone_search: {
    zone_radius_px: number;
    min_separation_px: number;
    evaluated_grid_points: number;
    suitable_grid_points: number;
    insufficiency_reason: string | null;
  };
  ranked_sites: RankedLandingSite[];
  a6: {
    run_id: string;
    voice_status: string;
    engine: 'ollama_qwen3_4b' | 'deterministic_fallback';
    model_name: string | null;
    ollama_eval_count: number;
    ollama_duration_ms: number;
    ollama_error: string | null;
    explanation_text: string;
    deterministic_summary: string;
  };
  a7: {
    run_id: string;
    recommended_site_label: string | null;
    recommended_site_id: SiteId | null;
    candidate_count: number;
    insufficiency_reason: string | null;
    requires_human_review: boolean;
    ranked_sites: RankedLandingSite[];
  };
  voice_status: string;
}

export interface A1Detection {
  id: string;
  kind: 'crater' | 'boulder';
  bbox_px: [number, number, number, number];
  center_px: [number, number];
  normalized_center: [number, number];
  diameter_px: number;
  diameter_m: number;
  confidence: number;
  detector: string;
}

export interface A1Output {
  output_id?: number;
  run_id: string;
  site_id: SiteId;
  status: string;
  confidence: number;
  model_info: string;
  source: string;
  artifact_id: string | null;
  is_sample_input: boolean;
  image_dimensions_px: { width: number; height: number };
  meters_per_pixel: number;
  area_m2: number;
  yolo_pipeline: {
    status: string;
    model_available: boolean;
    model_path: string | null;
    expected_path: string;
    dataset_requirement?: string;
    note: string;
  };
  crater_count: number;
  boulder_count: number;
  craters: A1Detection[];
  boulders: A1Detection[];
  segmentation_stats: {
    nominal_pct: number;
    deep_shadow_pct: number;
    high_roughness_pct: number;
    hazard_footprint_pct: number;
  };
  hazard_density_per_100m2: number;
  annotated_image_url: string;
  segmentation_image_url: string;
  assumptions: string[];
  limitations: string[];
  created_at?: string;
}

export interface ProjectedHazard3D {
  id: string;
  kind: 'crater' | 'boulder';
  x_m: number;
  y_elevation_m: number;
  z_m: number;
  local_slope_deg: number;
  diameter_m: number;
  confidence: number;
}

export interface A2Output {
  output_id?: number;
  run_id: string;
  site_id: SiteId;
  status: string;
  confidence: number;
  model_info: string;
  dem_source: string;
  dem_artifact_id: string | null;
  is_sample_dem: boolean;
  linked_a1_run_id: string | null;
  grid_dim: number;
  span_x_m: number;
  span_z_m: number;
  dx_m: number;
  dz_m: number;
  elevation_grid: number[][];
  slope_grid_deg: number[][];
  stats: {
    min_elevation_m: number;
    max_elevation_m: number;
    mean_elevation_m: number;
    relief_range_m: number;
    mean_slope_deg: number;
    max_slope_deg: number;
    p95_slope_deg: number;
    pct_slope_gt_10deg: number;
    pct_slope_gt_15deg: number;
    mean_tri_m: number;
  };
  topographic_depressions: Array<{
    id: string;
    x_m: number;
    z_m: number;
    elevation_m: number;
    relief_depth_m: number;
  }>;
  projected_hazards: ProjectedHazard3D[];
  assumptions: string[];
  limitations: string[];
  created_at?: string;
}

export interface A3TrajectoryPoint {
  t_s: number;
  x_m: number;
  y_world_m: number;
  z_m: number;
  altitude_agl_m: number;
  vz_mps: number;
  vh_mps: number;
  thrust_accel_mps2: number;
}

export interface A3Output {
  output_id?: number;
  run_id: string;
  site_id: SiteId;
  scenario_name: string;
  status: string;
  confidence: number;
  model_info: string;
  prototype_notice: string;
  linked_a1_run_id: string | null;
  linked_a2_run_id: string | null;
  config: {
    initial_altitude_m: number;
    initial_vz_mps: number;
    horizontal_speed_mps: number;
    max_thrust_accel_mps2: number;
    target_x_m: number;
    target_z_m: number;
    drift_x_m: number;
    drift_z_m: number;
    dispersion_radius_m: number;
    max_safe_slope_deg: number;
    max_safe_vz_mps: number;
  };
  outcome: 'SUCCESS' | 'MARGINAL' | 'FAILURE';
  failure_reasons: string[];
  warning_reasons: string[];
  touchdown: {
    x_m: number;
    z_m: number;
    elevation_m: number;
    local_slope_deg: number;
    vertical_speed_mps: number;
    horizontal_speed_mps: number;
    flight_duration_s: number;
  };
  footprint_analysis: {
    dispersion_radius_m: number;
    overlapping_hazard_count: number;
    overlapping_hazards: Array<{
      id: string;
      kind: string;
      distance_m: number;
      diameter_m: number;
      x_m: number;
      z_m: number;
    }>;
    steep_footprint_pct: number;
    footprint_max_slope_deg: number;
  };
  trajectory: A3TrajectoryPoint[];
  assumptions: string[];
  created_at?: string;
}

export interface A4AssetExposure {
  name: string;
  x_m: number;
  z_m: number;
  sensitivity: string;
  distance_m: number;
  azimuth_deg: number;
  relative_flux_index: number;
  exposure_zone: string;
  exposure_tier: 'HIGH' | 'MODERATE' | 'LOW' | 'NEGLIGIBLE';
}

export interface A4Output {
  output_id?: number;
  run_id: string;
  site_id: SiteId;
  scenario_name: string;
  status: string;
  confidence: number;
  model_info: string;
  model_disclaimer: string;
  linked_a2_run_id: string | null;
  linked_a3_run_id: string | null;
  config: {
    thrust_n: number;
    hover_altitude_m: number;
    nozzle_diameter_m: number;
    touchdown_x_m: number;
    touchdown_z_m: number;
    regolith_type: string;
  };
  local_slope_deg: number;
  peak_impingement_pa: number;
  zones_m: {
    scour_radius_m: number;
    high_ejecta_radius_m: number;
    moderate_dust_radius_m: number;
    outer_dispersion_radius_m: number;
  };
  overall_plume_tier: 'LOW' | 'MODERATE' | 'HIGH';
  asset_exposures: A4AssetExposure[];
  radial_profile: Array<{
    radius_m: number;
    surface_pressure_pa: number;
    relative_ejecta_flux: number;
  }>;
  assumptions: string[];
  limitations: string[];
  created_at?: string;
}

export interface A5Contribution {
  factor: string;
  label: string;
  source_agent: string;
  raw_metric: string;
  score_0_to_100: number;
  weight: number;
  weighted_contribution: number;
  explanation: string;
}

export interface A5Output {
  output_id?: number;
  run_id: string;
  site_id: SiteId;
  status: string;
  model_info: string;
  composite_risk_score: number;
  hazard_category: string;
  confidence: number;
  missing_agents: string[];
  uncertainty_flags: string[];
  weights: Record<string, number>;
  contributions: A5Contribution[];
  heatmap: {
    dim: number;
    span_x_m: number;
    span_z_m: number;
    values: number[][];
    max_cell_risk: number;
    mean_cell_risk: number;
  };
  upstream_links: Record<string, { run_id: string; status: string } | null>;
  assumptions: string[];
  limitations: string[];
  created_at?: string;
}

export interface A5SiteCompareItem {
  site_id: SiteId;
  has_assessment: boolean;
  run_id: string | null;
  composite_risk_score: number | null;
  hazard_category: string;
  confidence: number;
  missing_agents: string[];
  contributions: A5Contribution[];
  updated_at: string | null;
}

export interface A6Output {
  output_id?: number;
  run_id: string;
  site_id: SiteId;
  focus_agent: string;
  question: string;
  voice_status: string;
  engine: 'ollama_qwen3_4b' | 'deterministic_fallback';
  model_name: string | null;
  ollama_eval_count: number;
  ollama_duration_ms: number;
  ollama_error: string | null;
  explanation_text: string;
  deterministic_summary: string;
  evidence_citations: string[];
  missing_agents: string[];
  uncertainty_flags: string[];
  grounded_context: Record<string, unknown>;
  created_at?: string;
}

export interface A7RankedSite {
  site_id: SiteId;
  rank: number;
  eligibility: string;
  disqualified: boolean;
  missing_stages: string[];
  composite_risk_score: number | null;
  hazard_category: string;
  confidence: number;
  mean_slope_deg: number | null;
  p95_slope_deg: number | null;
  a3_outcome: string | null;
  advantages: string[];
  disadvantages: string[];
  rule_flags: string[];
  latest_run_ids: Record<string, string>;
}

export interface A7Output {
  output_id?: number;
  run_id: string;
  recommended_site_id: SiteId | null;
  recommendation_status: string;
  requires_human_review: boolean;
  rationale: string;
  ranked_sites: A7RankedSite[];
  review_checklist: string[];
  decision_rules: string[];
  created_at?: string;
}

export interface AgentOutputRecord<T = Record<string, unknown>> {
  id: number;
  run_id: string;
  mission_id: string;
  site_id: SiteId;
  agent_code: string;
  status: string;
  model_info: string;
  confidence: number;
  assumptions: string[];
  inputs: Record<string, unknown>;
  output: T;
  created_at: string;
}

export interface AnalysisRunSummary {
  run_id: string;
  mission_id: string;
  site_id: string;
  title: string;
  status: string;
  created_at: string;
  updated_at: string;
  agent_count: number;
  agents: Record<string, { agent_code: string; status: string; confidence: number; created_at: string }>;
}

export interface RunBundle {
  run: AnalysisRunSummary;
  latest_by_agent: Record<string, AgentOutputRecord>;
  outputs: AgentOutputRecord[];
  artifacts: UploadedArtifact[];
  human_reviews: Array<{
    id: number;
    run_id: string;
    recommended_site_id: string | null;
    decision: string;
    reviewer: string;
    notes: string;
    created_at: string;
  }>;
}

async function fetchJson<T>(path: string, init?: RequestInit, timeoutMs = 20000): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
    });
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const body = (await res.json()) as { detail?: string };
        if (body.detail) msg = body.detail;
      } catch {
        // ignore JSON parse error
      }
      throw new Error(msg);
    }
    return (await res.json()) as T;
  } finally {
    window.clearTimeout(timer);
  }
}

export const agentApi = {
  getAgentsOverview: () =>
    fetchJson<{
      phase: string;
      execution_mode: string;
      voice_status: string;
      yolo_pipeline: A1Output['yolo_pipeline'];
      latest_runs: Record<
        string,
        { run_id: string; site_id: string; status: string; confidence: number; created_at: string } | null
      >;
    }>('/agents', { cache: 'no-store' }, 5000),

  listArtifacts: (kind?: 'lunar_image' | 'dem_grid', siteId?: SiteId) => {
    const qs = new URLSearchParams();
    if (kind) qs.set('kind', kind);
    if (siteId) qs.set('site_id', siteId);
    return fetchJson<{ artifacts: UploadedArtifact[] }>(`/v1/artifacts?${qs.toString()}`, { cache: 'no-store' });
  },

  listRuns: (limit = 25) =>
    fetchJson<{ runs: AnalysisRunSummary[] }>(`/v1/runs?limit=${limit}`, { cache: 'no-store' }),

  getRunBundle: (runId: string) =>
    fetchJson<RunBundle>(`/v1/runs/${encodeURIComponent(runId)}`, { cache: 'no-store' }),

  listOutputs: <T = Record<string, unknown>>(params: {
    agent_code?: string;
    site_id?: SiteId;
    run_id?: string;
    limit?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.agent_code) qs.set('agent_code', params.agent_code);
    if (params.site_id) qs.set('site_id', params.site_id);
    if (params.run_id) qs.set('run_id', params.run_id);
    if (params.limit) qs.set('limit', String(params.limit));
    return fetchJson<{ outputs: AgentOutputRecord<T>[] }>(`/v1/agents/outputs?${qs.toString()}`, {
      cache: 'no-store',
    });
  },

  async uploadA1Image(file: File, siteId: SiteId, metersPerPixel?: number, runId?: string): Promise<UploadedArtifact> {
    const form = new FormData();
    form.append('file', file);
    form.append('site_id', siteId);
    if (metersPerPixel !== undefined) {
      form.append('meters_per_pixel', String(metersPerPixel));
    }
    if (runId) form.append('run_id', runId);
    const res = await fetch(`${API_BASE}/v1/agents/a1/upload-image`, { method: 'POST', body: form });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
      throw new Error((err as { detail?: string }).detail || `HTTP ${res.status}`);
    }
    const data = (await res.json()) as { artifact: UploadedArtifact };
    return data.artifact;
  },

  analyzeA1: (payload: {
    site_id: SiteId;
    run_id?: string | null;
    artifact_id?: string | null;
    sample_image_name?: string | null;
    meters_per_pixel?: number;
    save_to_evidence?: boolean;
  }) =>
    fetchJson<A1Output>('/v1/agents/a1/analyze', {
      method: 'POST',
      body: JSON.stringify(payload),
    }, 45000),

  async uploadA2Dem(
    file: File,
    siteId: SiteId,
    opts: { cellsizeM?: number; elevationMinM?: number; elevationMaxM?: number; runId?: string } = {}
  ): Promise<UploadedArtifact> {
    const form = new FormData();
    form.append('file', file);
    form.append('site_id', siteId);
    form.append('cellsize_m', String(opts.cellsizeM ?? 2.0));
    form.append('elevation_min_m', String(opts.elevationMinM ?? -8.0));
    form.append('elevation_max_m', String(opts.elevationMaxM ?? 8.0));
    if (opts.runId) form.append('run_id', opts.runId);
    const res = await fetch(`${API_BASE}/v1/agents/a2/upload-dem`, { method: 'POST', body: form });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
      throw new Error((err as { detail?: string }).detail || `HTTP ${res.status}`);
    }
    const data = (await res.json()) as { artifact: UploadedArtifact };
    return data.artifact;
  },

  reconstructA2: (payload: {
    site_id: SiteId;
    run_id?: string | null;
    dem_artifact_id?: string | null;
    use_sample_dem?: boolean;
    save_to_evidence?: boolean;
  }) =>
    fetchJson<A2Output>('/v1/agents/a2/reconstruct', {
      method: 'POST',
      body: JSON.stringify(payload),
    }, 30000),

  simulateA3: (payload: {
    site_id: SiteId;
    run_id?: string | null;
    scenario_name?: string;
    initial_altitude_m?: number;
    initial_vz_mps?: number;
    horizontal_speed_mps?: number;
    max_thrust_accel_mps2?: number;
    target_x_m?: number;
    target_z_m?: number;
    drift_x_m?: number;
    drift_z_m?: number;
    dispersion_radius_m?: number;
    max_safe_slope_deg?: number;
    max_safe_vz_mps?: number;
    save_to_evidence?: boolean;
  }) =>
    fetchJson<A3Output>('/v1/agents/a3/simulate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listA3Scenarios: (siteId?: SiteId) =>
    fetchJson<{ scenarios: A3Output[] }>(
      `/v1/agents/a3/scenarios${siteId ? `?site_id=${siteId}` : ''}`,
      { cache: 'no-store' }
    ),

  simulateA4Plume: (payload: {
    site_id: SiteId;
    run_id?: string | null;
    scenario_name?: string;
    thrust_n?: number;
    hover_altitude_m?: number;
    nozzle_diameter_m?: number;
    touchdown_x_m?: number | null;
    touchdown_z_m?: number | null;
    regolith_type?: string;
    assets?: Array<{ name: string; x_m: number; z_m: number; sensitivity: string }>;
    save_to_evidence?: boolean;
  }) =>
    fetchJson<A4Output>('/v1/agents/a4/plume', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listA4Scenarios: (siteId?: SiteId) =>
    fetchJson<{ scenarios: A4Output[] }>(
      `/v1/agents/a4/scenarios${siteId ? `?site_id=${siteId}` : ''}`,
      { cache: 'no-store' }
    ),

  assessA5Risk: (payload: {
    site_id: SiteId;
    run_id?: string | null;
    weights?: Record<string, number>;
    save_to_evidence?: boolean;
  }) =>
    fetchJson<A5Output>('/v1/agents/a5/assess', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  compareA5Sites: () =>
    fetchJson<{ sites: A5SiteCompareItem[] }>('/v1/agents/a5/compare', { cache: 'no-store' }),

  explainA6: (payload: {
    site_id: SiteId;
    run_id?: string | null;
    focus_agent?: string;
    question: string;
    save_to_evidence?: boolean;
  }) =>
    fetchJson<A6Output>('/v1/agents/a6/explain', {
      method: 'POST',
      body: JSON.stringify(payload),
    }, 90000),

  recommendA7: (payload: { run_id?: string | null; save_to_evidence?: boolean }) =>
    fetchJson<A7Output>('/v1/agents/a7/recommend', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  submitA7Review: (payload: {
    run_id: string;
    recommended_site_id?: SiteId | null;
    decision: 'APPROVED' | 'HOLD' | 'REJECTED';
    reviewer: string;
    notes: string;
  }) =>
    fetchJson<{ review: RunBundle['human_reviews'][0] }>('/v1/agents/a7/review', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runPipeline: (payload: {
    site_id?: SiteId;
    all_sites?: boolean;
    run_id?: string;
    include_a6?: boolean;
  }) =>
    fetchJson<Record<string, unknown>>('/v1/pipeline/run', {
      method: 'POST',
      body: JSON.stringify(payload),
    }, 120000),

  getModelsStatus: () =>
    fetchJson<{
      yolo: A1Output['yolo_pipeline'] & { model_name?: string | null };
      ollama: { status: string; required_model: string; required_model_state: string; detail: string };
      voice_status: string;
    }>('/v1/models/status', { cache: 'no-store' }),

  async uploadYoloModel(file: File): Promise<{ yolo: A1Output['yolo_pipeline'] }> {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(`${API_BASE}/v1/models/upload-yolo`, { method: 'POST', body: form });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
      throw new Error((err as { detail?: string }).detail || `HTTP ${res.status}`);
    }
    return (await res.json()) as { yolo: A1Output['yolo_pipeline'] };
  },

  runIntegratedAnalysis: (payload: {
    image_artifact_id?: string | null;
    sample_image_name?: string | null;
    dem_artifact_id?: string | null;
    meters_per_pixel?: number | null;
    min_separation_px?: number | null;
    save_to_evidence?: boolean;
  }) =>
    fetchJson<IntegratedAnalysisResponse>(
      '/v1/analysis/run',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
      120000
    ),

  getLatestIntegratedAnalysis: () =>
    fetchJson<{ analysis: IntegratedAnalysisResponse | null }>('/v1/analysis/latest', { cache: 'no-store' }),

  getIntegratedAnalysis: (runId: string) =>
    fetchJson<IntegratedAnalysisResponse>(`/v1/analysis/${encodeURIComponent(runId)}`, { cache: 'no-store' }),
};
