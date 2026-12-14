import { useCallback, useEffect, useState } from 'react';
import { Play, ShieldAlert, Workflow } from 'lucide-react';
import { AgentWorkspaceShell } from '../../components/console/AgentWorkspaceShell';
import {
  agentApi,
  type A5Output,
  type A5SiteCompareItem,
  type SiteId,
} from '../../services/agentApi';
import type { AgentPageProps } from './AgentA1Page';

const DEFAULT_WEIGHTS: Record<string, number> = {
  crater_hazard: 0.22,
  boulder_hazard: 0.2,
  terrain_slope: 0.22,
  descent_footprint: 0.18,
  plume_exposure: 0.1,
  uncertainty_missing_data: 0.08,
};

function heatColor(v: number): string {
  if (v < 25) return '#083344';
  if (v < 45) return '#0891b2';
  if (v < 65) return '#8b5cf6';
  if (v < 82) return '#f59e0b';
  return '#e11d48';
}

export function AgentA5Page({
  siteId,
  onChangeSite,
  onNavigateSection,
  onAddEvidence,
  onRefreshMissionData,
}: AgentPageProps) {
  const [result, setResult] = useState<A5Output | null>(null);
  const [comparison, setComparison] = useState<A5SiteCompareItem[]>([]);
  const [weights, setWeights] = useState<Record<string, number>>(DEFAULT_WEIGHTS);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savingEvidence, setSavingEvidence] = useState(false);
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    try {
      const [outRes, cmpRes] = await Promise.all([
        agentApi.listOutputs<A5Output>({ agent_code: 'A5', site_id: siteId, limit: 1 }),
        agentApi.compareA5Sites(),
      ]);
      setResult(outRes.outputs[0]?.output ?? null);
      setComparison(cmpRes.sites);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load A5 risk state.');
    }
  }, [siteId]);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  const handleAssess = async () => {
    setProcessing(true);
    setError(null);
    setSaveFeedback(null);
    try {
      const out = await agentApi.assessA5Risk({ site_id: siteId, weights, save_to_evidence: true });
      setResult(out);
      const cmp = await agentApi.compareA5Sites();
      setComparison(cmp.sites);
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Risk assessment failed.');
    } finally {
      setProcessing(false);
    }
  };

  const handleRunAllSitesPipeline = async () => {
    setProcessing(true);
    setError(null);
    try {
      await agentApi.runPipeline({ all_sites: true, include_a6: false });
      await loadState();
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Connected multi-site pipeline failed.');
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
        agent_code: 'A5',
        source: 'A5 Risk Assessment Fusion',
        finding: `Composite risk ${result.composite_risk_score}/100 (${result.hazard_category}), confidence ${Math.round(result.confidence * 100)}%, missing upstream: ${result.missing_agents.join(', ') || 'None'}.`,
        confidence: `${result.hazard_category} (${Math.round(result.confidence * 100)}%)`,
        assumption: result.assumptions[0] || 'Weighted deterministic risk fusion.',
      });
      setSaveFeedback(res.savedTo === 'sqlite' ? 'Saved snapshot to SQLite Evidence Centre.' : 'Queued in IndexedDB.');
    } finally {
      setSavingEvidence(false);
    }
  };

  const riskTone =
    result?.hazard_category === 'LOW_RISK'
      ? 'cyan'
      : result?.hazard_category === 'MODERATE_RISK'
        ? 'amber'
        : 'rose';

  return (
    <AgentWorkspaceShell
      agentNumber="A5"
      title="Risk Assessment Agent"
      description="Fuses A1 terrain hazards, A2 DEM slope, A3 descent footprint overlap, A4 plume exposure, and data completeness into a transparent deterministic risk score and spatial heatmap."
      statusLabel={result ? result.hazard_category : 'READY TO ASSESS'}
      statusTone={result ? riskTone : 'amber'}
      processing={processing}
      error={error}
      siteId={siteId}
      onChangeSite={onChangeSite}
      runId={result?.run_id}
      confidence={result?.confidence ?? null}
      modelInfo={result?.model_info ?? 'Deterministic Multi-Factor Weighted Risk Fusion'}
      assumptions={result?.assumptions ?? []}
      limitations={result?.limitations ?? []}
      onSaveToEvidence={result ? handleSaveSnapshot : undefined}
      savingEvidence={savingEvidence}
      saveFeedback={saveFeedback}
      onNavigateSection={onNavigateSection}
      linkedAgents={[
        { section: 'a1', label: 'A1 — Terrain', relation: 'upstream' },
        { section: 'a2', label: 'A2 — 3D Slope', relation: 'upstream' },
        { section: 'a3', label: 'A3 — Descent', relation: 'upstream' },
        { section: 'a4', label: 'A4 — Plume', relation: 'upstream' },
        { section: 'a7', label: 'A7 — Decision Gate', relation: 'downstream' },
        { section: 'a6', label: 'A6 — Explainability', relation: 'explain' },
      ]}
    >
      {/* Weight Controls & Actions */}
      <div className="border border-slate-800 bg-[#040914] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
          <span className="font-mono-tech text-[11px] text-slate-300">
            TRANSPARENT FACTOR WEIGHTS (AUTO-NORMALIZED)
          </span>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setWeights(DEFAULT_WEIGHTS)}
              className="cursor-pointer border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-[10px] text-slate-300 hover:border-cyan-400"
            >
              RESET BASELINE
            </button>
            <button
              type="button"
              disabled={processing}
              onClick={() => void handleAssess()}
              className="inline-flex cursor-pointer items-center gap-1.5 border border-cyan-400/60 bg-cyan-500/20 px-3.5 py-1.5 font-mono-tech text-xs font-semibold text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              COMPUTE RISK (A5)
            </button>
            <button
              type="button"
              disabled={processing}
              onClick={() => void handleRunAllSitesPipeline()}
              className="inline-flex cursor-pointer items-center gap-1.5 border border-violet-400/60 bg-violet-500/20 px-3.5 py-1.5 font-mono-tech text-xs font-semibold text-violet-100 hover:bg-violet-500/30 disabled:opacity-50"
            >
              <Workflow className="h-3.5 w-3.5" />
              RUN ALL 3 SITES (A1–A5)
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {Object.entries(weights).map(([key, val]) => (
            <div key={key} className="border border-slate-800 bg-[#060d1b] p-2.5">
              <div className="flex justify-between font-mono-tech text-[10px] text-slate-400">
                <span className="truncate uppercase">{key.replace(/_/g, ' ')}</span>
                <span className="text-cyan-300">{val.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0}
                max={0.5}
                step={0.02}
                value={val}
                onChange={(e) => setWeights((prev) => ({ ...prev, [key]: Number(e.target.value) }))}
                className="mt-1.5 w-full accent-cyan-400"
              />
            </div>
          ))}
        </div>
      </div>

      {result && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Score + Breakdown */}
          <div className="space-y-4 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-4 border border-slate-800 bg-[#040914] p-4">
              <div>
                <span className="font-mono-tech text-[10px] text-slate-400">
                  COMPOSITE RISK SCORE // SITE {siteId.toUpperCase()}
                </span>
                <div className="mt-1 flex items-baseline gap-3">
                  <span className="font-display text-4xl font-bold text-white">
                    {result.composite_risk_score}
                  </span>
                  <span className="font-mono-tech text-xs text-slate-400">/ 100</span>
                  <span
                    className={`font-mono-tech border px-2.5 py-0.5 text-xs ${
                      result.hazard_category === 'LOW_RISK'
                        ? 'border-cyan-400/50 bg-cyan-500/10 text-cyan-300'
                        : result.hazard_category === 'MODERATE_RISK'
                          ? 'border-amber-400/50 bg-amber-500/10 text-amber-300'
                          : 'border-rose-400/50 bg-rose-500/10 text-rose-300'
                    }`}
                  >
                    {result.hazard_category}
                  </span>
                </div>
              </div>

              <div className="font-mono-tech text-right text-[11px]">
                <div className="text-slate-400">
                  MISSING UPSTREAM:{' '}
                  <strong className={result.missing_agents.length ? 'text-amber-300' : 'text-cyan-300'}>
                    {result.missing_agents.length ? result.missing_agents.join(', ') : 'NONE (FULL A1–A4)'}
                  </strong>
                </div>
                <div className="text-slate-400">
                  CONFIDENCE: <strong className="text-cyan-300">{Math.round(result.confidence * 100)}%</strong>
                </div>
              </div>
            </div>

            {result.uncertainty_flags.length > 0 && (
              <div className="border border-amber-400/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                <div className="mb-1 flex items-center gap-1.5 font-mono-tech text-[10px] font-semibold">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  UNCERTAINTY &amp; FIDELITY FLAGS
                </div>
                <ul className="space-y-1">
                  {result.uncertainty_flags.map((f, i) => (
                    <li key={i}>• {f}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="space-y-2.5">
              {result.contributions.map((c) => (
                <div key={c.factor} className="border border-slate-800 bg-[#040914] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono-tech text-xs">
                    <span className="font-semibold text-white">{c.label}</span>
                    <span className="text-cyan-300">
                      {c.score_0_to_100}/100 × {Math.round(c.weight * 100)}% ={' '}
                      <strong>{c.weighted_contribution} pts</strong>
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full bg-slate-800">
                    <div
                      className="h-full transition-all"
                      style={{
                        width: `${Math.min(100, c.score_0_to_100)}%`,
                        backgroundColor: heatColor(c.score_0_to_100),
                      }}
                    />
                  </div>
                  <div className="mt-1.5 flex flex-wrap justify-between gap-2 text-[11px] text-slate-400">
                    <span>{c.explanation}</span>
                    <span className="font-mono-tech text-[10px] text-slate-300">{c.raw_metric}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* 2D Spatial Risk Heatmap */}
          <div className="space-y-4 lg:col-span-5">
            <div className="border border-slate-800 bg-[#03060d] p-4">
              <div className="mb-2 flex items-center justify-between font-mono-tech text-[10px] text-slate-400">
                <span>SPATIAL RISK HEATMAP ({result.heatmap.dim}×{result.heatmap.dim})</span>
                <span>MAX CELL: {result.heatmap.max_cell_risk}/100</span>
              </div>
              <div
                className="mx-auto grid aspect-square w-full max-w-[340px] border border-slate-800"
                style={{ gridTemplateColumns: `repeat(${result.heatmap.dim}, minmax(0, 1fr))` }}
              >
                {result.heatmap.values.flatMap((row, r) =>
                  row.map((val, col) => (
                    <div
                      key={`${r}-${col}`}
                      title={`Cell (${r}, ${col}): risk ${val}/100`}
                      style={{ backgroundColor: heatColor(val) }}
                    />
                  ))
                )}
              </div>
              <div className="mt-2 flex justify-between font-mono-tech text-[10px] text-slate-400">
                <span>LOW (&lt;25)</span>
                <span>MOD (45–65)</span>
                <span>HIGH (&gt;82)</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Multi-Site Comparison Table */}
      <div className="border border-slate-800 bg-[#03060d]">
        <div className="border-b border-slate-800 bg-[#060d1b] px-4 py-2.5 font-mono-tech text-[11px] text-slate-300">
          CANDIDATE SITE RISK COMPARISON (SQLITE PERSISTED A5 RUNS)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono-tech text-[11px]">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="px-4 py-2">SITE</th>
                <th className="px-4 py-2">COMPOSITE RISK</th>
                <th className="px-4 py-2">CATEGORY</th>
                <th className="px-4 py-2">CONFIDENCE</th>
                <th className="px-4 py-2">MISSING STAGES</th>
                <th className="px-4 py-2">SELECT</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-slate-200">
              {comparison.map((c) => (
                <tr key={c.site_id} className="hover:bg-slate-900/40">
                  <td className="px-4 py-2 font-semibold uppercase text-cyan-300">Site {c.site_id}</td>
                  <td className="px-4 py-2">
                    {c.composite_risk_score !== null ? `${c.composite_risk_score} / 100` : 'Not assessed'}
                  </td>
                  <td className="px-4 py-2">{c.hazard_category}</td>
                  <td className="px-4 py-2">{Math.round(c.confidence * 100)}%</td>
                  <td className="px-4 py-2 text-slate-400">
                    {c.missing_agents.length ? c.missing_agents.join(', ') : 'Complete (A1–A4)'}
                  </td>
                  <td className="px-4 py-2">
                    <button
                      type="button"
                      onClick={() => onChangeSite(c.site_id as SiteId)}
                      className="cursor-pointer text-cyan-300 hover:underline"
                    >
                      INSPECT
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </AgentWorkspaceShell>
  );
}
