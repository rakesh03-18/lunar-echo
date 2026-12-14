import { useEffect, useState } from 'react';
import { Play, RotateCcw, AlertCircle } from 'lucide-react';
import { usePrefersReducedMotion } from '../../utils/webgl';

type SimScenarioId = 'nominal' | 'shifted' | 'uncertainty';

const SCENARIOS: Record<
  SimScenarioId,
  {
    label: string;
    shiftX: number;
    footprintRx: number;
    footprintRy: number;
    overlapNote: string;
    clearanceStatus: string;
    statusTone: string;
  }
> = {
  nominal: {
    label: 'Nominal scenario',
    shiftX: 0,
    footprintRx: 48,
    footprintRy: 14,
    overlapNote: '0% simulated overlap with mapped crater/boulder polygons',
    clearanceStatus: 'CLEAR IN DEMO RUN',
    statusTone: 'text-cyan-300 border-cyan-400/40 bg-cyan-500/10',
  },
  shifted: {
    label: 'Changed touchdown position',
    shiftX: 52,
    footprintRx: 52,
    footprintRy: 15,
    overlapNote: '+18 m illustrative lateral drift intersects eastern boulder hazard',
    clearanceStatus: 'HAZARD OVERLAP DETECTED',
    statusTone: 'text-amber-300 border-amber-400/50 bg-amber-500/15',
  },
  uncertainty: {
    label: 'Higher uncertainty scenario',
    shiftX: 16,
    footprintRx: 78,
    footprintRy: 22,
    overlapNote: 'Expanded dispersion envelope overlaps both crater rim & rock field',
    clearanceStatus: 'HUMAN REVIEW FLAGGED',
    statusTone: 'text-violet-300 border-violet-400/50 bg-violet-500/15',
  },
};

