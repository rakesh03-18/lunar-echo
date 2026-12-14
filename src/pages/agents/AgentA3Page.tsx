import { useCallback, useEffect, useMemo, useState } from 'react';
import { Crosshair, Pause, Play, RotateCcw } from 'lucide-react';
import { AgentWorkspaceShell } from '../../components/console/AgentWorkspaceShell';
import { AgentTerrain3DViewer } from '../../components/three/AgentTerrain3DViewer';
import { agentApi, type A2Output, type A3Output } from '../../services/agentApi';
import { a2Api, type A2ReconstructionModel } from '../../services/a2Api';
import type { AgentPageProps } from './AgentA1Page';

export function AgentA3Page({
  siteId,
  onChangeSite,
  onNavigateSection,
  onAddEvidence,
  onRefreshMissionData,
  sharedA2Result = null,
}: AgentPageProps) {
  const [a2, setA2] = useState<A2Output | A2ReconstructionModel | null>(sharedA2Result);
  const [result, setResult] = useState<A3Output | null>(null);
  const [scenarios, setScenarios] = useState<A3Output[]>([]);

  const [scenarioName, setScenarioName] = useState('Nominal Approach');
  const [initialAlt, setInitialAlt] = useState(180);
  const [initialVz, setInitialVz] = useState(12);
  const [horizSpeed, setHorizSpeed] = useState(5);
  const [maxThrust, setMaxThrust] = useState(3.8);
  const [targetX, setTargetX] = useState(0);
  const [targetZ, setTargetZ] = useState(0);
  const [driftX, setDriftX] = useState(0);
  const [driftZ, setDriftZ] = useState(0);
  const [dispRadius, setDispRadius] = useState(18);
  const [maxSafeSlope, setMaxSafeSlope] = useState(10);

  const [playback, setPlayback] = useState(1.0);
  const [playingAnim, setPlayingAnim] = useState(false);
  const [inspectedPoint, setInspectedPoint] = useState<{
    x_m: number;
    z_m: number;
    elevation_m: number;
    slope_deg: number;
  } | null>(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savingEvidence, setSavingEvidence] = useState(false);
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    try {
      const [a2Res, scRes] = await Promise.all([
        agentApi.listOutputs<A2Output | A2ReconstructionModel>({ agent_code: 'A2', site_id: siteId, limit: 1 }),
        agentApi.listA3Scenarios(siteId),
      ]);
      let resolvedA2: A2Output | A2ReconstructionModel | null = sharedA2Result;
      if (!resolvedA2) {
        const latestOut = a2Res.outputs[0]?.output ?? null;
        if (latestOut && 'analysis_id' in latestOut && !('elevation_grid' in latestOut)) {
          resolvedA2 = await a2Api.getModel(latestOut.analysis_id).catch(() => latestOut);
        } else {
          resolvedA2 = latestOut;
        }
      }
      setA2(resolvedA2);
      setScenarios(scRes.scenarios);
      setResult(scRes.scenarios[0] ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load A3 scenarios.');
    }
  }, [sharedA2Result, siteId]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  useEffect(() => {
    if (!playingAnim) return;
    const timer = window.setInterval(() => {
      setPlayback((prev) => {
        if (prev >= 1) {
          setPlayingAnim(false);
          return 1;
        }
        return Math.min(1, prev + 0.025);
      });
    }, 50);
    return () => window.clearInterval(timer);
  }, [playingAnim]);

  const linkedA2Id = sharedA2Result?.analysis_id ?? (a2 && 'analysis_id' in a2 ? a2.analysis_id : undefined);

  const flattestZone = useMemo(() => {
    const activeA2 = sharedA2Result ?? a2;
    if (!activeA2) return null;
    const isNew = 'mesh' in activeA2 && Boolean(activeA2.mesh);
    const newA2 = isNew ? (activeA2 as A2ReconstructionModel) : null;
    const legacyA2 = !isNew && 'grid_dim' in activeA2 ? (activeA2 as A2Output) : null;
    const slopeGrid = newA2 ? newA2.mesh?.slope_grid_deg : legacyA2?.slope_grid_deg;
    if (!slopeGrid || slopeGrid.length < 4) return null;

    const spanX = newA2 ? (newA2.mesh?.span_x_m ?? newA2.metrics.span_x_m ?? 160) : (legacyA2?.span_x_m || 160);
    const spanZ = newA2 ? (newA2.mesh?.span_y_m ?? newA2.metrics.span_y_m ?? spanX) : (legacyA2?.span_z_m || 160);
    const rows = slopeGrid.length;
    const cols = slopeGrid[0]?.length ?? 0;
    if (cols < 4) return null;

    const step = Math.max(2, Math.floor(rows / 22));
    const margin = Math.max(2, Math.floor(rows / 10));
    let best: { score: [number, number, number]; x_m: number; z_m: number; localSlope: number; maxFpSlope: number; pctSteep: number } | null = null;
    for (let r = margin; r < rows - margin; r += step) {
      for (let c = margin; c < cols - margin; c += step) {
        const cx = ((c / Math.max(1, cols - 1)) - 0.5) * spanX;
        const cz = ((r / Math.max(1, rows - 1)) - 0.5) * spanZ;
        const cSlope = Number(slopeGrid[r]?.[c] ?? 99);
        let fpCount = 0;
        let fpSteep = 0;
        let fpMax = 0;
        for (let rr = 0; rr < rows; rr += Math.max(1, Math.floor(step / 2))) {
          const rz = ((rr / Math.max(1, rows - 1)) - 0.5) * spanZ;
          for (let cc = 0; cc < cols; cc += Math.max(1, Math.floor(step / 2))) {
            const rx = ((cc / Math.max(1, cols - 1)) - 0.5) * spanX;
            if ((rx - cx) ** 2 + (rz - cz) ** 2 <= dispRadius ** 2) {
              const sv = Number(slopeGrid[rr]?.[cc] ?? 99);
              fpCount++;
              if (sv > maxSafeSlope) fpSteep++;
              if (sv > fpMax) fpMax = sv;
            }
          }
        }
        const pctSteep = fpCount > 0 ? (fpSteep / fpCount) * 100 : 100;
        const score: [number, number, number] = [Number(pctSteep.toFixed(1)), Number(cSlope.toFixed(2)), Number(fpMax.toFixed(2))];
        if (
          !best ||
          score[0] < best.score[0] ||
          (score[0] === best.score[0] && score[1] < best.score[1]) ||
          (score[0] === best.score[0] && score[1] === best.score[1] && score[2] < best.score[2])
        ) {
          best = {
            score,
            x_m: Number(cx.toFixed(1)),
            z_m: Number(cz.toFixed(1)),
            localSlope: Number(cSlope.toFixed(2)),
            maxFpSlope: Number(fpMax.toFixed(2)),
            pctSteep: Number(pctSteep.toFixed(1)),
          };
        }
      }
    }
    return best;
  }, [a2, dispRadius, maxSafeSlope, sharedA2Result]);

  const handleSimulate = async (overrideTarget?: { x: number; z: number; name?: string }) => {
    setProcessing(true);
    setError(null);
    setSaveFeedback(null);
    const tx = overrideTarget ? overrideTarget.x : targetX;
    const tz = overrideTarget ? overrideTarget.z : targetZ;
    const sName = overrideTarget?.name ?? scenarioName;
    if (overrideTarget) {
      setTargetX(tx);
      setTargetZ(tz);
      if (overrideTarget.name) setScenarioName(overrideTarget.name);
    }
    try {
      const out = await agentApi.simulateA3({
        site_id: siteId,
        run_id: linkedA2Id,
        scenario_name: sName,
        initial_altitude_m: initialAlt,
        initial_vz_mps: initialVz,
        horizontal_speed_mps: horizSpeed,
        max_thrust_accel_mps2: maxThrust,
        target_x_m: tx,
        target_z_m: tz,
        drift_x_m: driftX,
        drift_z_m: driftZ,
        dispersion_radius_m: dispRadius,
        max_safe_slope_deg: maxSafeSlope,
        save_to_evidence: true,
      });
      setResult(out);
      setScenarios((prev) => [out, ...prev.slice(0, 9)]);
      setPlayback(0);
      setPlayingAnim(true);
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Descent simulation failed.');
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
        agent_code: 'A3',
        source: `A3 Descent Prototype (${result.scenario_name})`,
        finding: `Outcome ${result.outcome} at (${result.touchdown.x_m}m, ${result.touchdown.z_m}m), slope ${result.touchdown.local_slope_deg}°, Vz ${result.touchdown.vertical_speed_mps} m/s, ${result.footprint_analysis.overlapping_hazard_count} footprint hazard(s).`,
        confidence: `${result.outcome} (${Math.round(result.confidence * 100)}%)`,
        assumption: result.prototype_notice,
      });
      setSaveFeedback(res.savedTo === 'sqlite' ? 'Saved snapshot to SQLite Evidence Centre.' : 'Queued in IndexedDB.');
    } finally {
      setSavingEvidence(false);
    }
  };

  const outcomeTone =
    result?.outcome === 'SUCCESS' ? 'cyan' : result?.outcome === 'MARGINAL' ? 'amber' : 'rose';

  return (
    <AgentWorkspaceShell
      agentNumber="A3"
      title="Descent Simulation Agent"
      description="Simulates a simplified powered lunar descent trajectory, evaluates touchdown speed and footpad slope against A2 elevation terrain, and detects landing footprint overlap with A1 hazards."
      statusLabel={result ? `${result.outcome} // PROTOTYPE` : 'READY TO SIMULATE'}
      statusTone={result ? outcomeTone : 'amber'}
      processing={processing}
      error={error}
      siteId={siteId}
      onChangeSite={onChangeSite}
      runId={result?.run_id}
      confidence={result?.confidence ?? null}
      modelInfo={result?.model_info ?? 'Simplified Lunar Kinematic Descent Prototype (g=1.62 m/s²)'}
      assumptions={result?.assumptions ?? []}
      limitations={['Prototype kinematic simulation only — NOT flight-validated 6-DOF GNC or closed-loop guidance.']}
      onSaveToEvidence={result ? handleSaveSnapshot : undefined}
      savingEvidence={savingEvidence}
      saveFeedback={saveFeedback}
      onNavigateSection={onNavigateSection}
      linkedAgents={[
        { section: 'a1', label: 'A1 — Terrain Hazards', relation: 'upstream' },
        { section: 'a2', label: 'A2 — 3D Elevation DEM', relation: 'upstream' },
        { section: 'a4', label: 'A4 — Plume Intelligence', relation: 'downstream' },
        { section: 'a5', label: 'A5 — Risk Assessment', relation: 'downstream' },
      ]}
    >
      {(sharedA2Result || (a2 && 'dem' in a2 && 'metrics' in a2)) && (() => {
        const refA2 = sharedA2Result ?? (a2 as A2ReconstructionModel);
        return (
          <div className="border border-cyan-500/40 bg-cyan-500/10 px-3.5 py-2 font-mono-tech text-[11px] text-cyan-100">
            LINKED A2 TERRAIN EVIDENCE: <strong className="text-white">{refA2.analysis_id}</strong> ·{' '}
            {refA2.dem.filename} (Elev {refA2.metrics.min_elevation_m}..{refA2.metrics.max_elevation_m}{' '}
            {refA2.metrics.units}
            {refA2.metrics.calculable && refA2.metrics.mean_slope_deg !== null
              ? `, Mean Slope ${refA2.metrics.mean_slope_deg}°`
              : ''}
            )
          </div>
        );
      })()}

      <div className="border border-amber-400/45 bg-amber-500/10 px-3.5 py-2 font-mono-tech text-[11px] text-amber-200">
        PROTOTYPE KINEMATIC MODEL: Simplified 1.62 m/s² lunar gravity descent &amp; dispersion footprint check — NOT flight-validated spacecraft dynamics.
      </div>

      {/* Parameter Form */}
      <div className="grid grid-cols-2 gap-3 border border-slate-800 bg-[#040914] p-4 sm:grid-cols-3 lg:grid-cols-6">
        <div className="col-span-2 sm:col-span-1">
          <label className="font-mono-tech block text-[10px] text-slate-400">SCENARIO NAME</label>
          <input
            type="text"
            value={scenarioName}
            onChange={(e) => setScenarioName(e.target.value)}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">INIT ALT (m)</label>
          <input
            type="number"
            value={initialAlt}
            onChange={(e) => setInitialAlt(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">DESCENT Vz (m/s)</label>
          <input
            type="number"
            value={initialVz}
            onChange={(e) => setInitialVz(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">MAX THRUST (m/s²)</label>
          <input
            type="number"
            step={0.2}
            value={maxThrust}
            onChange={(e) => setMaxThrust(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">TARGET X / Z (m)</label>
          <div className="mt-1 flex gap-1">
            <input
              type="number"
              value={targetX}
              onChange={(e) => setTargetX(Number(e.target.value))}
              className="w-1/2 border border-slate-700 bg-[#060d1b] px-2 py-1.5 font-mono-tech text-xs text-white"
            />
            <input
              type="number"
              value={targetZ}
              onChange={(e) => setTargetZ(Number(e.target.value))}
              className="w-1/2 border border-slate-700 bg-[#060d1b] px-2 py-1.5 font-mono-tech text-xs text-white"
            />
          </div>
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">DRIFT dX / dZ (m)</label>
          <div className="mt-1 flex gap-1">
            <input
              type="number"
              value={driftX}
              onChange={(e) => setDriftX(Number(e.target.value))}
              className="w-1/2 border border-slate-700 bg-[#060d1b] px-2 py-1.5 font-mono-tech text-xs text-white"
            />
            <input
              type="number"
              value={driftZ}
              onChange={(e) => setDriftZ(Number(e.target.value))}
              className="w-1/2 border border-slate-700 bg-[#060d1b] px-2 py-1.5 font-mono-tech text-xs text-white"
            />
          </div>
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">HORIZ SPD (m/s)</label>
          <input
            type="number"
            value={horizSpeed}
            onChange={(e) => setHorizSpeed(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">DISPERSION (m)</label>
          <input
            type="number"
            value={dispRadius}
            onChange={(e) => setDispRadius(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div>
          <label className="font-mono-tech block text-[10px] text-slate-400">MAX SLOPE (°)</label>
          <input
            type="number"
            value={maxSafeSlope}
            onChange={(e) => setMaxSafeSlope(Number(e.target.value))}
            className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-xs text-white"
          />
        </div>
        <div className="col-span-2 flex items-end lg:col-span-3">
          <button
            type="button"
            disabled={processing}
            onClick={() => void handleSimulate()}
            className="flex w-full cursor-pointer items-center justify-center gap-2 border border-cyan-400/60 bg-cyan-500/20 px-4 py-2 font-mono-tech text-xs font-semibold text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {processing ? 'SIMULATING...' : 'SIMULATE DESCENT SCENARIO (A3)'}
          </button>
        </div>
      </div>

      {result && (
        <div className="space-y-4">
          {/* Outcome & Touchdown Readout */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div className="border border-slate-800 bg-[#040914] p-3">
              <span className="font-mono-tech block text-[10px] text-slate-400">OUTCOME</span>
              <span
                className={`font-display text-lg font-bold ${
                  result.outcome === 'SUCCESS'
                    ? 'text-cyan-300'
                    : result.outcome === 'MARGINAL'
                      ? 'text-amber-300'
                      : 'text-rose-300'
                }`}
              >
                {result.outcome}
              </span>
            </div>
            <div className="border border-slate-800 bg-[#040914] p-3">
              <span className="font-mono-tech block text-[10px] text-slate-400">TOUCHDOWN POS</span>
              <span className="font-mono-tech text-sm font-semibold text-white">
                ({result.touchdown.x_m}m, {result.touchdown.z_m}m)
              </span>
            </div>
            <div className="border border-slate-800 bg-[#040914] p-3">
              <span className="font-mono-tech block text-[10px] text-slate-400">TD FOOTPAD SLOPE</span>
              <span className="font-mono-tech text-sm font-semibold text-cyan-300">
                {result.touchdown.local_slope_deg}°
              </span>
            </div>
            <div className="border border-slate-800 bg-[#040914] p-3">
              <span className="font-mono-tech block text-[10px] text-slate-400">TOUCHDOWN Vz</span>
              <span className="font-mono-tech text-sm font-semibold text-white">
                {result.touchdown.vertical_speed_mps} m/s
              </span>
            </div>
            <div className="border border-slate-800 bg-[#040914] p-3">
              <span className="font-mono-tech block text-[10px] text-slate-400">FOOTPRINT OVERLAPS</span>
              <span className="font-mono-tech text-sm font-semibold text-amber-300">
                {result.footprint_analysis.overlapping_hazard_count} hazards · {result.footprint_analysis.steep_footprint_pct}% steep
              </span>
            </div>
          </div>

          {(result.failure_reasons.length > 0 || result.warning_reasons.length > 0 || flattestZone) && (
            <div className="space-y-2 border border-slate-800 bg-[#040914] p-3 text-xs">
              {result.failure_reasons.map((r, i) => (
                <p key={i} className="font-mono-tech text-rose-300">
                  FAILURE: {r}
                </p>
              ))}
              {result.warning_reasons.map((w, i) => (
                <p key={i} className="font-mono-tech text-amber-300">
                  WARNING: {w}
                </p>
              ))}
              {flattestZone && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 font-mono-tech text-[11px] text-emerald-100">
                  <span>
                    FLATTEST CLEAR DEM POCKET: ({flattestZone.x_m}m, {flattestZone.z_m}m) ·{' '}
                    Center Slope {flattestZone.localSlope}° · Footprint Max {flattestZone.maxFpSlope}° ({flattestZone.pctSteep}% &gt; {maxSafeSlope}°)
                  </span>
                  <button
                    type="button"
                    disabled={processing}
                    onClick={() =>
                      void handleSimulate({
                        x: flattestZone.x_m,
                        z: flattestZone.z_m,
                        name: `Flat Zone (${flattestZone.x_m}m, ${flattestZone.z_m}m)`,
                      })
                    }
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-emerald-400/70 bg-emerald-500/20 px-3 py-1 text-[10px] font-bold text-white hover:bg-emerald-500/30 disabled:opacity-40"
                  >
                    <Crosshair className="h-3 w-3" />
                    Target Flattest DEM Zone &amp; Re-Simulate
                  </button>
                </div>
              )}
            </div>
          )}

          {/* 3D Animated Descent Playback */}
          {a2 ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-3 border border-slate-800 bg-[#040914] px-3 py-2">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      if (playback >= 1) setPlayback(0);
                      setPlayingAnim((p) => !p);
                    }}
                    className="inline-flex cursor-pointer items-center gap-1 border border-cyan-400/50 bg-cyan-500/15 px-2.5 py-1 font-mono-tech text-[11px] text-cyan-200"
                  >
                    {playingAnim ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                    {playingAnim ? 'PAUSE' : 'ANIMATE DESCENT'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPlayingAnim(false);
                      setPlayback(0);
                    }}
                    className="inline-flex cursor-pointer items-center gap-1 border border-slate-700 bg-[#060d1b] px-2.5 py-1 font-mono-tech text-[11px] text-slate-300"
                  >
                    <RotateCcw className="h-3 w-3" />
                    RESET
                  </button>
                </div>

                <div className="flex flex-1 items-center gap-3 px-2">
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.01}
                    value={playback}
                    onChange={(e) => {
                      setPlayingAnim(false);
                      setPlayback(Number(e.target.value));
                    }}
                    className="w-full accent-cyan-400"
                  />
                  <span className="font-mono-tech whitespace-nowrap text-[11px] text-cyan-300">
                    {Math.round(playback * 100)}% ({result.touchdown.flight_duration_s}s)
                  </span>
                </div>
              </div>

              <AgentTerrain3DViewer
                a2={a2}
                layer="slope"
                showHazards
                footprint={{
                  x_m: result.touchdown.x_m,
                  z_m: result.touchdown.z_m,
                  radius_m: result.footprint_analysis.dispersion_radius_m,
                  outcome: result.outcome,
                }}
                trajectory={result.trajectory}
                playbackProgress={playback}
                onInspectPoint={setInspectedPoint}
              />

              {inspectedPoint && (
                <div className="flex flex-wrap items-center justify-between gap-2 border border-cyan-500/45 bg-[#040914] px-3.5 py-2 font-mono-tech text-[11px] text-cyan-100">
                  <span>
                    CLICKED 3D TERRAIN: ({inspectedPoint.x_m}m, {inspectedPoint.z_m}m) · Elev {inspectedPoint.elevation_m}m ·{' '}
                    <strong className={inspectedPoint.slope_deg <= maxSafeSlope ? 'text-emerald-300' : 'text-rose-300'}>
                      Slope {inspectedPoint.slope_deg}°
                    </strong>
                  </span>
                  <button
                    type="button"
                    disabled={processing}
                    onClick={() =>
                      void handleSimulate({
                        x: inspectedPoint.x_m,
                        z: inspectedPoint.z_m,
                        name: `Picked (${inspectedPoint.x_m}m, ${inspectedPoint.z_m}m)`,
                      })
                    }
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-cyan-400/70 bg-cyan-500/20 px-3 py-1 text-[10px] font-bold text-white hover:bg-cyan-500/30 disabled:opacity-40"
                  >
                    <Crosshair className="h-3 w-3" />
                    Target This Spot &amp; Re-Simulate
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="border border-amber-400/40 bg-amber-500/10 p-3 font-mono-tech text-xs text-amber-200">
              Run A2 3D Reconstruction for Site {siteId.toUpperCase()} to inspect the animated 3D descent trajectory on DEM terrain.
            </div>
          )}

          {/* Scenario Comparison Table */}
          {scenarios.length > 0 && (
            <div className="border border-slate-800 bg-[#03060d]">
              <div className="border-b border-slate-800 bg-[#060d1b] px-3 py-2 font-mono-tech text-[11px] text-slate-300">
                SAVED DESCENT SCENARIO COMPARISON ({scenarios.length})
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono-tech text-[11px]">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="px-3 py-2">SCENARIO</th>
                      <th className="px-3 py-2">OUTCOME</th>
                      <th className="px-3 py-2">TOUCHDOWN (X, Z)</th>
                      <th className="px-3 py-2">SLOPE</th>
                      <th className="px-3 py-2">TD Vz</th>
                      <th className="px-3 py-2">FOOTPRINT OVERLAPS</th>
                      <th className="px-3 py-2">ACTION</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70 text-slate-200">
                    {scenarios.map((sc, idx) => (
                      <tr key={`${sc.run_id}-${idx}`} className="hover:bg-slate-900/40">
                        <td className="px-3 py-2">{sc.scenario_name}</td>
                        <td
                          className={`px-3 py-2 font-semibold ${
                            sc.outcome === 'SUCCESS'
                              ? 'text-cyan-300'
                              : sc.outcome === 'MARGINAL'
                                ? 'text-amber-300'
                                : 'text-rose-300'
                          }`}
                        >
                          {sc.outcome}
                        </td>
                        <td className="px-3 py-2">
                          ({sc.touchdown.x_m}m, {sc.touchdown.z_m}m)
                        </td>
                        <td className="px-3 py-2">{sc.touchdown.local_slope_deg}°</td>
                        <td className="px-3 py-2">{sc.touchdown.vertical_speed_mps} m/s</td>
                        <td className="px-3 py-2">{sc.footprint_analysis.overlapping_hazard_count} hazards</td>
                        <td className="px-3 py-2">
                          <button
                            type="button"
                            onClick={() => {
                              setResult(sc);
                              setPlayback(1);
                            }}
                            className="cursor-pointer text-cyan-300 hover:underline"
                          >
                            LOAD
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </AgentWorkspaceShell>
  );
}
