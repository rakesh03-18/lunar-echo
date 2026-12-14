const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api';

export interface PariAgentGuideResponse {
  welcome_greeting: string;
  agent_id: string;
  agent_name: string;
  short_summary: string;
  explanation: string;
  initial_explanation: string;
  what_it_does: string;
  input_info: string;
  expected_output: string;
  next_step: string;
  status: string;
  analysis_id: string | null;
  live_status_note: string | null;
  missing_data: string[];
  warnings: string[];
  evidence_count: number;
}

export interface PariSiteExplanation {
  candidate_id: string;
  display_name: string;
  nearby_hazard_count: number;
  nearby_hazard_types: string[];
  nearest_hazard_px: number | null;
  advantages: string[];
  concerns: string[];
  elevation_available: boolean;
  slope_available: boolean;
  validation_required: boolean;
  spoken_summary: string;
}

export interface PariResultsExplanationResponse {
  agent_id: string;
  agent_name: string;
  has_results: boolean;
  analysis_id: string | null;
  status: string;
  model_status_text: string | null;
  explanation: string;
  site_explanations: PariSiteExplanation[];
  summary: Record<string, unknown>;
  models?: Record<string, unknown>;
  missing_data: string[];
  warnings: string[];
  limitations: string[];
  next_step: string;
}

export interface PariAskResponse {
  answer: string;
  source_engine: string;
  agent_id: string;
  analysis_id: string | null;
  missing_data: string[];
}

export interface PariAskPayload {
  agent_id: string;
  question: string;
  site_id?: string;
  analysis_id?: string | null;
  client_status?: string | null;
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: string };
    if (typeof data?.detail === 'string' && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return `HTTP ${response.status}`;
}

export const pariGuideApi = {
  async getAgentGuide(
    agentId: string,
    options?: {
      siteId?: string;
      analysisId?: string | null;
      clientStatus?: string | null;
      signal?: AbortSignal;
    }
  ): Promise<PariAgentGuideResponse> {
    const params = new URLSearchParams();
    if (options?.siteId) params.set('site_id', options.siteId);
    if (options?.analysisId) params.set('analysis_id', options.analysisId);
    if (options?.clientStatus) params.set('client_status', options.clientStatus);
    const qs = params.toString();
    const url = `${API_BASE}/pari/guide/${encodeURIComponent(agentId)}${qs ? `?${qs}` : ''}`;

    const response = await fetch(url, {
      cache: 'no-store',
      signal: options?.signal,
    });
    if (!response.ok) {
      throw new Error(await parseErrorMessage(response));
    }
    return (await response.json()) as PariAgentGuideResponse;
  },

  async explainResults(
    agentId: string,
    options?: {
      siteId?: string;
      analysisId?: string | null;
      clientStatus?: string | null;
      signal?: AbortSignal;
    }
  ): Promise<PariResultsExplanationResponse> {
    const response = await fetch(`${API_BASE}/pari/explain-results`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        agent_id: agentId,
        site_id: options?.siteId ?? 'alpha',
        analysis_id: options?.analysisId ?? null,
        client_status: options?.clientStatus ?? null,
      }),
      signal: options?.signal,
    });
    if (!response.ok) {
      throw new Error(await parseErrorMessage(response));
    }
    return (await response.json()) as PariResultsExplanationResponse;
  },

  async askAgentGuide(
    payload: PariAskPayload,
    signal?: AbortSignal
  ): Promise<PariAskResponse> {
    const response = await fetch(`${API_BASE}/pari/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    });
    if (!response.ok) {
      throw new Error(await parseErrorMessage(response));
    }
    return (await response.json()) as PariAskResponse;
  },

  async speakTextWav(
    text: string,
    signal?: AbortSignal
  ): Promise<{ blob: Blob; engine: string; detail: string }> {
    const cleanText = text.replace(/\s+/g, ' ').trim().slice(0, 1450);
    const response = await fetch(`${API_BASE}/pari/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: cleanText }),
      signal,
    });
    if (!response.ok) {
      throw new Error(await parseErrorMessage(response));
    }
    const blob = await response.blob();
    return {
      blob,
      engine: response.headers.get('X-TTS-Engine') || 'unknown',
      detail: response.headers.get('X-TTS-Detail') || '',
    };
  },
};
