import { useState, type FormEvent, type RefObject } from 'react';
import { Mic, RotateCcw, Send, Sparkles, Square, Volume2, VolumeX } from 'lucide-react';
import { PARI_EXAMPLE_COMMANDS, type ConsoleSectionId } from '../../data/consoleData';
import type { usePariAssistant } from '../../hooks/usePariAssistant';

interface PariConsolePanelProps {
  pari: ReturnType<typeof usePariAssistant>;
  pariFullyOperational: boolean;
  onNavigateSection: (section: ConsoleSectionId) => void;
  inputRef?: RefObject<HTMLInputElement | null>;
}

export function PariConsolePanel({
  pari,
  pariFullyOperational,
  onNavigateSection,
  inputRef,
}: PariConsolePanelProps) {
  const [input, setInput] = useState('');

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    void pari.executeCommandText(input);
    setInput('');
  };

  return (
    <section id="console-pari" className="border border-violet-500/35 bg-[#060d1b] p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2 font-mono-tech text-[11px] tracking-[0.18em] text-violet-300">
            <Sparkles className="h-3.5 w-3.5" />
            PARI — PERSONAL AI RESEARCH INTERFACE
          </div>
          <p className="mt-1 text-sm text-slate-300">
            {pari.voicePaused
              ? 'Offline text-based explainability operator (Ollama qwen3:4b · Voice paused).'
              : 'Offline mission voice operator (Ollama qwen3:4b + Local Speech).'}
          </p>
        </div>

        <span
          className={`font-mono-tech inline-flex items-center gap-1.5 border px-2.5 py-1 text-[10px] tracking-wider ${
            pari.voicePaused
              ? 'border-cyan-400/45 bg-cyan-500/10 text-cyan-300'
              : pariFullyOperational
                ? 'border-cyan-400/50 bg-cyan-500/10 text-cyan-300'
                : 'border-amber-400/45 bg-amber-500/10 text-amber-300'
          }`}
        >
          {pari.voicePaused ? (
            <VolumeX className="h-3 w-3" />
          ) : pariFullyOperational ? (
            <Volume2 className="h-3 w-3" />
          ) : (
            <VolumeX className="h-3 w-3" />
          )}
          {pari.voicePaused
            ? 'TEXT MODE (VOICE PAUSED)'
            : pariFullyOperational
              ? 'ALL LOCAL ENGINES READY'
              : 'OFFLINE FALLBACK SPEECH ACTIVE'}
        </span>
      </div>

      {/* Transcript / Interaction Window */}
      <div className="mt-4 max-h-60 space-y-2.5 overflow-y-auto border border-slate-800/90 bg-[#030711] p-3.5">
        {pari.messages.map((msg) => (
          <div
            key={msg.id}
            className={`border-l-2 px-3 py-2 text-xs leading-relaxed ${
              msg.role === 'user'
                ? 'border-cyan-400 bg-cyan-500/5 text-slate-100'
                : 'border-violet-400 bg-violet-500/8 text-slate-200'
            }`}
          >
            <div className="font-mono-tech mb-1 flex flex-wrap items-center justify-between gap-2 text-[10px] tracking-wider text-slate-400">
              <span>{msg.role === 'user' ? 'OPERATOR // INPUT' : 'PARI // RESPONSE'}</span>
              {msg.metaTag && <span className="text-cyan-300/80">{msg.metaTag}</span>}
            </div>
            <p>{msg.text}</p>
            {msg.suggestedSection && msg.suggestedLabel && (
              <button
                type="button"
                onClick={() => onNavigateSection(msg.suggestedSection!)}
                className="mt-2 inline-flex cursor-pointer items-center border border-violet-400/45 bg-violet-500/15 px-2.5 py-1 font-mono-tech text-[10px] tracking-wider text-violet-200 transition hover:bg-violet-500/25 hover:text-white"
              >
                {msg.suggestedLabel}
              </button>
            )}
          </div>
        ))}
      </div>

      {/* Active runtime summary line */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border border-slate-800/80 bg-[#040914] px-3 py-1.5 font-mono-tech text-[10px] text-slate-400">
        <span>
          AI: <strong className="text-cyan-300">{pari.lastEngines.ai}</strong> · STT:{' '}
          <strong className="text-cyan-300">{pari.lastEngines.stt}</strong> · TTS:{' '}
          <strong className="text-cyan-300">{pari.lastEngines.tts}</strong>
        </span>
        <span>MIC: {pari.micPermission.toUpperCase()}</span>
      </div>

      {/* Command Input + Microphone / Speak Controls */}
      <form onSubmit={handleSubmit} className="mt-3.5 flex flex-col gap-2 sm:flex-row">
        {!pari.voicePaused && (
          pari.listeningState === 'push_to_talk' ? (
            <button
              type="button"
              onClick={() => void pari.stopPushToTalkAndRun()}
              className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 border border-rose-400 bg-rose-500/20 px-3.5 py-2.5 font-mono-tech text-xs text-rose-200 animate-pulse"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              <span>SEND VOICE</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void pari.startPushToTalk()}
              disabled={pari.processing}
              title="Push-to-talk local voice command"
              className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 border border-violet-400/45 bg-violet-500/10 px-3.5 py-2.5 font-mono-tech text-xs text-violet-200 transition hover:bg-violet-500/20 disabled:opacity-50"
            >
              <Mic className="h-4 w-4 text-violet-300" />
              <span>TALK</span>
            </button>
          )
        )}

        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask PARI or command LUNAR ECHO (Qwen3 4B local)..."
          className="min-w-0 flex-1 border border-slate-700 bg-[#040914] px-3.5 py-2.5 text-xs text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
        />

        <button
          type="submit"
          disabled={pari.processing}
          className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 border border-cyan-400/60 bg-cyan-500/15 px-4 py-2.5 font-mono-tech text-xs font-semibold tracking-wider text-cyan-200 transition hover:bg-cyan-500/25 hover:text-white disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
          SEND
        </button>
      </form>

      {/* Example Command Chips + Quick Repeat */}
      <div className="mt-3.5 flex flex-wrap items-center gap-2">
        <span className="font-mono-tech text-[10px] tracking-wider text-slate-500">
          EXAMPLE COMMANDS:
        </span>
        {PARI_EXAMPLE_COMMANDS.map((cmd) => (
          <button
            key={cmd}
            type="button"
            disabled={pari.processing}
            onClick={() => void pari.executeCommandText(cmd)}
            className="cursor-pointer border border-slate-800 bg-[#040914] px-2.5 py-1 font-mono-tech text-[11px] text-slate-300 transition hover:border-cyan-400/50 hover:text-cyan-200 disabled:opacity-50"
          >
            {cmd}
          </button>
        ))}
        <button
          type="button"
          onClick={() => void pari.repeatLastResponse()}
          className="inline-flex cursor-pointer items-center gap-1 border border-slate-700 bg-[#040914] px-2.5 py-1 font-mono-tech text-[11px] text-violet-300 hover:border-violet-400"
        >
          <RotateCcw className="h-3 w-3" />
          Repeat Last
        </button>
      </div>
    </section>
  );
}
