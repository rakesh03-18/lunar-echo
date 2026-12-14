import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Bot,
  ChevronDown,
  ChevronUp,
  Info,
  Loader2,
  MapPin,
  MessageSquare,
  Pause,
  Play,
  RefreshCw,
  Send,
  Sparkles,
  Square,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import type { ConsoleSectionId } from '../../data/consoleData';
import {
  pariGuideApi,
  type PariAgentGuideResponse,
  type PariResultsExplanationResponse,
} from '../../services/pariGuideApi';

interface PariMissionGuidePanelProps {
  activeSection: ConsoleSectionId;
  siteId: 'alpha' | 'beta' | 'gamma';
  analysisId?: string | null;
  dataRefreshKey?: number;
}

interface PariQaEntry {
  id: string;
  agentId: string;
  question: string;
  answer: string;
  sourceEngine: string;
}

type PariPanelMode = 'guide' | 'results';

const GREETING_STORAGE_KEY = 'lunar_echo_pari_greeted_v1';

const DEFAULT_WELCOME_GREETING =
  "Welcome to Lunar Echo! I'm PARI, your personal mission guide. I'll help you understand each agent, explain what it's doing, and guide you through the lunar landing analysis.";

const GUIDE_QUICK_QUESTIONS = [
  'What is the purpose of this agent?',
  'What is a DEM?',
  'Why is the analysis incomplete?',
  'What should I do next?',
];

const RESULTS_QUICK_QUESTIONS = [
  'How many hazards did you detect?',
  'Is the YOLO model installed?',
  'Compare Alpha and Beta.',
  'Which site has fewer nearby hazards?',
  'What should I do next?',
];

const ENGINE_LABELS: Record<string, string> = {
  pari_live_results: 'Live Analysis Results',
  pari_glossary: 'PARI Glossary',
  pari_agent_guide: 'PARI Agent Guide',
  pari_live_context: 'Live Mission Evidence',
  deterministic_live_context: 'Offline Evidence',
};

function statusBadgeStyle(status: string): string {
  const low = status.toLowerCase();
  if (
    low.includes('complete') ||
    low.includes('ready') ||
    low.includes('low risk') ||
    low.includes('online')
  ) {
    return 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200';
  }
  if (low.includes('fail') || low.includes('error') || low.includes('high')) {
    return 'border-rose-400/45 bg-rose-500/15 text-rose-200';
  }
  if (
    low.includes('wait') ||
    low.includes('needed') ||
    low.includes('missing') ||
    low.includes('moderate') ||
    low.includes('partial')
  ) {
    return 'border-amber-400/40 bg-amber-500/15 text-amber-200';
  }
  return 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200';
}

