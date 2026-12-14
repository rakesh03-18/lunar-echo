import { useState } from 'react';
import { STRESS_TEST_SCENARIOS } from '../../data/missionData';
import { ArrowRight, ShieldAlert, FileWarning, CheckCircle2 } from 'lucide-react';

export function StressTestSection() {
  const [selectedId, setSelectedId] = useState(STRESS_TEST_SCENARIOS[0].id);
  const current =
    STRESS_TEST_SCENARIOS.find((s) => s.id === selectedId) ?? STRESS_TEST_SCENARIOS[0];

  return (
    <section
      id="stress-testing"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#03060d] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="font-mono-tech text-xs tracking-[0.22em] text-amber-400">
            07 // MISSION STRESS TESTING
          </p>
          <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
            DON&apos;T JUST TEST THE BEST CASE.
            <span className="mt-1 block text-amber-300">CHALLENGE THE WORST CASE.</span>
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-slate-300 sm:text-base">
            LUNAR ECHO investigates how a landing decision shifts when assumptions break. Select a
            perturbation below to inspect how simulated risk, evidence sufficiency, and site
            recommendations react—illustrated for demonstration, not real mission probabilities.
          </p>
        </div>

        {/* Interactive Perturbation Tabs */}
        <div className="mt-10 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {STRESS_TEST_SCENARIOS.map((item) => {
            const active = item.id === selectedId;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedId(item.id)}
                className={`cursor-pointer border px-4 py-3 text-left transition ${
                  active
                    ? 'border-amber-400 bg-amber-500/12 shadow-[0_0_24px_rgba(245,158,11,0.12)]'
                    : 'border-slate-800 bg-[#060b16] hover:border-slate-600'
                }`}
              >
                <div className="font-mono-tech text-[10px] tracking-wider text-amber-300">
                  PERTURBATION CASE
                </div>
                <div className="mt-1 text-sm font-semibold text-white">{item.label}</div>
              </button>
            );
          })}
        </div>

        {/* Animated Scenario Comparison Panel */}
        <div className="mt-6 border border-slate-800 bg-[#060b16] p-6 sm:p-8">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
            <div>
              <span className="font-mono-tech text-[11px] tracking-wider text-amber-400">
                ACTIVE STRESS PARAMETER
              </span>
              <h3 className="font-display mt-1 text-xl font-bold text-white sm:text-2xl">
                {current.label} — <span className="text-slate-300 font-normal text-base">{current.perturbation}</span>
              </h3>
            </div>
            <span className="font-mono-tech border border-amber-400/40 bg-amber-500/10 px-3 py-1 text-xs text-amber-300">
              {current.riskDelta} (ILLUSTRATIVE)
            </span>
          </div>

          {/* Original vs Modified Comparison Grid */}
          <div className="mt-6 grid grid-cols-1 items-stretch gap-4 lg:grid-cols-11">
            {/* ORIGINAL */}
            <div className="border border-cyan-500/30 bg-[#040914] p-5 lg:col-span-5">
              <div className="flex items-center gap-2 font-mono-tech text-xs text-cyan-300">
                <CheckCircle2 className="h-4 w-4" />
                ORIGINAL BASELINE SCENARIO
              </div>
              <dl className="mt-4 space-y-3 text-xs">
                <div>
                  <dt className="font-mono-tech text-slate-400">RISK LEVEL (DEMO)</dt>
                  <dd className="mt-1 text-sm font-semibold text-slate-100">{current.originalRisk}</dd>
                </div>
                <div>
                  <dt className="font-mono-tech text-slate-400">RECOMMENDATION</dt>
                  <dd className="mt-1 text-sm text-cyan-200">{current.recommendationBefore}</dd>
                </div>
              </dl>
            </div>

            {/* TRANSITION ARROW */}
            <div className="flex items-center justify-center py-2 lg:col-span-1">
              <div className="flex h-10 w-10 items-center justify-center rounded-full border border-amber-400/50 bg-amber-500/10 text-amber-300">
                <ArrowRight className="h-5 w-5 rotate-90 lg:rotate-0" />
              </div>
            </div>

            {/* MODIFIED */}
            <div className="border border-amber-500/45 bg-amber-950/15 p-5 lg:col-span-5">
              <div className="flex items-center gap-2 font-mono-tech text-xs text-amber-300">
                <ShieldAlert className="h-4 w-4" />
                MODIFIED STRESS SCENARIO
              </div>
              <dl className="mt-4 space-y-3 text-xs">
                <div>
                  <dt className="font-mono-tech text-slate-400">RISK CHANGE (DEMO)</dt>
                  <dd className="mt-1 text-sm font-semibold text-amber-200">{current.modifiedRisk}</dd>
                </div>
                <div>
                  <dt className="font-mono-tech text-slate-400">EVIDENCE CHANGE</dt>
                  <dd className="mt-1 text-sm text-slate-200">{current.evidenceChange}</dd>
                </div>
                <div>
                  <dt className="font-mono-tech text-slate-400">RECOMMENDATION CHANGE</dt>
                  <dd className="mt-1 text-sm font-semibold text-amber-300">
                    {current.recommendationAfter}
                  </dd>
                </div>
              </dl>
            </div>
          </div>

          <div className="mt-5 flex items-start gap-2.5 border-t border-slate-800 pt-4 text-xs text-slate-300">
            <FileWarning className="mt-0.5 h-4 w-4 shrink-0 text-violet-400" />
            <span>{current.explanation}</span>
          </div>
        </div>
      </div>
    </section>
  );
}
