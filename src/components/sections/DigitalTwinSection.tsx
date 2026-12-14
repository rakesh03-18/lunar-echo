import { lazy, Suspense, useState } from 'react';
import { CANDIDATE_SITES, type CandidateSite } from '../../data/missionData';
import { type TerrainOverlayMode } from '../three/LunarTerrainGeometry';
import { Layers, MapPin, Mountain, Activity, AlertTriangle, Info } from 'lucide-react';

const DigitalTwinScene = lazy(() =>
  import('../three/DigitalTwinScene').then((mod) => ({ default: mod.DigitalTwinScene }))
);

const LAYER_OPTIONS: Array<{ id: TerrainOverlayMode; label: string; icon: typeof Layers }> = [
  { id: 'terrain', label: 'Terrain', icon: Mountain },
  { id: 'elevation', label: 'Elevation', icon: Layers },
  { id: 'slope', label: 'Slope', icon: Activity },
  { id: 'hazards', label: 'Hazards', icon: AlertTriangle },
];

export function DigitalTwinSection() {
  const [mode, setMode] = useState<TerrainOverlayMode>('elevation');
  const [showLandingZones, setShowLandingZones] = useState(true);
  const [selectedSiteId, setSelectedSiteId] = useState<CandidateSite['id']>('alpha');

  const selectedSite =
    CANDIDATE_SITES.find((s) => s.id === selectedSiteId) ?? CANDIDATE_SITES[0];

  return (
    <section
      id="digital-twin"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#03060d] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div>
            <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
              05 // INTERACTIVE 3D DIGITAL TWIN
            </p>
            <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              SEE THE MOON BEYOND THE IMAGE.
            </h2>
          </div>

          <div className="flex items-start gap-2.5 border border-amber-400/35 bg-amber-500/5 px-4 py-2.5 text-xs text-amber-200/90 lg:max-w-md">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>Demonstration Terrain:</strong> Procedurally generated 3D lunar DEM for
              interactive preview—not reconstructed from live spacecraft telemetry.
            </span>
          </div>
        </div>

        {/* Controls Bar */}
        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border border-b-0 border-slate-800 bg-[#070d1a] px-4 py-3.5 sm:px-6">
          <div className="flex flex-wrap items-center gap-2">
            {LAYER_OPTIONS.map((opt) => {
              const Icon = opt.icon;
              const active = mode === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setMode(opt.id)}
                  className={`inline-flex cursor-pointer items-center gap-1.5 border px-3 py-1.5 font-mono-tech text-xs transition ${
                    active
                      ? 'border-cyan-400 bg-cyan-500/15 text-cyan-200'
                      : 'border-slate-700/80 bg-slate-900/60 text-slate-300 hover:border-slate-500'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {opt.label}
                </button>
              );
            })}

            <button
              type="button"
              onClick={() => setShowLandingZones((v) => !v)}
              className={`inline-flex cursor-pointer items-center gap-1.5 border px-3 py-1.5 font-mono-tech text-xs transition ${
                showLandingZones
                  ? 'border-violet-400 bg-violet-500/15 text-violet-200'
                  : 'border-slate-700/80 bg-slate-900/60 text-slate-400 hover:border-slate-500'
              }`}
            >
              <MapPin className="h-3.5 w-3.5" />
              Landing zones
            </button>
          </div>

          {/* Candidate site quick selector */}
          <div className="flex items-center gap-2">
            <span className="font-mono-tech text-[10px] tracking-wider text-slate-400">
              CANDIDATE:
            </span>
            {CANDIDATE_SITES.map((site) => (
              <button
                key={site.id}
                type="button"
                onClick={() => setSelectedSiteId(site.id)}
                className={`cursor-pointer border px-2.5 py-1 font-mono-tech text-[11px] transition ${
                  selectedSiteId === site.id
                    ? 'border-cyan-400 bg-cyan-500/20 text-white'
                    : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
                }`}
              >
                {site.name}
              </button>
            ))}
          </div>
        </div>

        {/* 3D Viewport + Compact Site Info Overlay */}
        <div className="relative grid grid-cols-1 border border-slate-800 bg-[#040812] lg:grid-cols-12">
          <div className="relative h-[420px] sm:h-[520px] lg:col-span-8">
            <Suspense
              fallback={
                <div className="flex h-full items-center justify-center bg-[#040812] font-mono-tech text-xs text-cyan-300">
                  INITIALIZING 3D LUNAR TERRAIN MESH...
                </div>
              }
            >
              <DigitalTwinScene
                mode={mode}
                showLandingZones={showLandingZones}
                selectedSiteId={selectedSiteId}
                onSelectSite={setSelectedSiteId}
              />
            </Suspense>

            <div className="pointer-events-none font-mono-tech absolute bottom-3 left-3 border border-slate-800 bg-[#03060d]/85 px-3 py-1.5 text-[10px] text-slate-300 backdrop-blur-sm">
              DRAG TO ROTATE · SCROLL TO ZOOM · CLICK BEACONS TO INSPECT SITES
            </div>
          </div>

          {/* Compact Selected Site Information Panel */}
          <aside className="flex flex-col justify-between border-t border-slate-800 bg-[#060c18] p-6 lg:col-span-4 lg:border-t-0 lg:border-l">
            <div>
              <div className="flex items-center justify-between">
                <span className="font-mono-tech text-[11px] tracking-[0.18em] text-cyan-400">
                  SITE TELEMETRY PANEL
                </span>
                <span
                  className={`font-mono-tech border px-2 py-0.5 text-[10px] ${
                    selectedSite.id === 'alpha'
                      ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200'
                      : selectedSite.id === 'beta'
                      ? 'border-violet-400/50 bg-violet-500/15 text-violet-200'
                      : 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                  }`}
                >
                  {selectedSite.assessmentStatus}
                </span>
              </div>

              <h3 className="font-display mt-3 text-2xl font-bold text-white">
                {selectedSite.name}
              </h3>
              <p className="font-mono-tech mt-1 text-xs text-slate-400">
                {selectedSite.coordinates}
              </p>

              <p className="mt-4 text-sm leading-relaxed text-slate-300">
                {selectedSite.summary}
              </p>

              <dl className="mt-6 space-y-3 border-t border-slate-800 pt-4 text-xs">
                <div className="flex justify-between">
                  <dt className="font-mono-tech text-slate-400">MEAN SLOPE</dt>
                  <dd className="font-mono-tech text-slate-100">{selectedSite.meanSlopeDeg}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="font-mono-tech text-slate-400">DETECTED HAZARDS</dt>
                  <dd className="font-mono-tech text-amber-300">
                    {selectedSite.detectedHazards} (demo count)
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="font-mono-tech text-slate-400">EVIDENCE COVERAGE</dt>
                  <dd className="font-mono-tech text-cyan-200">{selectedSite.evidenceCoverage}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="font-mono-tech text-slate-400">PLUME EXPOSURE</dt>
                  <dd className="font-mono-tech text-slate-200">{selectedSite.plumeExposure}</dd>
                </div>
              </dl>
            </div>

            {/* Color Legend */}
            <div className="mt-6 border-t border-slate-800 pt-4">
              <p className="font-mono-tech text-[10px] tracking-wider text-slate-400">
                ACTIVE LAYER: {mode.toUpperCase()}
              </p>
              <div className="mt-2 h-2 w-full rounded-sm bg-gradient-to-r from-[#091326] via-[#22d3ee] to-[#f59e0b]" />
              <div className="font-mono-tech mt-1 flex justify-between text-[10px] text-slate-500">
                <span>LOW / FLAT</span>
                <span>MODERATE</span>
                <span>STEEP / HAZARD</span>
              </div>
            </div>
          </aside>
        </div>
      </div>
    </section>
  );
}