export const PariMissionGuidePanel: React.FC<PariMissionGuidePanelProps> = ({
  activeSection,
  siteId,
  analysisId = null,
  dataRefreshKey = 0,
}) => {
  const [panelMode, setPanelMode] = useState<PariPanelMode>('guide');
  const [guide, setGuide] = useState<PariAgentGuideResponse | null>(null);
  const [liveResults, setLiveResults] = useState<PariResultsExplanationResponse | null>(null);
  const [loadingGuide, setLoadingGuide] = useState<boolean>(true);
  const [guideError, setGuideError] = useState<string | null>(null);

  const [minimized, setMinimized] = useState<boolean>(false);
  const [showAskDrawer, setShowAskDrawer] = useState<boolean>(false);
  const [showGreetingBanner, setShowGreetingBanner] = useState<boolean>(() => {
    try {
      return window.sessionStorage.getItem(GREETING_STORAGE_KEY) !== '1';
    } catch {
      return true;
    }
  });
  const initialSectionRef = useRef<ConsoleSectionId>(activeSection);
  const lastAutoAnalysisRef = useRef<string | null>(null);

  // Voice playback state
  const [speechState, setSpeechState] = useState<'idle' | 'loading' | 'speaking' | 'paused'>('idle');
  const [muted, setMuted] = useState<boolean>(false);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const ttsAbortRef = useRef<AbortController | null>(null);
  const browserUtteranceRef = useRef<SpeechSynthesisUtterance | null>(null);

  // Ask PARI state
  const [questionInput, setQuestionInput] = useState<string>('');
  const [asking, setAsking] = useState<boolean>(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [qaHistory, setQaHistory] = useState<PariQaEntry[]>([]);

  const stopSpeech = useCallback(() => {
    if (ttsAbortRef.current) {
      ttsAbortRef.current.abort();
      ttsAbortRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      browserUtteranceRef.current = null;
    }
    setSpeechState('idle');
  }, []);

  // Dismiss initial greeting automatically after navigating away from initial landing tab
  useEffect(() => {
    if (activeSection !== initialSectionRef.current && showGreetingBanner) {
      setShowGreetingBanner(false);
      try {
        window.sessionStorage.setItem(GREETING_STORAGE_KEY, '1');
      } catch {
        // Ignore storage restrictions
      }
    }
  }, [activeSection, showGreetingBanner]);

  const dismissGreeting = useCallback(() => {
    setShowGreetingBanner(false);
    try {
      window.sessionStorage.setItem(GREETING_STORAGE_KEY, '1');
    } catch {
      // Ignore storage restrictions
    }
  }, []);

  // Stop any active audio immediately when switching agents OR changing active analysis
  useEffect(() => {
    stopSpeech();
    setVoiceNote(null);
    setAskError(null);
  }, [activeSection, analysisId, stopSpeech]);

  useEffect(() => {
    return () => {
      stopSpeech();
    };
  }, [stopSpeech]);

  const loadBothModes = useCallback(
    async (signal?: AbortSignal, forceSwitchToResults = false) => {
      setLoadingGuide(true);
      setGuideError(null);
      try {
        const [guideData, resultData] = await Promise.all([
          pariGuideApi.getAgentGuide(activeSection, {
            siteId,
            analysisId,
            signal,
          }),
          pariGuideApi.explainResults(activeSection, {
            siteId,
            analysisId,
            signal,
          }),
        ]);
        if (signal?.aborted) return;
        setGuide(guideData);
        setLiveResults(resultData);

        const resolvedKey = `${activeSection}:${resultData.analysis_id ?? 'none'}:${resultData.has_results}`;
        if (forceSwitchToResults) {
          setPanelMode('results');
          lastAutoAnalysisRef.current = resolvedKey;
        } else if (lastAutoAnalysisRef.current !== resolvedKey) {
          // Automatically show Live Analysis Results when real results exist for the opened agent/analysis
          setPanelMode(resultData.has_results ? 'results' : 'guide');
          lastAutoAnalysisRef.current = resolvedKey;
        }
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        const msg = err instanceof Error ? err.message : 'Failed to load PARI mission guide.';
        setGuideError(msg);
      } finally {
        if (!signal?.aborted) {
          setLoadingGuide(false);
        }
      }
    },
    [activeSection, analysisId, siteId]
  );

  // Refresh automatically on agent navigation, site change, analysis completion, or evidence update
  useEffect(() => {
    const controller = new AbortController();
    void loadBothModes(controller.signal, false);
    return () => controller.abort();
  }, [loadBothModes, dataRefreshKey]);

  const speakWithBrowserFallback = useCallback((textToSpeak: string): boolean => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      return false;
    }
    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(textToSpeak);
      utterance.rate = 0.98;
      utterance.onend = () => {
        browserUtteranceRef.current = null;
        setSpeechState('idle');
      };
      utterance.onerror = () => {
        browserUtteranceRef.current = null;
        setSpeechState('idle');
      };
      browserUtteranceRef.current = utterance;
      window.speechSynthesis.speak(utterance);
      setSpeechState('speaking');
      setVoiceNote('Playing via browser voice synthesizer.');
      return true;
    } catch {
      return false;
    }
  }, []);

  const activeNarrationText =
    panelMode === 'results' && liveResults
      ? liveResults.explanation
      : guide?.explanation ?? '';

  const handleSpeakText = useCallback(
    async (customText?: string) => {
      const targetText = (customText ?? activeNarrationText).trim();
      if (!targetText) return;

      if (muted) {
        setVoiceNote('PARI voice is muted. Unmute to listen.');
        return;
      }

      stopSpeech();
      setVoiceNote(null);
      setSpeechState('loading');

      const controller = new AbortController();
      ttsAbortRef.current = controller;

      try {
        const { blob, engine } = await pariGuideApi.speakTextWav(targetText, controller.signal);
        if (controller.signal.aborted) return;

        const objectUrl = URL.createObjectURL(blob);
        audioUrlRef.current = objectUrl;

        const audio = new Audio(objectUrl);
        audioRef.current = audio;

        audio.onended = () => {
          setSpeechState('idle');
          if (audioUrlRef.current === objectUrl) {
            URL.revokeObjectURL(objectUrl);
            audioUrlRef.current = null;
          }
          audioRef.current = null;
        };

        audio.onerror = () => {
          if (audioUrlRef.current === objectUrl) {
            URL.revokeObjectURL(objectUrl);
            audioUrlRef.current = null;
          }
          audioRef.current = null;
          if (!speakWithBrowserFallback(targetText)) {
            setSpeechState('idle');
            setVoiceNote('Voice playback unavailable right now; text explanation remains active.');
          }
        };

        await audio.play();
        if (!controller.signal.aborted) {
          setSpeechState('speaking');
          setVoiceNote(
            engine === 'windows_sapi_offline_fallback'
              ? 'Offline Windows voice active.'
              : engine === 'piper' || engine === 'piper_tts'
                ? 'Local Piper voice active.'
                : null
          );
        }
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        if (!speakWithBrowserFallback(targetText)) {
          setSpeechState('idle');
          setVoiceNote('Voice service unavailable right now. You can continue reading the text guide.');
        }
      } finally {
        if (ttsAbortRef.current === controller) {
          ttsAbortRef.current = null;
        }
      }
    },
    [activeNarrationText, muted, speakWithBrowserFallback, stopSpeech]
  );

  const handlePauseResume = useCallback(() => {
    if (audioRef.current) {
      if (audioRef.current.paused) {
        void audioRef.current.play();
        setSpeechState('speaking');
      } else {
        audioRef.current.pause();
        setSpeechState('paused');
      }
      return;
    }

    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      if (window.speechSynthesis.paused) {
        window.speechSynthesis.resume();
        setSpeechState('speaking');
      } else if (window.speechSynthesis.speaking) {
        window.speechSynthesis.pause();
        setSpeechState('paused');
      }
    }
  }, []);

  const handleToggleMute = useCallback(() => {
    setMuted((prev) => {
      const next = !prev;
      if (next) {
        stopSpeech();
        setVoiceNote('Voice muted.');
      } else {
        setVoiceNote(null);
      }
      return next;
    });
  }, [stopSpeech]);

  const submitQuestion = useCallback(
    async (rawQuestion: string) => {
      const clean = rawQuestion.trim();
      if (!clean || asking) return;
      setAsking(true);
      setAskError(null);

      try {
        const res = await pariGuideApi.askAgentGuide({
          agent_id: activeSection,
          question: clean,
          site_id: siteId,
          analysis_id: analysisId ?? liveResults?.analysis_id ?? guide?.analysis_id ?? null,
          client_status: liveResults?.status ?? guide?.status ?? null,
        });

        setQaHistory((prev) => [
          {
            id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            agentId: res.agent_id,
            question: clean,
            answer: res.answer,
            sourceEngine: res.source_engine,
          },
          ...prev,
        ]);
        setQuestionInput('');
      } catch (err: unknown) {
        setAskError(err instanceof Error ? err.message : 'PARI could not answer right now.');
      } finally {
        setAsking(false);
      }
    },
    [activeSection, analysisId, asking, guide?.analysis_id, guide?.status, liveResults?.analysis_id, liveResults?.status, siteId]
  );

  const handleAskSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void submitQuestion(questionInput);
  };

  const agentTitle = guide?.agent_name ?? liveResults?.agent_name ?? `Agent Guide (${activeSection.toUpperCase()})`;
  const liveStatus = (panelMode === 'results' ? liveResults?.status : guide?.status) ?? (loadingGuide ? 'Loading' : guideError ? 'Offline' : 'Ready');
  const displayAnalysisId = liveResults?.analysis_id ?? guide?.analysis_id ?? analysisId ?? null;
  const currentAgentQa = qaHistory.filter(
    (item) => item.agentId.toLowerCase() === (guide?.agent_id ?? activeSection).toLowerCase()
  );
  const quickChips = panelMode === 'results' ? RESULTS_QUICK_QUESTIONS : GUIDE_QUICK_QUESTIONS;

  return (
    <section
      aria-label="PARI Personal Mission Guide"
      className="rounded-xl border border-cyan-500/35 bg-gradient-to-br from-[#071124]/95 via-[#090f20]/95 to-[#120d26]/95 shadow-[0_0_24px_rgba(34,211,238,0.08)] backdrop-blur-md transition-all"
    >
      {/* Top compact header bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-3">
          <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-cyan-400/50 bg-gradient-to-br from-cyan-500/20 to-purple-500/25 shadow-[0_0_12px_rgba(34,211,238,0.22)]">
            <Bot className="h-5 w-5 text-cyan-300" />
            {speechState === 'speaking' && (
              <span
                title="PARI Speaking"
                className="absolute -bottom-1 -right-1 flex h-3.5 items-end gap-0.5 rounded-full border border-cyan-400/60 bg-[#050b16] px-1 py-0.5"
              >
                <span className="h-1.5 w-0.5 animate-pulse rounded-full bg-cyan-300" />
                <span className="h-2.5 w-0.5 animate-bounce rounded-full bg-purple-300" />
                <span className="h-1.5 w-0.5 animate-pulse rounded-full bg-cyan-300" />
              </span>
            )}
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-300">
                <Sparkles className="h-3 w-3 text-purple-300" />
                PARI Assistant
              </span>
              <span className="text-xs text-slate-500">•</span>
              <h2 className="truncate text-sm font-semibold text-white">{agentTitle}</h2>
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider ${statusBadgeStyle(
                  liveStatus
                )}`}
              >
                {liveStatus}
              </span>
              {displayAnalysisId && (
                <span className="hidden rounded border border-purple-400/30 bg-purple-500/10 px-1.5 py-0.5 font-mono text-[10px] text-purple-200 sm:inline-block">
                  ID: {displayAnalysisId}
                </span>
              )}
            </div>
            {minimized && guide?.short_summary && (
              <p className="truncate text-xs text-slate-300">{guide.short_summary}</p>
            )}
          </div>
        </div>

        {/* Mode Switch + Explain Results + Voice + Ask PARI + Collapse */}
        <div className="flex flex-wrap items-center gap-1.5">
          {/* 2 Modes: Agent Guide vs Live Analysis Results */}
          <div className="flex items-center rounded-lg border border-slate-700/80 bg-[#040915] p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => {
                setMinimized(false);
                setPanelMode('guide');
              }}
              className={`inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                panelMode === 'guide'
                  ? 'bg-cyan-500/25 text-cyan-100'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <BookOpen className="h-3 w-3" />
              <span>Agent Guide</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setMinimized(false);
                setPanelMode('results');
              }}
              className={`inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                panelMode === 'results'
                  ? 'bg-purple-500/30 text-purple-100'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <BarChart3 className="h-3 w-3" />
              <span>Live Analysis Results</span>
            </button>
          </div>

          <button
            type="button"
            disabled={loadingGuide}
            onClick={() => {
              setMinimized(false);
              void loadBothModes(undefined, true);
            }}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-purple-400/45 bg-purple-500/15 px-2.5 py-1.5 text-xs font-medium text-purple-100 transition hover:bg-purple-500/25 disabled:opacity-45"
          >
            <RefreshCw className={`h-3 w-3 ${loadingGuide ? 'animate-spin' : ''}`} />
            <span>Explain Current Results</span>
          </button>

          {speechState === 'idle' ? (
            <button
              type="button"
              onClick={() => void handleSpeakText()}
              disabled={!activeNarrationText || loadingGuide}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-1.5 text-xs font-medium text-cyan-100 transition hover:bg-cyan-500/25 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <Volume2 className="h-3.5 w-3.5 text-cyan-300" />
              <span>Speak Explanation</span>
            </button>
          ) : speechState === 'loading' ? (
            <button
              type="button"
              onClick={stopSpeech}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-1.5 text-xs font-medium text-cyan-100"
            >
              <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-300" />
              <span>Preparing Voice…</span>
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={handlePauseResume}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-cyan-400/45 bg-cyan-500/20 px-2.5 py-1.5 text-xs font-medium text-cyan-100 transition hover:bg-cyan-500/30"
              >
                {speechState === 'paused' ? (
                  <>
                    <Play className="h-3.5 w-3.5 text-cyan-300" />
                    <span>Resume</span>
                  </>
                ) : (
                  <>
                    <Pause className="h-3.5 w-3.5 text-cyan-300" />
                    <span>Pause</span>
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={stopSpeech}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-rose-400/40 bg-rose-500/15 px-2.5 py-1.5 text-xs font-medium text-rose-100 transition hover:bg-rose-500/25"
              >
                <Square className="h-3 w-3 fill-current" />
                <span>Stop Speaking</span>
              </button>
            </>
          )}

          <button
            type="button"
            onClick={handleToggleMute}
            title={muted ? 'Unmute PARI voice' : 'Mute PARI voice'}
            className={`inline-flex cursor-pointer items-center gap-1 rounded-lg border px-2 py-1.5 text-xs font-medium transition ${
              muted
                ? 'border-amber-400/45 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25'
                : 'border-slate-700 bg-slate-900/70 text-slate-300 hover:border-cyan-400/40 hover:text-white'
            }`}
          >
            {muted ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
            <span className="hidden sm:inline">{muted ? 'Muted' : 'Mute'}</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setMinimized(false);
              setShowAskDrawer((prev) => !prev);
            }}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              showAskDrawer
                ? 'border-purple-400/60 bg-purple-500/25 text-purple-100'
                : 'border-purple-400/40 bg-purple-500/15 text-purple-100 hover:bg-purple-500/25'
            }`}
          >
            <MessageSquare className="h-3.5 w-3.5 text-purple-300" />
            <span>Ask PARI</span>
          </button>

          <button
            type="button"
            onClick={() => setMinimized((prev) => !prev)}
            title={minimized ? 'Expand PARI guide' : 'Minimize PARI guide'}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-700/80 bg-slate-900/70 px-2 py-1.5 text-xs text-slate-300 transition hover:border-cyan-400/40 hover:text-white"
          >
            {minimized ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
            <span className="hidden md:inline">{minimized ? 'Expand' : 'Minimize'}</span>
          </button>
        </div>
      </div>

      {/* Collapsible Body */}
      {!minimized && (
        <div className="space-y-3 border-t border-cyan-500/20 px-4 py-3">
          {showGreetingBanner && (
            <div className="flex items-start justify-between gap-3 rounded-lg border border-purple-400/35 bg-purple-500/10 px-3.5 py-2.5 text-xs text-purple-100">
              <div className="flex items-start gap-2.5">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-purple-300" />
                <p className="leading-relaxed">
                  {guide?.welcome_greeting ?? DEFAULT_WELCOME_GREETING}
                </p>
              </div>
              <button
                type="button"
                onClick={dismissGreeting}
                aria-label="Dismiss greeting"
                className="rounded p-0.5 text-purple-200/70 transition hover:bg-purple-500/20 hover:text-white"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {guideError && (
            <div className="flex items-center gap-2 rounded-lg border border-amber-400/35 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-300" />
              <span>
                Could not reach live backend guide ({guideError}). Verify FastAPI is running on port 8000.
              </span>
            </div>
          )}

          {loadingGuide && !guide && !liveResults ? (
            <div className="flex items-center gap-2 py-2 text-xs text-cyan-200">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>PARI is checking current mission evidence for this agent…</span>
            </div>
          ) : panelMode === 'results' && liveResults ? (
            /* MODE 2: LIVE ANALYSIS RESULTS */
            <div className="space-y-3">
              <div className="rounded-lg border border-purple-500/30 bg-[#050a16]/90 px-3.5 py-3">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-purple-300">
                    Live Analysis Result Narration
                  </span>
                  {liveResults.next_step && (
                    <span className="text-[11px] text-emerald-300">
                      Next: {liveResults.next_step}
                    </span>
                  )}
                </div>

                <p className="whitespace-pre-line text-sm leading-relaxed text-slate-100">
                  {liveResults.explanation}
                </p>

                {(liveResults.missing_data.length > 0 || liveResults.warnings.length > 0) && (
                  <div className="mt-2.5 flex flex-wrap gap-2">
                    {liveResults.missing_data.map((item) => (
                      <span
                        key={item}
                        className="inline-flex items-center gap-1 rounded-md border border-amber-400/35 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-200"
                      >
                        <AlertTriangle className="h-3 w-3 shrink-0" />
                        Missing: {item}
                      </span>
                    ))}
                  </div>
                )}

                {voiceNote && <p className="mt-2 text-[11px] text-slate-400">{voiceNote}</p>}
              </div>

              {/* Site-by-site dynamic breakdown (Site Alpha, Site Beta, Site Gamma when present) */}
              {liveResults.site_explanations.length > 0 && (
                <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
                  {liveResults.site_explanations.map((sc) => (
                    <div
                      key={sc.candidate_id}
                      className="flex flex-col justify-between rounded-lg border border-emerald-500/30 bg-[#050b18]/85 p-3 text-xs"
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 font-semibold text-white">
                            <MapPin className="h-3.5 w-3.5 text-emerald-400" />
                            {sc.display_name}
                          </span>
                          <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-200">
                            Nearby: {sc.nearby_hazard_count}
                          </span>
                        </div>
                        <p className="leading-relaxed text-slate-300">{sc.spoken_summary}</p>
                      </div>

                      <div className="mt-2 flex items-center justify-between border-t border-slate-800/80 pt-2 text-[10px] text-slate-400">
                        <span>
                          DEM/Slope: {sc.elevation_available ? 'Measured' : 'Needs A2 DEM'}
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleSpeakText(sc.spoken_summary)}
                          className="inline-flex cursor-pointer items-center gap-1 text-cyan-300 hover:text-cyan-200"
                        >
                          <Volume2 className="h-3 w-3" /> Read site
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : guide ? (
            /* MODE 1: AGENT GUIDE */
            <>
              <div className="rounded-lg border border-slate-800/90 bg-[#050a16]/85 px-3.5 py-3">
                <p className="whitespace-pre-line text-sm leading-relaxed text-slate-100">
                  {guide.initial_explanation}
                </p>

                {guide.live_status_note && (
                  <div className="mt-2.5 flex items-start gap-2 rounded-md border border-cyan-500/25 bg-cyan-500/10 px-3 py-2 text-xs text-cyan-100">
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-300" />
                    <span>{guide.live_status_note}</span>
                  </div>
                )}

                {(guide.missing_data.length > 0 || guide.warnings.length > 0) && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {guide.missing_data.map((item) => (
                      <span
                        key={item}
                        className="inline-flex items-center gap-1 rounded-md border border-amber-400/35 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-200"
                      >
                        <AlertTriangle className="h-3 w-3 shrink-0" />
                        Missing: {item}
                      </span>
                    ))}
                  </div>
                )}

                {voiceNote && <p className="mt-2 text-[11px] text-slate-400">{voiceNote}</p>}
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg border border-slate-800/80 bg-[#050b18]/75 p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                    What this agent does
                  </div>
                  <p className="mt-1 text-xs leading-snug text-slate-300">{guide.what_it_does}</p>
                </div>
                <div className="rounded-lg border border-slate-800/80 bg-[#050b18]/75 p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-purple-300">
                    Input information
                  </div>
                  <p className="mt-1 text-xs leading-snug text-slate-300">{guide.input_info}</p>
                </div>
                <div className="rounded-lg border border-slate-800/80 bg-[#050b18]/75 p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                    Expected output
                  </div>
                  <p className="mt-1 text-xs leading-snug text-slate-300">{guide.expected_output}</p>
                </div>
                <div className="rounded-lg border border-slate-800/80 bg-[#050b18]/75 p-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                    Next step
                  </div>
                  <p className="mt-1 text-xs leading-snug text-slate-300">{guide.next_step}</p>
                </div>
              </div>
            </>
          ) : null}

          {/* Ask PARI Interactive Drawer */}
          {showAskDrawer && (
            <div className="space-y-2.5 rounded-lg border border-purple-500/35 bg-[#050914]/90 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-purple-200">
                  Ask PARI about {agentTitle}
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {quickChips.map((q) => (
                    <button
                      key={q}
                      type="button"
                      disabled={asking}
                      onClick={() => void submitQuestion(q)}
                      className="cursor-pointer rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-[11px] text-cyan-200 transition hover:border-cyan-400/60 hover:bg-cyan-500/20 disabled:opacity-50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>

              <form onSubmit={handleAskSubmit} className="flex gap-2">
                <input
                  type="text"
                  value={questionInput}
                  onChange={(e) => setQuestionInput(e.target.value)}
                  placeholder="Ask about counts, YOLO, Gemini, Site Alpha/Beta/Gamma, or next steps..."
                  className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-[#081020] px-3 py-1.5 text-xs text-white placeholder-slate-400 focus:border-cyan-400 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={asking || !questionInput.trim()}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-purple-400/50 bg-purple-600/30 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-purple-600/45 disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {asking ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Send className="h-3.5 w-3.5" />
                  )}
                  <span>Ask</span>
                </button>
              </form>

              {askError && <p className="text-xs text-rose-300">{askError}</p>}

              {currentAgentQa.length > 0 && (
                <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                  {currentAgentQa.map((item) => (
                    <div
                      key={item.id}
                      className="rounded-lg border border-slate-800 bg-[#070f20] p-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px] text-cyan-300">
                        <span className="font-medium">You: {item.question}</span>
                        <span className="rounded border border-purple-400/30 bg-purple-500/10 px-1.5 py-0.5 text-[10px] text-purple-200">
                          {ENGINE_LABELS[item.sourceEngine] ?? item.sourceEngine}
                        </span>
                      </div>
                      <p className="mt-1.5 leading-relaxed text-slate-200">{item.answer}</p>
                      <div className="mt-1.5 flex justify-end">
                        <button
                          type="button"
                          onClick={() => void handleSpeakText(item.answer)}
                          className="inline-flex cursor-pointer items-center gap-1 text-[11px] text-cyan-300 hover:text-cyan-200"
                        >
                          <Volume2 className="h-3 w-3" />
                          Read answer
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
};
