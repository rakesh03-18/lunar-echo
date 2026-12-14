import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { MessageSquareText, MicOff, Send } from 'lucide-react';
import { AgentWorkspaceShell } from '../../components/console/AgentWorkspaceShell';
import { agentApi, type A6Output } from '../../services/agentApi';
import type { AgentPageProps } from './AgentA1Page';

const QUICK_QUESTIONS = [
  'Summarize the current terrain, 3D slope, descent, plume, and risk evidence for this site.',
  'Why is the top landing site recommended or why are other sites flagged?',
  'What data is missing, heuristic, or unvalidated across A1 through A5?',
  'Explain the A3 descent simulation and A4 plume assumptions and limitations.',
];

export function AgentA6Page({
  siteId,
  onChangeSite,
  onNavigateSection,
  onAddEvidence,
  onRefreshMissionData,
}: AgentPageProps) {
  const [focusAgent, setFocusAgent] = useState<string>('all');
  const [question, setQuestion] = useState<string>(QUICK_QUESTIONS[0]);
  const [result, setResult] = useState<A6Output | null>(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savingEvidence, setSavingEvidence] = useState(false);
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);

  const loadLatest = useCallback(async () => {
    try {
      const res = await agentApi.listOutputs<A6Output>({ agent_code: 'A6', site_id: siteId, limit: 1 });
      setResult(res.outputs[0]?.output ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load A6 explanation history.');
    }
  }, [siteId]);

  useEffect(() => {
    void loadLatest();
  }, [loadLatest]);

  const runExplanation = async (customQuestion?: string) => {
    const q = (customQuestion ?? question).trim();
    if (!q) return;
    setProcessing(true);
    setError(null);
    setSaveFeedback(null);
    try {
      const out = await agentApi.explainA6({
        site_id: siteId,
        focus_agent: focusAgent,
        question: q,
        save_to_evidence: false,
      });
      setResult(out);
      await onRefreshMissionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Explainability request failed.');
    } finally {
      setProcessing(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void runExplanation();
  };

  const handleSaveSnapshot = async () => {
    if (!result) return;
    setSavingEvidence(true);
    try {
      const res = await onAddEvidence({
        site_id: siteId,
        agent_code: 'A6',
        source: `A6 Text Explainability (${result.engine})`,
        finding: result.explanation_text.slice(0, 750),
        confidence: 'GROUNDED TEXT EXPLANATION',
        assumption: 'Text-only mode; grounded strictly in retrieved SQLite agent outputs.',
      });
      setSaveFeedback(res.savedTo === 'sqlite' ? 'Saved explanation to SQLite Evidence Centre.' : 'Queued in IndexedDB.');
    } finally {
      setSavingEvidence(false);
    }
  };

  return (
    <AgentWorkspaceShell
      agentNumber="A6"
      title="Explainability Agent (Text-Only · PARI Voice Paused)"
      description="Explains A1–A5 and A7 results using local Ollama (Qwen3 4B) grounded strictly in SQLite mission outputs. Voice/STT/TTS/wakeword functionality is temporarily paused."
      statusLabel={result ? `${result.engine.toUpperCase()}` : 'TEXT MODE READY'}
      statusTone="violet"
      processing={processing}
      error={error}
      siteId={siteId}
      onChangeSite={onChangeSite}
      runId={result?.run_id}
      confidence={result ? (result.missing_agents.length ? 0.55 : 0.85) : null}
      modelInfo={result ? `${result.engine} (${result.model_name ?? 'deterministic'})` : 'Ollama qwen3:4b (local) + deterministic evidence formatter'}
      assumptions={[
        'PARI voice assistant (wakeword, microphone, STT, TTS) is temporarily paused; text-only explainability is active.',
        'LLM is constrained to retrieved SQLite outputs and cannot invent measurements or alter A5/A7 scores.',
      ]}
      limitations={[
        'Explanation completeness depends directly on which upstream A1–A5/A7 agents have been executed.',
      ]}
      onSaveToEvidence={result ? handleSaveSnapshot : undefined}
      savingEvidence={savingEvidence}
      saveFeedback={saveFeedback}
      onNavigateSection={onNavigateSection}
      linkedAgents={[
        { section: 'a1', label: 'A1 — Terrain', relation: 'upstream' },
        { section: 'a5', label: 'A5 — Risk Matrix', relation: 'upstream' },
        { section: 'a7', label: 'A7 — Decision Gate', relation: 'upstream' },
        { section: 'evidence-centre', label: 'Evidence Centre', relation: 'evidence' },
      ]}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border border-violet-500/40 bg-violet-500/10 px-3.5 py-2 font-mono-tech text-[11px] text-violet-200">
        <span className="inline-flex items-center gap-2">
          <MicOff className="h-3.5 w-3.5 text-amber-300" />
          PARI VOICE TEMPORARILY PAUSED — TEXT EXPLAINABILITY ACTIVE (NO MIC / STT / TTS)
        </span>
        <span>LOCAL MODEL: OLLAMA QWEN3:4B</span>
      </div>

      {/* Query Form */}
      <form onSubmit={handleSubmit} className="space-y-3 border border-slate-800 bg-[#040914] p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="md:col-span-3">
            <label className="font-mono-tech block text-[10px] text-slate-400">FOCUS SCOPE</label>
            <select
              value={focusAgent}
              onChange={(e) => setFocusAgent(e.target.value)}
              className="mt-1 w-full border border-slate-700 bg-[#060d1b] px-3 py-2 font-mono-tech text-xs text-white"
            >
              <option value="all">All Connected Agents (A1–A7)</option>
              <option value="A1">A1 — Terrain Intelligence</option>
              <option value="A2">A2 — 3D Reconstruction</option>
              <option value="A3">A3 — Descent Simulation</option>
              <option value="A4">A4 — Plume Intelligence</option>
              <option value="A5">A5 — Risk Assessment</option>
              <option value="A7">A7 — Decision &amp; Recommendation</option>
            </select>
          </div>

          <div className="md:col-span-9">
            <label className="font-mono-tech block text-[10px] text-slate-400">EXPLAINABILITY QUESTION</label>
            <div className="mt-1 flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask A6 to explain findings, risks, missing data, or site recommendation..."
                className="min-w-0 flex-1 border border-slate-700 bg-[#060d1b] px-3 py-2 text-xs text-white focus:border-cyan-400 focus:outline-none"
              />
              <button
                type="submit"
                disabled={processing}
                className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 border border-cyan-400/60 bg-cyan-500/20 px-4 py-2 font-mono-tech text-xs font-semibold text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                {processing ? 'EXPLAINING...' : 'EXPLAIN'}
              </button>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          {QUICK_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              disabled={processing}
              onClick={() => {
                setQuestion(q);
                void runExplanation(q);
              }}
              className="cursor-pointer border border-slate-800 bg-[#060d1b] px-2.5 py-1 font-mono-tech text-[10px] text-slate-300 hover:border-cyan-400/60 hover:text-cyan-200"
            >
              {q}
            </button>
          ))}
        </div>
      </form>

      {result && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="space-y-3 border border-violet-500/35 bg-[#040914] p-5 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
              <div className="flex items-center gap-2 font-mono-tech text-xs font-semibold text-violet-300">
                <MessageSquareText className="h-4 w-4" />
                GROUNDED EXPLANATION ({result.engine.toUpperCase()})
              </div>
              {result.engine === 'ollama_qwen3_4b' && (
                <span className="font-mono-tech text-[10px] text-cyan-300">
                  {result.ollama_eval_count} tok · {result.ollama_duration_ms} ms
                </span>
              )}
            </div>

            <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
              {result.explanation_text}
            </div>

            {result.ollama_error && (
              <p className="font-mono-tech text-[10px] text-amber-300">
                Ollama fallback note: {result.ollama_error}
              </p>
            )}
          </div>

          <div className="space-y-3 border border-slate-800 bg-[#040914] p-5 lg:col-span-5">
            <div className="font-mono-tech text-xs font-semibold text-cyan-300">
              DETERMINISTIC EVIDENCE SUMMARY &amp; GAPS
            </div>
            <div className="whitespace-pre-wrap font-mono-tech text-[11px] leading-relaxed text-slate-300">
              {result.deterministic_summary}
            </div>
            <div className="border-t border-slate-800 pt-2.5 font-mono-tech text-[10px] text-slate-400">
              CITED AGENTS: {result.evidence_citations.join(', ') || 'None'} · MISSING:{' '}
              <span className={result.missing_agents.length ? 'text-amber-300' : 'text-cyan-300'}>
                {result.missing_agents.join(', ') || 'None'}
              </span>
            </div>
          </div>
        </div>
      )}
    </AgentWorkspaceShell>
  );
}
