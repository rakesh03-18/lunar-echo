import type { ReactNode } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookmarkCheck,
  CheckCircle2,
  Database,
  Loader2,
  ShieldAlert,
} from 'lucide-react';
import type { ConsoleSectionId } from '../../data/consoleData';
import type { SiteId } from '../../services/agentApi';

export interface LinkedAgentChip {
  section: ConsoleSectionId;
  label: string;
  relation: 'upstream' | 'downstream' | 'explain' | 'evidence';
}

interface AgentWorkspaceShellProps {
  agentNumber: string;
  title: string;
  description: string;
  statusLabel: string;
  statusTone?: 'cyan' | 'amber' | 'rose' | 'violet';
  processing: boolean;
  error: string | null;
  siteId?: SiteId;
  onChangeSite?: (site: SiteId) => void;
  runId?: string | null;
  confidence?: number | null;
  modelInfo?: string | null;
  assumptions?: string[];
  limitations?: string[];
  onSaveToEvidence?: () => Promise<void> | void;
  savingEvidence?: boolean;
  saveFeedback?: string | null;
  linkedAgents: LinkedAgentChip[];
  onNavigateSection: (section: ConsoleSectionId) => void;
  children: ReactNode;
}

function getToneCls(tone: NonNullable<AgentWorkspaceShellProps['statusTone']>) {
  switch (tone) {
    case 'cyan':
      return 'border-cyan-400/50 bg-cyan-500/10 text-cyan-200';
    case 'amber':
      return 'border-amber-400/50 bg-amber-500/10 text-amber-200';
    case 'rose':
      return 'border-rose-400/50 bg-rose-500/10 text-rose-200';
    case 'violet':
      return 'border-violet-400/50 bg-violet-500/10 text-violet-200';
  }
}

