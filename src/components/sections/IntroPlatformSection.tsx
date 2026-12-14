import { Database, ArrowRight, Cpu, ShieldCheck } from 'lucide-react';

const INPUTS = [
  'Lunar surface imagery',
  'Elevation models',
  'Mission parameters',
  'Landing-site candidates',
];

const CAPABILITIES = [
  '1. Terrain Intelligence',
  '2. 3D Lunar Reconstruction',
  '3. Descent Simulation',
  '4. Plume Intelligence',
  '5. Risk Assessment',
  '6. Explainability and Voice',
  '7. Decision and Recommendation',
];

const OUTPUTS = [
  'Terrain hazard maps',
  '3D lunar terrain',
  'Descent scenarios',
  'Plume visualizations',
  'Risk analysis',
  'Explainable recommendations',
];

export function IntroPlatformSection() {
  return (
    <section
      id="platform"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#050914] bg-telemetry-grid py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:items-end">
          <div className="lg:col-span-7">
            <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
              02 // THE PLATFORM
            </p>
            <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              FROM RAW LUNAR DATA TO MISSION INTELLIGENCE.
            </h2>
          </div>
          <div className="lg:col-span-5">
            <p className="text-sm leading-relaxed text-slate-300 sm:text-base">
              LUNAR ECHO integrates seven coordinated computational capabilities on top of shared
              evidence infrastructure—turning raw orbital imagery and mission assumptions into
              traceable, human-reviewed landing intelligence.
            </p>
          </div>
        </div>

        {/* Visual Data-to-Intelligence Transformation Flow */}
        <div className="mt-14 grid grid-cols-1 items-stretch gap-6 lg:grid-cols-12">
          {/* INPUTS */}
          <div className="flex flex-col justify-between border border-slate-800 bg-[#080f1e]/90 p-6 lg:col-span-3">
            <div>
              <div className="font-mono-tech flex items-center gap-2 text-xs tracking-[0.18em] text-cyan-300">
                <Database className="h-4 w-4" />
                <span>MISSION INPUTS</span>
              </div>
              <ul className="mt-5 space-y-3">
                {INPUTS.map((item) => (
                  <li
                    key={item}
                    className="flex items-center justify-between border-l-2 border-cyan-500/60 bg-slate-900/60 px-3 py-2.5 text-sm text-slate-200"
                  >
                    <span>{item}</span>
                    <ArrowRight className="h-3.5 w-3.5 text-cyan-400/70" />
                  </li>
                ))}
              </ul>
            </div>
            <p className="font-mono-tech mt-6 text-[10px] tracking-wider text-slate-400">
              LOCAL INGESTION // OFFLINE READY
            </p>
          </div>

          {/* CORE ENGINE + SHARED EVIDENCE INFRASTRUCTURE */}
          <div className="relative flex flex-col justify-between overflow-hidden border border-cyan-500/35 bg-gradient-to-b from-[#0b1529] to-[#070d1a] p-6 lg:col-span-6">
            <div>
              <div className="flex items-center justify-between">
                <span className="font-mono-tech flex items-center gap-2 text-xs tracking-[0.18em] text-white">
                  <Cpu className="h-4 w-4 text-cyan-400" />
                  LUNAR ECHO INTELLIGENCE CORE
                </span>
                <span className="font-mono-tech rounded border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] text-cyan-300">
                  7 CAPABILITIES
                </span>
              </div>

              <div className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {CAPABILITIES.map((cap, idx) => (
                  <div
                    key={cap}
                    className={`border px-3 py-2 font-mono-tech text-xs ${
                      idx === 5
                        ? 'border-violet-400/40 bg-violet-500/10 text-violet-200 sm:col-span-2'
                        : 'border-slate-700/80 bg-slate-950/70 text-slate-200'
                    }`}
                  >
                    {cap}
                  </div>
                ))}
              </div>
            </div>

            {/* Shared Infrastructure Callout */}
            <div className="mt-6 border border-amber-400/35 bg-amber-500/5 p-4">
              <div className="flex items-start gap-3">
                <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
                <div>
                  <p className="font-mono-tech text-xs font-semibold tracking-wider text-amber-300">
                    MISSION EVIDENCE &amp; EXPLAINABILITY CENTRE
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-300">
                    Shared system infrastructure—not an additional AI agent. It records evidence,
                    assumptions, confidence, and simulation results across every capability in real
                    time.
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* OUTPUTS */}
          <div className="flex flex-col justify-between border border-slate-800 bg-[#080f1e]/90 p-6 lg:col-span-3">
            <div>
              <div className="font-mono-tech flex items-center gap-2 text-xs tracking-[0.18em] text-violet-300">
                <span>INTELLIGENCE OUTPUTS</span>
              </div>
              <ul className="mt-5 space-y-3">
                {OUTPUTS.map((item) => (
                  <li
                    key={item}
                    className="flex items-center gap-2.5 border-r-2 border-violet-500/60 bg-slate-900/60 px-3 py-2.5 text-sm text-slate-200"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-violet-400" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
            <p className="font-mono-tech mt-6 text-[10px] tracking-wider text-slate-400">
              EVIDENCE-LINKED // HUMAN-REVIEWED
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
