import { ArrowRight, Layers } from 'lucide-react';

interface FinalCtaFooterProps {
  onExploreConsole?: () => void;
}

export function FinalCtaFooter({ onExploreConsole }: FinalCtaFooterProps) {
  const scrollTo = (id: string) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <>
      {/* 17. FINAL CALL TO ACTION */}
      <section className="relative overflow-hidden border-t border-slate-800/80 bg-[#03060d] py-28 sm:py-36">
        <img
          src="/assets/lunar-south-pole-earth.png"
          alt="Lunar South Pole horizon with Earth visible in space"
          loading="lazy"
          className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-50"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#03060d] via-[#03060d]/65 to-[#03060d]/90" />

        <div className="relative z-10 mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
          <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-300">
            DETECT · SIMULATE · CHALLENGE · EXPLAIN · REVIEW
          </p>
          <h2 className="font-display mt-4 text-3xl font-bold tracking-tight text-white sm:text-5xl lg:text-6xl">
            THE NEXT FRONTIER NEEDS BETTER DECISIONS.
          </h2>
          <p className="mx-auto mt-5 max-w-2xl text-sm leading-relaxed text-slate-300 sm:text-base">
            Explore how LUNAR ECHO brings terrain intelligence, simulation, explainability and
            local AI together to support more informed lunar landing decisions.
          </p>

          <div className="mt-9 flex flex-wrap items-center justify-center gap-4">
            <button
              type="button"
              onClick={() => {
                if (onExploreConsole) {
                  onExploreConsole();
                } else {
                  scrollTo('digital-twin');
                }
              }}
              className="group inline-flex cursor-pointer items-center gap-2 rounded-md bg-cyan-400 px-6 py-3.5 text-sm font-semibold text-slate-950 shadow-[0_0_28px_rgba(34,211,238,0.3)] transition hover:bg-cyan-300"
            >
              Explore LUNAR ECHO
              <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </button>
            <button
              type="button"
              onClick={() => scrollTo('architecture')}
              className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-slate-500/80 bg-[#050a14]/85 px-6 py-3.5 text-sm font-medium text-slate-100 backdrop-blur-sm transition hover:border-cyan-400 hover:text-cyan-200"
            >
              <Layers className="h-4 w-4 text-violet-400" />
              View System Architecture
            </button>
          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="border-t border-slate-800/80 bg-[#02040a] py-12">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col justify-between gap-8 md:flex-row md:items-center">
            <div>
              <p className="font-display text-base font-bold tracking-[0.2em] text-white">
                LUNAR ECHO
              </p>
              <p className="mt-1 text-xs text-slate-400">
                AI-Powered Lunar Landing Intelligence System
              </p>
              <p className="font-mono-tech mt-2 text-[10px] tracking-wider text-slate-500">
                PUBLIC PRESENTATION SITE · SEPARATE FROM INTERNAL MISSION CONSOLE · NOT FLIGHT CERTIFIED
              </p>
            </div>

            <div className="flex flex-wrap gap-x-6 gap-y-2 text-xs text-slate-400">
              {[
                { label: 'Home', id: 'home' },
                { label: 'The Challenge', id: 'challenge' },
                { label: 'Our Intelligence', id: 'intelligence' },
                { label: 'How It Works', id: 'how-it-works' },
                { label: 'Digital Twin', id: 'digital-twin' },
                { label: 'PARI', id: 'pari' },
                { label: 'Technology', id: 'technology' },
                { label: 'About', id: 'about' },
              ].map((item) => (
                <a
                  key={item.id}
                  href={`#${item.id}`}
                  onClick={(e) => {
                    e.preventDefault();
                    scrollTo(item.id);
                  }}
                  className="hover:text-cyan-300"
                >
                  {item.label}
                </a>
              ))}
            </div>
          </div>

          <div className="mt-8 border-t border-slate-900 pt-6 font-mono-tech text-[10px] text-slate-500 flex flex-wrap justify-between gap-2">
            <span>STACK: REACT · TYPESCRIPT · THREE.JS · PYTHON · FASTAPI · OLLAMA + QWEN · WHISPER.CPP · PIPER</span>
            <span>DEMONSTRATION DATA &amp; PROCEDURAL TERRAIN ONLY</span>
          </div>
        </div>
      </footer>
    </>
  );
}