export function DescentPlumeSection() {
  const [scenario, setScenario] = useState<SimScenarioId>('nominal');
  const [progress, setProgress] = useState(0.68);
  const [playing, setPlaying] = useState(true);
  const [thrustPct, setThrustPct] = useState(65);
  const [regolithLooseness, setRegolithLooseness] = useState(60);
  const reducedMotion = usePrefersReducedMotion();

  useEffect(() => {
    if (!playing || reducedMotion) return;
    const id = window.setInterval(() => {
      setProgress((p) => (p >= 1 ? 0.05 : Number((p + 0.012).toFixed(3))));
    }, 55);
    return () => window.clearInterval(id);
  }, [playing, reducedMotion]);

  const active = SCENARIOS[scenario];

  // Lander coordinates along quadratic trajectory curve
  const startX = 65;
  const startY = 38;
  const ctrlX = 185 + active.shiftX * 0.4;
  const ctrlY = 58;
  const endX = 240 + active.shiftX;
  const endY = 205;
  const t = progress;
  const lx = (1 - t) * (1 - t) * startX + 2 * (1 - t) * t * ctrlX + t * t * endX;
  const ly = (1 - t) * (1 - t) * startY + 2 * (1 - t) * t * ctrlY + t * t * endY;

  // Illustrative plume spread metrics
  const plumeSpreadWidth = 45 + (thrustPct / 100) * 60 + (regolithLooseness / 100) * 45;
  const ejectaReach = 85 + (thrustPct / 100) * 75 + (regolithLooseness / 100) * 55;
  const instrumentDistance = 175;
  const instrumentExposed = ejectaReach >= instrumentDistance;

  return (
    <section
      id="simulations"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#050914] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div>
            <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
              06 // DESCENT &amp; PLUME SIMULATION
            </p>
            <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              SIMULATE THE APPROACH.
              <span className="mt-1 block text-slate-400">INSPECT SURFACE INTERACTION.</span>
            </h2>
          </div>

          <div className="flex items-start gap-2.5 border border-slate-700/80 bg-slate-900/70 px-4 py-2.5 text-xs text-slate-300 lg:max-w-md">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
            <span>
              All numerical values and envelopes below are <strong>illustrative / simulated</strong>{' '}
              for scenario comparison—not validated spacecraft flight dynamics or physical CFD plume
              predictions.
            </span>
          </div>
        </div>

        {/* Scenario Comparison Switcher */}
        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border border-slate-800 bg-[#070d1a] px-4 py-3.5 sm:px-6">
          <div className="flex flex-wrap items-center gap-2">
            {(Object.keys(SCENARIOS) as SimScenarioId[]).map((id) => (
              <button
                key={id}
                type="button"
                onClick={() => setScenario(id)}
                className={`cursor-pointer border px-3.5 py-1.5 font-mono-tech text-xs transition ${
                  scenario === id
                    ? 'border-cyan-400 bg-cyan-500/15 text-cyan-200'
                    : 'border-slate-700 bg-slate-900/70 text-slate-300 hover:border-slate-500'
                }`}
              >
                {SCENARIOS[id].label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPlaying((p) => !p)}
              className="inline-flex cursor-pointer items-center gap-1.5 border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono-tech text-xs text-slate-200 hover:border-cyan-400"
            >
              <Play className="h-3.5 w-3.5 text-cyan-400" />
              {playing ? 'Pause' : 'Replay'}
            </button>
            <button
              type="button"
              onClick={() => setProgress(0.05)}
              className="inline-flex cursor-pointer items-center gap-1.5 border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono-tech text-xs text-slate-200 hover:border-cyan-400"
            >
              <RotateCcw className="h-3.5 w-3.5 text-slate-400" />
              Reset
            </button>
          </div>
        </div>

        {/* Split-Screen Scientific Visualization */}
        <div className="mt-4 grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* LEFT: DESCENT SIMULATION */}
          <div className="flex flex-col justify-between border border-slate-800 bg-[#040812] p-6">
            <div>
              <div className="flex items-center justify-between">
                <span className="font-mono-tech text-xs font-semibold tracking-wider text-cyan-300">
                  LEFT // DESCENT SIMULATION (A3)
                </span>
                <span className={`font-mono-tech border px-2 py-0.5 text-[10px] ${active.statusTone}`}>
                  {active.clearanceStatus}
                </span>
              </div>

              <svg viewBox="0 0 460 250" className="mt-4 w-full border border-slate-800/80 bg-[#03060d]">
                {/* Grid lines */}
                <line x1="0" y1="60" x2="460" y2="60" stroke="#1e293b" strokeDasharray="3 4" />
                <line x1="0" y1="130" x2="460" y2="130" stroke="#1e293b" strokeDasharray="3 4" />
                <text x="12" y="54" fill="#64748b" fontSize="8.5" fontFamily="monospace">
                  ALT ~120 m (SIMULATED)
                </text>
                <text x="12" y="124" fill="#64748b" fontSize="8.5" fontFamily="monospace">
                  ALT ~45 m (SIMULATED)
                </text>

                {/* Lunar surface profile */}
                <path d="M 0 212 Q 110 202 220 210 T 460 206 L 460 250 L 0 250 Z" fill="#0b1322" stroke="#475569" strokeWidth="1.5" />

                {/* Nearby hazards */}
                <polygon points="315,208 326,193 338,208" fill="#f59e0b" fillOpacity="0.4" stroke="#f59e0b" strokeWidth="1.2" />
                <polygon points="152,208 160,196 168,208" fill="#f59e0b" fillOpacity="0.35" stroke="#f59e0b" strokeWidth="1.2" />
                <text x="326" y="186" textAnchor="middle" fill="#fbbf24" fontSize="8" fontFamily="monospace">
                  BOULDER HAZARD
                </text>

                {/* Landing footprint ellipse */}
                <ellipse
                  cx={endX}
                  cy={208}
                  rx={active.footprintRx}
                  ry={active.footprintRy}
                  fill={scenario === 'nominal' ? '#22d3ee' : '#f59e0b'}
                  fillOpacity="0.16"
                  stroke={scenario === 'nominal' ? '#22d3ee' : '#f59e0b'}
                  strokeWidth="1.5"
                  strokeDasharray="5 3"
                />
                <circle cx={endX} cy={208} r="3.5" fill="#22d3ee" />

                {/* Descent trajectory */}
                <path
                  d={`M ${startX} ${startY} Q ${ctrlX} ${ctrlY} ${endX} ${endY}`}
                  fill="none"
                  stroke="#38bdf8"
                  strokeWidth="2"
                  strokeDasharray="6 4"
                />

                {/* Animated Lunar Lander */}
                <g transform={`translate(${lx}, ${ly})`}>
                  <polygon points="-10,-9 10,-9 13,4 -13,4" fill="#d49b35" stroke="#e2e8f0" strokeWidth="1" />
                  <line x1="-10" y1="4" x2="-16" y2="14" stroke="#cbd5e1" strokeWidth="1.6" />
                  <line x1="10" y1="4" x2="16" y2="14" stroke="#cbd5e1" strokeWidth="1.6" />
                  {/* Engine glow */}
                  <polygon points="-4,4 4,4 0,20" fill="#38bdf8" fillOpacity="0.7" />
                </g>
              </svg>
            </div>

            <div className="mt-4 border-t border-slate-800 pt-3 font-mono-tech text-xs text-slate-300">
              <div className="flex justify-between">
                <span className="text-slate-400">FOOTPRINT EVALUATION:</span>
                <span>{active.overlapNote}</span>
              </div>
              <div className="mt-1.5 flex justify-between text-[11px] text-slate-400">
                <span>DESCENT PHASE PROGRESS (SIMULATED):</span>
                <span className="text-cyan-300">{Math.round(progress * 100)}%</span>
              </div>
            </div>
          </div>

          {/* RIGHT: PLUME INTELLIGENCE */}
          <div className="flex flex-col justify-between border border-slate-800 bg-[#040812] p-6">
            <div>
              <div className="flex items-center justify-between">
                <span className="font-mono-tech text-xs font-semibold tracking-wider text-amber-300">
                  RIGHT // PLUME INTELLIGENCE (A4)
                </span>
                <span
                  className={`font-mono-tech border px-2 py-0.5 text-[10px] ${
                    instrumentExposed
                      ? 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                      : 'border-cyan-400/40 bg-cyan-500/10 text-cyan-200'
                  }`}
                >
                  {instrumentExposed ? 'INSTRUMENT EXPOSURE WARNING' : 'INSTRUMENT CLEAR (DEMO)'}
                </span>
              </div>

              <svg viewBox="0 0 460 250" className="mt-4 w-full border border-slate-800/80 bg-[#03060d]">
                {/* Surface */}
                <rect x="0" y="206" width="460" height="44" fill="#0b1322" />
                <line x1="0" y1="206" x2="460" y2="206" stroke="#475569" strokeWidth="1.5" />

                {/* Lander hovering near surface */}
                <g transform="translate(170, 96)">
                  <rect x="-18" y="-14" width="36" height="22" fill="#d49b35" stroke="#e2e8f0" strokeWidth="1" />
                  <line x1="-16" y1="8" x2="-26" y2="26" stroke="#cbd5e1" strokeWidth="2" />
                  <line x1="16" y1="8" x2="26" y2="26" stroke="#cbd5e1" strokeWidth="2" />
                  <polygon points="-7,8 7,8 10,16 -10,16" fill="#475569" />
                </g>

                {/* Exhaust cone */}
                <polygon
                  points={`162,112 178,112 ${170 + plumeSpreadWidth * 0.65},206 ${170 - plumeSpreadWidth * 0.65},206`}
                  fill="url(#plumeGlow)"
                  opacity="0.72"
                />
                <defs>
                  <linearGradient id="plumeGlow" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#fef08a" stopOpacity="0.95" />
                    <stop offset="55%" stopColor="#f59e0b" stopOpacity="0.55" />
                    <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.08" />
                  </linearGradient>
                </defs>

                {/* Radial dust & ejecta dispersion trajectories */}
                <path
                  d={`M 170 205 Q ${170 - ejectaReach * 0.55} ${188 - regolithLooseness * 0.25} ${170 - ejectaReach} 204`}
                  fill="none"
                  stroke="#fbbf24"
                  strokeWidth="1.8"
                  strokeDasharray="4 3"
                />
                <path
                  d={`M 170 205 Q ${170 + ejectaReach * 0.55} ${188 - regolithLooseness * 0.25} ${170 + ejectaReach} 204`}
                  fill="none"
                  stroke="#fbbf24"
                  strokeWidth="1.8"
                  strokeDasharray="4 3"
                />

                {/* Nearby Surface Instrument Marker */}
                <g transform={`translate(${170 + instrumentDistance}, 190)`}>
                  <rect
                    x="-10"
                    y="0"
                    width="20"
                    height="16"
                    fill={instrumentExposed ? '#78350f' : '#0f172a'}
                    stroke={instrumentExposed ? '#f59e0b' : '#22d3ee'}
                    strokeWidth="1.4"
                  />
                  <line x1="0" y1="0" x2="0" y2="-10" stroke="#94a3b8" strokeWidth="1.2" />
                  <circle cx="0" cy="-12" r="2.5" fill={instrumentExposed ? '#fbbf24' : '#22d3ee'} />
                </g>
                <text
                  x={170 + instrumentDistance}
                  y="170"
                  textAnchor="middle"
                  fill={instrumentExposed ? '#fbbf24' : '#67e8f9'}
                  fontSize="8"
                  fontFamily="monospace"
                >
                  SURFACE PAYLOAD
                </text>
              </svg>
            </div>

            {/* Adjustable Simulation Parameters */}
            <div className="mt-4 grid grid-cols-1 gap-3 border-t border-slate-800 pt-3 sm:grid-cols-2">
              <label className="block">
                <div className="flex justify-between font-mono-tech text-[10px] text-slate-300">
                  <span>THRUST INTENSITY (ILLUSTRATIVE)</span>
                  <span className="text-amber-300">{thrustPct}%</span>
                </div>
                <input
                  type="range"
                  min={25}
                  max={100}
                  value={thrustPct}
                  onChange={(e) => setThrustPct(Number(e.target.value))}
                  className="mt-1.5 w-full accent-amber-400"
                />
              </label>

              <label className="block">
                <div className="flex justify-between font-mono-tech text-[10px] text-slate-300">
                  <span>REGOLITH LOOSENESS (SIMULATED)</span>
                  <span className="text-cyan-300">{regolithLooseness}%</span>
                </div>
                <input
                  type="range"
                  min={20}
                  max={100}
                  value={regolithLooseness}
                  onChange={(e) => setRegolithLooseness(Number(e.target.value))}
                  className="mt-1.5 w-full accent-cyan-400"
                />
              </label>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