export function AgentWorkspaceShell({
  agentNumber,
  title,
  description,
  statusLabel,
  statusTone = 'cyan',
  processing,
  error,
  siteId,
  onChangeSite,
  runId,
  confidence,
  modelInfo,
  assumptions = [],
  limitations = [],
  onSaveToEvidence,
  savingEvidence = false,
  saveFeedback = null,
  linkedAgents,
  onNavigateSection,
  children,
}: AgentWorkspaceShellProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => onNavigateSection('mission-control')}
          className="inline-flex cursor-pointer items-center gap-2 border border-slate-700 bg-[#080f1e] px-3.5 py-2 font-mono-tech text-xs text-cyan-300 transition hover:border-cyan-400/60"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          BACK TO MISSION CONTROL
        </button>

        <div className="flex flex-wrap items-center gap-2">
          {siteId && onChangeSite && (
            <div className="flex items-center gap-1 border border-slate-800 bg-[#040914] p-1">
              <span className="font-mono-tech px-2 text-[10px] text-slate-400">SITE:</span>
              {(['alpha', 'beta', 'gamma'] as SiteId[]).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => onChangeSite(s)}
                  className={`cursor-pointer px-2.5 py-1 font-mono-tech text-[10px] uppercase transition ${
                    siteId === s
                      ? 'border border-cyan-400/60 bg-cyan-500/20 text-cyan-200'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          )}

          {runId && (
            <span className="font-mono-tech border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 text-[10px] text-slate-300">
              RUN: <strong className="text-cyan-300">{runId}</strong>
            </span>
          )}
        </div>
      </div>

      {/* Header & Description */}
      <section className="border border-slate-800 bg-[#060d1b] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <p className="font-mono-tech text-[11px] tracking-[0.18em] text-violet-300">
              AGENT {agentNumber} // CONNECTED OFFLINE PIPELINE
            </p>
            <h2 className="font-display mt-1 text-2xl font-bold text-white sm:text-3xl">
              {agentNumber} — {title}
            </h2>
            <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-300">{description}</p>
          </div>

          <div className="flex flex-col items-end gap-2">
            <span className={`font-mono-tech inline-flex items-center gap-1.5 border px-3 py-1 text-xs ${getToneCls(statusTone)}`}>
              {processing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              {processing ? 'PROCESSING...' : statusLabel}
            </span>
            {confidence !== undefined && confidence !== null && (
              <span className="font-mono-tech text-[11px] text-slate-400">
                CONFIDENCE: <strong className="text-cyan-300">{Math.round(confidence * 100)}%</strong>
              </span>
            )}
          </div>
        </div>

        {error && (
          <div className="mt-4 flex items-start gap-2.5 border border-rose-500/50 bg-rose-500/10 p-3 text-xs text-rose-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
            <div>
              <strong className="font-mono-tech block text-[11px]">EXECUTION NOTICE</strong>
              <span>{error}</span>
            </div>
          </div>
        )}

        <div className="mt-5 space-y-6">{children}</div>
      </section>

      {/* Confidence, Assumptions, Limitations + Save & Linked Agents */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="border border-slate-800 bg-[#060d1b] p-5 lg:col-span-7">
          <div className="flex items-center gap-2 font-mono-tech text-xs font-semibold tracking-wider text-amber-300">
            <ShieldAlert className="h-4 w-4" />
            MODEL METADATA, ASSUMPTIONS &amp; LIMITATIONS
          </div>
          {modelInfo && (
            <p className="font-mono-tech mt-2 border border-slate-800 bg-[#040914] px-3 py-1.5 text-[11px] text-cyan-200">
              ENGINE: {modelInfo}
            </p>
          )}
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <p className="font-mono-tech text-[10px] tracking-wider text-slate-400">ASSUMPTIONS</p>
              <ul className="mt-1.5 space-y-1.5 text-xs text-slate-300">
                {assumptions.length > 0 ? (
                  assumptions.map((a, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1 w-1 shrink-0 bg-cyan-400" />
                      <span>{a}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">Run analysis to record explicit model assumptions.</li>
                )}
              </ul>
            </div>
            <div>
              <p className="font-mono-tech text-[10px] tracking-wider text-slate-400">LIMITATIONS</p>
              <ul className="mt-1.5 space-y-1.5 text-xs text-slate-300">
                {limitations.length > 0 ? (
                  limitations.map((l, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1 w-1 shrink-0 bg-amber-400" />
                      <span>{l}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">Offline prototype boundaries apply.</li>
                )}
              </ul>
            </div>
          </div>
        </div>

        <div className="flex flex-col justify-between border border-slate-800 bg-[#060d1b] p-5 lg:col-span-5">
          <div>
            <div className="flex items-center gap-2 font-mono-tech text-xs font-semibold tracking-wider text-cyan-300">
              <Database className="h-4 w-4" />
              EVIDENCE PERSISTENCE &amp; WORKFLOW LINKS
            </div>
            <p className="mt-1.5 text-xs text-slate-400">
              Results are saved automatically to SQLite (`agent_outputs`). You can also snapshot an explicit operator entry to the Evidence Ledger or jump to connected stages.
            </p>

            {onSaveToEvidence && (
              <div className="mt-3">
                <button
                  type="button"
                  disabled={savingEvidence}
                  onClick={() => void onSaveToEvidence()}
                  className="inline-flex cursor-pointer items-center gap-1.5 border border-cyan-400/50 bg-cyan-500/15 px-3 py-2 font-mono-tech text-[11px] font-semibold text-cyan-200 transition hover:bg-cyan-500/25 disabled:opacity-50"
                >
                  <BookmarkCheck className="h-3.5 w-3.5" />
                  {savingEvidence ? 'SAVING...' : 'SAVE SNAPSHOT TO EVIDENCE CENTRE'}
                </button>
                {saveFeedback && (
                  <p className="font-mono-tech mt-2 text-[11px] text-cyan-300">{saveFeedback}</p>
                )}
              </div>
            )}
          </div>

          <div className="mt-4 border-t border-slate-800 pt-3">
            <p className="font-mono-tech mb-2 text-[10px] tracking-wider text-slate-500">
              CONNECTED WORKFLOW STAGES
            </p>
            <div className="flex flex-wrap gap-2">
              {linkedAgents.map((link) => (
                <button
                  key={`${link.section}-${link.relation}`}
                  type="button"
                  onClick={() => onNavigateSection(link.section)}
                  className="inline-flex cursor-pointer items-center gap-1.5 border border-slate-700 bg-[#040914] px-2.5 py-1.5 font-mono-tech text-[10px] text-slate-200 transition hover:border-cyan-400/60 hover:text-cyan-200"
                >
                  <span className="text-violet-300 uppercase">{link.relation}:</span>
                  <span>{link.label}</span>
                  <ArrowRight className="h-3 w-3 text-cyan-400" />
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
