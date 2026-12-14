import { useState, type FormEvent } from 'react';
import {
  CheckCircle2,
  Mic,
  MicOff,
  Radio,
  RotateCcw,
  Send,
  Square,
  Volume2,
  VolumeX,
  XCircle,
} from 'lucide-react';
import type { LiveSystemState } from '../../hooks/useSystemHealth';
import type { usePariAssistant } from '../../hooks/usePariAssistant';

interface PersistentPariBarProps {
  currentPageTitle: string;
  systemHealth: LiveSystemState;
  pari: ReturnType<typeof usePariAssistant>;
}

export function PersistentPariBar({
  currentPageTitle,
  systemHealth,
  pari,
}: PersistentPariBarProps) {
  const [quickInput, setQuickInput] = useState('');

  const handleQuickSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!quickInput.trim()) return;
    void pari.executeCommandText(quickInput);
    setQuickInput('');
  };

  const h = systemHealth.health;
  const pariReady = Boolean(h?.pari_fully_operational);
  const aiReady = h?.ai_runtime.required_model_state === 'READY';
  const wakewordReady = systemHealth.wakewordOperational;

  const statusBadge = pari.voicePaused
    ? systemHealth.backendReachable && aiReady
      ? { label: 'TEXT EXPLAINABILITY (VOICE PAUSED)', cls: 'border-cyan-400/50 bg-cyan-500/10 text-cyan-300' }
      : { label: `TEXT MODE (${systemHealth.apiState})`, cls: 'border-amber-400/50 bg-amber-500/10 text-amber-300' }
    : pariReady
      ? { label: 'PARI FULLY OPERATIONAL', cls: 'border-cyan-400/50 bg-cyan-500/10 text-cyan-300' }
      : systemHealth.backendReachable && aiReady
        ? {
            label: 'OFFLINE LOCAL (FALLBACK SPEECH)',
            cls: 'border-amber-400/50 bg-amber-500/10 text-amber-300',
          }
        : {
            label: `PARI DEGRADED (${systemHealth.apiState})`,
            cls: 'border-rose-400/50 bg-rose-500/10 text-rose-300',
          };

  return (
    <aside
      aria-label="Persistent PARI Mission Assistant"
      className="sticky bottom-0 z-30 border-t border-violet-500/40 bg-[#040916]/95 px-4 py-3 shadow-[0_-10px_30px_rgba(0,0,0,0.6)] backdrop-blur-md sm:px-6"
    >
      <div className="mx-auto max-w-[1440px] space-y-2.5">
        {/* Pending Human Confirmation Gate */}
        {pari.pendingConfirmation && (
          <div className="flex flex-wrap items-center justify-between gap-2 border border-amber-400/50 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            <span className="font-mono-tech text-[11px]">
              CONFIRMATION REQUIRED: {pari.pendingConfirmation.prompt}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void pari.confirmPendingAction()}
                className="inline-flex cursor-pointer items-center gap-1 border border-cyan-400/60 bg-cyan-500/20 px-2.5 py-1 font-mono-tech text-[10px] font-semibold text-cyan-100 hover:bg-cyan-500/30"
              >
                <CheckCircle2 className="h-3 w-3" />
                CONFIRM
              </button>
              <button
                type="button"
                onClick={pari.cancelPendingAction}
                className="inline-flex cursor-pointer items-center gap-1 border border-slate-600 bg-slate-900 px-2.5 py-1 font-mono-tech text-[10px] text-slate-300 hover:border-rose-400"
              >
                <XCircle className="h-3 w-3" />
                CANCEL
              </button>
            </div>
          </div>
        )}

        {/* Top row: Identity, States, Controls */}
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-display text-xs font-bold tracking-[0.18em] text-violet-300">
              PARI
            </span>
            <span className={`font-mono-tech border px-2 py-0.5 text-[10px] ${statusBadge.cls}`}>
              {statusBadge.label}
            </span>
            <span className="font-mono-tech border border-slate-700 bg-[#060d1b] px-2 py-0.5 text-[10px] text-slate-300">
              PAGE: {currentPageTitle.toUpperCase()}
            </span>
            <span className="font-mono-tech border border-slate-800 bg-[#060d1b] px-2 py-0.5 text-[10px] text-cyan-300">
              {pari.listeningState === 'push_to_talk'
                ? 'LISTENING (PTT)'
                : pari.listeningState === 'wakeword_listening' && wakewordReady
                  ? 'WAKE-WORD ACTIVE ("HEY PARI")'
                  : pari.processing
                    ? 'PROCESSING (QWEN3)'
                    : pari.speaking
                      ? 'SPEAKING'
                      : 'IDLE'}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {pari.voicePaused ? (
              <span
                title="Voice wake-word, STT, and TTS are preserved in the codebase and temporarily paused."
                className="inline-flex items-center gap-1.5 border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-[10px] text-slate-400"
              >
                <MicOff className="h-3.5 w-3.5 text-amber-300" />
                VOICE PAUSED (TEXT MODE)
              </span>
            ) : (
              <>
                {/* Push-to-Talk Button */}
                {pari.listeningState === 'push_to_talk' ? (
                  <button
                    type="button"
                    onClick={() => void pari.stopPushToTalkAndRun()}
                    className="inline-flex cursor-pointer items-center gap-1.5 border border-rose-400 bg-rose-500/20 px-3 py-1.5 font-mono-tech text-[11px] font-semibold text-rose-200 animate-pulse"
                  >
                    <Square className="h-3 w-3 fill-current" />
                    STOP &amp; SEND VOICE
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => void pari.startPushToTalk()}
                    disabled={pari.processing}
                    className="inline-flex cursor-pointer items-center gap-1.5 border border-violet-400/60 bg-violet-500/20 px-3 py-1.5 font-mono-tech text-[11px] font-semibold text-violet-100 hover:bg-violet-500/30 disabled:opacity-50"
                  >
                    <Mic className="h-3.5 w-3.5" />
                    PUSH TO TALK
                  </button>
                )}

                {/* Hey PARI Wake-word Listener Toggle (Disabled/Honest when hey_pari.onnx is missing) */}
                <button
                  type="button"
                  onClick={() => void pari.toggleWakewordMode()}
                  title={
                    wakewordReady
                      ? 'Toggle local offline Hey PARI wake-word listener'
                      : 'Custom hey_pari.onnx wake-word model missing (MODEL_MISSING). Use Push-to-Talk.'
                  }
                  className={`inline-flex cursor-pointer items-center gap-1.5 border px-2.5 py-1.5 font-mono-tech text-[10px] transition ${
                    pari.listeningState === 'wakeword_listening' && wakewordReady
                      ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                      : 'border-slate-700 bg-[#060d1b] text-slate-400 hover:border-amber-400/50'
                  }`}
                >
                  {pari.listeningState === 'wakeword_listening' && wakewordReady ? (
                    <Radio className="h-3.5 w-3.5 text-cyan-300 animate-pulse" />
                  ) : (
                    <MicOff className="h-3.5 w-3.5 text-amber-300" />
                  )}
                  {wakewordReady ? 'HEY PARI' : 'WAKE: MODEL_MISSING'}
                </button>

                {/* Stop Speaking */}
                <button
                  type="button"
                  onClick={pari.stopSpeaking}
                  disabled={!pari.speaking}
                  className="inline-flex cursor-pointer items-center gap-1 border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-[10px] text-slate-200 hover:border-amber-400 disabled:opacity-40"
                >
                  <Square className="h-3 w-3" />
                  STOP
                </button>

                {/* Mute */}
                <button
                  type="button"
                  onClick={pari.toggleMute}
                  className={`inline-flex cursor-pointer items-center gap-1 border px-2.5 py-1.5 font-mono-tech text-[10px] ${
                    pari.muted
                      ? 'border-amber-400/60 bg-amber-500/15 text-amber-200'
                      : 'border-slate-700 bg-[#060d1b] text-slate-300 hover:border-cyan-400/50'
                  }`}
                >
                  {pari.muted ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
                  {pari.muted ? 'MUTED' : 'AUDIO'}
                </button>
              </>
            )}

            {/* Repeat Last Response */}
            <button
              type="button"
              onClick={() => void pari.repeatLastResponse()}
              className="inline-flex cursor-pointer items-center gap-1 border border-slate-700 bg-[#060d1b] px-2.5 py-1.5 font-mono-tech text-[10px] text-cyan-300 hover:border-cyan-400/50"
            >
              <RotateCcw className="h-3 w-3" />
              REPEAT
            </button>
          </div>
        </div>

        {/* Bottom row: Recognized Command, Response Text & Compact Text Input */}
        <div className="grid grid-cols-1 items-center gap-2.5 lg:grid-cols-12">
          <div className="min-w-0 border border-slate-800 bg-[#03060d] px-3 py-1.5 text-xs lg:col-span-8">
            <div className="flex flex-wrap items-center gap-2 font-mono-tech text-[10px] text-slate-400">
              <span>
                CMD:{' '}
                <strong className="text-cyan-300">
                  {pari.recognizedCommand || 'None yet'}
                </strong>
              </span>
              <span className="text-slate-600">|</span>
              <span className="truncate text-slate-300">{pari.responseText}</span>
            </div>
          </div>

          <form onSubmit={handleQuickSubmit} className="flex gap-1.5 lg:col-span-4">
            <input
              type="text"
              value={quickInput}
              onChange={(e) => setQuickInput(e.target.value)}
              placeholder="Ask PARI across any page..."
              className="min-w-0 flex-1 border border-slate-700 bg-[#03060d] px-2.5 py-1.5 text-xs text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={pari.processing}
              className="inline-flex shrink-0 cursor-pointer items-center gap-1 border border-cyan-400/50 bg-cyan-500/15 px-3 py-1.5 font-mono-tech text-[10px] font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
            >
              <Send className="h-3 w-3" />
              ASK
            </button>
          </form>
        </div>
      </div>
    </aside>
  );
}
