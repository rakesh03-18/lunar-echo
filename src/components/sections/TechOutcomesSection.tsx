import { CheckCircle2, Code2, Server, Brain, ScanSearch, Mic, Globe2, Box, HardDrive } from 'lucide-react';

const TECH_STACK = [
  {
    category: 'Frontend',
    items: 'React, TypeScript, Three.js, React Three Fiber',
    description: 'Interactive 3D lunar scenes, telemetry UI, and scientific overlays.',
    status: 'Active in Presentation & UI Layer',
    icon: Code2,
  },
  {
    category: 'Backend',
    items: 'Python, FastAPI',
    description: 'Local orchestration APIs coordinating analysis modules and simulation state.',
    status: 'Local Orchestration Architecture',
    icon: Server,
  },
  {
    category: 'Local AI',
    items: 'Ollama, Qwen',
    description: 'On-device natural language understanding and human-readable explanations.',
    status: 'Local AI Runtime Target',
    icon: Brain,
  },
  {
    category: 'Computer Vision',
    items: 'YOLO-based detection pipeline',
    description: 'Candidate crater and boulder detection, subject to lunar-specific training and validation.',
    status: 'Pipeline Design / Validation Required',
    icon: ScanSearch,
  },
  {
    category: 'Speech',
    items: 'Whisper.cpp, Piper',
    description: 'Offline speech-to-text recognition and local neural voice synthesis for PARI.',
    status: 'Local Voice Architecture (Mocked on Web)',
    icon: Mic,
  },
  {
    category: 'Terrain Data',
    items: 'LROC, LOLA & lunar DEM/DTM datasets',
    description: 'Orbital imagery and laser altimetry elevation models for surface analysis.',
    status: 'Compatible Data Specification',
    icon: Globe2,
  },
  {
    category: 'Visualization',
    items: 'Three.js, scientific terrain layers & charts',
    description: 'Elevation gradients, slope heatmaps, trajectory arcs, and footprint overlays.',
    status: 'Active in 3D Digital Twin',
    icon: Box,
  },
  {
    category: 'Storage',
    items: 'SQLite and local files',
    description: 'Self-contained persistence for evidence records, scenarios, and terrain tiles.',
    status: 'Offline Persistence Design',
    icon: HardDrive,
  },
];

const OUTCOMES = [
  'Unified terrain and mission analysis.',
  'Interactive 3D terrain inspection.',
  'Descent and plume scenario exploration.',
  'Transparent risk assessment.',
  'Uncertainty-aware comparisons.',
  'Offline-first local processing.',
  'Voice-enabled mission interaction.',
  'Evidence-based human-reviewed recommendations.',
];

export function TechOutcomesSection() {
  return (
    <>
      {/* 15. TECHNOLOGY STACK */}
      <section
        id="technology"
        className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#03060d] py-24 sm:py-32"
      >
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-3xl">
            <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
              11 // TECHNOLOGY STACK
            </p>
            <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              BUILT ON OPEN, LOCAL-CAPABLE ENGINEERING TOOLS.
            </h2>
            <p className="mt-4 text-sm text-slate-400">
              Component roles distinguish active presentation capabilities from local backend
              services and lunar-specific model validation milestones.
            </p>
          </div>

          <div className="mt-12 grid grid-cols-1 gap-px border border-slate-800 bg-slate-800 sm:grid-cols-2 lg:grid-cols-4">
            {TECH_STACK.map((tech) => {
              const Icon = tech.icon;
              return (
                <div key={tech.category} className="flex flex-col justify-between bg-[#050a14] p-6">
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="font-mono-tech text-[11px] tracking-wider text-cyan-400">
                        {tech.category.toUpperCase()}
                      </span>
                      <Icon className="h-4 w-4 text-slate-400" />
                    </div>
                    <h3 className="font-display mt-3 text-lg font-semibold text-white">
                      {tech.items}
                    </h3>
                    <p className="mt-2 text-xs leading-relaxed text-slate-300">
                      {tech.description}
                    </p>
                  </div>
                  <p className="font-mono-tech mt-5 border-t border-slate-800/80 pt-3 text-[10px] text-slate-400">
                    {tech.status}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 16. PROJECT OUTCOMES AND VALUE */}
      <section
        id="about"
        className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#050914] py-24 sm:py-32"
      >
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
            {/* Strong Central Visual */}
            <div className="lg:col-span-6">
              <div className="relative overflow-hidden border border-slate-800 bg-[#03060d]">
                <img
                  src="/assets/lunar-surface-closeup.png"
                  alt="Lunar terrain mission intelligence synthesis"
                  loading="lazy"
                  className="aspect-[4/3] w-full object-cover opacity-80"
                />
                <div className="absolute inset-0 bg-gradient-to-tr from-[#03060d]/90 via-transparent to-cyan-950/30" />
                <div className="absolute right-5 bottom-5 left-5 border border-cyan-500/35 bg-[#03060d]/88 p-4 backdrop-blur-sm">
                  <p className="font-mono-tech text-[10px] tracking-[0.2em] text-cyan-300">
                    MISSION DECISION-SUPPORT PRINCIPLE
                  </p>
                  <p className="mt-1.5 text-sm text-slate-200">
                    LUNAR ECHO augments mission teams with unified evidence and scenario
                    exploration—keeping final authority with human engineers.
                  </p>
                </div>
              </div>
            </div>

            {/* Supporting Outcomes */}
            <div className="lg:col-span-6">
              <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
                12 // PROJECT OUTCOMES &amp; VALUE
              </p>
              <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
                MAKING LUNAR LANDING DECISIONS MORE UNDERSTANDABLE.
              </h2>

              <ul className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {OUTCOMES.map((val) => (
                  <li
                    key={val}
                    className="flex items-start gap-2.5 border-l-2 border-cyan-500/50 bg-[#070d1a] px-3.5 py-3 text-sm text-slate-200"
                  >
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                    <span>{val}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
