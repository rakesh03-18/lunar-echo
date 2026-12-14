import { useCallback, useEffect, useState } from 'react';
import { Flame, Plus, Trash2 } from 'lucide-react';
import { AgentWorkspaceShell } from '../../components/console/AgentWorkspaceShell';
import { agentApi, type A4Output } from '../../services/agentApi';
import type { AgentPageProps } from './AgentA1Page';

interface AssetDraft {
  name: string;
  x_m: number;
  z_m: number;
  sensitivity: string;
}

export function AgentA4Page({
  siteId,
  onChangeSite,
  onNavigateSection,
  onAddEvidence,
  onRefreshMissionData,
}: AgentPageProps) {
  const [result, setResult] = useState<A4Output | null>(null);
  const [scenarios, setScenarios] = useState<A4Output[]>([]);

  const [scenarioName, setScenarioName] = useState('Nominal Terminal Hover');
  const [thrustN, setThrustN] = useState(3000);
  const [hoverAlt, setHoverAlt] = useState(3.5);
  const [nozzleD, setNozzleD] = useState(0.45);
  const [regolith, setRegolith] = useState('loose_south_pole_regolith');
  const [tdX, setTdX] = useState<string>('');
  const [tdZ, setTdZ] = useState<string>('');
  const [assets, setAssets] = useState<AssetDraft[]>([
    { name: 'Optical Relay Beacon', x_m: 16, z_m: -8, sensitivity: 'HIGH' },
    { name: 'Surface Mobility Rover', x_m: -24, z_m: 14, sensitivity: 'MODERATE' },
    { name: 'Solar Power Array', x_m: 34, z_m: 22, sensitivity: 'HIGH' },
  ]);

  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savingEvidence, setSavingEvidence] = useState(false);
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    try {
      const res = await agentApi.listA4Scenarios(siteId);
      setScenarios(res.scenarios);
      setResult(res.scenarios[0] ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load A4 scenarios.');
    }
  }, [siteId]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  const handleRunPlume = async () => {
    setProcessing(true);
    setError(null);
    setSaveFeedback(null);
    try {
      const out = await agentApi.simulateA4Plume({
        site_id: siteId,
        scenario_name: scenarioName,
        thrust_n: thrustN,
        hover_altitude_m: hoverAlt,
        nozzle_diameter_m: nozzleD,
        touchdown_x_m: tdX.trim() === '' ? null : Number(tdX),
        touchdown_z_m: tdZ.trim() === '' ? null : Number(tdZ),
        regolith_type: regolith,
        assets,
        save_to_evidence: true,
      });
      setResult(out);
      setScenarios((prev) => [out, ...prev.slice(0, 9)]);
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Plume simulation failed.');
    } finally {
      setProcessing(false);
    }
  };

  const handleSaveSnapshot = async () => {
    if (!result) return;
    setSavingEvidence(true);
    try {
      const res = await onAddEvidence({
        site_id: siteId,
        agent_code: 'A4',
        source: `A4 Plume Estimator (${result.scenario_name})`,
        finding: `${result.overall_plume_tier} plume exposure: scour ${result.zones_m.scour_radius_m}m, high ejecta ${result.zones_m.high_ejecta_radius_m}m, outer dust ${result.zones_m.outer_dispersion_radius_m}m.`,
        confidence: `${result.overall_plume_tier} (${Math.round(result.confidence * 100)}%)`,
        assumption: result.model_disclaimer,
      });
      setSaveFeedback(res.savedTo === 'sqlite' ? 'Saved snapshot to SQLite Evidence Centre.' : 'Queued in IndexedDB.');
    } finally {
      setSavingEvidence(false);
    }
  };

  const mapExtent = Math.max(60, (result?.zones_m.outer_dispersion_radius_m ?? 45) * 1.25);
  const toSvg = (v: number) => 180 + (v / mapExtent) * 155;
  const rScale = (m: number) => (m / mapExtent) * 155;

  return (
    <AgentWorkspaceShell
      agentNumber="A4"
      title="Plume Intelligence Agent"
      description="Estimates simplified engine exhaust impingement, dust/ejecta dispersion zones, and nearby exposed asset risk around the A3 touchdown point and A2 terrain slope."
      statusLabel={result ? `${result.overall_plume_tier} EXPOSURE` : 'READY TO ESTIMATE'}
      statusTone={result?.overall_plume_tier === 'HIGH' ? 'rose' : result?.overall_plume_tier === 'MODERATE' ? 'amber' : 'cyan'}
      processing={processing}
      error={error}
      siteId={siteId}
      onChangeSite={onChangeSite}
      runId={result?.run_id}
      confidence={result?.confidence ?? null}
      modelInfo={result?.model_info ?? 'Simplified Analytical Plume-Regolith Estimator (Non-CFD)'}
      assumptions={result?.assumptions ?? []}
      limitations={result?.limitations ?? []}
      onSaveToEvidence={result ? handleSaveSnapshot : undefined}
      savingEvidence={savingEvidence}
      saveFeedback={saveFeedback}
      onNavigateSection={onNavigateSection}
      linkedAgents={[
        { section: 'a2', label: 'A2 — Local Slope', relation: 'upstream' },
        { section: 'a3', label: 'A3 — Touchdown Point', relation: 'upstream' },
        { section: 'a5', label: 'A5 — Risk Assessment', relation: 'downstream' },
        { section: 'a6', label: 'A6 — Explainability', relation: 'explain' },
      ]}
    >
      <div className="border border-amber-400/45 bg-amber-500/10 px-3.5 py-2 font-mono-tech text-[11px] text-amber-200">
        ANALYTICAL ESTIMATE ONLY: Uses simplified radial impingement &amp; ejecta scaling — NOT validated rarefied-gas CFD / DSMC.
      </div>

      {/* Plume Configuration */}
      <div className="grid grid-cols-2 gap-3 border border-slate-800 bg-[#040914] p-4 sm:grid-cols-3 lg:grid-cols-6">
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">SCENARIO</label>
          <input
            type="text"
            value={scenarioName}
            onChange={(e) => setScenarioName(e.target.value)}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">THRUST (N)</label>
          <input
            type="number"
            step={250}
            value={thrustN}
            onChange={(e) => setThrustN(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">HOVER ALT (m)</label>
          <input
            type="number"
            step={0.5}
            value={hoverAlt}
            onChange={(e) => setHoverAlt(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">NOZZLE DIA (m)</label>
          <input
            type="number"
            step={0.05}
            value={nozzleD}
            onChange={(e) => setNozzleD(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">REGOLITH MODEL</label>
          <select
            value={regolith}
            onChange={(e) => setRegolith(e.target.value)}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2 py-1.5 font-mono-tech text-xs text-white"
          >
            <option value="loose_south_pole_regolith">Loose South Pole</option>
            <option value="compact_highland">Compact Highland</option>
            <option value="crater_rim_fine">Crater Rim Fine</option>
          </select>
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">OVERRIDE TD X/Z (OPT)</label>
          <div className="mt-1 flex gap-1">
            <input
              type="text"
              placeholder="A3 X"
              value={tdX}
              onChange={(e) => setTdX(e.target.value)}
              className="w-1/2 border border-slate-700 bg-[#060d1b] px-2 py-1.5 font-mono-tech text-xs text-white"
            />
            <input
              type="text"
              placeholder="A3 Z"
              value={tdZ}
              onChange={(e) => setTdZ(e.target.value)}
              className="w-1/2 border border-slate-700 bg-[#060d1b] px-2 py-1.5 font-mono-tech text-xs text-white"
            />
          </div>
        </div>
      </div>

      {/* Nearby Exposed Assets Editor + Run Button */}
      <div className="border border-slate-800 bg-[#040914] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
          <span className="font-mono-tech text-[11px] text-slate-300">
            NEARBY EXPOSED SURFACE ASSETS ({assets.length})
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() =>
                setAssets((prev) => [...prev, { name: `Asset ${prev.length + 1}`, x_m: 20, z_m: 15, sensitivity: 'MODERATE' }])
              }
              className="inline-flex cursor-pointer items-center gap-1 border border-slate-700 bg-[#060d1b] px-2.5 py-1 font-mono-tech text-[10px] text-cyan-300"
            >
              <Plus className="h-3 w-3" />
              ADD ASSET
            </button>
            <button
              type="button"
              disabled={processing}
              onClick={() => void handleRunPlume()}
              className="inline-flex cursor-pointer items-center gap-1.5 border border-cyan-400/60 bg-cyan-500/20 px-4 py-1.5 font-mono-tech text-xs font-semibold text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50"
            >
              <Flame className="h-3.5 w-3.5" />
              {processing ? 'COMPUTING...' : 'ESTIMATE PLUME ZONE (A4)'}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
          {assets.map((asset, idx) => (
            <div key={idx} className="flex items-center gap-1.5 border border-slate-800 bg-[#060d1b] p-2">
              <input
                type="text"
                value={asset.name}
                onChange={(e) => {
                  const next = [...assets];
                  next[idx] = { ...next[idx], name: e.target.value };
                  setAssets(next);
                }}
                className="min-w-0 flex-1 bg-transparent text-xs text-white focus:outline-none"
              />
              <input
                type="number"
                value={asset.x_m}
                onChange={(e) => {
                  const next = [...assets];
                  next[idx] = { ...next[idx], x_m: Number(e.target.value) };
                  setAssets(next);
                }}
                className="w-14 border border-slate-700 bg-[#03060d] px-1.5 py-0.5 font-mono-tech text-[11px] text-cyan-200"
                title="X (m)"
              />
              <input
                type="number"
                value={asset.z_m}
                onChange={(e) => {
                  const next = [...assets];
                  next[idx] = { ...next[idx], z_m: Number(e.target.value) };
                  setAssets(next);
                }}
                className="w-14 border border-slate-700 bg-[#03060d] px-1.5 py-0.5 font-mono-tech text-[11px] text-cyan-200"
                title="Z (m)"
              />
              <button
                type="button"
                onClick={() => setAssets((prev) => prev.filter((_, i) => i !== idx))}
                className="cursor-pointer p-1 text-slate-400 hover:text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>

      {result && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Top-down Dispersion Map */}
          <div className="border border-slate-800 bg-[#03060d] p-4 lg:col-span-5">
            <div className="mb-2 flex items-center justify-between font-mono-tech text-[10px] text-slate-400">
              <span>TOP-DOWN PLUME &amp; EJECTA ZONES</span>
              <span>SLOPE AT TD: {result.local_slope_deg}°</span>
            </div>
            <svg viewBox="0 0 360 360" className="mx-auto w-full max-w-[340px] border border-slate-800 bg-[#040914]">
              <line x1="180" y1="0" x2="180" y2="360" stroke="#1e293b" strokeDasharray="3 3" />
              <line x1="0" y1="180" x2="360" y2="180" stroke="#1e293b" strokeDasharray="3 3" />

              {(() => {
                const cx = toSvg(result.config.touchdown_x_m);
                const cy = toSvg(result.config.touchdown_z_m);
                return (
                  <>
                    <circle
                      cx={cx}
                      cy={cy}
                      r={rScale(result.zones_m.outer_dispersion_radius_m)}
                      fill="rgba(56,189,248,0.06)"
                      stroke="#38bdf8"
                      strokeDasharray="4 3"
                    />
                    <circle
                      cx={cx}
                      cy={cy}
                      r={rScale(result.zones_m.moderate_dust_radius_m)}
                      fill="rgba(139,92,246,0.1)"
                      stroke="#8b5cf6"
                    />
                    <circle
                      cx={cx}
                      cy={cy}
                      r={rScale(result.zones_m.high_ejecta_radius_m)}
                      fill="rgba(245,158,11,0.16)"
                      stroke="#f59e0b"
                    />
                    <circle
                      cx={cx}
                      cy={cy}
                      r={rScale(result.zones_m.scour_radius_m)}
                      fill="rgba(244,63,94,0.28)"
                      stroke="#f43f5e"
                    />
                    <circle cx={cx} cy={cy} r={4} fill="#22d3ee" />
                  </>
                );
              })()}

              {result.asset_exposures.map((a) => {
                const ax = toSvg(a.x_m);
                const ay = toSvg(a.z_m);
                const col = a.exposure_tier === 'HIGH' ? '#f43f5e' : a.exposure_tier === 'MODERATE' ? '#f59e0b' : '#22d3ee';
                return (
                  <g key={a.name}>
                    <rect x={ax - 4} y={ay - 4} width={8} height={8} fill={col} />
                    <text x={ax + 7} y={ay + 3} fill="#e2e8f0" fontSize="9" fontFamily="monospace">
                      {a.name.slice(0, 12)}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Zone Metrics & Asset Exposure Table */}
          <div className="space-y-4 lg:col-span-7">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div className="border border-slate-800 bg-[#040914] p-3">
                <span className="font-mono-tech block text-[10px] text-rose-300">SCOUR RADIUS</span>
                <span className="font-mono-tech text-base font-bold text-white">{result.zones_m.scour_radius_m} m</span>
              </div>
              <div className="border border-slate-800 bg-[#040914] p-3">
                <span className="font-mono-tech block text-[10px] text-amber-300">HIGH EJECTA</span>
                <span className="font-mono-tech text-base font-bold text-white">{result.zones_m.high_ejecta_radius_m} m</span>
              </div>
              <div className="border border-slate-800 bg-[#040914] p-3">
                <span className="font-mono-tech block text-[10px] text-violet-300">MOD DUST</span>
                <span className="font-mono-tech text-base font-bold text-white">{result.zones_m.moderate_dust_radius_m} m</span>
              </div>
              <div className="border border-slate-800 bg-[#040914] p-3">
                <span className="font-mono-tech block text-[10px] text-cyan-300">OUTER TRACE</span>
                <span className="font-mono-tech text-base font-bold text-white">{result.zones_m.outer_dispersion_radius_m} m</span>
              </div>
            </div>

            <div className="overflow-x-auto border border-slate-800 bg-[#03060d]">
              <table className="w-full text-left font-mono-tech text-[11px]">
                <thead className="border-b border-slate-800 bg-[#060d1b] text-slate-400">
                  <tr>
                    <th className="px-3 py-2">ASSET</th>
                    <th className="px-3 py-2">DIST</th>
                    <th className="px-3 py-2">FLUX</th>
                    <th className="px-3 py-2">ZONE</th>
                    <th className="px-3 py-2">TIER</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 text-slate-200">
                  {result.asset_exposures.map((a) => (
                    <tr key={a.name}>
                      <td className="px-3 py-2">{a.name}</td>
                      <td className="px-3 py-2">{a.distance_m} m</td>
                      <td className="px-3 py-2">{a.relative_flux_index}</td>
                      <td className="px-3 py-2 text-slate-400">{a.exposure_zone}</td>
                      <td
                        className={`px-3 py-2 font-semibold ${
                          a.exposure_tier === 'HIGH'
                            ? 'text-rose-300'
                            : a.exposure_tier === 'MODERATE'
                              ? 'text-amber-300'
                              : 'text-cyan-300'
                        }`}
                      >
                        {a.exposure_tier}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {scenarios.length > 1 && (
              <div className="border border-slate-800 bg-[#040914] p-3">
                <div className="mb-2 font-mono-tech text-[10px] text-slate-400">
                  RECENT PLUME SCENARIOS ({scenarios.length})
                </div>
                <div className="flex flex-wrap gap-2">
                  {scenarios.map((sc, i) => (
                    <button
                      key={`${sc.run_id}-${i}`}
                      type="button"
                      onClick={() => setResult(sc)}
                      className="cursor-pointer border border-slate-700 bg-[#060d1b] px-2.5 py-1 font-mono-tech text-[10px] text-slate-200 hover:border-cyan-400"
                    >
                      {sc.scenario_name}: {sc.overall_plume_tier} ({sc.zones_m.high_ejecta_radius_m}m)
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </AgentWorkspaceShell>
  );
}
