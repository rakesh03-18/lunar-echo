export interface ChallengeItem {
  code: string;
  title: string;
  summary: string;
  challengeText?: string;
  solutions?: string[];
  resultText?: string;
  approachHeadline?: string;
  approachPoints?: string[];
  responsibleAgents?: string[];
  missionOutput?: string;
  visualType: 'communication' | 'terrain' | 'uncertainty' | 'plume' | 'risk';
  image: string;
  telemetryTag: string;
}

export const CHALLENGES: ChallengeItem[] = [
  {
    code: '01',
    title: 'LIMITED COMMUNICATION',
    summary:
      'Lunar missions cannot rely on ordinary internet or mobile connectivity. Communication with Earth can be interrupted by terrain geometry and mission conditions.',
    challengeText:
      'Lunar missions cannot rely on ordinary internet or mobile connectivity. Communication with Earth can be interrupted by terrain geometry and mission conditions.',
    solutions: [
      'Processes preloaded lunar imagery, elevation data and mission parameters locally.',
      'Runs its AI and analysis components on local hardware.',
      'Connects agents through internal local APIs.',
      'Stores mission evidence and results locally.',
    ],
    resultText: 'Mission analysis can continue without continuous Earth connectivity.',
    visualType: 'communication',
    image: '/assets/limited-communication.jpg',
    telemetryTag: 'LINK MARGIN: INTERMITTENT // LOCAL FALLBACK ACTIVE',
  },
  {
    code: 'B',
    title: 'INCOMPLETE TERRAIN INTELLIGENCE',
    summary:
      'Shadows, image resolution and incomplete elevation information can make small boulders, craters and surface irregularities difficult to assess.',
    approachHeadline: 'AI-powered terrain analysis and 3D lunar reconstruction.',
    approachPoints: [
      'A1 analyses lunar images to identify potential boulders and craters.',
      'Uses elevation data to derive terrain slope and surface variation.',
      'A2 reconstructs the area into an interactive 3D digital twin.',
      'Overlays hazards with coordinates and detection confidence.',
    ],
    responsibleAgents: ['A1 Terrain Intelligence', 'A2 3D Reconstruction'],
    missionOutput:
      'Terrain hazard maps, detected features and an interactive 3D lunar terrain.',
    visualType: 'terrain',
    image: '/assets/lunar-crater-boulder-dem.png',
    telemetryTag:
      'REGION: SOUTH POLE (DEMO) // RESOLUTION: 2m/pixel // LAYERS: IMAGE | ELEVATION | SLOPE | HAZARD',
  },
  {
    code: 'C',
    title: 'LANDING POSITION UNCERTAINTY',
    summary:
      'Actual touchdown position may differ from the target. A landing footprint can overlap with hazards even when the intended centre point appears safe.',
    approachHeadline: 'Scenario-based descent simulation and landing-footprint analysis.',
    approachPoints: [
      'Descent Simulation: A3 simulates a simplified descent trajectory.',
      'Touchdown Variation: Tests shifted touchdown coordinates around the target.',
      'Footprint Analysis: Visualizes the landing footprint against terrain hazards.',
      'Hazard Overlap Detection: Identifies potential footprint-hazard overlaps.',
      'Scenario Comparison: Compares nominal and shifted touchdown scenarios to understand risk change.',
    ],
    responsibleAgents: ['A3 – Descent Simulation Agent'],
    missionOutput:
      'Simulates descent trajectories, touchdown variations and landing-footprint overlap with terrain hazards.',
    visualType: 'uncertainty',
    image: '/assets/landing-uncertainty-descent.jpg',
    telemetryTag: '3-SIGMA DISPERSION ELLIPSE // FOOTPRINT OVERLAP CHECK',
  },
  {
    code: 'D',
    title: 'DESCENT AND PLUME HAZARDS',
    summary:
      'Engine exhaust interacts with lunar soil and can create dust and ejecta that may affect nearby instruments or equipment.',
    approachHeadline: 'Simplified plume-surface interaction analysis.',
    approachPoints: [
      'Plume Simulation: A4 models the engine exhaust interaction with lunar soil.',
      'Dust & Ejecta Dispersion: Visualizes the spread and direction of lifted particles.',
      'Exposure Estimation: Estimates potential exposure for nearby instruments or rovers.',
      'Scenario Comparison: Evaluates different engine and surface conditions.',
      'Risk Zoning: Highlights areas with higher particle exposure.',
    ],
    responsibleAgents: ['A4 – Plume Intelligence Agent'],
    missionOutput:
      'Simulates engine plume interaction, dust dispersion and potential exposure of nearby equipment.',
    visualType: 'plume',
    image: '/assets/plume-hazards-scene.jpg',
    telemetryTag: 'PSI INTERACTION // ILLUSTRATIVE EJECTA CORRIDOR',
  },
  {
    code: 'E',
    title: 'FRAGMENTED RISK ANALYSIS',
    summary:
      'Terrain, descent, plume behaviour and uncertainty must be evaluated together rather than as isolated pieces of information.',
    approachHeadline:
      'Integrated risk assessment and explainable landing-site recommendation.',
    approachPoints: [
      'A5: Combines terrain hazards, slope, footprint and simulation evidence.',
      'A7: Compares candidate landing sites using transparent decision rules.',
      'A6 / PARI: Explains the results in natural language.',
      'Mission Evidence Centre: Stores findings, assumptions and confidence for review.',
    ],
    responsibleAgents: [
      'A5 – Risk Assessment',
      'A6 – Explainability & Voice',
      'A7 – Decision & Recommendation',
      'Mission Evidence Centre',
    ],
    visualType: 'risk',
    image: '/assets/lunar-crater-boulder-dem.png',
    telemetryTag: 'TERRAIN + DESCENT + PLUME + UNCERTAINTY → INTEGRATED RISK',
  },
];

