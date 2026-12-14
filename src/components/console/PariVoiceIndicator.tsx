import { Mic, MicOff, Volume2 } from 'lucide-react';
import { usePariContext } from '../../context/PariContext';
import type { PariHealthCode, PariVoiceState } from '../../hooks/usePariAssistant';

function getOrbAppearance(state: PariVoiceState, healthCode: PariHealthCode) {
  const isHardError =
    healthCode === 'MICROPHONE_PERMISSION_DENIED' ||
    healthCode === 'MICROPHONE_UNAVAILABLE' ||
    healthCode === 'WAKE_SERVICE_ERROR' ||
    healthCode === 'STT_UNAVAILABLE' ||
    healthCode === 'QWEN_UNAVAILABLE' ||
    healthCode === 'TTS_UNAVAILABLE';

  if (isHardError && state === 'standby') {
    return {
      ringClass: 'border-rose-400/55 bg-[#070f1f] shadow-[0_0_24px_rgba(244,63,94,0.22)]',
      iconClass: 'text-rose-300',
      haloClass: 'border-rose-400/25',
      textClass: 'text-rose-300',
    };
  }

  switch (state) {
    case 'wake_detected':
      return {
        ringClass: 'border-cyan-300 bg-[#071529] shadow-[0_0_34px_rgba(34,211,238,0.55)]',
        iconClass: 'text-cyan-200',
        haloClass: 'border-cyan-300/70 animate-pulse-ring',
        textClass: 'text-cyan-200',
      };
    case 'listening':
      return {
        ringClass: 'border-cyan-400 bg-[#08172b] shadow-[0_0_30px_rgba(34,211,238,0.42)]',
        iconClass: 'text-cyan-300',
        haloClass: 'border-cyan-400/60 animate-pulse',
        textClass: 'text-cyan-300',
      };
    case 'processing':
      return {
        ringClass: 'border-violet-400/80 bg-[#0a1026] shadow-[0_0_28px_rgba(139,92,246,0.38)]',
        iconClass: 'text-violet-300',
        haloClass: 'border-violet-400/60',
        textClass: 'text-violet-300',
      };
    case 'executing':
      return {
        ringClass: 'border-blue-400 bg-[#07162d] shadow-[0_0_32px_rgba(59,130,246,0.5)]',
        iconClass: 'text-blue-300',
        haloClass: 'border-blue-400/70 animate-pulse-ring',
        textClass: 'text-blue-300',
      };
    case 'speaking':
      return {
        ringClass: 'border-cyan-300/90 bg-[#07162a] shadow-[0_0_30px_rgba(34,211,238,0.45)]',
        iconClass: 'text-cyan-200',
        haloClass: 'border-cyan-400/60 animate-pulse-ring',
        textClass: 'text-cyan-200',
      };
    case 'standby':
    default:
      return {
        ringClass:
          healthCode === 'WAKE_MODEL_MISSING'
            ? 'border-cyan-500/45 bg-[#070f1f] shadow-[0_0_22px_rgba(34,211,238,0.16)]'
            : 'border-cyan-400/60 bg-[#070f1f] shadow-[0_0_24px_rgba(34,211,238,0.24)]',
        iconClass: healthCode === 'MUTED' ? 'text-amber-300' : 'text-cyan-300',
        haloClass: 'border-cyan-400/25 animate-pulse',
        textClass: 'text-slate-300',
      };
  }
}

function getHealthBadgeTone(healthCode: PariHealthCode) {
  switch (healthCode) {
    case 'READY':
      return 'text-cyan-300/90';
    case 'WAKE_MODEL_MISSING':
    case 'MUTED':
      return 'text-amber-300/90';
    default:
      return 'text-rose-300/90';
  }
}

/**
 * Compact circular PARI live voice activity indicator for Mission Control.
 * Subscribes strictly to the persistent application-level PariContext without
 * rendering a chat window or disturbing the minimal dark aerospace canvas.
 */
export function PariVoiceIndicator() {
  const { pari } = usePariContext();
  const { voiceState, voiceStatusLabel, healthCode, healthDetail } = pari;
  const style = getOrbAppearance(voiceState, healthCode);
  const isMutedOrBlocked =
    healthCode === 'MUTED' ||
    healthCode === 'MICROPHONE_PERMISSION_DENIED' ||
    healthCode === 'MICROPHONE_UNAVAILABLE';

  return (
    <div
      aria-live="polite"
      aria-label={`PARI voice status: ${voiceStatusLabel}`}
      title={healthDetail}
      className="flex select-none flex-col items-center gap-3.5 text-center"
    >
      {/* Circular Microphone Orb */}
      <div className="relative flex h-24 w-24 items-center justify-center">
        {/* Outer subtle halo */}
        <span
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 rounded-full border transition-all duration-300 ${style.haloClass}`}
        />

        {/* Processing orbital arc */}
        {voiceState === 'processing' && (
          <svg
            viewBox="0 0 96 96"
            className="pointer-events-none absolute inset-0 h-24 w-24 animate-spin"
            aria-hidden="true"
          >
            <circle
              cx="48"
              cy="48"
              r="45"
              fill="none"
              stroke="url(#pariProcessArc)"
              strokeWidth="2"
              strokeLinecap="round"
              strokeDasharray="88 195"
            />
            <defs>
              <linearGradient id="pariProcessArc" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#22d3ee" />
                <stop offset="100%" stopColor="#8b5cf6" />
              </linearGradient>
            </defs>
          </svg>
        )}

        {/* Inner dark navy circular emblem */}
        <div
          className={`relative flex h-[72px] w-[72px] items-center justify-center rounded-full border transition-all duration-300 ${style.ringClass}`}
        >
          {voiceState === 'listening' ? (
            <div className="flex h-7 items-center gap-1" aria-hidden="true">
              {[0, 120, 240, 120, 0].map((delay, idx) => (
                <span
                  key={idx}
                  className="animate-pari-wave w-1 rounded-full bg-cyan-300"
                  style={{
                    height: idx === 2 ? '26px' : idx === 1 || idx === 3 ? '20px' : '12px',
                    animationDelay: `${delay}ms`,
                  }}
                />
              ))}
            </div>
          ) : voiceState === 'speaking' ? (
            <div className="flex items-center gap-1.5" aria-hidden="true">
              <Volume2 className={`h-6 w-6 ${style.iconClass}`} />
            </div>
          ) : isMutedOrBlocked ? (
            <MicOff className={`h-6 w-6 transition-colors duration-300 ${style.iconClass}`} />
          ) : (
            <Mic className={`h-6 w-6 transition-colors duration-300 ${style.iconClass}`} />
          )}
        </div>
      </div>

      {/* Small PARI label & compact single-line status */}
      <div className="flex flex-col items-center gap-1">
        <span className="font-mono-tech text-[11px] font-semibold tracking-[0.28em] text-cyan-300">
          PARI
        </span>
        <span className={`text-xs font-medium tracking-wide transition-colors ${style.textClass}`}>
          {voiceStatusLabel}
        </span>
        <span className={`font-mono-tech text-[10px] tracking-[0.16em] ${getHealthBadgeTone(healthCode)}`}>
          {healthCode}
        </span>
      </div>
    </div>
  );
}
