import { useState } from 'react';
import { Database, Mic, ShieldCheck } from 'lucide-react';

const FLOW_STEPS = [
  {
    step: 'STEP 01',
    title: 'DATA INPUT',
    agents: 'INGESTION',
    description: 'Lunar imagery, elevation models and mission parameters enter the platform.',
  },
  {
    step: 'STEP 02',
    title: 'TERRAIN INTELLIGENCE',
    agents: 'A1 + A2',
    description: 'A1 identifies potential hazards, while A2 reconstructs the 3D terrain.',
  },
  {
    step: 'STEP 03',
    title: 'PARALLEL SIMULATION',
    agents: 'A3 + A4',
    description:
      'A3 performs descent simulation and A4 performs plume and dust interaction simulation in parallel when required inputs are ready.',
  },
  {
    step: 'STEP 04',
    title: 'RISK FUSION',
    agents: 'A5',
    description: 'A5 combines terrain, descent, plume and uncertainty evidence.',
  },
  {
    step: 'STEP 05',
    title: 'MISSION DECISION',
    agents: 'A7',
    description:
      'A7 compares candidate landing sites and generates a recommendation, requests further analysis or flags human review.',
  },
  {
    step: 'STEP 06',
    title: 'EXPLANATION & REVIEW',
    agents: 'A6 / PARI (CONTINUOUS)',
    description:
      'A6 / PARI explains results and supports mission interaction throughout the entire workflow.',
  },
];

