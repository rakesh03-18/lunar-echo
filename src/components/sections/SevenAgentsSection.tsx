import { useState } from 'react';
import { AGENTS, type AgentCapability } from '../../data/missionData';
import { Check, Cpu, Mic, AlertCircle } from 'lucide-react';

function AgentVisual({ agent }: { agent: AgentCapability }) {
  const [overlaySplit, setOverlaySplit] = useState(55);

  if (agent.visualMode === 'hazard-overlay') {
    return (
      <div className="relative flex h-full min-h-[340px] flex-col justify-between overflow-hidden border border-slate-800 bg-[#040812]">
        <div className="relative flex-1 overflow-hidden">
          <img
            src="/assets/lunar-crater-boulder-dem.png"
            alt="Lunar terrain imagery transitioning into hazard detection overlay"
            className="h-full w-full object-cover opacity-85"
          />
          {/* Split hazard detection overlay */}
          <div
            className="absolute inset-y-0 right-0 overflow-hidden border-l-2 border-cyan-400 bg-cyan-950/20"
            style={{ left: `${overlaySplit}%` }}
          >
            <svg viewBox="0 0 400 260" className="h-full w-full" preserveAspectRatio="none">
              <circle cx="140" cy="95" r="36" fill="#f59e0b" fillOpacity="0.22" stroke="#f59e0b" strokeWidth="1.8" />
              <text x="140" y="52" textAnchor="middle" fill="#fbbf24" fontSize="9" fontFamily="monospace">
                CRATER-04 // 0.89 CONF
              </text>
              <rect x="242" y="138" width="46" height="36" fill="#ef4444" fillOpacity="0.22" stroke="#f87171" strokeWidth="1.6" />
              <text x="265" y="130" textAnchor="middle" fill="#fca5a5" fontSize="9" fontFamily="monospace">
                BOULDER 1.3m (EST)
              </text>
              <circle cx="75" cy="185" r="22" fill="#22d3ee" fillOpacity="0.18" stroke="#22d3ee" strokeWidth="1.4" />
            </svg>
          </div>
          <div className="font-mono-tech absolute top-3 left-3 bg-[#03060d]/85 px-2.5 py-1 text-[10px] text-slate-300">
            RAW IMAGERY
          </div>
          <div className="font-mono-tech absolute top-3 right-3 bg-[#03060d]/85 px-2.5 py-1 text-[10px] text-amber-300">
            A1 HAZARD OVERLAY
          </div>
        </div>
        <div className="flex items-center justify-between gap-4 border-t border-slate-800 bg-[#060c18] px-4 py-2.5">
          <span className="font-mono-tech text-[10px] text-slate-400">
            SLIDE HAZARD OVERLAY SPLIT (ILLUSTRATIVE)
          </span>
          <input
            type="range"
            min={15}
            max={85}
            value={overlaySplit}
            onChange={(e) => setOverlaySplit(Number(e.target.value))}
            aria-label="Hazard overlay split position"
            className="w-32 accent-cyan-400"
          />
        </div>
      </div>
    );
  }

  if (agent.visualMode === '2d-to-3d') {
    return (
      <div className="relative flex h-full min-h-[340px] flex-col justify-between overflow-hidden border border-slate-800 bg-[#040812] p-5">
        <div className="flex items-center justify-between font-mono-tech text-[10px] text-cyan-300">
          <span>2D ORTHOMOSAIC + DEM → 3D MESH</span>
          <span>MESH VERTICES: 18,432 (DEMO)</span>
        </div>
        <svg viewBox="0 0 460 220" className="my-4 w-full">
          {/* Flat 2D tile on left */}
          <g transform="translate(18, 35)">
            <rect x="0" y="0" width="120" height="120" fill="#0f172a" stroke="#475569" strokeWidth="1.2" />
            <circle cx="48" cy="52" r="22" fill="none" stroke="#94a3b8" strokeWidth="1.2" />
            <circle cx="88" cy="84" r="14" fill="none" stroke="#94a3b8" strokeWidth="1" />
            <text x="60" y="142" textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
              FLAT IMAGE + DEM
            </text>
          </g>
          {/* Arrow */}
          <path d="M 155 95 L 205 95" stroke="#22d3ee" strokeWidth="2" strokeDasharray="4 3" />
          <polygon points="205,90 216,95 205,100" fill="#22d3ee" />
          {/* 3D isometric wireframe mesh on right */}
          <g transform="translate(230, 22)">
            {[0, 1, 2, 3, 4, 5].map((row) => (
              <path
                key={row}
                d={`M ${10 + row * 8} ${30 + row * 18} Q 95 ${10 + row * 18 + (row === 2 ? 22 : 0)} ${190 + row * 6} ${30 + row * 18}`}
                fill="none"
                stroke="#22d3ee"
                strokeOpacity={0.45 + row * 0.08}
                strokeWidth="1.2"
              />
            ))}
            {[0, 1, 2, 3, 4, 5, 6].map((col) => (
              <path
                key={col}
                d={`M ${15 + col * 28} 30 Q ${35 + col * 28} 85 ${52 + col * 28} 125`}
                fill="none"
                stroke="#8b5cf6"
                strokeOpacity="0.45"
                strokeWidth="1"
              />
            ))}
            <ellipse cx="115" cy="78" rx="32" ry="15" fill="none" stroke="#f59e0b" strokeWidth="1.5" />
            <text x="115" y="156" textAnchor="middle" fill="#67e8f9" fontSize="9.5" fontFamily="monospace">
              3D DIGITAL TWIN MESH
            </text>
          </g>
        </svg>
        <p className="font-mono-tech text-[10px] text-slate-400">
          LAYERS: REGOLITH ALBEDO · ELEVATION CONTOURS · SLOPE GRADIENT · HAZARD POLYGONS
        </p>
      </div>
    );
  }

  if (agent.visualMode === 'descent-footprint') {
    return (
      <div className="relative flex h-full min-h-[340px] flex-col justify-between overflow-hidden border border-slate-800 bg-[#040812] p-5">
        <div className="flex items-center justify-between font-mono-tech text-[10px] text-blue-300">
          <span>DESCENT TRAJECTORY &amp; TOUCHDOWN FOOTPRINT</span>
          <span>SIMULATED PROFILE</span>
        </div>
        <svg viewBox="0 0 440 220" className="my-2 w-full">
          {/* Terrain ground arc */}
          <path d="M 20 185 Q 150 175 240 186 T 420 182" fill="none" stroke="#475569" strokeWidth="2" />
          {/* Hazard crater on right edge of footprint */}
          <ellipse cx="326" cy="184" rx="28" ry="9" fill="#f59e0b" fillOpacity="0.22" stroke="#f59e0b" strokeWidth="1.5" />
          {/* Footprint ellipse */}
          <ellipse cx="265" cy="184" rx="74" ry="16" fill="#3b82f6" fillOpacity="0.16" stroke="#38bdf8" strokeWidth="1.5" strokeDasharray="5 3" />
          {/* Nominal vs alternative trajectories */}
          <path d="M 75 32 Q 195 55 265 182" fill="none" stroke="#22d3ee" strokeWidth="2.2" />
          <path d="M 75 32 Q 210 42 308 182" fill="none" stroke="#f59e0b" strokeWidth="1.5" strokeDasharray="4 4" />
          {/* Lander icon on curve */}
          <g transform="translate(158, 66)">
            <polygon points="-10,-8 10,-8 13,4 -13,4" fill="#d49b35" stroke="#22d3ee" strokeWidth="1" />
            <line x1="-10" y1="4" x2="-16" y2="14" stroke="#cbd5e1" strokeWidth="1.5" />
            <line x1="10" y1="4" x2="16" y2="14" stroke="#cbd5e1" strokeWidth="1.5" />
          </g>
          <text x="180" y="34" fill="#67e8f9" fontSize="9" fontFamily="monospace">
            NOMINAL APPROACH
          </text>
          <text x="315" y="128" fill="#fbbf24" fontSize="9" fontFamily="monospace">
            ALT SHIFTED PATH
          </text>
          <text x="265" y="210" textAnchor="middle" fill="#93c5fd" fontSize="9" fontFamily="monospace">
            TOUCHDOWN FOOTPRINT // OVERLAP CHECK
          </text>
        </svg>
        <p className="font-mono-tech text-[10px] text-slate-400">
          ILLUSTRATIVE TRAJECTORY GEOMETRY — NOT VALIDATED FLIGHT DYNAMICS
        </p>
      </div>
    );
  }

  if (agent.visualMode === 'plume-dispersion') {
    return (
      <div className="relative flex h-full min-h-[340px] flex-col justify-between overflow-hidden border border-slate-800 bg-[#040812]">
        <img
          src="/assets/lunar-plume-dust.png"
          alt="Illustrative engine plume and lunar dust dispersion"
          className="h-full w-full object-cover opacity-90"
        />
        <svg viewBox="0 0 440 260" className="pointer-events-none absolute inset-0 h-full w-full">
          <path d="M 110 180 Q 75 162 40 165" fill="none" stroke="#fbbf24" strokeWidth="1.6" strokeDasharray="4 3" />
          <path d="M 330 180 Q 365 162 400 165" fill="none" stroke="#fbbf24" strokeWidth="1.6" strokeDasharray="4 3" />
          <rect x="295" y="135" width="120" height="22" fill="#03060d" fillOpacity="0.82" stroke="#f59e0b" strokeWidth="1" />
          <text x="355" y="149" textAnchor="middle" fill="#fbbf24" fontSize="8.5" fontFamily="monospace">
            INSTRUMENT EXPOSURE ZONE
          </text>
        </svg>
        <div className="font-mono-tech absolute right-3 bottom-3 left-3 flex justify-between border border-slate-700/80 bg-[#03060d]/85 px-3 py-1.5 text-[10px] text-amber-300">
          <span>SIMPLIFIED PLUME-SOIL DISPERSION</span>
          <span className="text-slate-400">ILLUSTRATIVE</span>
        </div>
      </div>
    );
  }

  if (agent.visualMode === 'risk-heatmap') {
    return (
      <div className="relative flex h-full min-h-[340px] flex-col justify-between overflow-hidden border border-slate-800 bg-[#040812] p-5">
        <div className="flex items-center justify-between font-mono-tech text-[10px] text-violet-300">
          <span>MULTI-LAYER RISK FUSION HEATMAP</span>
          <span>DETERMINISTIC SCORING</span>
        </div>
        <div className="my-3 grid grid-cols-6 gap-1.5">
          {[
            0.18, 0.22, 0.35, 0.62, 0.79, 0.44,
            0.14, 0.19, 0.28, 0.54, 0.85, 0.68,
            0.12, 0.16, 0.24, 0.39, 0.66, 0.51,
            0.21, 0.29, 0.45, 0.58, 0.72, 0.42,
          ].map((val, idx) => {
            const bg =
              val > 0.7
                ? 'bg-amber-500/45 border-amber-400/70 text-amber-200'
                : val > 0.45
                ? 'bg-violet-500/35 border-violet-400/60 text-violet-200'
                : 'bg-cyan-500/20 border-cyan-400/40 text-cyan-200';
            return (
              <div
                key={idx}
                className={`flex h-11 items-center justify-center border font-mono-tech text-[10px] ${bg}`}
              >
                {val.toFixed(2)}
              </div>
            );
          })}
        </div>
        <div className="grid grid-cols-3 gap-2 font-mono-tech text-[10px]">
          <div className="border border-cyan-500/30 bg-cyan-500/10 p-2 text-cyan-200">
            TERRAIN: 38% WEIGHT
          </div>
          <div className="border border-violet-500/30 bg-violet-500/10 p-2 text-violet-200">
            FOOTPRINT: 34% WEIGHT
          </div>
          <div className="border border-amber-500/30 bg-amber-500/10 p-2 text-amber-200">
            UNCERTAINTY: +PENALTY
          </div>
        </div>
      </div>
    );
  }

  if (agent.visualMode === 'pari-voice') {
    return (
      <div className="relative flex h-full min-h-[340px] flex-col justify-between overflow-hidden border border-cyan-500/35 bg-[#040812] p-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-mono-tech text-[11px] text-cyan-300">
            <Mic className="h-4 w-4 animate-pulse" />
            <span>PARI — PERSONAL AI RESEARCH INTERFACE</span>
          </div>
          <span className="font-mono-tech rounded border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] text-cyan-200">
            OFFLINE VOICE
          </span>
        </div>

        {/* Illuminated Audio Waveform */}
        <div className="my-5 flex h-20 items-center justify-center gap-1.5 border border-slate-800 bg-slate-950/80 px-4">
          {[28, 52, 74, 42, 88, 65, 95, 54, 78, 38, 64, 84, 48, 70, 32, 58, 42, 24].map((h, i) => (
            <span
              key={i}
              className="w-1.5 rounded-full bg-gradient-to-t from-violet-500 to-cyan-300"
              style={{ height: `${h}%` }}
            />
          ))}
        </div>

        <div className="space-y-2.5 text-xs">
          <div className="border-l-2 border-slate-600 bg-slate-900/70 px-3 py-2 text-slate-300">
            <span className="font-mono-tech block text-[10px] text-slate-400">OPERATOR QUERY</span>
            &ldquo;Why was Site Beta flagged for additional review?&rdquo;
          </div>
          <div className="border-l-2 border-cyan-400 bg-cyan-950/30 px-3 py-2 text-cyan-100">
            <span className="font-mono-tech block text-[10px] text-cyan-300">PARI EXPLANATION</span>
            Site Beta exhibits a partial illumination shadow gap along the southern crater rim, raising slope uncertainty beyond the nominal review threshold.
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="relative flex h-full min-h-[340px] flex-col justify-between overflow-hidden border border-slate-800 bg-[#040812] p-5">
      <div className="flex items-center justify-between font-mono-tech text-[10px] text-cyan-300">
        <span>CANDIDATE LANDING SITES // COMPARATIVE MATRIX</span>
        <span>HUMAN REVIEW GATE</span>
      </div>
      <div className="my-3 space-y-2.5">
        {[
          { site: 'SITE ALPHA', status: 'FAVORABLE (DEMO)', badge: 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200', note: 'Lowest hazard count · High local evidence' },
          { site: 'SITE BETA', status: 'NEEDS REVIEW', badge: 'border-violet-400/50 bg-violet-500/15 text-violet-200', note: 'Shadow gap · Additional DEM check advised' },
          { site: 'SITE GAMMA', status: 'HIGH HAZARD', badge: 'border-amber-400/50 bg-amber-500/15 text-amber-200', note: 'Crater wall slope + 11 boulder detections' },
        ].map((row) => (
          <div key={row.site} className="flex flex-wrap items-center justify-between gap-2 border border-slate-800 bg-slate-950/75 px-3.5 py-3">
            <div>
              <p className="font-mono-tech text-xs font-semibold text-white">{row.site}</p>
              <p className="mt-0.5 text-xs text-slate-400">{row.note}</p>
            </div>
            <span className={`font-mono-tech border px-2 py-0.5 text-[10px] ${row.badge}`}>
              {row.status}
            </span>
          </div>
        ))}
      </div>
      <p className="font-mono-tech text-[10px] text-slate-400">
        TRANSPARENT RULE RANKING · ESCALATES TO HUMAN MISSION REVIEW WHEN EVIDENCE IS INSUFFICIENT
      </p>
    </div>
  );
}

export function SevenAgentsSection() {
  const [activeId, setActiveId] = useState<string>(AGENTS[0].id);
  const activeAgent = AGENTS.find((a) => a.id === activeId) ?? AGENTS[0];

  return (
    <section
      id="intelligence"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#03060d] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div>
            <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
              03 // SEVEN INTELLIGENCE AGENTS
            </p>
            <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              SEVEN INTELLIGENCE CAPABILITIES.
              <span className="mt-1 block text-cyan-300">ONE CONNECTED MISSION.</span>
            </h2>
          </div>

          {/* Architectural Clarity Note */}
          <div className="max-w-md border-l-2 border-violet-400/70 bg-violet-500/5 px-4 py-3">
            <div className="flex items-center gap-2 font-mono-tech text-[11px] font-semibold text-violet-300">
              <AlertCircle className="h-3.5 w-3.5" />
              COORDINATED COMPUTATIONAL ARCHITECTURE
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-300">
              These are not seven independent LLMs. Each capability combines specialized computer
              vision, terrain processing, deterministic simulations, or rule analysis; local AI
              powers natural-language understanding and explanations.
            </p>
          </div>
        </div>

        {/* Agent Selector Strip (A1 - A7) */}
        <div className="mt-12 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
          {AGENTS.map((agent) => {
            const active = agent.id === activeId;
            return (
              <button
                key={agent.id}
                type="button"
                onClick={() => setActiveId(agent.id)}
                className={`cursor-pointer border px-3 py-3 text-left transition ${
                  active
                    ? 'border-cyan-400 bg-cyan-500/15 shadow-[0_0_24px_rgba(34,211,238,0.14)]'
                    : 'border-slate-800 bg-[#070c18] hover:border-slate-600'
                }`}
              >
                <div className="font-mono-tech text-[11px] font-bold text-cyan-300">
                  {agent.code}
                </div>
                <div className="mt-1 line-clamp-2 text-xs font-medium text-slate-100">
                  {agent.name.replace(' AGENT', '').replace(' (PARI)', '')}
                </div>
              </button>
            );
          })}
        </div>

        {/* Active Agent Spotlight */}
        <div className="mt-6 grid grid-cols-1 gap-8 border border-slate-800 bg-[#060b16] p-6 sm:p-8 lg:grid-cols-12">
          <div className="flex flex-col justify-between lg:col-span-5">
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="font-mono-tech border border-cyan-400/50 bg-cyan-500/15 px-2.5 py-1 text-xs font-bold text-cyan-200">
                  {activeAgent.code}
                </span>
                <span className="font-mono-tech flex items-center gap-1.5 text-[11px] text-slate-400">
                  <Cpu className="h-3.5 w-3.5 text-violet-400" />
                  {activeAgent.computeKind}
                </span>
              </div>

              <h3 className="font-display mt-4 text-2xl font-bold text-white sm:text-3xl">
                {activeAgent.name}
              </h3>

              <p className="mt-3 text-sm font-medium text-cyan-200/90">
                Purpose: <span className="font-normal text-slate-300">{activeAgent.purpose}</span>
              </p>

              <div className="mt-6">
                <p className="font-mono-tech text-[11px] tracking-[0.18em] text-slate-400">
                  CORE CAPABILITIES
                </p>
                <ul className="mt-3 space-y-2.5">
                  {activeAgent.capabilities.map((cap) => (
                    <li key={cap} className="flex items-start gap-2.5 text-sm text-slate-200">
                      <Check className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                      <span>{cap}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {activeAgent.id === 'a6' && (
                <div className="mt-6 border border-cyan-500/35 bg-cyan-500/5 p-3.5">
                  <p className="font-mono-tech text-[11px] font-semibold text-cyan-300">
                    PARI — PERSONAL AI RESEARCH INTERFACE
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-300">
                    An offline hands-free voice assistant designed to let mission operators navigate
                    LUNAR ECHO, request analysis and understand mission results using natural language.
                  </p>
                </div>
              )}
            </div>
          </div>

          <div className="lg:col-span-7">
            <AgentVisual agent={activeAgent} />
          </div>
        </div>
      </div>
    </section>
  );
}
