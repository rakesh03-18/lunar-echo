export type ConsoleSectionId =
  | 'mission-control'
  | 'a1'
  | 'a2'
  | 'a3'
  | 'a4'
  | 'a5'
  | 'a6'
  | 'a7'
  | 'evidence-centre'
  | 'settings';

export type DemoAgentState = 'READY' | 'STANDBY' | 'DEMO COMPLETE';

export interface ConsoleNavItem {
  id: ConsoleSectionId;
  agentNumber?: string;
  label: string;
  shortLabel: string;
}

export interface ConsoleMetric {
  id: string;
  label: string;
  value: string;
  tag: string;
  accent: 'cyan' | 'violet' | 'blue' | 'amber';
}

export interface AgentPanelData {
  id: Exclude<ConsoleSectionId, 'mission-control' | 'evidence-centre' | 'settings'>;
  agentNumber: string;
  name: string;
  description: string;
  status: DemoAgentState;
  latestActivity: string;
  computeEngine: string;
  accent: 'cyan' | 'violet' | 'blue' | 'amber';
  plannedEndpoints: string[];
  plannedInputs: string[];
  plannedOutputs: string[];
}

export interface ConsoleCandidateSite {
  id: 'alpha' | 'beta' | 'gamma';
  candidateId: string;
  name: string;
  coordinates: string;
  previewImage: string;
  riskClassification: 'LOW RISK (DEMO)' | 'MODERATE / REVIEW (DEMO)' | 'HIGH HAZARD (DEMO)';
  riskTone: 'cyan' | 'amber' | 'rose';
  meanSlope: string;
  detectedHazards: string;
  plumeExposure: string;
  uncertaintyRange: string;
  summary: string;
}

export interface SystemStatusItem {
  label: string;
  value: string;
  category: 'runtime' | 'demo';
  tone: 'slate' | 'amber' | 'cyan';
}

export const CONSOLE_NAV_ITEMS: ConsoleNavItem[] = [
  { id: 'mission-control', label: 'Mission Control', shortLabel: 'Control' },
  { id: 'a1', agentNumber: 'A1', label: 'Terrain Intelligence Agent', shortLabel: 'Terrain' },
  { id: 'a2', agentNumber: 'A2', label: '3D Reconstruction Agent', shortLabel: '3D Twin' },
  { id: 'a3', agentNumber: 'A3', label: 'Descent Simulation Agent', shortLabel: 'Descent' },
  { id: 'a4', agentNumber: 'A4', label: 'Plume Intelligence Agent', shortLabel: 'Plume' },
  { id: 'a5', agentNumber: 'A5', label: 'Risk Assessment Agent', shortLabel: 'Risk' },
  { id: 'a6', agentNumber: 'A6', label: 'Explainability & Voice Agent', shortLabel: 'PARI' },
  { id: 'a7', agentNumber: 'A7', label: 'Decision & Recommendation Agent', shortLabel: 'Decision' },
  { id: 'evidence-centre', label: 'Mission Evidence Centre', shortLabel: 'Evidence' },
  { id: 'settings', label: 'Settings', shortLabel: 'Settings' },
];

export const MISSION_OVERVIEW_METRICS: ConsoleMetric[] = [
  {
    id: 'sites',
    label: 'Candidate Landing Sites',
    value: '03',
    tag: 'SAMPLE DATASET // DEMO',
    accent: 'cyan',
  },
  {
    id: 'agents',
    label: 'Active AI Agents',
    value: '07',
    tag: 'SIMULATED PIPELINE STATES',
    accent: 'violet',
  },
  {
    id: 'terrain',
    label: 'Terrain Data',
    value: 'DEMO DATA LOADED',
    tag: 'ILLUSTRATIVE SOUTH POLE PACK',
    accent: 'blue',
  },
  {
    id: 'mode',
    label: 'Mission Mode',
    value: 'OFFLINE DEMO',
    tag: 'NO EXTERNAL NETWORK REQUIRED',
    accent: 'amber',
  },
];

