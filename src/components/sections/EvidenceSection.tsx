import { useState } from 'react';
import { EVIDENCE_RECORDS } from '../../data/missionData';
import { ShieldCheck, FileText, Eye } from 'lucide-react';

export function EvidenceSection() {
  const [selectedId, setSelectedId] = useState(EVIDENCE_RECORDS[0].id);
  const record =
    EVIDENCE_RECORDS.find((r) => r.id === selectedId) ?? EVIDENCE_RECORDS[0];

  return (
    <section
      id="evidence"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#050914] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
            10 // MISSION EVIDENCE &amp; EXPLAINABILITY
          </p>
          <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
            EVERY RECOMMENDATION SHOULD HAVE A REASON.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-slate-300 sm:text-base">
            The Mission Evidence Centre binds every hazard score and ranking to its underlying
            data source, assumptions, measurement vs. inference type, and uncertainty—supporting
            transparent human review.
          </p>
        </div>

        {/* Futuristic Scientific Evidence Dashboard */}
        <div className="mt-12 grid grid-cols-1 gap-6 border border-slate-800 bg-[#040812] p-5 sm:p-7 lg:grid-cols-12">
          {/* Left: Linked Terrain Image with Hazard Markers & Audit Stream */}
          <div className="flex flex-col gap-5 lg:col-span-5">
            <div className="relative aspect-[16/10] overflow-hidden border border-slate-800 bg-slate-950">
              <img
                src="/assets/lunar-crater-boulder-dem.png"
                alt="Linked lunar terrain evidence tile with hazard overlays"
                loading="lazy"
                className="h-full w-full object-cover opacity-80"
              />
              <svg viewBox="0 0 400 250" className="pointer-events-none absolute inset-0 h-full w-full">
                <circle cx="155" cy="118" r="45" fill="none" stroke="#22d3ee" strokeWidth="1.5" strokeDasharray="5 3" />
                <rect x="92" y="72" width="28" height="24" fill="#f59e0b" fillOpacity="0.2" stroke="#f59e0b" strokeWidth="1.4" />
                <text x="155" y="182" textAnchor="middle" fill="#67e8f9" fontSize="9" fontFamily="monospace">
                  SITE ALPHA // LINKED EVIDENCE TILE
                </text>
              </svg>
              <div className="font-mono-tech absolute top-2.5 left-2.5 bg-[#03060d]/85 px-2.5 py-1 text-[10px] text-cyan-300">
                PROVENANCE LINKED
              </div>
            </div>

            {/* Record Selector List */}
            <div className="space-y-2">
              <p className="font-mono-tech text-[10px] tracking-[0.18em] text-slate-400">
                EVIDENCE LEDGER ENTRIES (DEMO TRACE)
              </p>
              {EVIDENCE_RECORDS.map((ev) => {
                const active = ev.id === selectedId;
                return (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => setSelectedId(ev.id)}
                    className={`flex w-full cursor-pointer items-center justify-between border px-3.5 py-2.5 text-left transition ${
                      active
                        ? 'border-cyan-400 bg-cyan-500/12'
                        : 'border-slate-800 bg-[#070c18] hover:border-slate-600'
                    }`}
                  >
                    <div>
                      <span className="font-mono-tech text-[11px] font-bold text-cyan-300">
                        {ev.id}
                      </span>
                      <span className="ml-2 text-xs text-slate-200">{ev.agent}</span>
                    </div>
                    <span className="font-mono-tech text-[10px] text-slate-400">
                      {ev.inferenceType.toUpperCase()}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right: Full Structured Evidence Record Inspector */}
          <div className="flex flex-col justify-between border border-slate-800 bg-[#060c18] p-6 lg:col-span-7">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-4">
                <div className="flex items-center gap-2 font-mono-tech text-xs text-cyan-300">
                  <FileText className="h-4 w-4" />
                  <span>EVIDENCE RECORD // {record.id}</span>
                </div>
                <span className="font-mono-tech text-[11px] text-slate-400">
                  {record.timestamp}
                </span>
              </div>

              <dl className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="border-l-2 border-cyan-500/60 bg-slate-950/60 p-3.5">
                  <dt className="font-mono-tech text-[10px] text-slate-400">AGENT RESPONSIBLE</dt>
                  <dd className="mt-1 text-sm font-semibold text-white">{record.agent}</dd>
                </div>
                <div className="border-l-2 border-violet-500/60 bg-slate-950/60 p-3.5">
                  <dt className="font-mono-tech text-[10px] text-slate-400">
                    MEASUREMENT / INFERENCE TYPE
                  </dt>
                  <dd className="mt-1 text-sm font-semibold text-violet-200">
                    {record.inferenceType}
                  </dd>
                </div>
                <div className="border border-slate-800 bg-slate-950/60 p-3.5 sm:col-span-2">
                  <dt className="font-mono-tech text-[10px] text-slate-400">DATA SOURCE</dt>
                  <dd className="mt-1 text-sm text-slate-200">{record.dataSource}</dd>
                </div>
                <div className="border border-slate-800 bg-slate-950/60 p-3.5 sm:col-span-2">
                  <dt className="font-mono-tech text-[10px] text-slate-400">FINDING</dt>
                  <dd className="mt-1 text-sm font-medium text-cyan-100">{record.finding}</dd>
                </div>
                <div className="border border-slate-800 bg-slate-950/60 p-3.5">
                  <dt className="font-mono-tech text-[10px] text-slate-400">CONFIDENCE</dt>
                  <dd className="mt-1 text-xs text-slate-200">{record.confidence}</dd>
                </div>
                <div className="border border-slate-800 bg-slate-950/60 p-3.5">
                  <dt className="font-mono-tech text-[10px] text-slate-400">UNCERTAINTY</dt>
                  <dd className="mt-1 text-xs text-amber-200">{record.uncertainty}</dd>
                </div>
                <div className="border border-slate-800 bg-slate-950/60 p-3.5">
                  <dt className="font-mono-tech text-[10px] text-slate-400">ASSUMPTIONS</dt>
                  <dd className="mt-1 text-xs text-slate-300">{record.assumptions}</dd>
                </div>
                <div className="border border-slate-800 bg-slate-950/60 p-3.5">
                  <dt className="font-mono-tech text-[10px] text-slate-400">SIMULATION RESULT</dt>
                  <dd className="mt-1 text-xs text-cyan-200">{record.simulationResult}</dd>
                </div>
              </dl>
            </div>

            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
              <div className="flex items-center gap-2 text-xs text-slate-300">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                <span>Designed for human-in-the-loop engineering sign-off</span>
              </div>
              <span className="inline-flex items-center gap-1.5 font-mono-tech text-[10px] text-cyan-300">
                <Eye className="h-3.5 w-3.5" />
                FULL AUDIT TRACEABILITY
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
