import { useState } from 'react';
import { CHALLENGES, type ChallengeItem } from '../../data/missionData';
import {
  Radio,
  Mountain,
  Crosshair,
  Flame,
  ShieldAlert,
  Layers,
  Settings,
  CheckCircle2,
  Bot,
  Box,
  Check,
  AlertTriangle,
  XCircle,
  Rocket,
  BarChart3,
  Network,
  Target,
  Mic,
  Database,
} from 'lucide-react';

type TerrainLayerId = 'image' | 'elevation' | 'slope' | 'hazard';

const TERRAIN_LAYERS: Array<{ id: TerrainLayerId; label: string }> = [
  { id: 'image', label: 'LUNAR IMAGE' },
  { id: 'elevation', label: 'ELEVATION (DEM)' },
  { id: 'slope', label: 'SLOPE MAP' },
  { id: 'hazard', label: 'HAZARD DETECTION' },
];

function TerrainIntelligenceVisual({ item }: { item: ChallengeItem }) {
  const [activeLayer, setActiveLayer] = useState<TerrainLayerId>('image');

  return (
    <div className="overflow-hidden rounded-xl border border-cyan-500/35 bg-[#040914] p-3 shadow-[0_0_40px_rgba(34,211,238,0.08)]">
      {/* Main Annotated Lunar Frame */}
      <div className="relative aspect-[16/10] w-full overflow-hidden rounded-lg border border-slate-800 bg-[#03060d]">
        <img
          src={item.image}
          alt={item.title}
          loading="lazy"
          className={`h-full w-full object-cover transition duration-500 ${
            activeLayer === 'elevation'
              ? 'hue-rotate-180 saturate-200 contrast-125 brightness-95'
              : activeLayer === 'slope'
              ? 'hue-rotate-90 saturate-150 contrast-150 brightness-90'
              : activeLayer === 'hazard'
              ? 'grayscale contrast-200 brightness-50'
              : 'opacity-90'
          }`}
        />

        {activeLayer === 'elevation' && (
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-tr from-blue-600/35 via-emerald-400/25 to-amber-500/35 mix-blend-color" />
        )}
        {activeLayer === 'slope' && (
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-bl from-cyan-500/30 via-teal-400/20 to-slate-950/40 mix-blend-screen" />
        )}
        {activeLayer === 'hazard' && (
          <div className="pointer-events-none absolute inset-0 bg-red-600/25 mix-blend-screen" />
        )}

        {/* Top-left LROC DEM + IMAGERY Pill */}
        <div className="font-mono-tech absolute top-3 left-3 inline-flex items-center gap-1.5 rounded border border-cyan-400/45 bg-[#040b16]/90 px-2.5 py-1 text-[10px] font-medium tracking-wider text-cyan-200 backdrop-blur-sm">
          <Layers className="h-3 w-3 text-cyan-400" />
          LROC DEM + IMAGERY
        </div>

        {/* Scientific Callout Annotations */}
        <svg
          viewBox="0 0 600 375"
          className="pointer-events-none absolute inset-0 h-full w-full"
        >
          {/* Left High-Risk Slope Zone */}
          <circle
            cx="145"
            cy="228"
            r="68"
            fill="#eab308"
            fillOpacity={activeLayer === 'hazard' ? '0.32' : '0.24'}
            stroke="#facc15"
            strokeWidth="1.6"
            strokeDasharray="6 4"
          />
          <circle cx="145" cy="228" r="2.8" fill="#fef08a" />
          <line x1="145" y1="225" x2="145" y2="178" stroke="#fde047" strokeWidth="1.2" />
          <rect
            x="78"
            y="134"
            width="134"
            height="44"
            rx="4"
            fill="#040812"
            fillOpacity="0.88"
            stroke="#facc15"
            strokeWidth="1.1"
          />
          <text
            x="145"
            y="153"
            textAnchor="middle"
            fill="#fef08a"
            fontSize="11.5"
            fontWeight="bold"
            fontFamily="monospace"
          >
            SLOPE &gt; 15°
          </text>
          <text
            x="145"
            y="169"
            textAnchor="middle"
            fill="#facc15"
            fontSize="10"
            fontFamily="monospace"
          >
            HIGH RISK ZONE
          </text>

          {/* Upper Crater Annotation */}
          <circle
            cx="336"
            cy="108"
            r="58"
            fill="#8b5cf6"
            fillOpacity="0.16"
            stroke="#a78bfa"
            strokeWidth="1.8"
          />
          <circle cx="336" cy="108" r="2.8" fill="#c4b5fd" />
          <line x1="364" y1="92" x2="404" y2="68" stroke="#e2e8f0" strokeWidth="1.2" />
          <circle cx="404" cy="68" r="3" fill="#ffffff" />
          <rect
            x="408"
            y="38"
            width="102"
            height="42"
            rx="4"
            fill="#040812"
            fillOpacity="0.88"
            stroke="#a78bfa"
            strokeWidth="1.1"
          />
          <text
            x="459"
            y="55"
            textAnchor="middle"
            fill="#e9d5ff"
            fontSize="11"
            fontWeight="bold"
            fontFamily="monospace"
          >
            CRATER
          </text>
          <text
            x="459"
            y="71"
            textAnchor="middle"
            fill="#cbd5e1"
            fontSize="10"
            fontFamily="monospace"
          >
            D = 1.28 km
          </text>

          {/* Lower-Right Boulder Annotation */}
          <rect
            x="324"
            y="258"
            width="58"
            height="54"
            fill="#22d3ee"
            fillOpacity="0.12"
            stroke="#22d3ee"
            strokeWidth="1.6"
          />
          <circle cx="353" cy="285" r="2.5" fill="#67e8f9" />
          <line x1="382" y1="274" x2="412" y2="256" stroke="#67e8f9" strokeWidth="1.2" />
          <rect
            x="412"
            y="226"
            width="92"
            height="42"
            rx="4"
            fill="#040812"
            fillOpacity="0.88"
            stroke="#22d3ee"
            strokeWidth="1.1"
          />
          <text
            x="458"
            y="243"
            textAnchor="middle"
            fill="#a5f3fc"
            fontSize="11"
            fontWeight="bold"
            fontFamily="monospace"
          >
            BOULDER
          </text>
          <text
            x="458"
            y="259"
            textAnchor="middle"
            fill="#e2e8f0"
            fontSize="10"
            fontFamily="monospace"
          >
            ≈ 12 m
          </text>
        </svg>
      </div>

      {/* 4 Interactive Layer Thumbnails */}
      <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {TERRAIN_LAYERS.map((layer) => {
          const isSelected = activeLayer === layer.id;
          return (
            <button
              key={layer.id}
              type="button"
              onClick={() => setActiveLayer(layer.id)}
              className={`group cursor-pointer overflow-hidden rounded border text-left transition ${
                isSelected
                  ? 'border-cyan-400 bg-cyan-950/30 shadow-[0_0_16px_rgba(34,211,238,0.22)]'
                  : 'border-slate-800 bg-[#050a14] hover:border-slate-600'
              }`}
            >
              <div className="relative h-14 w-full overflow-hidden bg-[#03060d]">
                <img
                  src={item.image}
                  alt={layer.label}
                  loading="lazy"
                  className={`h-full w-full object-cover ${
                    layer.id === 'elevation'
                      ? 'hue-rotate-180 saturate-200 contrast-125'
                      : layer.id === 'slope'
                      ? 'hue-rotate-90 saturate-150 contrast-150'
                      : layer.id === 'hazard'
                      ? 'grayscale contrast-200 brightness-50'
                      : 'opacity-85'
                  }`}
                />
                {layer.id === 'elevation' && (
                  <div className="absolute inset-0 bg-gradient-to-r from-blue-600/55 via-emerald-400/50 to-red-500/55 mix-blend-color" />
                )}
                {layer.id === 'slope' && (
                  <div className="absolute inset-0 bg-gradient-to-tr from-cyan-500/45 via-emerald-400/35 to-slate-950/50 mix-blend-screen" />
                )}
                {layer.id === 'hazard' && (
                  <svg viewBox="0 0 120 56" className="absolute inset-0 h-full w-full">
                    <rect width="120" height="56" fill="#030508" fillOpacity="0.6" />
                    <circle cx="34" cy="30" r="10" fill="#ef4444" fillOpacity="0.82" />
                    <circle cx="82" cy="22" r="7" fill="none" stroke="#ef4444" strokeWidth="2.4" />
                    <circle cx="96" cy="34" r="5" fill="#dc2626" fillOpacity="0.85" />
                  </svg>
                )}
              </div>
              <div
                className={`font-mono-tech px-2 py-1 text-center text-[9.5px] tracking-wider ${
                  isSelected ? 'text-cyan-200' : 'text-slate-300'
                }`}
              >
                {layer.label}
              </div>
            </button>
          );
        })}
      </div>

      {/* Bottom Telemetry Strip */}
      <div className="font-mono-tech mt-2.5 rounded border border-slate-800/90 bg-[#030710] px-3 py-1.5 text-[10px] tracking-wider text-cyan-300/90">
        {item.telemetryTag}
      </div>
    </div>
  );
}

