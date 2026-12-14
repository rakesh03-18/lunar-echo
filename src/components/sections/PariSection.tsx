import { useState, useEffect } from 'react';
import { PARI_COMMANDS } from '../../data/missionData';
import { Mic, Volume2, Cpu, Terminal, Info } from 'lucide-react';
import { usePrefersReducedMotion } from '../../utils/webgl';

const WAVE_BARS = [24, 48, 72, 38, 86, 62, 94, 52, 76, 40, 68, 88, 46, 74, 30, 60, 44, 28, 66, 36];

export function PariSection() {
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [isSpeaking, setIsSpeaking] = useState(true);
  const [pulsePhase, setPulsePhase] = useState(0);
  const reducedMotion = usePrefersReducedMotion();

  const current = PARI_COMMANDS[selectedIndex];

  useEffect(() => {
    if (reducedMotion || !isSpeaking) return;
    const id = window.setInterval(() => {
      setPulsePhase((p) => (p + 1) % 100);
    }, 130);
    return () => window.clearInterval(id);
  }, [reducedMotion, isSpeaking]);

  const handleSelectCommand = (idx: number) => {
    setSelectedIndex(idx);
    setIsSpeaking(true);
  };

  return (
    <section
      id="pari"
      className="relative scroll-mt-20 border-t border-slate-800/80 bg-[#050914] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:items-start">
          {/* Left Narrative & Offline Voice Architecture */}
          <div className="lg:col-span-5">
            <p className="font-mono-tech text-xs tracking-[0.22em] text-cyan-400">
              08 // PERSONAL AI RESEARCH INTERFACE
            </p>
            <h2 className="font-display mt-3 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              MEET PARI.
              <span className="mt-1 block text-cyan-300">
                YOUR MISSION INTELLIGENCE COMPANION.
              </span>
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-slate-300 sm:text-base">
              PARI is the offline voice interface designed to make LUNAR ECHO easier to operate
              through natural conversation—keeping operators focused on terrain and risk without
              depending on cloud connectivity.
            </p>

            {/* Offline Architecture Stack */}
            <div className="mt-8 space-y-3 border-t border-slate-800 pt-6">
              <p className="font-mono-tech text-[11px] tracking-[0.18em] text-slate-400">
                LOCAL OFFLINE VOICE ARCHITECTURE
              </p>
              {[
                { name: 'Whisper.cpp', role: 'Local speech-to-text transcription' },
                { name: 'Ollama + Qwen', role: 'Local natural-language understanding & explanation' },
                { name: 'Piper', role: 'Offline neural text-to-speech synthesis' },
                {
                  name: 'Controlled Command Interface',
                  role: 'Deterministic routing for UI navigation & approved analysis actions',
                },
              ].map((item) => (
                <div
                  key={item.name}
                  className="flex items-start gap-3 border-l-2 border-cyan-500/60 bg-[#070d1a] px-3.5 py-2.5"
                >
                  <Cpu className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                  <div>
                    <div className="font-mono-tech text-xs font-semibold text-white">
                      {item.name}
                    </div>
                    <div className="text-xs text-slate-400">{item.role}</div>
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-6 flex items-start gap-2.5 border border-slate-800 bg-slate-950/70 p-3.5 text-xs text-slate-400">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-violet-400" />
              <span>
                Interactive preview uses scripted mock demonstration data. Live microphone/voice
                engine execution occurs only in the local runtime environment.
              </span>
            </div>
          </div>

          {/* Right Futuristic Assistant Console */}
          <div className="border border-cyan-500/35 bg-[#040812] p-6 sm:p-8 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
              <div className="flex items-center gap-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-full border border-cyan-400/50 bg-cyan-500/15 text-cyan-300">
                  <Mic className="h-4 w-4" />
                </span>
                <div>
                  <div className="font-mono-tech text-xs font-bold tracking-wider text-white">
                    PARI ASSISTANT INTERFACE
                  </div>
                  <div className="font-mono-tech text-[10px] text-cyan-300">
                    {current.contextTag}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <span className="inline-flex items-center gap-1.5 border border-emerald-400/40 bg-emerald-500/10 px-2.5 py-1 font-mono-tech text-[10px] text-emerald-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  LISTENING READY (MOCK DEMO)
                </span>
                <button
                  type="button"
                  onClick={() => setIsSpeaking((s) => !s)}
                  className="inline-flex cursor-pointer items-center gap-1.5 border border-violet-400/40 bg-violet-500/10 px-2.5 py-1 font-mono-tech text-[10px] text-violet-200 hover:bg-violet-500/20"
                >
                  <Volume2 className="h-3.5 w-3.5" />
                  {isSpeaking ? 'SPOKEN RESPONSE ACTIVE' : 'MUTED'}
                </button>
              </div>
            </div>

            {/* Illuminated Audio Waveform */}
            <div className="my-6 flex h-24 items-center justify-center gap-1.5 border border-slate-800/90 bg-[#03060d] px-4">
              {WAVE_BARS.map((baseH, idx) => {
                const mod = isSpeaking && !reducedMotion ? Math.sin(pulsePhase * 0.45 + idx * 0.7) * 20 : 0;
                const height = Math.max(12, Math.min(96, baseH + mod));
                return (
                  <span
                    key={idx}
                    className="w-1.5 rounded-full bg-gradient-to-t from-violet-500 via-cyan-400 to-cyan-200 transition-all duration-150"
                    style={{ height: `${height}%` }}
                  />
                );
              })}
            </div>

            {/* Transcribed Command & AI Response */}
            <div className="space-y-4">
              <div className="border-l-2 border-slate-500 bg-slate-900/60 p-4">
                <span className="font-mono-tech block text-[10px] tracking-wider text-slate-400">
                  USER // TRANSCRIBED COMMAND
                </span>
                <p className="mt-1.5 text-sm font-medium text-white sm:text-base">
                  &ldquo;{current.command}&rdquo;
                </p>
              </div>

              <div className="border-l-2 border-cyan-400 bg-cyan-950/25 p-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono-tech text-[10px] tracking-wider text-cyan-300">
                    PARI // LOCAL EXPLANATION RESPONSE
                  </span>
                  <span className="font-mono-tech text-[10px] text-violet-300">
                    ACTION: {current.actionPreview}
                  </span>
                </div>
                <p className="mt-2 text-sm leading-relaxed text-cyan-50 sm:text-base">
                  &ldquo;{current.response}&rdquo;
                </p>
              </div>
            </div>

            {/* Clickable Example Voice Commands */}
            <div className="mt-6 border-t border-slate-800 pt-5">
              <div className="mb-3 flex items-center gap-2 font-mono-tech text-[10px] tracking-[0.18em] text-slate-400">
                <Terminal className="h-3.5 w-3.5 text-cyan-400" />
                SELECT EXAMPLE VOICE COMMAND TO SIMULATE INTERACTION
              </div>
              <div className="flex flex-wrap gap-2">
                {PARI_COMMANDS.map((item, idx) => (
                  <button
                    key={item.command}
                    type="button"
                    onClick={() => handleSelectCommand(idx)}
                    className={`cursor-pointer border px-3 py-1.5 text-left text-xs transition ${
                      selectedIndex === idx
                        ? 'border-cyan-400 bg-cyan-500/15 text-cyan-100'
                        : 'border-slate-800 bg-slate-950 text-slate-300 hover:border-slate-600'
                    }`}
                  >
                    &ldquo;{item.command}&rdquo;
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