export const AGENT_PANELS: AgentPanelData[] = [
  {
    id: 'a1',
    agentNumber: 'A1',
    name: 'Terrain Intelligence Agent',
    description: 'Detects lunar boulders, craters, slopes and potential landing hazards.',
    status: 'DEMO COMPLETE',
    latestActivity: 'Sample crater & boulder mask loaded for Candidates Alpha–Gamma (illustrative).',
    computeEngine: 'Computer Vision + DEM Slope Pipeline',
    accent: 'amber',
    plannedEndpoints: ['POST /api/v1/agents/a1/analyze', 'GET /api/v1/agents/a1/hazards/{site_id}'],
    plannedInputs: ['LROC NAC surface tile', 'LOLA / local DTM elevation grid'],
    plannedOutputs: ['Detected boulder & crater bounding coordinates', 'Derived slope & roughness hazard mask'],
  },
  {
    id: 'a2',
    agentNumber: 'A2',
    name: '3D Reconstruction Agent',
    description:
      'Reconstructs lunar terrain into an interactive 3D digital twin using imagery and elevation data.',
    status: 'READY',
    latestActivity: 'Digital twin elevation mesh schema staged for Phase 2 terrain ingestion.',
    computeEngine: 'Photometric + DEM Mesh Synthesis',
    accent: 'cyan',
    plannedEndpoints: ['POST /api/v1/agents/a2/reconstruct', 'GET /api/v1/agents/a2/mesh/{site_id}'],
    plannedInputs: ['Calibrated terrain imagery', 'Co-registered elevation array'],
    plannedOutputs: ['3D heightfield geometry & texture layers', 'Aligned A1 hazard overlay coordinates'],
  },
  {
    id: 'a3',
    agentNumber: 'A3',
    name: 'Descent Simulation Agent',
    description:
      'Simulates lander descent, touchdown position, trajectory and landing-footprint interactions.',
    status: 'DEMO COMPLETE',
    latestActivity: 'Nominal and shifted touchdown envelopes staged in sample scenario table.',
    computeEngine: 'Deterministic Trajectory + Dispersion Model',
    accent: 'blue',
    plannedEndpoints: ['POST /api/v1/agents/a3/simulate', 'GET /api/v1/agents/a3/footprint/{run_id}'],
    plannedInputs: ['Target aimpoint & approach vector', 'Dispersion ellipse radius & A1 hazard layer'],
    plannedOutputs: ['Simulated descent corridor points', 'Footprint-to-hazard overlap assessment'],
  },
  {
    id: 'a4',
    agentNumber: 'A4',
    name: 'Plume Intelligence Agent',
    description:
      'Models simplified engine plume interaction with lunar soil, dust and ejecta dispersion.',
    status: 'STANDBY',
    latestActivity: 'Simplified regolith ejecta parameters initialized for Phase 2 solver hook.',
    computeEngine: 'Simplified Plume-Soil Interaction Model',
    accent: 'amber',
    plannedEndpoints: ['POST /api/v1/agents/a4/plume', 'GET /api/v1/agents/a4/exposure/{run_id}'],
    plannedInputs: ['Hover altitude & thrust profile', 'Surface regolith grain assumption'],
    plannedOutputs: ['Illustrative dust dispersion radius', 'Nearby instrument exposure zones'],
  },
  {
    id: 'a5',
    agentNumber: 'A5',
    name: 'Risk Assessment Agent',
    description:
      'Combines terrain, descent, plume and uncertainty information into transparent risk assessments.',
    status: 'READY',
    latestActivity: 'Sample risk matrix compiled across terrain, descent, plume and shadow gaps.',
    computeEngine: 'Deterministic Multi-Layer Risk Fusion',
    accent: 'violet',
    plannedEndpoints: ['POST /api/v1/agents/a5/fuse', 'GET /api/v1/agents/a5/matrix/{site_id}'],
    plannedInputs: ['A1 terrain hazards', 'A3 footprint overlap & A4 plume zones'],
    plannedOutputs: ['Composite factor breakdown', 'Uncertainty & missing-evidence flags'],
  },
  {
    id: 'a6',
    agentNumber: 'A6',
    name: 'Explainability & Voice Agent',
    description: 'Explains mission findings and powers PARI, the offline AI voice assistant.',
    status: 'STANDBY',
    latestActivity: 'Text demo console active; Whisper.cpp, Ollama/Qwen & Piper pending Phase 2.',
    computeEngine: 'Local AI (Ollama + Qwen) + Speech Pipeline',
    accent: 'cyan',
    plannedEndpoints: ['POST /api/v1/pari/command', 'POST /api/v1/pari/voice'],
    plannedInputs: ['Transcribed operator query', 'Mission Evidence Centre records'],
    plannedOutputs: ['Grounded natural-language rationale', 'Deterministic UI action & spoken audio'],
  },
  {
    id: 'a7',
    agentNumber: 'A7',
    name: 'Decision & Recommendation Agent',
    description:
      'Compares candidate landing sites and generates explainable recommendations for human review.',
    status: 'DEMO COMPLETE',
    latestActivity: 'Illustrative ranking places Site Alpha first pending operator sign-off.',
    computeEngine: 'Rule-Based Ranking + Evidence Sufficiency Gate',
    accent: 'cyan',
    plannedEndpoints: ['POST /api/v1/agents/a7/recommend', 'POST /api/v1/agents/a7/signoff'],
    plannedInputs: ['A5 multi-site risk profiles', 'Evidence sufficiency thresholds'],
    plannedOutputs: ['Ordered candidate comparison', 'Human-review sign-off checklist'],
  },
];

