export type ServiceState =
  | 'CONNECTED'
  | 'DISCONNECTED'
  | 'READY'
  | 'NOT_INSTALLED'
  | 'MODEL_MISSING'
  | 'PERMISSION_DENIED'
  | 'ERROR'
  | 'NOT_TESTED';

export interface ComponentStatus {
  state: ServiceState;
  detail: string;
  path_or_endpoint?: string | null;
}

export interface BackendHealth {
  status: ServiceState;
  version: string;
  uptime_seconds: number;
  host: string;
  python_version: string;
}

export interface DatabaseHealth {
  status: ServiceState;
  engine: string;
  path: string;
  mission_count: number;
  site_count: number;
  evidence_count: number;
  detail: string;
}

export interface DataDirHealth {
  status: ServiceState;
  path: string;
  writable: boolean;
  frontend_assets_found: number;
  detail: string;
}

export interface AiRuntimeHealth {
  status: ServiceState;
  provider: string;
  endpoint: string;
  required_model: string;
  required_model_state: ServiceState;
  required_model_available: boolean;
  model_count: number;
  models: string[];
  detail: string;
}

export interface SpeechRuntimeHealth {
  whisper_state: ServiceState;
  whisper_binary_present: boolean;
  whisper_model_present: boolean;
  stt_active_engine: 'whisper_cpp' | 'windows_sapi_offline_fallback' | 'unavailable';
  stt_fallback_state: ServiceState;
  piper_state: ServiceState;
  piper_package_installed: boolean;
  piper_model_present: boolean;
  tts_active_engine: 'piper' | 'windows_sapi_offline_fallback' | 'unavailable';
  tts_fallback_state: ServiceState;
  wakeword_runtime_state: ServiceState;
  wakeword_model_state: ServiceState;
  wakeword_vad_present: boolean;
  wakeword_custom_pari_present: boolean;
  status: 'operational' | 'degraded_policy_fallback' | 'incomplete';
  detail: string;
}

export interface SystemHealthResponse {
  overall_status: 'ok' | 'degraded';
  pari_fully_operational: boolean;
  phase: string;
  timestamp_utc: string;
  components: Record<string, ComponentStatus>;
  backend: BackendHealth;
  database: DatabaseHealth;
  local_data_dir: DataDirHealth;
  ai_runtime: AiRuntimeHealth;
  speech_runtime: SpeechRuntimeHealth;
}

export interface ApiMissionRecord {
  mission_id: string;
  name: string;
  mode: string;
  terrain_pack: string;
  selected_site_id: 'alpha' | 'beta' | 'gamma';
  updated_at: string;
}

export interface ApiCandidateSite {
  id: 'alpha' | 'beta' | 'gamma';
  mission_id: string;
  candidate_id: string;
  name: string;
  coordinates: string;
  preview_image: string;
  risk_classification: string;
  risk_tone: 'cyan' | 'amber' | 'rose';
  mean_slope: string;
  detected_hazards: string;
  plume_exposure: string;
  uncertainty_range: string;
  summary: string;
  is_sample_data: boolean;
}

export interface ApiMissionOverview {
  mission: ApiMissionRecord;
  candidate_sites: ApiCandidateSite[];
  evidence_count: number;
  storage_source: string;
}

export interface ApiEvidenceEntry {
  id: number;
  mission_id: string;
  site_id: string | null;
  agent_code: string;
  source: string;
  finding: string;
  confidence: string;
  assumption: string;
  created_at: string;
  pendingOfflineSync?: boolean;
}

export interface ApiEvidenceCreate {
  mission_id?: string;
  site_id?: string | null;
  agent_code: string;
  source: string;
  finding: string;
  confidence: string;
  assumption: string;
}

export interface ApiPariLogEntry {
  id: number;
  command_text: string;
  response_text: string;
  suggested_section: string | null;
  suggested_label: string | null;
  command_id?: string | null;
  created_at: string;
}