export interface AgentCapability {
  id: string;
  code: string;
  name: string;
  computeKind: string;
  purpose: string;
  capabilities: string[];
  accent: 'cyan' | 'violet' | 'amber' | 'blue';
  visualMode: 'hazard-overlay' | '2d-to-3d' | 'descent-footprint' | 'plume-dispersion' | 'risk-heatmap' | 'pari-voice' | 'site-compare';
}

export const AGENTS: AgentCapability[] = [
  {
    id: 'a1',
    code: 'A1',
    name: 'TERRAIN INTELLIGENCE AGENT',
    computeKind: 'Computer Vision + Slope DEM Processing',
    purpose: 'Identify and analyse potential landing hazards.',
    capabilities: [
      'Detect boulders and craters.',
      'Estimate feature dimensions where source resolution permits.',
      'Analyse elevation and slope using suitable terrain data.',
      'Generate hazard maps.',
      'Display detection confidence and coordinates.',
    ],
    accent: 'amber',
    visualMode: 'hazard-overlay',
  },
  {
    id: 'a2',
    code: 'A2',
    name: '3D RECONSTRUCTION AGENT',
    computeKind: 'Photometric + DEM Mesh Synthesis',
    purpose: 'Transform lunar imagery and elevation data into an interactive 3D digital twin.',
    capabilities: [
      'Reconstruct terrain from imagery and DEM.',
      'Visualize craters, boulders and elevation.',
      'Display slope and hazard layers.',
      'Allow interactive terrain inspection.',
    ],
    accent: 'cyan',
    visualMode: '2d-to-3d',
  },
  {
    id: 'a3',
    code: 'A3',
    name: 'DESCENT SIMULATION AGENT',
    computeKind: 'Deterministic Trajectory + Dispersion Model',
    purpose: 'Investigate the landing approach and touchdown scenarios.',
    capabilities: [
      'Simulate a simplified descent trajectory.',
      'Visualize the lander approach.',
      'Display touchdown location and landing footprint.',
      'Compare alternative touchdown positions.',
      'Identify footprint overlap with terrain hazards.',
    ],
    accent: 'blue',
    visualMode: 'descent-footprint',
  },
  {
    id: 'a4',
    code: 'A4',
    name: 'PLUME INTELLIGENCE AGENT',
    computeKind: 'Simplified Plume-Soil Interaction Model',
    purpose: 'Explore the potential interaction between engine exhaust and lunar soil.',
    capabilities: [
      'Simulate simplified engine plume interaction.',
      'Visualize dust and ejecta dispersion.',
      'Highlight potential exposure of nearby equipment.',
      'Compare different simulation scenarios.',
    ],
    accent: 'amber',
    visualMode: 'plume-dispersion',
  },
  {
    id: 'a5',
    code: 'A5',
    name: 'RISK ASSESSMENT AGENT',
    computeKind: 'Deterministic Multi-Layer Risk Fusion',
    purpose: 'Combine different mission risks into a transparent assessment.',
    capabilities: [
      'Combine terrain hazards.',
      'Evaluate slope and landing footprint overlap.',
      'Include descent and plume estimates.',
      'Account for missing information and uncertainty.',
      'Compare candidate sites.',
    ],
    accent: 'violet',
    visualMode: 'risk-heatmap',
  },
  {
    id: 'a6',
    code: 'A6',
    name: 'EXPLAINABILITY AND VOICE AGENT (PARI)',
    computeKind: 'Local AI (Ollama + Qwen) + Speech Pipeline',
    purpose: 'Make complex mission intelligence understandable and accessible across every workflow stage.',
    capabilities: [
      'Explain analysis results.',
      'Explain why a candidate site is considered risky.',
      'Communicate uncertainty and assumptions.',
      'Answer mission questions.',
      'Provide voice-based interaction and spoken summaries via PARI.',
    ],
    accent: 'cyan',
    visualMode: 'pari-voice',
  },
  {
    id: 'a7',
    code: 'A7',
    name: 'DECISION AND RECOMMENDATION AGENT',
    computeKind: 'Rule-Based Ranking + Evidence Sufficiency Gate',
    purpose: 'Compare candidate landing locations and support human-reviewed decisions.',
    capabilities: [
      'Compare candidate sites.',
      'Evaluate evidence and risk.',
      'Rank candidate sites using transparent rules.',
      'Recommend further analysis when evidence is insufficient.',
      'Flag human review when necessary.',
    ],
    accent: 'cyan',
    visualMode: 'site-compare',
  },
];