function ChallengeVisual({ item }: { item: ChallengeItem }) {
  if (item.visualType === 'terrain') {
    return <TerrainIntelligenceVisual item={item} />;
  }

  return (
    <div className="relative aspect-[16/10] w-full overflow-hidden border border-slate-800/90 bg-[#050a14]">
      <img
        src={item.image}
        alt={item.title}
        loading="lazy"
        className="h-full w-full object-cover opacity-90 transition-transform duration-700 hover:scale-[1.03]"
      />
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#03060d]/85 via-transparent to-[#03060d]/25" />

      {item.visualType === 'uncertainty' && (
        <svg viewBox="0 0 400 250" className="pointer-events-none absolute inset-0 h-full w-full">
          <ellipse
            cx="200"
            cy="142"
            rx="94"
            ry="44"
            fill="#22d3ee"
            fillOpacity="0.08"
            stroke="#22d3ee"
            strokeWidth="1.5"
            strokeDasharray="6 4"
          />
          <circle cx="200" cy="142" r="4" fill="#22d3ee" />
          <text x="200" y="128" textAnchor="middle" fill="#bae6fd" fontSize="8.5" fontFamily="monospace">
            NOMINAL AIMPOINT
          </text>
          <circle cx="258" cy="156" r="14" fill="#f59e0b" fillOpacity="0.24" stroke="#f59e0b" strokeWidth="1.4" />
          <text x="258" y="182" textAnchor="middle" fill="#fbbf24" fontSize="8.5" fontFamily="monospace">
            OVERLAP HAZARD
          </text>
        </svg>
      )}

      {item.visualType === 'plume' && (
        <svg viewBox="0 0 400 250" className="pointer-events-none absolute inset-0 h-full w-full">
          <path d="M 200 55 L 110 185 M 200 55 L 290 185" stroke="#f59e0b" strokeWidth="1.2" strokeDasharray="4 4" opacity="0.75" />
          <path d="M 160 175 Q 105 162 55 170" fill="none" stroke="#fbbf24" strokeWidth="1.5" />
          <path d="M 240 175 Q 295 162 345 170" fill="none" stroke="#fbbf24" strokeWidth="1.5" />
          <rect x="280" y="132" width="102" height="20" fill="#03060d" fillOpacity="0.82" stroke="#f59e0b" strokeWidth="0.9" />
          <text x="331" y="145" textAnchor="middle" fill="#fbbf24" fontSize="8" fontFamily="monospace">
            EJECTA EXPOSURE
          </text>
        </svg>
      )}

      {item.visualType === 'risk' && (
        <svg viewBox="0 0 400 250" className="pointer-events-none absolute inset-0 h-full w-full">
          <g opacity="0.68">
            <rect x="70" y="60" width="60" height="45" fill="#22d3ee" fillOpacity="0.16" stroke="#22d3ee" strokeWidth="0.8" />
            <rect x="130" y="60" width="60" height="45" fill="#8b5cf6" fillOpacity="0.22" stroke="#8b5cf6" strokeWidth="0.8" />
            <rect x="190" y="60" width="60" height="45" fill="#f59e0b" fillOpacity="0.28" stroke="#f59e0b" strokeWidth="0.8" />
            <rect x="250" y="60" width="60" height="45" fill="#ef4444" fillOpacity="0.3" stroke="#ef4444" strokeWidth="0.8" />
            <rect x="130" y="105" width="60" height="45" fill="#f59e0b" fillOpacity="0.24" stroke="#f59e0b" strokeWidth="0.8" />
            <rect x="190" y="105" width="60" height="45" fill="#22d3ee" fillOpacity="0.18" stroke="#22d3ee" strokeWidth="0.8" />
          </g>
          <rect x="70" y="166" width="240" height="22" fill="#03060d" fillOpacity="0.86" stroke="#8b5cf6" strokeWidth="0.9" />
          <text x="190" y="180" textAnchor="middle" fill="#ddd6fe" fontSize="8.5" fontFamily="monospace">
            TERRAIN + DESCENT + PLUME + UNCERTAINTY
          </text>
        </svg>
      )}

      <div className="font-mono-tech absolute right-3 bottom-3 left-3 flex items-center justify-between border border-slate-700/80 bg-[#03060d]/85 px-3 py-1.5 text-[10px] tracking-wider text-cyan-200 backdrop-blur-sm">
        <span>{item.telemetryTag}</span>
        <span className="text-slate-400">DEMO VISUAL</span>
      </div>
    </div>
  );
}

type TouchdownScenarioKey = 'nominal' | 'shifted60' | 'shifted120';

