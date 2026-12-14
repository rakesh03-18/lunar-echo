import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { CheckCircle2, Play, Scale, ShieldCheck, Workflow } from 'lucide-react';
import { AgentWorkspaceShell } from '../../components/console/AgentWorkspaceShell';
import { agentApi, type A7Output, type SiteId } from '../../services/agentApi';
import type { AgentPageProps } from './AgentA1Page';

export function AgentA7Page({
  siteId,
  onChangeSite,
  onNavigateSection,
  onRefreshMissionData,
}: AgentPageProps) {
  const [result, setResult] = useState<A7Output | null>(null);
  const [reviewer, setReviewer] = useState('Mission Operator');
  const [decision, setDecision] = useState<'APPROVED' | 'HOLD' | 'REJECTED'>('APPROVED');
  const [notes, setNotes] = useState('Reviewed A1–A5 evidence, uncertainty flags, and prototype boundaries.');
  const [reviewSubmitted, setReviewSubmitted] = useState<string | null>(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadLatest = useCallback(async () => {
    try {
      const res = await agentApi.listOutputs<A7Output>({ agent_code: 'A7', limit: 1 });
      setResult(res.outputs[0]?.output ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load A7 decision state.');
    }
  }, []);

  useEffect(() => {
    void loadLatest();
  }, [loadLatest]);

  const handleRecommend = async () => {
    setProcessing(true);
    setError(null);
    setReviewSubmitted(null);
    try {
      const out = await agentApi.recommendA7({ save_to_evidence: true });
      setResult(out);
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Recommendation generation failed.');
    } finally {
      setProcessing(false);
    }
  };

  const handleRunFullMission = async () => {
    setProcessing(true);
    setError(null);
    setReviewSubmitted(null);
    try {
      const res = (await agentApi.runPipeline({ all_sites: true, include_a6: true })) as {
        a7?: A7Output;
      };
      if (res.a7) setResult(res.a7);
      else await loadLatest();
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Full connected pipeline failed.');
    } finally {
      setProcessing(false);
    }
  };

  const handleReviewSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!result) return;
    setProcessing(true);
    setError(null);
    try {
      const res = await agentApi.submitA7Review({
        run_id: result.run_id,
        recommended_site_id: result.recommended_site_id,
        decision,
        reviewer,
        notes,
      });
      setReviewSubmitted(
        `Human review recorded: ${res.review.decision} by ${res.review.reviewer} at ${res.review.created_at}.`
      );
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit human review.');
    } finally {
      setProcessing(false);
    }
  };

  return (
    <AgentWorkspaceShell
      agentNumber="A7"
      title="Decision & Recommendation Agent"
      description="Compares candidate landing sites using A1–A5 results and transparent deterministic rules, flags insufficient evidence, and enforces a mandatory human review gate."
      statusLabel={result ? result.recommendation_status : 'READY TO EVALUATE'}
      statusTone={
        result?.recommendation_status === 'PENDING_HUMAN_REVIEW'
          ? 'cyan'
          : result?.recommendation_status === 'INSUFFICIENT_EVIDENCE'
            ? 'amber'
            : 'rose'
      }
      processing={processing}
      error={error}
      siteId={siteId}
      onChangeSite={onChangeSite}
      runId={result?.run_id}
      confidence={result?.ranked_sites[0]?.confidence ?? null}
      modelInfo="Deterministic Rule-Based Site Ranking + Evidence Sufficiency Gate (No LLM Decision Authority)"
      assumptions={[
        'Ranking strictly follows deterministic safety rules and A5 weighted risk scores.',
        'Any site missing >=2 upstream stages is flagged INSUFFICIENT_EVIDENCE.',
        'Human operator sign-off is required before accepting any landing recommendation.',
      ]}
      limitations={[
        'Advisory decision-support only; requires human engineering review and calibrated orbital datasets before flight decisions.',
      ]}
      onNavigateSection={onNavigateSection}
      linkedAgents={[
        { section: 'a5', label: 'A5 — Risk Assessment', relation: 'upstream' },
        { section: 'a6', label: 'A6 — Explainability', relation: 'explain' },
        { section: 'evidence-centre', label: 'Evidence Centre', relation: 'evidence' },
      ]}
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border border-slate-800 bg-[#040914] p-4">
        <div className="font-mono-tech text-xs text-slate-300">
          EVALUATE ALL CANDIDATE SITES (ALPHA, BETA, GAMMA) FROM STORED A1–A5 RUNS
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={processing}
            onClick={() => void handleRecommend()}
            className="inline-flex cursor-pointer items-center gap-1.5 border border-cyan-400/60 bg-cyan-500/20 px-4 py-2 font-mono-tech text-xs font-semibold text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            EVALUATE &amp; RANK (A7)
          </button>
          <button
            type="button"
            disabled={processing}
            onClick={() => void handleRunFullMission()}
            className="inline-flex cursor-pointer items-center gap-1.5 border border-violet-400/60 bg-violet-500/20 px-4 py-2 font-mono-tech text-xs font-semibold text-violet-100 hover:bg-violet-500/30 disabled:opacity-50"
          >
            <Workflow className="h-3.5 w-3.5" />
            RUN FULL A1–A7 WORKFLOW
          </button>
        </div>
      </div>

      {result && (
        <div className="space-y-5">
          {/* Recommendation Summary Banner */}
          <div className="border border-cyan-500/40 bg-[#040914] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <Scale className="h-5 w-5 text-cyan-300" />
                <div>
                  <div className="font-mono-tech text-[10px] text-cyan-300">
                    DETERMINISTIC RECOMMENDATION // {result.recommendation_status}
                  </div>
                  <h3 className="font-display text-xl font-bold text-white">
                    {result.recommended_site_id
                      ? `Recommended Candidate: Site ${result.recommended_site_id.toUpperCase()} (Pending Human Review)`
                      : 'No Site Recommended — Review Insufficient Evidence or Safety Disqualifications'}
                  </h3>
                </div>
              </div>
              <span className="font-mono-tech border border-amber-400/50 bg-amber-500/10 px-3 py-1 text-[11px] text-amber-200">
                HUMAN REVIEW REQUIRED
              </span>
            </div>
            <p className="mt-3 text-sm leading-relaxed text-slate-200">{result.rationale}</p>
          </div>

          {/* Ranked Site Cards */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {result.ranked_sites.map((site) => (
              <article
                key={site.site_id}
                className={`flex flex-col justify-between border p-4 ${
                  site.site_id === result.recommended_site_id
                    ? 'border-cyan-400/60 bg-[#061022]'
                    : 'border-slate-800 bg-[#040914]'
                }`}
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="font-display text-lg font-bold text-white">
                      #{site.rank} Site {site.site_id.toUpperCase()}
                    </span>
                    <span
                      className={`font-mono-tech border px-2 py-0.5 text-[10px] ${
                        site.eligibility === 'RECOMMENDED_CANDIDATE'
                          ? 'border-cyan-400/50 bg-cyan-500/10 text-cyan-300'
                          : site.eligibility === 'CONDITIONAL_REVIEW'
                            ? 'border-amber-400/50 bg-amber-500/10 text-amber-300'
                            : 'border-rose-400/50 bg-rose-500/10 text-rose-300'
                      }`}
                    >
                      {site.eligibility}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2 font-mono-tech text-[11px]">
                    <div className="border border-slate-800 bg-[#03060d] p-2">
                      <span className="block text-[9px] text-slate-500">A5 RISK</span>
                      <span className="text-white">
                        {site.composite_risk_score !== null ? `${site.composite_risk_score}/100` : 'N/A'}
                      </span>
                    </div>
                    <div className="border border-slate-800 bg-[#03060d] p-2">
                      <span className="block text-[9px] text-slate-500">CONFIDENCE</span>
                      <span className="text-cyan-300">{Math.round(site.confidence * 100)}%</span>
                    </div>
                  </div>

                  <div>
                    <div className="font-mono-tech text-[10px] text-cyan-300">ADVANTAGES</div>
                    <ul className="mt-1 space-y-1 text-xs text-slate-300">
                      {site.advantages.map((a, i) => (
                        <li key={i}>+ {a}</li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <div className="font-mono-tech text-[10px] text-amber-300">DISADVANTAGES / FLAGS</div>
                    <ul className="mt-1 space-y-1 text-xs text-slate-300">
                      {site.disadvantages.map((d, i) => (
                        <li key={i}>- {d}</li>
                      ))}
                      {site.rule_flags.map((f, i) => (
                        <li key={`rf-${i}`} className="font-mono-tech text-[10px] text-rose-300">
                          ! {f}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => onChangeSite(site.site_id as SiteId)}
                  className="mt-4 w-full cursor-pointer border border-slate-700 bg-[#060d1b] py-1.5 font-mono-tech text-[10px] text-cyan-300 hover:border-cyan-400"
                >
                  SELECT SITE {site.site_id.toUpperCase()} FOR INSPECTION
                </button>
              </article>
            ))}
          </div>

          {/* Deterministic Rules + Mandatory Human Review Form */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="border border-slate-800 bg-[#040914] p-4 lg:col-span-5">
              <div className="font-mono-tech text-xs font-semibold text-cyan-300">
                DETERMINISTIC DECISION RULES
              </div>
              <ul className="mt-2.5 space-y-2 text-xs text-slate-300">
                {result.decision_rules.map((r, i) => (
                  <li key={i} className="border-l-2 border-cyan-500/40 pl-2.5">
                    {r}
                  </li>
                ))}
              </ul>
            </div>

            <form
              onSubmit={handleReviewSubmit}
              className="space-y-3 border border-amber-400/45 bg-[#040914] p-4 lg:col-span-7"
            >
              <div className="flex items-center gap-2 font-mono-tech text-xs font-semibold text-amber-300">
                <ShieldCheck className="h-4 w-4" />
                MANDATORY HUMAN REVIEW &amp; SIGN-OFF GATE
              </div>
              <ul className="space-y-1 text-xs text-slate-300">
                {result.review_checklist.map((item, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                <div>
                  <label className="font-mono-tech block text-[10px] text-slate-400">REVIEWER</label>
                  <input
                    type="text"
                    value={reviewer}
                    onChange={(e) => setReviewer(e.target.value)}
                    className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-3 py-1.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="font-mono-tech block text-[10px] text-slate-400">DECISION</label>
                  <select
                    value={decision}
                    onChange={(e) => setDecision(e.target.value as 'APPROVED' | 'HOLD' | 'REJECTED')}
                    className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-3 py-1.5 font-mono-tech text-xs text-white"
                  >
                    <option value="APPROVED">APPROVE RECOMMENDATION</option>
                    <option value="HOLD">HOLD FOR MORE DATA</option>
                    <option value="REJECTED">REJECT RECOMMENDATION</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="font-mono-tech block text-[10px] text-slate-400">REVIEW NOTES</label>
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-3 py-1.5 text-xs text-white"
                />
              </div>

              <button
                type="submit"
                disabled={processing}
                className="cursor-pointer border border-cyan-400/60 bg-cyan-500/20 px-4 py-2 font-mono-tech text-xs font-semibold text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50"
              >
                RECORD HUMAN SIGN-OFF
              </button>

              {reviewSubmitted && (
                <p className="font-mono-tech text-xs text-cyan-300">{reviewSubmitted}</p>
              )}
            </form>
          </div>
        </div>
      )}
    </AgentWorkspaceShell>
  );
}