export interface CandidateSite {
  id: 'alpha' | 'beta' | 'gamma';
  name: string;
  coordinates: string;
  position: [number, number];
  meanSlopeDeg: string;
  detectedHazards: number;
  evidenceCoverage: string;
  assessmentStatus: 'FAVORABLE (DEMO)' | 'NEEDS REVIEW' | 'HIGH HAZARD';
  summary: string;
  plumeExposure: string;
}

export const CANDIDATE_SITES: CandidateSite[] = [
  {
    id: 'alpha',
    name: 'Site Alpha',
    coordinates: '84.62° S, 29.14° E (Illustrative)',
    position: [-2.2, 1.4],
    meanSlopeDeg: '3.8° (simulated)',
    detectedHazards: 2,
    evidenceCoverage: 'High in demo dataset',
    assessmentStatus: 'FAVORABLE (DEMO)',
    summary:
      'Lowest boulder density inside the simulated touchdown ellipse; minor ridge slope near north-west perimeter.',
    plumeExposure: 'Low lateral ejecta intersection',
  },
  {
    id: 'beta',
    name: 'Site Beta',
    coordinates: '84.89° S, 31.05° E (Illustrative)',
    position: [2.6, -0.8],
    meanSlopeDeg: '7.4° (simulated)',
    detectedHazards: 6,
    evidenceCoverage: 'Partial shadow gap',
    assessmentStatus: 'NEEDS REVIEW',
    summary:
      'Moderate crater rim undulation and unverified shadow pocket; requires supplementary elevation sampling before clearance.',
    plumeExposure: 'Moderate instrument corridor overlap',
  },
  {
    id: 'gamma',
    name: 'Site Gamma',
    coordinates: '85.12° S, 27.90° E (Illustrative)',
    position: [0.4, -3.1],
    meanSlopeDeg: '12.1° (simulated)',
    detectedHazards: 11,
    evidenceCoverage: 'Moderate',
    assessmentStatus: 'HIGH HAZARD',
    summary:
      'Clustered boulders and steep crater wall intersect the nominal dispersion footprint under current demonstration parameters.',
    plumeExposure: 'High regolith backscatter risk',
  },
];

export interface StressTestScenario {
  id: string;
  label: string;
  perturbation: string;
  originalRisk: string;
  modifiedRisk: string;
  riskDelta: string;
  evidenceChange: string;
  recommendationBefore: string;
  recommendationAfter: string;
  explanation: string;
}