export interface PariCommandRequest {
  command_text: string;
  current_page: string;
  selected_site_id?: string;
  confirmed?: boolean;
  session_id?: string;
}

export interface PariCommandResponse {
  recognized_text: string;
  cleaned_command: string;
  wake_word_detected: boolean;
  command_id: string;
  command_label: string | null;
  target_section: string | null;
  params: Record<string, string>;
  requires_confirmation: boolean;
  executed_backend_action: boolean;
  response_text: string;
  ai_engine: 'ollama_qwen3_4b' | 'deterministic_safety' | 'unavailable';
  model_name: string | null;
  ollama_eval_count: number;
  ollama_duration_ms: number;
  referenced_agent: string | null;
  evidence_count_cited: number;
  created_at: string;
}

export interface TranscribeResponse {
  text: string;
  unclear: boolean;
  engine: 'whisper_cpp' | 'windows_sapi_offline_fallback' | 'unavailable';
  whisper_blocked_by_policy: boolean;
  detail: string;
}

export interface WakewordCheckResponse {
  speech_detected: boolean;
  wakeword_triggered: boolean;
  engine: string;
  vad_probability?: number;
  recognized_phrase?: string;
  inline_command?: string;
  scores: Record<string, number>;
  detail: string;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api';

async function requestJson<T>(path: string, init?: RequestInit, timeoutMs = 4500): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  } finally {
    window.clearTimeout(timer);
  }
}

export const apiClient = {
  getHealth: () => requestJson<SystemHealthResponse>('/health', { cache: 'no-store' }, 5000),
  getMission: () => requestJson<ApiMissionOverview>('/mission', { cache: 'no-store' }, 4000),
  selectSite: (siteId: 'alpha' | 'beta' | 'gamma') =>
    requestJson<ApiMissionRecord>('/mission/selected-site', {
      method: 'PATCH',
      body: JSON.stringify({ site_id: siteId }),
    }),
  listEvidence: (limit = 50) =>
    requestJson<ApiEvidenceEntry[]>(`/evidence?limit=${limit}`, { cache: 'no-store' }),
  createEvidence: (payload: ApiEvidenceCreate) =>
    requestJson<ApiEvidenceEntry>('/evidence', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteEvidence: (entryId: number) =>
    requestJson<void>(`/evidence/${entryId}`, { method: 'DELETE' }),
  listPariLogs: () => requestJson<ApiPariLogEntry[]>('/pari/log', { cache: 'no-store' }),
  logPariCommand: (commandText: string) =>
    requestJson<ApiPariLogEntry>(
      '/pari/log',
      {
        method: 'POST',
        body: JSON.stringify({ command_text: commandText }),
      },
      90000
    ),
  sendPariCommand: (payload: PariCommandRequest) =>
    requestJson<PariCommandResponse>(
      '/pari/command',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
      90000
    ),
  async transcribeAudioWav(wavBlob: Blob): Promise<TranscribeResponse> {
    const form = new FormData();
    form.append('file', wavBlob, 'command.wav');
    const response = await fetch(`${API_BASE}/pari/transcribe`, {
      method: 'POST',
      body: form,
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return (await response.json()) as TranscribeResponse;
  },
  async checkWakewordWav(wavBlob: Blob): Promise<WakewordCheckResponse> {
    const form = new FormData();
    form.append('file', wavBlob, 'wake.wav');
    const response = await fetch(`${API_BASE}/pari/wakeword/check`, {
      method: 'POST',
      body: form,
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return (await response.json()) as WakewordCheckResponse;
  },
  async speakTextWav(text: string): Promise<{ blob: Blob; engine: string; detail: string }> {
    const response = await fetch(`${API_BASE}/pari/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const blob = await response.blob();
    return {
      blob,
      engine: response.headers.get('X-TTS-Engine') || 'unknown',
      detail: response.headers.get('X-TTS-Detail') || '',
    };
  },
};
