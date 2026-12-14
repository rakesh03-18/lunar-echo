import { lazy, Suspense } from 'react';
import { ArrowDown, ArrowRight, Orbit, Terminal } from 'lucide-react';

const HeroLunarScene = lazy(() =>
  import('../three/HeroLunarScene').then((mod) => ({ default: mod.HeroLunarScene }))
);

interface HeroSectionProps {
  onOpenMissionConsole?: () => void;
}

const HERO_HIGHLIGHTS = [
  {
    num: '01',
    title: 'UNDERSTAND',
    detail: 'Terrain hazard detection and 3D lunar reconstruction.',
  },
  {
    num: '02',
    title: 'SIMULATE',
    detail: 'Descent, touchdown and plume interaction scenarios.',
  },
  {
    num: '03',
    title: 'DECIDE',
    detail: 'Integrated risk assessment and explainable landing-site recommendations.',
  },
];

export function HeroSection({ onOpenMissionConsole }: HeroSectionProps) {
  const scrollTo = (id: string) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <section
      id="home"
      className="relative flex min-h-screen w-full scroll-mt-20 flex-col justify-between overflow-x-clip bg-[#03060d]"
    >
      {/* Full-Screen 3D Lunar Environment (Non-blocking Suspense) */}
      <Suspense
        fallback={
          <div className="absolute inset-0 bg-[#03060d]">
            <img
              src="/assets/lunar-south-pole-earth.png"
              alt="Lunar horizon preview"
              className="h-full w-full object-cover opacity-55"
            />
          </div>
        }
      >
        <HeroLunarScene />
      </Suspense>

      {/* Atmospheric Readability Vignettes (Pointer-events-none so 3D remains interactive) */}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-[#03060d]/80 via-transparent to-[#03060d]" />
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#03060d]/92 via-[#03060d]/45 to-transparent lg:w-3/5" />

      {/* Top HUD Layer */}
      <div className="pointer-events-none relative z-10 mx-auto flex w-full max-w-7xl items-start justify-between px-4 pt-24 sm:px-6 lg:px-8">
        {/* LEFT SCIENTIFIC HUD */}
        <div className="hidden border-l border-cyan-400/50 bg-[#03060d]/65 px-4 py-3 backdrop-blur-sm sm:block">
          <div className="font-mono-tech space-y-1 text-[11px] leading-relaxed tracking-[0.13em]">
            <div className="flex items-center gap-2 text-cyan-300">
              <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-pulse" />
              <span>MISSION: LUNAR ECHO</span>
            </div>
            <div className="text-slate-200">
              MISSION TYPE: AI-POWERED LUNAR LANDING INTELLIGENCE
            </div>
            <div className="text-slate-300">SYSTEM: SEVEN-AGENT LOCAL AI ARCHITECTURE</div>
            <div className="text-amber-300/95">STATUS: INTERACTIVE DEMONSTRATION</div>
          </div>
        </div>

        {/* RIGHT SCIENTIFIC HUD */}
        <div className="hidden border-r border-violet-400/50 bg-[#03060d]/65 px-4 py-3 text-right backdrop-blur-sm sm:block">
          <div className="font-mono-tech space-y-1 text-[11px] leading-relaxed tracking-[0.13em]">
            <div className="text-cyan-300">MULTI-AGENT INTELLIGENCE</div>
            <div className="text-slate-200">CANDIDATES: ALPHA / BETA / GAMMA</div>
            <div className="flex items-center justify-end gap-2 text-cyan-200">
              <span>TERRAIN ANALYSIS: AVAILABLE</span>
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            </div>
            <div className="text-violet-300">DECISION SUPPORT: ENABLED</div>
          </div>
        </div>
      </div>

      {/* Main Editorial Hero Content — Compact left column keeps 3D lander unobstructed */}
      <div className="pointer-events-none relative z-10 mx-auto my-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="max-w-xl rounded-lg bg-[#03060d]/45 p-1 backdrop-blur-[2px] sm:bg-transparent sm:p-0 sm:backdrop-blur-none lg:max-w-[560px]">
          <p className="font-mono-tech mb-4 inline-flex items-center gap-2 border border-cyan-400/35 bg-cyan-500/10 px-3 py-1 text-[11px] font-medium tracking-[0.2em] text-cyan-300">
            <Orbit className="h-3.5 w-3.5" />
            NEXT-GENERATION LUNAR MISSION INTELLIGENCE
          </p>

          <h1 className="font-display text-3xl font-bold tracking-tight text-white sm:text-5xl lg:text-[3.1rem] lg:leading-[1.08]">
            DON&apos;T JUST FIND A{' '}
            <span className="text-cyan-300">LANDING SITE.</span>
            <br />
            UNDERSTAND{' '}
            <span className="text-cyan-300">EVERY RISK</span> BEFORE TOUCHDOWN.
          </h1>

          <p className="mt-4 max-w-lg rounded border-l-2 border-cyan-400/40 bg-[#03060d]/60 px-3.5 py-2.5 text-sm leading-relaxed text-slate-200 backdrop-blur-sm sm:text-[15px]">
            LUNAR ECHO is an AI-powered lunar landing intelligence system that analyses lunar
            terrain, reconstructs 3D landing environments, simulates descent and plume scenarios,
            and generates explainable, evidence-based landing-site recommendations.
          </p>

          <p className="font-mono-tech mt-3.5 text-[11px] font-medium tracking-[0.18em] text-cyan-200/90">
            DETECT &middot; RECONSTRUCT &middot; SIMULATE &middot; ASSESS &middot; RECOMMEND
          </p>

          {/* Three Compact Capability Highlights */}
          <div className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-3">
            {HERO_HIGHLIGHTS.map((hl) => (
              <div
                key={hl.num}
                className="border border-slate-800/90 bg-[#050b16]/85 px-3 py-2.5 backdrop-blur-sm"
              >
                <div className="font-mono-tech text-[10px] font-semibold tracking-wider text-cyan-300">
                  {hl.num}. {hl.title}
                </div>
                <p className="mt-1 text-[11px] leading-snug text-slate-300">{hl.detail}</p>
              </div>
            ))}
          </div>

          {/* Three Action Buttons */}
          <div className="pointer-events-auto mt-6 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => {
                if (onOpenMissionConsole) {
                  onOpenMissionConsole();
                } else {
                  scrollTo('intelligence');
                }
              }}
              className="group inline-flex cursor-pointer items-center gap-2 rounded-md bg-cyan-400 px-4 py-2.5 font-mono-tech text-xs font-semibold tracking-wider text-slate-950 shadow-[0_0_24px_rgba(34,211,238,0.35)] transition hover:bg-cyan-300"
            >
              EXPLORE THE SYSTEM
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </button>
            <button
              type="button"
              onClick={() => scrollTo('how-it-works')}
              className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-slate-600/80 bg-[#080f1e]/85 px-4 py-2.5 font-mono-tech text-xs font-medium tracking-wider text-slate-100 backdrop-blur-sm transition hover:border-cyan-400/60 hover:text-cyan-200"
            >
              HOW IT WORKS
            </button>
            <button
              type="button"
              onClick={() => {
                if (onOpenMissionConsole) {
                  onOpenMissionConsole();
                } else {
                  scrollTo('digital-twin');
                }
              }}
              className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-violet-400/50 bg-violet-500/15 px-4 py-2.5 font-mono-tech text-xs font-medium tracking-wider text-violet-200 backdrop-blur-sm transition hover:bg-violet-500/25 hover:text-white"
            >
              <Terminal className="h-3.5 w-3.5 text-violet-300" />
              OPEN MISSION CONTROL
            </button>
          </div>
        </div>
      </div>

      {/* Bottom Scroll Indicator & 3D Interaction Hint */}
      <div className="pointer-events-none relative z-10 mx-auto flex w-full max-w-7xl items-end justify-between px-4 pb-6 sm:px-6 lg:px-8">
        <div className="font-mono-tech text-[10px] tracking-[0.18em] text-slate-400/90">
          INTERACTIVE 3D SCENE // DRAG TO ORBIT LUNAR LANDER
        </div>

        <button
          type="button"
          onClick={() => scrollTo('challenge')}
          className="pointer-events-auto group flex cursor-pointer items-center gap-2 font-mono-tech text-[11px] tracking-[0.18em] text-cyan-300/90 transition hover:text-cyan-200"
        >
          <span>SCROLL TO BEGIN BRIEFING</span>
          <span className="flex h-7 w-7 items-center justify-center rounded-full border border-cyan-400/40 bg-cyan-500/10">
            <ArrowDown className="h-3.5 w-3.5 animate-bounce" />
          </span>
        </button>
      </div>
    </section>
  );
}