export const STRESS_TEST_SCENARIOS: StressTestScenario[] = [
  {
    id: 'shift',
    label: 'Touchdown position shifted',
    perturbation: '+18 m lateral drift east of nominal aimpoint (illustrative)',
    originalRisk: 'Low-Moderate (Demo Index 0.24)',
    modifiedRisk: 'Elevated (Demo Index 0.63)',
    riskDelta: '+0.39 shift',
    evidenceChange: 'Footprint now overlaps 2 previously peripheral boulders',
    recommendationBefore: 'Candidate Site Alpha — Proceed to review',
    recommendationAfter: 'Flagged for re-targeting or hazard re-verification',
    explanation:
      'Even when the central point appears clear, a simulated 18 m lateral shift pushes the 3-sigma footprint onto uncrewed boulder clusters.',
  },
  {
    id: 'boulder',
    label: 'Hidden boulder introduced',
    perturbation: '1.1 m sub-resolution obstacle injected inside shadow pocket',
    originalRisk: 'Low-Moderate (Demo Index 0.24)',
    modifiedRisk: 'High Hazard (Demo Index 0.78)',
    riskDelta: '+0.54 shift',
    evidenceChange: 'Shadowed zone uncertainty penalty triggered in A5',
    recommendationBefore: 'Candidate Site Alpha — Proceed to review',
    recommendationAfter: 'Hold — Higher-resolution illumination pass required',
    explanation:
      'Demonstrates sensitivity to sub-pixel obstacles masked by low-angle lunar shadows when source resolution is limited.',
  },
  {
    id: 'slope',
    label: 'Slope uncertainty increased',
    perturbation: 'DEM vertical noise floor doubled across southern rim',
    originalRisk: 'Moderate (Demo Index 0.41)',
    modifiedRisk: 'Elevated (Demo Index 0.69)',
    riskDelta: '+0.28 shift',
    evidenceChange: 'Slope confidence interval widens past 10° tip-over bound',
    recommendationBefore: 'Candidate Site Beta — Conditional review',
    recommendationAfter: 'Insufficient terrain evidence — human review required',
    explanation:
      'When elevation uncertainty grows, A5 widens risk bounds rather than masking ambiguity behind a single deterministic number.',
  },
  {
    id: 'footprint',
    label: 'Landing footprint changed',
    perturbation: 'Dispersion ellipse radius expanded by 45% (illustrative)',
    originalRisk: 'Low-Moderate (Demo Index 0.24)',
    modifiedRisk: 'Moderate-High (Demo Index 0.59)',
    riskDelta: '+0.35 shift',
    evidenceChange: '4 additional crater rims intersect expanded ellipse',
    recommendationBefore: 'Candidate Site Alpha — Proceed to review',
    recommendationAfter: 'Compare against Site Beta / narrow approach corridor',
    explanation:
      'Expanding guidance dispersion changes the effective hazard count immediately inside A3 + A5.',
  },
  {
    id: 'evidence',
    label: 'Terrain evidence reduced',
    perturbation: '30% of optical imagery masked as missing/corrupted',
    originalRisk: 'Low-Moderate (Demo Index 0.24)',
    modifiedRisk: 'Indeterminate / Flagged',
    riskDelta: 'Confidence drop',
    evidenceChange: 'Evidence sufficiency threshold failed in A7',
    recommendationBefore: 'Candidate Site Alpha — Proceed to review',
    recommendationAfter: 'Recommend further analysis — insufficient evidence',
    explanation:
      'LUNAR ECHO refuses to issue a confident clearance when supporting evidence drops below required coverage.',
  },
  {
    id: 'plume',
    label: 'Plume assumptions varied',
    perturbation: 'Ejecta cone angle widened & surface cohesion lowered',
    originalRisk: 'Low-Moderate (Demo Index 0.24)',
    modifiedRisk: 'Moderate (Demo Index 0.51)',
    riskDelta: '+0.27 shift',
    evidenceChange: 'Nearby optical sensor zone enters simulated dust corridor',
    recommendationBefore: 'Candidate Site Alpha — Proceed to review',
    recommendationAfter: 'Adjust hover duration or relocate surface payload',
    explanation:
      'Varied plume assumptions reveal potential dust impingement on neighboring surface hardware.',
  },
];

export interface PariCommandExample {
  command: string;
  response: string;
  contextTag: string;
  actionPreview: string;
}

export const PARI_COMMANDS: PariCommandExample[] = [
  {
    command: 'PARI, compare Site Alpha and Site Beta.',
    response:
      'Site Alpha has fewer detected terrain hazards in the current demonstration dataset. Site Beta requires additional slope and uncertainty assessment. Would you like to inspect the evidence?',
    contextTag: 'MISSION CONTEXT // SITE COMPARISON (A5 + A7)',
    actionPreview: 'Loaded dual-site evidence comparison panel (Demo Dataset)',
  },
  {
    command: 'Open the 3D terrain view.',
    response:
      'Switching focus to the Interactive 3D Lunar Digital Twin. Terrain, elevation, slope, and hazard overlays are ready for inspection.',
    contextTag: 'VIEW NAVIGATION // A2 DIGITAL TWIN',
    actionPreview: 'Focused 3D Digital Twin viewport',
  },
  {
    command: 'Select Site Alpha.',
    response:
      'Site Alpha selected in demonstration mode. Mean simulated slope is 3.8 degrees with two perimeter boulder detections and high local evidence coverage.',
    contextTag: 'SITE SELECTION // ALPHA',
    actionPreview: 'Highlighted Site Alpha marker & footprint',
  },
  {
    command: 'Show me the failed landing scenarios.',
    response:
      'Displaying stress-test perturbations where footprint expansion, shifted touchdown, or sub-resolution boulders triggered hazard or evidence holds.',
    contextTag: 'STRESS TESTING // FAILURE MODES',
    actionPreview: 'Filtered Mission Stress Test scenarios',
  },
  {
    command: 'Explain why this site has a higher risk.',
    response:
      'Site Gamma intersects steep crater wall slopes and eleven detected boulders within the simulated 3-sigma landing footprint, increasing tip-over and plume backscatter exposure.',
    contextTag: 'EXPLAINABILITY // A6 + EVIDENCE CENTRE',
    actionPreview: 'Opened factor attribution trace for Site Gamma',
  },
  {
    command: 'Run a shifted touchdown scenario.',
    response:
      'Simulated an 18-meter eastward touchdown shift on Site Alpha. Footprint overlap increased to include two boulder hazards, elevating the demo risk index and flagging human review.',
    contextTag: 'SCENARIO REPLAY // A3 + A5',
    actionPreview: 'Updated Descent & Stress Test overlay (+18 m drift)',
  },
];