export const CONSOLE_CANDIDATE_SITES: ConsoleCandidateSite[] = [
  {
    id: 'alpha',
    candidateId: 'SITE-ALPHA // 01',
    name: 'Site Alpha',
    coordinates: '84.62° S, 29.14° E (Illustrative)',
    previewImage: '/assets/lunar-crater-boulder-dem.png',
    riskClassification: 'LOW RISK (DEMO)',
    riskTone: 'cyan',
    meanSlope: '3.8° (sample)',
    detectedHazards: '02 minor ridges (sample)',
    plumeExposure: 'Low lateral ejecta corridor',
    uncertaintyRange: '±18 m nominal ellipse',
    summary:
      'Lowest boulder density in the sample dataset with minor elevation rise near the north-west margin.',
  },
  {
    id: 'beta',
    candidateId: 'SITE-BETA // 02',
    name: 'Site Beta',
    coordinates: '84.89° S, 31.05° E (Illustrative)',
    previewImage: '/assets/landing-uncertainty-descent.jpg',
    riskClassification: 'MODERATE / REVIEW (DEMO)',
    riskTone: 'amber',
    meanSlope: '7.4° (sample)',
    detectedHazards: '06 features + shadow pocket',
    plumeExposure: 'Moderate instrument zone overlap',
    uncertaintyRange: '±28 m dispersion sensitivity',
    summary:
      'Crater rim undulation and partial optical shadow gap; flagged for additional DEM verification.',
  },
  {
    id: 'gamma',
    candidateId: 'SITE-GAMMA // 03',
    name: 'Site Gamma',
    coordinates: '85.12° S, 27.90° E (Illustrative)',
    previewImage: '/assets/plume-hazards-scene.jpg',
    riskClassification: 'HIGH HAZARD (DEMO)',
    riskTone: 'rose',
    meanSlope: '12.1° (sample)',
    detectedHazards: '11 clustered boulders (sample)',
    plumeExposure: 'High regolith backscatter zone',
    uncertaintyRange: '±35 m slope-edge overlap',
    summary:
      'Dense boulder clusters and steep crater wall intersect the nominal landing footprint in sample data.',
  },
];

export const PARI_EXAMPLE_COMMANDS = [
  'Open terrain intelligence.',
  'Show the 3D lunar terrain.',
  'Compare landing sites.',
  'Explain the mission risk.',
];

export const OFFLINE_SYSTEM_STATUS: SystemStatusItem[] = [
  { label: 'Application', value: 'LOCAL DEMO', category: 'runtime', tone: 'cyan' },
  { label: 'Backend', value: 'NOT CONNECTED', category: 'runtime', tone: 'amber' },
  { label: 'AI Runtime', value: 'NOT CONNECTED', category: 'runtime', tone: 'amber' },
  { label: 'Evidence Database', value: 'DEMO MODE', category: 'demo', tone: 'slate' },
  { label: 'Network', value: 'OFFLINE DEMONSTRATION', category: 'runtime', tone: 'cyan' },
];