const TOUCHDOWN_SCENARIOS: Array<{
  key: TouchdownScenarioKey;
  title: string;
  offset: string;
  stroke: string;
  cx: number;
  statusNote: string;
}> = [
  {
    key: 'nominal',
    title: 'Nominal',
    offset: '(0 m)',
    stroke: '#22c55e',
    cx: 56,
    statusNote: 'Nominal target center clear in demo terrain.',
  },
  {
    key: 'shifted60',
    title: 'Shifted',
    offset: '(+60 m)',
    stroke: '#f59e0b',
    cx: 70,
    statusNote: 'Perimeter boulder enters 220 m dispersion edge.',
  },
  {
    key: 'shifted120',
    title: 'Shifted',
    offset: '(+120 m)',
    stroke: '#ef4444',
    cx: 86,
    statusNote: 'Significant hazard overlap detected — re-targeting flagged.',
  },
];

function LandingUncertaintyShowcase({
  item,
  idx,
}: {
  item: ChallengeItem;
  idx: number;
}) {
  const [scenario, setScenario] = useState<TouchdownScenarioKey>('nominal');
  const activeScenario =
    TOUCHDOWN_SCENARIOS.find((s) => s.key === scenario) ?? TOUCHDOWN_SCENARIOS[0];

  return (
    <article className="reveal-section py-12 lg:py-16">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
        {/* Left Column: Challenge + The LUNAR ECHO Approach */}
        <div className="lg:col-span-4">
          <div className="flex items-center gap-3">
            <span className="font-mono-tech flex h-8 w-8 items-center justify-center border border-amber-400/50 bg-amber-500/10 text-xs font-semibold text-amber-300">
              {item.code}
            </span>
            <Crosshair className="h-4 w-4 text-cyan-400" />
            <span className="font-mono-tech text-[11px] tracking-[0.18em] text-slate-400">
              CHALLENGE FACTOR 0{idx + 1}
            </span>
          </div>

          <h3 className="font-display mt-4 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            {item.title}
          </h3>
          <div className="mt-2 h-0.5 w-16 bg-cyan-400" />

          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            {item.summary}
          </p>

          {/* THE LUNAR ECHO APPROACH */}
          <div className="mt-6 rounded-lg border border-cyan-500/35 bg-[#060d1b] p-4 sm:p-5">
            <div className="font-mono-tech mb-3 inline-flex items-center gap-1.5 rounded border border-cyan-400/50 bg-[#040a14] px-3 py-1 text-[11px] font-semibold tracking-[0.16em] text-cyan-300">
              <Settings className="h-3.5 w-3.5" />
              THE LUNAR ECHO APPROACH
            </div>
            <p className="text-sm font-semibold text-white">
              {item.approachHeadline}
            </p>
            <ul className="mt-3.5 space-y-2.5">
              {item.approachPoints?.map((point) => {
                const colonIdx = point.indexOf(':');
                const lead = colonIdx > -1 ? point.slice(0, colonIdx + 1) : '';
                const rest = colonIdx > -1 ? point.slice(colonIdx + 1) : point;
                return (
                  <li
                    key={point}
                    className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-300"
                  >
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                    <span>
                      {lead && <strong className="text-slate-100">{lead}</strong>}
                      {rest}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>

        {/* Right Column: Descent Scene + Touchdown Scenarios + Agent & Output */}
        <div className="space-y-4 lg:col-span-8">
          {/* Top Row: Main Descent Visual + Touchdown Scenarios */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            <div className="relative overflow-hidden rounded-lg border border-cyan-500/35 bg-[#040812] xl:col-span-8">
              <img
                src={item.image}
                alt="Lunar lander descent trajectory and landing footprint hazard overlap"
                loading="lazy"
                className="h-full w-full object-cover"
              />
              <div className="font-mono-tech border-t border-slate-800/80 bg-[#040914]/90 px-3 py-1.5 text-[10px] text-cyan-200">
                SCENARIO ACTIVE: {activeScenario.title.toUpperCase()} {activeScenario.offset} —{' '}
                <span className="text-slate-300">{activeScenario.statusNote}</span>
              </div>
            </div>

            {/* TOUCHDOWN SCENARIOS Panel */}
            <div className="flex flex-col justify-between rounded-lg border border-cyan-500/35 bg-[#050c19] p-3.5 xl:col-span-4">
              <p className="font-mono-tech text-center text-[11px] font-semibold tracking-[0.16em] text-cyan-300">
                TOUCHDOWN SCENARIOS
              </p>

              <div className="mt-3 space-y-2.5">
                {TOUCHDOWN_SCENARIOS.map((sc) => {
                  const selected = sc.key === scenario;
                  return (
                    <button
                      key={sc.key}
                      type="button"
                      onClick={() => setScenario(sc.key)}
                      className={`flex w-full cursor-pointer items-center justify-between gap-2.5 rounded border p-2 text-left transition ${
                        selected
                          ? 'border-cyan-400 bg-cyan-950/35 shadow-[0_0_16px_rgba(34,211,238,0.18)]'
                          : 'border-slate-800 bg-[#040812] hover:border-slate-600'
                      }`}
                    >
                      {/* Mini crater dispersion thumbnail */}
                      <div className="relative h-12 w-20 shrink-0 overflow-hidden rounded border border-slate-700 bg-[#03060d]">
                        <img
                          src="/assets/lunar-crater-boulder-dem.png"
                          alt={`${sc.title} ${sc.offset}`}
                          loading="lazy"
                          className="h-full w-full object-cover opacity-75"
                        />
                        <svg viewBox="0 0 120 72" className="absolute inset-0 h-full w-full">
                          <ellipse
                            cx={sc.cx}
                            cy="38"
                            rx="32"
                            ry="18"
                            fill={sc.stroke}
                            fillOpacity="0.16"
                            stroke={sc.stroke}
                            strokeWidth="2"
                            strokeDasharray="4 2.5"
                          />
                          <circle cx={sc.cx} cy="38" r="3" fill={sc.stroke} />
                        </svg>
                      </div>

                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-semibold text-white">{sc.title}</div>
                        <div className="font-mono-tech text-[11px] text-slate-300">{sc.offset}</div>
                      </div>

                      <div className="shrink-0">
                        {sc.key === 'nominal' && <Check className="h-4 w-4 text-emerald-400" />}
                        {sc.key === 'shifted60' && (
                          <AlertTriangle className="h-4 w-4 text-amber-400" />
                        )}
                        {sc.key === 'shifted120' && <XCircle className="h-4 w-4 text-red-400" />}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Bottom Row: Responsible Agent + Mission Output + Overlap Risk Heatmap */}
          <div className="grid grid-cols-1 gap-4 rounded-lg border border-slate-800 bg-[#050b16] p-4 md:grid-cols-12">
            {/* RESPONSIBLE AGENT */}
            <div className="md:col-span-4 md:border-r md:border-slate-800 md:pr-4">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.15em] text-slate-300">
                <Rocket className="h-4 w-4 text-cyan-400" />
                RESPONSIBLE AGENT
              </div>
              <div className="mt-3 rounded border border-violet-400/50 bg-violet-950/35 px-3 py-2 text-center font-mono-tech text-xs font-semibold text-violet-100">
                A3 – Descent Simulation Agent
              </div>
              <p className="mt-3 text-xs leading-relaxed text-slate-300">
                {item.missionOutput}
              </p>
            </div>

            {/* MISSION OUTPUT */}
            <div className="md:col-span-8">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.15em] text-slate-300">
                <Layers className="h-4 w-4 text-cyan-400" />
                MISSION OUTPUT
              </div>
              <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-12 sm:items-center">
                <ul className="space-y-1.5 sm:col-span-6">
                  {[
                    'Descent trajectory visualization',
                    'Nominal and shifted touchdown positions',
                    'Landing footprint visualization',
                    'Potential hazard-overlap regions',
                    'Scenario comparison and risk evidence',
                  ].map((out) => (
                    <li
                      key={out}
                      className="flex items-start gap-2 text-xs text-slate-200"
                    >
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" />
                      <span>{out}</span>
                    </li>
                  ))}
                </ul>

                <div className="flex items-center gap-3 sm:col-span-6">
                  <div className="overflow-hidden rounded border border-cyan-500/35 bg-[#03060d]">
                    <img
                      src="/assets/landing-uncertainty-heatmap.jpg"
                      alt="Overlap Risk Illustrative Heatmap"
                      loading="lazy"
                      className="h-24 w-40 object-cover"
                    />
                  </div>
                  <div className="flex flex-col items-start">
                    <span className="font-mono-tech text-[9.5px] leading-tight text-slate-300">
                      Overlap Risk
                      <br />
                      (Illustrative)
                    </span>
                    <div className="mt-1.5 flex items-center gap-1.5">
                      <div className="h-14 w-2.5 rounded-sm bg-gradient-to-b from-red-500 via-emerald-400 to-blue-600" />
                      <div className="flex h-14 flex-col justify-between font-mono-tech text-[9px] text-slate-300">
                        <span>High</span>
                        <span>Medium</span>
                        <span>Low</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Callout Banner */}
      <div className="mt-5 flex flex-col justify-between gap-2 rounded-lg border border-violet-500/40 bg-gradient-to-r from-[#071022] via-[#0b1228] to-[#070c1a] px-4 py-3 sm:flex-row sm:items-center">
        <p className="font-mono-tech text-xs font-semibold tracking-wider text-slate-200">
          // DON&apos;T JUST TARGET A LANDING SITE.{' '}
          <span className="text-cyan-300">
            TEST WHERE THE LANDER COULD ACTUALLY TOUCH DOWN.
          </span>{' '}
          //
        </p>
        <p className="text-[11px] text-slate-400">
          Note: The values and results shown are illustrative (demo) and will be replaced with
          calculated simulation results.
        </p>
      </div>
    </article>
  );
}

type PlumeRegimeKey = 'nominal' | 'thrust' | 'regolith';

const PLUME_REGIMES: Array<{
  key: PlumeRegimeKey;
  label: string;
  note: string;
}> = [
  {
    key: 'nominal',
    label: 'Nominal (Ve)',
    note: 'Baseline exhaust cone; lateral dust sheet stays clear of distant rover.',
  },
  {
    key: 'thrust',
    label: 'Higher Thrust',
    note: 'Increased impingement pressure widens ejecta corridor toward nearby assets.',
  },
  {
    key: 'regolith',
    label: 'Finer Regolith',
    note: 'Low-cohesion fine grains travel farther, raising surface instrument exposure.',
  },
];

function PlumeHazardsShowcase({
  item,
  idx,
}: {
  item: ChallengeItem;
  idx: number;
}) {
  const [regime, setRegime] = useState<PlumeRegimeKey>('nominal');
  const activeRegime = PLUME_REGIMES.find((r) => r.key === regime) ?? PLUME_REGIMES[0];

  return (
    <article className="reveal-section py-12 lg:py-16">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
        {/* Left Column */}
        <div className="lg:col-span-4">
          <div className="flex items-center gap-3">
            <span className="font-mono-tech flex h-8 w-8 items-center justify-center border border-amber-400/50 bg-amber-500/10 text-xs font-semibold text-amber-300">
              {item.code}
            </span>
            <Flame className="h-4 w-4 text-cyan-400" />
            <span className="font-mono-tech text-[11px] tracking-[0.18em] text-slate-400">
              CHALLENGE FACTOR 0{idx + 1}
            </span>
          </div>

          <h3 className="font-display mt-4 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            {item.title}
          </h3>
          <div className="mt-2 h-0.5 w-16 bg-cyan-400" />

          <p className="mt-4 text-sm leading-relaxed text-slate-300">{item.summary}</p>

          {/* THE LUNAR ECHO APPROACH */}
          <div className="mt-6 rounded-lg border border-cyan-500/35 bg-[#060d1b] p-4 sm:p-5">
            <div className="font-mono-tech mb-3 inline-flex items-center gap-1.5 rounded border border-cyan-400/50 bg-[#040a14] px-3 py-1 text-[11px] font-semibold tracking-[0.16em] text-cyan-300">
              <Settings className="h-3.5 w-3.5" />
              THE LUNAR ECHO APPROACH
            </div>
            <p className="text-sm font-semibold text-white">{item.approachHeadline}</p>
            <ul className="mt-3.5 space-y-2.5">
              {item.approachPoints?.map((point) => {
                const colonIdx = point.indexOf(':');
                const lead = colonIdx > -1 ? point.slice(0, colonIdx + 1) : '';
                const rest = colonIdx > -1 ? point.slice(colonIdx + 1) : point;
                return (
                  <li
                    key={point}
                    className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-300"
                  >
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                    <span>
                      {lead && <strong className="text-slate-100">{lead}</strong>}
                      {rest}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-4 lg:col-span-8">
          <div className="overflow-hidden rounded-lg border border-cyan-500/35 bg-[#040812]">
            <img
              src={item.image}
              alt="Lunar lander engine plume interaction, dust dispersion, and nearby equipment exposure"
              loading="lazy"
              className="w-full object-cover"
            />
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/90 bg-[#040914] px-3.5 py-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono-tech mr-1 text-[10px] text-slate-400">
                  INSPECT REGIME:
                </span>
                {PLUME_REGIMES.map((r) => (
                  <button
                    key={r.key}
                    type="button"
                    onClick={() => setRegime(r.key)}
                    className={`cursor-pointer rounded border px-2 py-0.5 font-mono-tech text-[10px] transition ${
                      regime === r.key
                        ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                        : 'border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
              <span className="font-mono-tech text-[10px] text-amber-200/90">
                {activeRegime.note}
              </span>
            </div>
          </div>

          {/* Bottom Grid: Responsible Agent + Mission Output + Particle Exposure */}
          <div className="grid grid-cols-1 gap-4 rounded-lg border border-slate-800 bg-[#050b16] p-4 md:grid-cols-12">
            {/* RESPONSIBLE AGENT */}
            <div className="md:col-span-4 md:border-r md:border-slate-800 md:pr-4">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.15em] text-slate-300">
                <Layers className="h-4 w-4 text-cyan-400" />
                RESPONSIBLE AGENT
              </div>
              <div className="mt-3 rounded border border-violet-400/50 bg-violet-950/35 px-3 py-2 text-center font-mono-tech text-xs font-semibold text-violet-100">
                A4 – Plume Intelligence Agent
              </div>
              <p className="mt-3 text-xs leading-relaxed text-slate-300">
                {item.missionOutput}
              </p>
            </div>

            {/* MISSION OUTPUT */}
            <div className="md:col-span-4 md:border-r md:border-slate-800 md:pr-4">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.15em] text-slate-300">
                <Crosshair className="h-4 w-4 text-cyan-400" />
                MISSION OUTPUT
              </div>
              <ul className="mt-3 space-y-1.5">
                {[
                  '3D plume and dust dispersion visualization',
                  'Potential exposure regions',
                  'Scenario comparison (e.g., thrust, soil type)',
                  'Risk zones for nearby instruments',
                  'Illustrative analysis for mission planning',
                ].map((out) => (
                  <li key={out} className="flex items-start gap-2 text-xs text-slate-200">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" />
                    <span>{out}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* PARTICLE EXPOSURE (ILLUSTRATIVE) */}
            <div className="md:col-span-4">
              <p className="font-mono-tech text-[11px] font-semibold tracking-[0.12em] text-slate-300">
                PARTICLE EXPOSURE (ILLUSTRATIVE)
              </p>
              <div className="mt-2.5 flex items-center gap-2.5">
                <div className="overflow-hidden rounded border border-cyan-500/35 bg-[#03060d]">
                  <img
                    src="/assets/plume-exposure-heatmap.jpg"
                    alt="Particle exposure illustrative heatmap"
                    loading="lazy"
                    className="h-24 w-36 object-cover"
                  />
                </div>
                <div className="flex items-center gap-1.5">
                  <div className="h-20 w-2.5 rounded-sm bg-gradient-to-b from-red-500 via-yellow-400 via-emerald-400 to-blue-600" />
                  <div className="flex h-20 flex-col justify-between font-mono-tech text-[9px] leading-tight text-slate-300">
                    <span>
                      Higher
                      <br />
                      Exposure
                    </span>
                    <span>
                      Lower
                      <br />
                      Exposure
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Callout Banner */}
      <div className="mt-5 flex flex-col justify-between gap-2 rounded-lg border border-violet-500/40 bg-gradient-to-r from-[#071022] via-[#0b1228] to-[#070c1a] px-4 py-3 sm:flex-row sm:items-center">
        <p className="font-mono-tech text-xs font-semibold tracking-wider text-slate-200">
          // UNDERSTAND THE PLUME.{' '}
          <span className="text-cyan-300">ASSESS DUST RISKS.</span>{' '}
          <span className="text-violet-300">PROTECT YOUR MISSION ASSETS.</span> //
        </p>
        <p className="text-[11px] text-slate-400">
          Note: The plume behaviour and dust dispersion are simplified and illustrative for mission
          analysis.
        </p>
      </div>
    </article>
  );
}

type RiskLayerKey = 'terrain' | 'slope' | 'descent' | 'plume' | 'uncertainty';
type RiskSiteKey = 'alpha' | 'beta' | 'gamma';

const RISK_LAYERS: Array<{ key: RiskLayerKey; label: string }> = [
  { key: 'terrain', label: 'Terrain (Hazards)' },
  { key: 'slope', label: 'Slope / Elevation' },
  { key: 'descent', label: 'Descent (Footprint)' },
  { key: 'plume', label: 'Plume (Exposure)' },
  { key: 'uncertainty', label: 'Uncertainty (Range)' },
];

const SITE_RISK_ROWS: Array<{
  key: RiskSiteKey;
  site: string;
  terrain: string;
  descent: string;
  plume: string;
  uncertainty: string;
  overall: 'Low' | 'Medium' | 'High';
}> = [
  {
    key: 'alpha',
    site: 'Site α',
    terrain: 'Low',
    descent: 'Low',
    plume: 'Low',
    uncertainty: 'Medium',
    overall: 'Low',
  },
  {
    key: 'beta',
    site: 'Site β',
    terrain: 'Medium',
    descent: 'Medium',
    plume: 'Low',
    uncertainty: 'Medium',
    overall: 'Medium',
  },
  {
    key: 'gamma',
    site: 'Site γ',
    terrain: 'High',
    descent: 'Medium',
    plume: 'High',
    uncertainty: 'High',
    overall: 'High',
  },
];

function RiskLayerThumbnail({ layerKey, image }: { layerKey: RiskLayerKey; image: string }) {
  return (
    <div className="relative h-9 w-14 shrink-0 overflow-hidden rounded border border-slate-700 bg-[#03060d]">
      {layerKey === 'terrain' && (
        <img src={image} alt="Terrain hazards" loading="lazy" className="h-full w-full object-cover opacity-85" />
      )}
      {layerKey === 'slope' && (
        <>
          <img
            src={image}
            alt="Slope and elevation"
            loading="lazy"
            className="h-full w-full object-cover hue-rotate-180 saturate-200 contrast-125"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-blue-600/55 via-emerald-400/50 to-amber-500/55 mix-blend-color" />
        </>
      )}
      {layerKey === 'descent' && (
        <svg viewBox="0 0 60 36" className="h-full w-full bg-[#040d1e]">
          <path d="M 8 28 Q 30 6 52 28" fill="none" stroke="#22d3ee" strokeWidth="1.5" strokeDasharray="3 2" />
          <circle cx="30" cy="18" r="2.2" fill="#38bdf8" />
          <circle cx="8" cy="28" r="2" fill="#22d3ee" />
          <circle cx="52" cy="28" r="2" fill="#22d3ee" />
        </svg>
      )}
      {layerKey === 'plume' && (
        <div
          className="h-full w-full"
          style={{
            background:
              'radial-gradient(circle at 50% 55%, rgba(226,232,240,0.85) 0%, rgba(148,163,184,0.35) 36%, rgba(8,15,30,0.95) 75%)',
          }}
        />
      )}
      {layerKey === 'uncertainty' && (
        <svg viewBox="0 0 60 36" className="h-full w-full bg-[#070818]">
          <ellipse cx="30" cy="18" rx="18" ry="10" fill="#8b5cf6" fillOpacity="0.18" stroke="#a78bfa" strokeWidth="1.2" strokeDasharray="2.5 2" />
          <circle cx="30" cy="18" r="2.5" fill="#c4b5fd" />
        </svg>
      )}
    </div>
  );
}

function FragmentedRiskShowcase({
  item,
  idx,
}: {
  item: ChallengeItem;
  idx: number;
}) {
  const [activeLayer, setActiveLayer] = useState<RiskLayerKey>('terrain');
  const [selectedSite, setSelectedSite] = useState<RiskSiteKey>('alpha');

  return (
    <article className="reveal-section py-12 lg:py-16">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
        {/* Left Column */}
        <div className="lg:col-span-4">
          <div className="flex items-center gap-3">
            <span className="font-mono-tech flex h-8 w-8 items-center justify-center border border-amber-400/50 bg-amber-500/10 text-xs font-semibold text-amber-300">
              {item.code}
            </span>
            <Layers className="h-4 w-4 text-cyan-400" />
            <span className="font-mono-tech text-[11px] tracking-[0.18em] text-slate-400">
              CHALLENGE FACTOR 0{idx + 1}
            </span>
          </div>

          <h3 className="font-display mt-4 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            {item.title}
          </h3>
          <div className="mt-2 h-0.5 w-16 bg-cyan-400" />

          <p className="mt-4 text-sm leading-relaxed text-slate-300">{item.summary}</p>

          {/* THE LUNAR ECHO APPROACH */}
          <div className="mt-6 rounded-lg border border-cyan-500/35 bg-[#060d1b] p-4 sm:p-5">
            <div className="font-mono-tech mb-3 inline-flex items-center gap-1.5 rounded border border-cyan-400/50 bg-[#040a14] px-3 py-1 text-[11px] font-semibold tracking-[0.16em] text-cyan-300">
              <Settings className="h-3.5 w-3.5" />
              THE LUNAR ECHO APPROACH
            </div>
            <p className="text-sm font-semibold text-white">{item.approachHeadline}</p>
            <ul className="mt-3.5 space-y-2.5">
              {item.approachPoints?.map((point) => {
                const colonIdx = point.indexOf(':');
                const lead = colonIdx > -1 ? point.slice(0, colonIdx + 1) : '';
                const rest = colonIdx > -1 ? point.slice(colonIdx + 1) : point;
                return (
                  <li
                    key={point}
                    className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-300"
                  >
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                    <span>
                      {lead && <strong className="text-slate-100">{lead}</strong>}
                      {rest}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-4 lg:col-span-8">
          {/* Top Row: Integrated Risk Map + Multi-Layer Sidebar */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            <div className="relative overflow-hidden rounded-lg border border-cyan-500/35 bg-[#040812] xl:col-span-8">
              <div className="relative aspect-[16/9] w-full overflow-hidden">
                <img
                  src={item.image}
                  alt="Integrated lunar multi-layer risk map across candidate sites"
                  loading="lazy"
                  className={`h-full w-full object-cover transition duration-500 ${
                    activeLayer === 'slope'
                      ? 'hue-rotate-180 saturate-200 contrast-125'
                      : activeLayer === 'uncertainty'
                      ? 'brightness-75 contrast-125'
                      : 'opacity-85'
                  }`}
                />
                {activeLayer === 'slope' && (
                  <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-blue-600/30 via-emerald-400/20 to-amber-500/30 mix-blend-color" />
                )}

                <svg viewBox="0 0 600 338" className="absolute inset-0 h-full w-full">
                  {/* 6-cell integrated risk grid */}
                  <rect x="135" y="45" width="90" height="82" fill="#22d3ee" fillOpacity={selectedSite === 'alpha' ? '0.28' : '0.16'} stroke="#22d3ee" strokeWidth="1.4" />
                  <rect x="225" y="45" width="90" height="82" fill="#8b5cf6" fillOpacity="0.22" stroke="#8b5cf6" strokeWidth="1.1" />
                  <rect x="315" y="45" width="90" height="82" fill="#f59e0b" fillOpacity="0.24" stroke="#f59e0b" strokeWidth="1.1" />
                  <rect x="405" y="45" width="90" height="82" fill="#ef4444" fillOpacity={selectedSite === 'gamma' ? '0.34' : '0.22'} stroke="#ef4444" strokeWidth="1.4" />
                  <rect x="225" y="127" width="90" height="82" fill="#f59e0b" fillOpacity={selectedSite === 'beta' ? '0.32' : '0.2'} stroke="#f59e0b" strokeWidth="1.4" />
                  <rect x="315" y="127" width="90" height="82" fill="#22d3ee" fillOpacity="0.16" stroke="#22d3ee" strokeWidth="1.1" />

                  {/* SITE Alpha */}
                  <g onClick={() => setSelectedSite('alpha')} className="cursor-pointer">
                    <circle cx="180" cy="86" r="5" fill="#22d3ee" />
                    <circle cx="180" cy="86" r="14" fill="none" stroke="#22d3ee" strokeOpacity="0.55" />
                    <line x1="175" y1="82" x2="122" y2="56" stroke="#22d3ee" strokeWidth="1.1" />
                    <rect x="38" y="34" width="84" height="44" rx="4" fill="#040b16" fillOpacity="0.9" stroke="#22d3ee" strokeWidth="1.2" />
                    <text x="80" y="53" textAnchor="middle" fill="#a5f3fc" fontSize="11.5" fontWeight="bold" fontFamily="monospace">SITE α</text>
                    <text x="80" y="69" textAnchor="middle" fill="#67e8f9" fontSize="9.5" fontFamily="monospace">(Low Risk)</text>
                  </g>

                  {/* SITE Beta */}
                  <g onClick={() => setSelectedSite('beta')} className="cursor-pointer">
                    <circle cx="270" cy="168" r="5" fill="#facc15" />
                    <circle cx="270" cy="168" r="14" fill="none" stroke="#facc15" strokeOpacity="0.55" />
                    <line x1="274" y1="172" x2="294" y2="195" stroke="#facc15" strokeWidth="1.1" />
                    <rect x="278" y="195" width="96" height="44" rx="4" fill="#040b16" fillOpacity="0.9" stroke="#f59e0b" strokeWidth="1.2" />
                    <text x="326" y="214" textAnchor="middle" fill="#fef08a" fontSize="11.5" fontWeight="bold" fontFamily="monospace">SITE β</text>
                    <text x="326" y="230" textAnchor="middle" fill="#fbbf24" fontSize="9.5" fontFamily="monospace">(Medium Risk)</text>
                  </g>

                  {/* SITE Gamma */}
                  <g onClick={() => setSelectedSite('gamma')} className="cursor-pointer">
                    <circle cx="450" cy="86" r="5" fill="#ef4444" />
                    <circle cx="450" cy="86" r="14" fill="none" stroke="#ef4444" strokeOpacity="0.55" />
                    <line x1="455" y1="82" x2="492" y2="58" stroke="#ef4444" strokeWidth="1.1" />
                    <rect x="492" y="36" width="84" height="44" rx="4" fill="#040b16" fillOpacity="0.9" stroke="#ef4444" strokeWidth="1.2" />
                    <text x="534" y="55" textAnchor="middle" fill="#fecaca" fontSize="11.5" fontWeight="bold" fontFamily="monospace">SITE γ</text>
                    <text x="534" y="71" textAnchor="middle" fill="#f87171" fontSize="9.5" fontFamily="monospace">(High Risk)</text>
                  </g>
                </svg>
              </div>

              {/* Integrated Formula Bar */}
              <div className="font-mono-tech flex flex-wrap items-center justify-center gap-2 border-t border-violet-500/35 bg-[#060c1a] px-3 py-2 text-[11px] tracking-wider text-slate-200">
                <span>TERRAIN</span>
                <span className="text-slate-500">+</span>
                <span>DESCENT</span>
                <span className="text-slate-500">+</span>
                <span>PLUME</span>
                <span className="text-slate-500">+</span>
                <span>UNCERTAINTY</span>
                <span className="text-cyan-400">→</span>
                <span className="font-semibold text-cyan-300">INTEGRATED RISK</span>
              </div>
            </div>

            {/* MULTI-LAYER RISK MAP Sidebar */}
            <div className="flex flex-col justify-between rounded-lg border border-cyan-500/35 bg-[#050c19] p-3.5 xl:col-span-4">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.14em] text-cyan-300">
                <Layers className="h-3.5 w-3.5" />
                MULTI-LAYER RISK MAP
              </div>

              <div className="mt-3 space-y-2">
                {RISK_LAYERS.map((layer) => {
                  const selected = activeLayer === layer.key;
                  return (
                    <button
                      key={layer.key}
                      type="button"
                      onClick={() => setActiveLayer(layer.key)}
                      className={`flex w-full cursor-pointer items-center gap-2.5 rounded border p-1.5 text-left transition ${
                        selected
                          ? 'border-cyan-400 bg-cyan-950/35'
                          : 'border-slate-800/90 bg-[#040812] hover:border-slate-600'
                      }`}
                    >
                      <RiskLayerThumbnail layerKey={layer.key} image={item.image} />
                      <span className="text-xs font-medium text-slate-200">{layer.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Bottom Grid: Site Risk Comparison + Responsible Components + Mission Output */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            {/* SITE RISK COMPARISON (ILLUSTRATIVE) */}
            <div className="rounded-lg border border-slate-800 bg-[#050b16] p-4 xl:col-span-5">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.12em] text-cyan-300">
                <BarChart3 className="h-4 w-4" />
                SITE RISK COMPARISON <span className="text-slate-400">(ILLUSTRATIVE)</span>
              </div>

              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead>
                    <tr className="border-b border-slate-800 font-mono-tech text-[9.5px] text-slate-400">
                      <th className="py-1.5 pr-2">Landing Site</th>
                      <th className="py-1.5 px-1.5">Terrain</th>
                      <th className="py-1.5 px-1.5">Descent</th>
                      <th className="py-1.5 px-1.5">Plume</th>
                      <th className="py-1.5 px-1.5">Uncert.</th>
                      <th className="py-1.5 pl-1.5 text-right">Overall</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {SITE_RISK_ROWS.map((row) => {
                      const active = selectedSite === row.key;
                      const badgeCls =
                        row.overall === 'Low'
                          ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-300'
                          : row.overall === 'Medium'
                          ? 'border-amber-400/50 bg-amber-500/15 text-amber-300'
                          : 'border-red-400/50 bg-red-500/15 text-red-300';
                      const sitePillCls =
                        row.key === 'alpha'
                          ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200'
                          : row.key === 'beta'
                          ? 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                          : 'border-red-400/50 bg-red-500/15 text-red-200';
                      return (
                        <tr
                          key={row.key}
                          onClick={() => setSelectedSite(row.key)}
                          className={`cursor-pointer transition ${
                            active ? 'bg-slate-900/80' : 'hover:bg-slate-900/40'
                          }`}
                        >
                          <td className="py-2 pr-2">
                            <span
                              className={`inline-block rounded-full border px-2 py-0.5 font-mono-tech text-[10px] ${sitePillCls}`}
                            >
                              {row.site}
                            </span>
                          </td>
                          <td className="py-2 px-1.5 text-slate-200">{row.terrain}</td>
                          <td className="py-2 px-1.5 text-slate-200">{row.descent}</td>
                          <td className="py-2 px-1.5 text-slate-200">{row.plume}</td>
                          <td className="py-2 px-1.5 text-slate-200">{row.uncertainty}</td>
                          <td className="py-2 pl-1.5 text-right">
                            <span
                              className={`inline-block rounded-full border px-2 py-0.5 font-mono-tech text-[10px] ${badgeCls}`}
                            >
                              {row.overall}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* RESPONSIBLE COMPONENTS */}
            <div className="rounded-lg border border-slate-800 bg-[#050b16] p-4 xl:col-span-4">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.12em] text-cyan-300">
                <Network className="h-4 w-4" />
                RESPONSIBLE COMPONENTS
              </div>
              <div className="mt-3 space-y-2">
                {[
                  { label: 'A5 – Risk Assessment', icon: BarChart3 },
                  { label: 'A6 – Explainability & Voice', icon: Mic },
                  { label: 'A7 – Decision & Recommendation', icon: Target },
                  { label: 'Mission Evidence Centre', icon: Database },
                ].map((comp) => {
                  const CompIcon = comp.icon;
                  return (
                    <div
                      key={comp.label}
                      className="flex items-center gap-2 rounded-full border border-violet-500/45 bg-violet-950/30 px-3 py-1.5 text-xs text-slate-100"
                    >
                      <CompIcon className="h-3.5 w-3.5 shrink-0 text-violet-300" />
                      <span>{comp.label}</span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* MISSION OUTPUT */}
            <div className="rounded-lg border border-slate-800 bg-[#050b16] p-4 xl:col-span-3">
              <div className="font-mono-tech flex items-center gap-2 text-[11px] font-semibold tracking-[0.12em] text-cyan-300">
                <Target className="h-4 w-4" />
                MISSION OUTPUT
              </div>
              <ul className="mt-3 space-y-2">
                {[
                  'Integrated risk assessment',
                  'Multi-site comparison',
                  'Explainable recommendation',
                  'Evidence, assumptions & confidence',
                  'Human-review decision support',
                ].map((out) => (
                  <li key={out} className="flex items-start gap-2 text-xs text-slate-200">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" />
                    <span>{out}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Callout Banner */}
      <div className="mt-5 flex flex-col justify-between gap-3 rounded-lg border border-violet-500/40 bg-gradient-to-r from-[#071022] via-[#0b1228] to-[#070c1a] px-5 py-3 sm:flex-row sm:items-center">
        <div className="flex items-center gap-2.5">
          <Rocket className="h-4 w-4 shrink-0 text-cyan-400" />
          <p className="font-mono-tech text-xs font-semibold tracking-wider text-slate-100">
            FROM SEPARATE ANALYSES TO A{' '}
            <span className="text-cyan-300">UNIFIED, EXPLAINABLE</span> LANDING DECISION.
          </p>
        </div>
        <div className="text-left sm:text-right">
          <p className="font-display text-xs font-bold tracking-[0.2em] text-white">LUNAR ECHO</p>
          <p className="font-mono-tech text-[9px] tracking-[0.14em] text-slate-400">
            AI-POWERED LUNAR LANDING INTELLIGENCE
          </p>
        </div>
      </div>
    </article>
  );
}

const CHALLENGE_ICONS = {
  communication: Radio,
  terrain: Mountain,
  uncertainty: Crosshair,
  plume: Flame,
  risk: ShieldAlert,
};

export function ChallengeSection() {
  return (
    <section
      id="challenge"
      className="relative scroll-mt-20 border-t border-slate-800/70 bg-[#03060d] py-24 sm:py-32"
    >
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.07]"
        style={{
          backgroundImage: 'url(/assets/lunar-surface-closeup.png)',
          backgroundSize: 'cover',
          backgroundPosition: 'center',
        }}
      />
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-[#03060d] via-transparent to-[#03060d]" />

      <div className="relative z-10 mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Editorial Heading */}
        <div className="max-w-4xl">
          <p className="font-mono-tech text-xs tracking-[0.22em] text-amber-400">
            01 // THE MISSION CHALLENGE
          </p>
          <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl lg:leading-[1.1]">
            LANDING ON THE MOON IS NOT JUST ABOUT REACHING THE SURFACE.
            <span className="mt-2 block text-slate-400">
              IT IS ABOUT UNDERSTANDING WHAT WAITS BELOW.
            </span>
          </h2>
        </div>

        {/* Asymmetric Editorial Storyline */}
        <div className="mt-16 divide-y divide-slate-800/80 border-t border-b border-slate-800/80">
          {CHALLENGES.map((item, idx) => {
            if (item.visualType === 'uncertainty') {
              return <LandingUncertaintyShowcase key={item.code} item={item} idx={idx} />;
            }
            if (item.visualType === 'plume') {
              return <PlumeHazardsShowcase key={item.code} item={item} idx={idx} />;
            }
            if (item.visualType === 'risk') {
              return <FragmentedRiskShowcase key={item.code} item={item} idx={idx} />;
            }
            const Icon = CHALLENGE_ICONS[item.visualType];
            const reversed = idx % 2 === 1;
            return (
              <article
                key={item.code}
                className="reveal-section grid grid-cols-1 items-center gap-8 py-12 lg:grid-cols-12 lg:gap-12 lg:py-16"
              >
                <div className={`lg:col-span-5 ${reversed ? 'lg:order-2' : ''}`}>
                  <div className="flex items-center gap-3">
                    <span className="font-mono-tech flex h-8 w-8 items-center justify-center border border-amber-400/50 bg-amber-500/10 text-xs font-semibold text-amber-300">
                      {item.code}
                    </span>
                    <Icon className="h-4 w-4 text-cyan-400" />
                    <span className="font-mono-tech text-[11px] tracking-[0.18em] text-slate-400">
                      CHALLENGE FACTOR 0{idx + 1}
                    </span>
                  </div>

                  <h3 className="font-display mt-4 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
                    {item.code === '01' ? `01 — ${item.title}` : item.title}
                  </h3>

                  {item.challengeText && item.solutions && item.resultText ? (
                    <div className="mt-4 space-y-4 text-sm leading-relaxed text-slate-300 sm:text-base">
                      <p>
                        <span className="font-semibold text-amber-300">The challenge: </span>
                        {item.challengeText}
                      </p>
                      <div>
                        <p className="font-semibold text-cyan-300">How LUNAR ECHO addresses it:</p>
                        <ul className="mt-2 space-y-1.5 border-l border-cyan-500/40 pl-3.5 text-sm text-slate-200">
                          {item.solutions.map((sol) => (
                            <li key={sol}>{sol}</li>
                          ))}
                        </ul>
                      </div>
                      <p className="border border-cyan-500/30 bg-cyan-500/5 px-3.5 py-2.5 text-sm text-cyan-100">
                        <span className="font-mono-tech text-xs font-semibold text-cyan-300">
                          RESULT:{' '}
                        </span>
                        {item.resultText}
                      </p>
                    </div>
                  ) : item.approachHeadline && item.approachPoints ? (
                    <div className="mt-4 space-y-5">
                      <p className="text-sm leading-relaxed text-slate-300 sm:text-base">
                        {item.summary}
                      </p>

                      {/* THE LUNAR ECHO APPROACH */}
                      <div className="relative rounded-lg border border-cyan-500/35 bg-[#060d1b] p-4 sm:p-5">
                        <div className="font-mono-tech mb-3 inline-flex items-center gap-1.5 rounded border border-cyan-400/50 bg-[#050c18] px-3 py-1 text-[11px] font-semibold tracking-[0.16em] text-cyan-300">
                          <Settings className="h-3.5 w-3.5" />
                          THE LUNAR ECHO APPROACH
                        </div>
                        <p className="text-sm font-semibold text-white sm:text-base">
                          {item.approachHeadline}
                        </p>
                        <ul className="mt-3 space-y-2">
                          {item.approachPoints.map((point) => (
                            <li
                              key={point}
                              className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-200 sm:text-sm"
                            >
                              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                              <span>{point}</span>
                            </li>
                          ))}
                        </ul>
                      </div>

                      {/* RESPONSIBLE AGENTS & MISSION OUTPUT */}
                      <div className="grid grid-cols-1 gap-4 border-t border-slate-800/90 pt-4 sm:grid-cols-2">
                        <div>
                          <div className="font-mono-tech flex items-center gap-1.5 text-[10px] tracking-[0.16em] text-slate-400">
                            <Bot className="h-3.5 w-3.5 text-violet-400" />
                            RESPONSIBLE AGENTS
                          </div>
                          <div className="mt-2.5 flex flex-col gap-2">
                            {item.responsibleAgents?.map((agentLabel) => (
                              <span
                                key={agentLabel}
                                className="inline-flex items-center rounded-md border border-violet-500/45 bg-violet-950/35 px-3 py-1.5 font-mono-tech text-xs text-violet-200"
                              >
                                {agentLabel}
                              </span>
                            ))}
                          </div>
                        </div>

                        <div className="sm:border-l sm:border-slate-800/90 sm:pl-4">
                          <div className="font-mono-tech flex items-center gap-1.5 text-[10px] tracking-[0.16em] text-slate-400">
                            <Box className="h-3.5 w-3.5 text-cyan-400" />
                            MISSION OUTPUT
                          </div>
                          <p className="mt-2.5 text-xs leading-relaxed text-cyan-200 sm:text-sm">
                            {item.missionOutput}
                          </p>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="mt-4 text-base leading-relaxed text-slate-300">
                      {item.summary}
                    </p>
                  )}
                </div>

                <div className={`lg:col-span-7 ${reversed ? 'lg:order-1' : ''}`}>
                  <ChallengeVisual item={item} />
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