export interface EvidenceRecord {
  id: string;
  timestamp: string;
  agent: string;
  dataSource: string;
  finding: string;
  inferenceType: 'Measurement' | 'Inference' | 'Simulation';
  confidence: string;
  uncertainty: string;
  assumptions: string;
  simulationResult: string;
}

export const EVIDENCE_RECORDS: EvidenceRecord[] = [
  {
    id: 'EV-1042',
    timestamp: '2026-12-06T08:12:04Z (Demo)',
    agent: 'A1 — Terrain Intelligence',
    dataSource: 'Demo Optical Mosaic + Synthetic DEM Tile #04',
    finding: '2 boulder clusters (>0.8 m est.) along NW rim of Site Alpha',
    inferenceType: 'Inference',
    confidence: '0.84 (illustrative model score)',
    uncertainty: '±0.35 m horizontal due to low sun shadow angle',
    assumptions: 'Assumes 0.5 m/px effective ground sample distance',
    simulationResult: 'Marked as amber perimeter hazard polygon',
  },
  {
    id: 'EV-1043',
    timestamp: '2026-12-06T08:12:09Z (Demo)',
    agent: 'A2 — 3D Reconstruction',
    dataSource: 'Synthetic LOLA-style Elevation Grid (Demo)',
    finding: 'Mean slope 3.8° inside central 30 m radius of Site Alpha',
    inferenceType: 'Measurement',
    confidence: '0.91 (grid fidelity)',
    uncertainty: '±1.1° local slope variance across crater floor',
    assumptions: 'Bicubic interpolation between elevation postings',
    simulationResult: 'Published mesh & slope shader layer to Digital Twin',
  },
  {
    id: 'EV-1044',
    timestamp: '2026-12-06T08:12:14Z (Demo)',
    agent: 'A3 — Descent Simulation',
    dataSource: 'Nominal 3-DOF Approach Profile + Guidance Dispersion',
    finding: 'Nominal touchdown ellipse avoids central boulder cluster',
    inferenceType: 'Simulation',
    confidence: 'N/A (deterministic scenario)',
    uncertainty: '±15 m cross-range dispersion envelope (illustrative)',
    assumptions: 'Constant terminal vertical descent rate; zero wind',
    simulationResult: 'Footprint hazard overlap: 0% nominal / 14% shifted (+18 m)',
  },
  {
    id: 'EV-1045',
    timestamp: '2026-12-06T08:12:17Z (Demo)',
    agent: 'A4 — Plume Intelligence',
    dataSource: 'Simplified Plume-Regolith Empirical Model',
    finding: 'Radial ejecta corridor clears eastern payload keep-out zone',
    inferenceType: 'Simulation',
    confidence: 'N/A (illustrative physical proxy)',
    uncertainty: 'High sensitivity to unmeasured regolith cohesion',
    assumptions: 'Uniform loose regolith layer; simplified cone expansion',
    simulationResult: 'Low lateral exposure in nominal scenario',
  },
  {
    id: 'EV-1046',
    timestamp: '2026-12-06T08:12:21Z (Demo)',
    agent: 'A7 — Decision & Recommendation',
    dataSource: 'Mission Evidence Centre Fusion State (A1–A5)',
    finding: 'Site Alpha ranked #1 for further review; Site Beta flagged for shadow gap',
    inferenceType: 'Inference',
    confidence: 'High rule traceability',
    uncertainty: 'Contingent on unverified sub-pixel obstacles in shadow zones',
    assumptions: 'Human mission review required prior to operational commitment',
    simulationResult: 'Recommendation emitted with full evidence audit links',
  },
];
