import { WifiOff, AlertTriangle } from 'lucide-react';

const BOUNDARY_NOTES = [
  'Required models and datasets must be downloaded before disconnection.',
  'Agents communicate through local APIs and internal functions.',
  'Results, telemetry logs, and audit trails are stored locally.',
  'New external datasets cannot be fetched without a communication connection.',
  'Offline operation does not imply flight certification.',
];

export function ArchitectureSection() {
  return (
    <section
      id="architecture"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#03060d] bg-telemetry-grid py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div>
            <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
              09 // OFFLINE-FIRST ARCHITECTURE
            </p>
            <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              MISSION INTELLIGENCE
              <span className="mt-1 block text-slate-400">WITHOUT CLOUD DEPENDENCY.</span>
            </h2>
          </div>

          <div className="inline-flex items-center gap-2 border border-cyan-500/35 bg-cyan-500/10 px-3.5 py-2 font-mono-tech text-xs text-cyan-200">
            <WifiOff className="h-4 w-4 text-cyan-400" />
            LOCALHOST / AIR-GAPPED EXECUTION TOPOLOGY
          </div>
        </div>

        {/* Technical Dark Architecture Illustration */}
        <div className="mt-12 border border-slate-800 bg-[#040812] p-4 sm:p-8">
          <svg
            viewBox="0 0 1040 460"
            className="w-full"
            aria-label="LUNAR ECHO offline-first system architecture schematic"
          >
            {/* Outer Local Machine Boundary */}
            <rect
              x="16"
              y="16"
              width="1008"
              height="428"
              rx="6"
              fill="#050a14"
              stroke="#1e293b"
              strokeWidth="1.5"
              strokeDasharray="8 5"
            />
            <text x="36" y="40" fill="#64748b" fontSize="10.5" fontFamily="monospace">
              LOCAL WORKSTATION / ONBOARD MISSION NODE (ZERO EXTERNAL CLOUD CALLS AT RUNTIME)
            </text>

            {/* Connecting Bus Lines */}
            <path d="M 270 115 L 390 115" stroke="#22d3ee" strokeWidth="1.8" />
            <path d="M 270 135 L 340 135 L 340 275 L 390 275" stroke="#8b5cf6" strokeWidth="1.6" strokeDasharray="4 3" />
            <path d="M 650 115 L 740 115" stroke="#22d3ee" strokeWidth="1.8" />
            <path d="M 650 135 L 700 135 L 700 225 L 740 225" stroke="#f59e0b" strokeWidth="1.6" />
            <path d="M 520 170 L 520 225" stroke="#22d3ee" strokeWidth="1.8" />
            <path d="M 520 330 L 520 365" stroke="#38bdf8" strokeWidth="1.6" />
            <path d="M 650 285 L 740 345" stroke="#94a3b8" strokeWidth="1.5" strokeDasharray="4 4" />

            {/* Animated Signal Pulses */}
            <circle r="3.5" fill="#22d3ee">
              <animateMotion dur="3s" repeatCount="indefinite" path="M 270 115 L 390 115 L 520 115 L 520 225" />
            </circle>
            <circle r="3.5" fill="#fbbf24">
              <animateMotion dur="3.4s" begin="0.8s" repeatCount="indefinite" path="M 740 225 L 700 225 L 700 135 L 650 135" />
            </circle>

            {/* 1. FRONTEND */}
            <g transform="translate(40, 68)">
              <rect width="230" height="105" rx="4" fill="#091324" stroke="#22d3ee" strokeWidth="1.5" />
              <text x="16" y="26" fill="#22d3ee" fontSize="10" fontFamily="monospace">FRONTEND LAYER</text>
              <text x="16" y="50" fill="#ffffff" fontSize="14" fontFamily="sans-serif" fontWeight="bold">React + Three.js</text>
              <text x="16" y="72" fill="#94a3b8" fontSize="10" fontFamily="monospace">3D Digital Twin &amp; Mission UI</text>
              <text x="16" y="88" fill="#64748b" fontSize="9.5" fontFamily="monospace">Local WebSocket / REST Client</text>
            </g>

            {/* 2. SPEECH INTERFACE */}
            <g transform="translate(40, 225)">
              <rect width="230" height="105" rx="4" fill="#091324" stroke="#8b5cf6" strokeWidth="1.5" />
              <text x="16" y="26" fill="#c4b5fd" fontSize="10" fontFamily="monospace">OFFLINE SPEECH (PARI)</text>
              <text x="16" y="50" fill="#ffffff" fontSize="14" fontFamily="sans-serif" fontWeight="bold">Whisper.cpp + Piper</text>
              <text x="16" y="72" fill="#94a3b8" fontSize="10" fontFamily="monospace">Local STT &amp; Neural TTS</text>
              <text x="16" y="88" fill="#64748b" fontSize="9.5" fontFamily="monospace">Controlled Command Routing</text>
            </g>

            {/* 3. LOCAL ORCHESTRATION */}
            <g transform="translate(390, 68)">
              <rect width="260" height="105" rx="4" fill="#0b172c" stroke="#22d3ee" strokeWidth="1.8" />
              <text x="16" y="26" fill="#22d3ee" fontSize="10" fontFamily="monospace">LOCAL ORCHESTRATION</text>
              <text x="16" y="50" fill="#ffffff" fontSize="14" fontFamily="sans-serif" fontWeight="bold">Python + FastAPI</text>
              <text x="16" y="72" fill="#94a3b8" fontSize="10" fontFamily="monospace">Agent Coordination &amp; Evidence Bus</text>
              <text x="16" y="88" fill="#64748b" fontSize="9.5" fontFamily="monospace">Internal Functions &amp; Local APIs</text>
            </g>

            {/* 4. COMPUTATION ENGINE */}
            <g transform="translate(390, 225)">
              <rect width="260" height="105" rx="4" fill="#091324" stroke="#38bdf8" strokeWidth="1.5" />
              <text x="16" y="26" fill="#7dd3fc" fontSize="10" fontFamily="monospace">COMPUTATION MODULES</text>
              <text x="16" y="48" fill="#ffffff" fontSize="12.5" fontFamily="sans-serif" fontWeight="bold">CV · Terrain · Sim · Risk</text>
              <text x="16" y="69" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">Computer vision + DEM processing</text>
              <text x="16" y="86" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">Simplified sims + deterministic risk</text>
            </g>

            {/* 5. LOCAL AI */}
            <g transform="translate(740, 68)">
              <rect width="250" height="105" rx="4" fill="#091324" stroke="#8b5cf6" strokeWidth="1.5" />
              <text x="16" y="26" fill="#c4b5fd" fontSize="10" fontFamily="monospace">LOCAL AI ENGINE</text>
              <text x="16" y="50" fill="#ffffff" fontSize="14" fontFamily="sans-serif" fontWeight="bold">Ollama + Qwen</text>
              <text x="16" y="72" fill="#94a3b8" fontSize="10" fontFamily="monospace">NLU, Narrative Explanations</text>
              <text x="16" y="88" fill="#64748b" fontSize="9.5" fontFamily="monospace">Pre-cached Local Weights</text>
            </g>

            {/* 6. TERRAIN DATASETS */}
            <g transform="translate(740, 195)">
              <rect width="250" height="100" rx="4" fill="#091324" stroke="#f59e0b" strokeWidth="1.5" />
              <text x="16" y="26" fill="#fcd34d" fontSize="10" fontFamily="monospace">TERRAIN DATASETS</text>
              <text x="16" y="48" fill="#ffffff" fontSize="13.5" fontFamily="sans-serif" fontWeight="bold">LROC + LOLA Data</text>
              <text x="16" y="69" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">Pre-loaded Optical &amp; Elevation</text>
              <text x="16" y="84" fill="#64748b" fontSize="9.5" fontFamily="monospace">Lunar DEM / DTM Tiles</text>
            </g>

            {/* 7. LOCAL STORAGE */}
            <g transform="translate(390, 365)">
              <rect width="600" height="62" rx="4" fill="#070e1c" stroke="#475569" strokeWidth="1.4" />
              <text x="20" y="26" fill="#cbd5e1" fontSize="10" fontFamily="monospace">PERSISTENT LOCAL STORAGE</text>
              <text x="20" y="46" fill="#ffffff" fontSize="13" fontFamily="sans-serif" fontWeight="bold">
                Local Files + SQLite — Mission Evidence Centre Logs, Artifacts &amp; Scenario Snapshots
              </text>
            </g>
          </svg>
        </div>

        {/* Operational Boundaries */}
        <div className="mt-8 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-5">
          {BOUNDARY_NOTES.map((note, idx) => (
            <div
              key={note}
              className={`border p-4 ${
                idx === 4
                  ? 'border-amber-400/45 bg-amber-500/5'
                  : 'border-slate-800 bg-[#060b16]'
              }`}
            >
              <div className="flex items-center gap-2 font-mono-tech text-[10px] tracking-wider text-slate-400">
                {idx === 4 && <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />}
                <span>BOUNDARY 0{idx + 1}</span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-200">{note}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