export function MissionFlowSection() {
  const [activeStep, setActiveStep] = useState(0);

  return (
    <section
      id="how-it-works"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#050914] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
            04 // END-TO-END MISSION FLOW
          </p>
          <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
            FROM LUNAR DATA TO AN EXPLAINABLE LANDING DECISION.
          </h2>
        </div>

        {/* Full-Width Animated Pipeline Diagram */}
        <div className="mt-12 overflow-hidden border border-slate-800 bg-[#040812] p-5 sm:p-8">
          {/* Top Cross-Cutting Layer: A6 / PARI */}
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3 border border-violet-400/40 bg-violet-500/10 px-4 py-3">
            <div className="flex items-center gap-2.5">
              <Mic className="h-4 w-4 text-violet-300" />
              <span className="font-mono-tech text-xs font-semibold tracking-wider text-violet-200">
                A6 / PARI — EXPLAINABILITY &amp; VOICE INTERFACE
              </span>
            </div>
            <span className="font-mono-tech text-[11px] text-violet-300">
              SUPPORTS EVERY STAGE CONTINUOUSLY (NOT A FINAL-ONLY STEP)
            </span>
          </div>

          {/* Animated SVG + Grid Flow */}
          <div className="relative">
            <svg
              viewBox="0 0 1000 175"
              className="hidden w-full lg:block"
              aria-label="LUNAR ECHO data processing pipeline diagram"
            >
              <defs>
                <linearGradient id="pipeGrad" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stopColor="#22d3ee" />
                  <stop offset="50%" stopColor="#8b5cf6" />
                  <stop offset="100%" stopColor="#22d3ee" />
                </linearGradient>
              </defs>

              {/* Connecting Lines */}
              <line x1="175" y1="88" x2="235" y2="88" stroke="#22d3ee" strokeWidth="2" strokeDasharray="6 4" />
              <path d="M 385 88 L 420 88 L 420 48 L 455 48" fill="none" stroke="#22d3ee" strokeWidth="2" />
              <path d="M 385 88 L 420 88 L 420 128 L 455 128" fill="none" stroke="#f59e0b" strokeWidth="2" />
              <path d="M 605 48 L 640 48 L 640 88 L 675 88" fill="none" stroke="#22d3ee" strokeWidth="2" />
              <path d="M 605 128 L 640 128 L 640 88 L 675 88" fill="none" stroke="#f59e0b" strokeWidth="2" />
              <line x1="805" y1="88" x2="855" y2="88" stroke="#8b5cf6" strokeWidth="2" strokeDasharray="6 4" />

              {/* Animated Glowing Data Particles */}
              <circle r="4" fill="#22d3ee">
                <animateMotion dur="3.5s" repeatCount="indefinite" path="M 175 88 L 420 88 L 420 48 L 640 48 L 640 88 L 855 88" />
              </circle>
              <circle r="4" fill="#fbbf24">
                <animateMotion dur="3.5s" begin="1.1s" repeatCount="indefinite" path="M 175 88 L 420 88 L 420 128 L 640 128 L 640 88 L 855 88" />
              </circle>

              {/* Stage 1: DATA INPUT */}
              <g onClick={() => setActiveStep(0)} className="cursor-pointer">
                <rect x="20" y="48" width="155" height="80" rx="4" fill="#091324" stroke={activeStep === 0 ? '#22d3ee' : '#334155'} strokeWidth="1.5" />
                <text x="97" y="80" textAnchor="middle" fill="#67e8f9" fontSize="11" fontFamily="monospace" fontWeight="bold">DATA INPUT</text>
                <text x="97" y="102" textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">Imagery · DEM · Params</text>
              </g>

              {/* Stage 2: A1 + A2 */}
              <g onClick={() => setActiveStep(1)} className="cursor-pointer">
                <rect x="235" y="48" width="150" height="80" rx="4" fill="#091324" stroke={activeStep === 1 ? '#22d3ee' : '#334155'} strokeWidth="1.5" />
                <text x="310" y="80" textAnchor="middle" fill="#ffffff" fontSize="12" fontFamily="monospace" fontWeight="bold">A1 + A2</text>
                <text x="310" y="102" textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">Hazards + 3D Twin</text>
              </g>

              {/* Stage 3a: A3 */}
              <g onClick={() => setActiveStep(2)} className="cursor-pointer">
                <rect x="455" y="16" width="150" height="62" rx="4" fill="#091324" stroke={activeStep === 2 ? '#22d3ee' : '#334155'} strokeWidth="1.5" />
                <text x="530" y="43" textAnchor="middle" fill="#93c5fd" fontSize="11" fontFamily="monospace" fontWeight="bold">A3 DESCENT SIM</text>
                <text x="530" y="61" textAnchor="middle" fill="#94a3b8" fontSize="9" fontFamily="monospace">Parallel Execution</text>
              </g>

              {/* Stage 3b: A4 */}
              <g onClick={() => setActiveStep(2)} className="cursor-pointer">
                <rect x="455" y="98" width="150" height="62" rx="4" fill="#091324" stroke={activeStep === 2 ? '#f59e0b' : '#334155'} strokeWidth="1.5" />
                <text x="530" y="125" textAnchor="middle" fill="#fcd34d" fontSize="11" fontFamily="monospace" fontWeight="bold">A4 PLUME SIM</text>
                <text x="530" y="143" textAnchor="middle" fill="#94a3b8" fontSize="9" fontFamily="monospace">Parallel Execution</text>
              </g>

              {/* Stage 4: A5 */}
              <g onClick={() => setActiveStep(3)} className="cursor-pointer">
                <rect x="675" y="48" width="130" height="80" rx="4" fill="#091324" stroke={activeStep === 3 ? '#8b5cf6' : '#334155'} strokeWidth="1.5" />
                <text x="740" y="80" textAnchor="middle" fill="#ddd6fe" fontSize="12" fontFamily="monospace" fontWeight="bold">A5</text>
                <text x="740" y="102" textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">Risk Fusion</text>
              </g>

              {/* Stage 5: A7 */}
              <g onClick={() => setActiveStep(4)} className="cursor-pointer">
                <rect x="855" y="48" width="125" height="80" rx="4" fill="#091324" stroke={activeStep === 4 ? '#22d3ee' : '#334155'} strokeWidth="1.5" />
                <text x="917" y="80" textAnchor="middle" fill="#67e8f9" fontSize="12" fontFamily="monospace" fontWeight="bold">A7</text>
                <text x="917" y="102" textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">Mission Decision</text>
              </g>
            </svg>

            {/* Bottom Cross-Cutting Shared Infrastructure: Mission Evidence Centre */}
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border border-amber-400/35 bg-amber-500/5 px-4 py-3">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="h-4 w-4 text-amber-400" />
                <span className="font-mono-tech text-xs font-semibold tracking-wider text-amber-300">
                  MISSION EVIDENCE CENTRE — SHARED INFRASTRUCTURE
                </span>
              </div>
              <span className="font-mono-tech text-[11px] text-slate-300">
                LOGS FINDINGS, ASSUMPTIONS &amp; CONFIDENCE FROM EVERY STAGE
              </span>
            </div>
          </div>

          {/* Interactive 6-Step Breakdown */}
          <div className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {FLOW_STEPS.map((item, idx) => {
              const isSelected = activeStep === idx;
              return (
                <button
                  key={item.step}
                  type="button"
                  onClick={() => setActiveStep(idx)}
                  className={`cursor-pointer border p-4 text-left transition ${
                    isSelected
                      ? 'border-cyan-400/70 bg-cyan-500/10'
                      : 'border-slate-800/90 bg-slate-950/60 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between font-mono-tech text-[10px]">
                    <span className="text-cyan-300">{item.step}</span>
                    <span className="flex items-center gap-1 text-slate-400">
                      <Database className="h-3 w-3" />
                      {item.agents}
                    </span>
                  </div>
                  <h3 className="font-display mt-2 text-base font-semibold text-white">
                    {item.title}
                  </h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                    {item.description}
                  </p>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
