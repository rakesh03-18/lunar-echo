import { useEffect, useState } from 'react';
import {
  ArrowLeft,
  Globe,
  Menu,
  Mic,
  Server,
  ServerOff,
  ShieldCheck,
  User,
  WifiOff,
} from 'lucide-react';
import type { LiveSystemState } from '../../hooks/useSystemHealth';

interface ConsoleHeaderProps {
  missionId: string;
  activePageTitle: string;
  systemHealth: LiveSystemState;
  onOpenMobileSidebar: () => void;
  onOpenPariAccess?: () => void;
  showPariButton?: boolean;
  onBackToLanding: () => void;
}

export function ConsoleHeader({
  missionId,
  activePageTitle,
  systemHealth,
  onOpenMobileSidebar,
  onOpenPariAccess,
  showPariButton = false,
  onBackToLanding,
}: ConsoleHeaderProps) {
  const [localTime, setLocalTime] = useState<string>(() =>
    new Date().toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    })
  );

  useEffect(() => {
    const timer = window.setInterval(() => {
      setLocalTime(
        new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: false,
        })
      );
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);

  const { browserOnline, apiState } = systemHealth;
  const backendReachable = apiState === 'CONNECTED';

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-[#040814]/95 backdrop-blur-md">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        {/* Left: Mobile drawer button + Console title & Mission ID */}
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileSidebar}
            aria-label="Open Mission Console sidebar"
            className="inline-flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center border border-slate-700 bg-[#080f1e] text-slate-200 hover:border-cyan-400/60 lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-display text-sm font-bold tracking-[0.14em] text-white sm:text-base">
                MISSION CONSOLE
              </h1>
              <span className="font-mono-tech border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 text-[10px] tracking-wider text-cyan-300">
                MISSION ID: {missionId}
              </span>
              <span className="font-mono-tech hidden border border-amber-400/40 bg-amber-500/10 px-2 py-0.5 text-[10px] tracking-wider text-amber-300 sm:inline-flex">
                DEMONSTRATION MODE
              </span>
            </div>
            <p className="font-mono-tech mt-0.5 truncate text-[10px] tracking-[0.14em] text-slate-400">
              ACTIVE VIEW // {activePageTitle.toUpperCase()}
            </p>
          </div>
        </div>

        {/* Right: Real Internet vs Local Service Indicators, Clock, PARI, Operator, Back */}
        <div className="flex flex-wrap items-center gap-2 sm:gap-2.5">
          {/* Browser Internet Indicator */}
          <div
            title="Browser network connectivity (distinct from localhost services)"
            className={`flex items-center gap-1.5 border px-2.5 py-1.5 font-mono-tech text-[10px] tracking-wider ${
              browserOnline
                ? 'border-slate-700 bg-[#070f1f] text-slate-200'
                : 'border-amber-400/50 bg-amber-500/10 text-amber-300'
            }`}
          >
            {browserOnline ? (
              <Globe className="h-3.5 w-3.5 text-cyan-300" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-amber-300" />
            )}
            <span className="hidden sm:inline">INTERNET:</span>
            <span>{browserOnline ? 'ONLINE' : 'OFFLINE'}</span>
          </div>

          {/* Local FastAPI Service Indicator */}
          <div
            title="Local FastAPI backend on 127.0.0.1:8000 (works without internet)"
            className={`flex items-center gap-1.5 border px-2.5 py-1.5 font-mono-tech text-[10px] tracking-wider ${
              backendReachable
                ? 'border-cyan-500/45 bg-cyan-500/10 text-cyan-200'
                : apiState === 'NOT_TESTED'
                  ? 'border-slate-700 bg-[#070f1f] text-slate-300'
                  : 'border-rose-500/40 bg-rose-500/10 text-rose-200'
            }`}
          >
            {backendReachable ? (
              <Server className="h-3.5 w-3.5 text-cyan-300" />
            ) : (
              <ServerOff className="h-3.5 w-3.5 text-rose-300" />
            )}
            <span className="hidden sm:inline">LOCAL API:</span>
            <span>{apiState}</span>
          </div>

          {/* Local System Time */}
          <div className="hidden items-center gap-1.5 border border-slate-800 bg-[#070f1f] px-2.5 py-1.5 font-mono-tech text-[11px] text-slate-200 xl:flex">
            <span className="text-slate-500">LOCAL</span>
            <span className="tabular-nums text-cyan-300">{localTime}</span>
          </div>

          {/* PARI Assistant Access Button (hidden when voice is paused) */}
          {showPariButton && onOpenPariAccess && (
            <button
              type="button"
              onClick={onOpenPariAccess}
              className="inline-flex cursor-pointer items-center gap-1.5 border border-violet-400/50 bg-violet-500/15 px-3 py-1.5 font-mono-tech text-[11px] font-medium tracking-wider text-violet-200 transition hover:bg-violet-500/25 hover:text-white"
            >
              <Mic className="h-3.5 w-3.5 text-violet-300" />
              <span>PARI</span>
            </button>
          )}

          {/* Operator Profile Placeholder */}
          <div className="hidden items-center gap-2 border border-slate-800 bg-[#070f1f] px-2.5 py-1.5 sm:flex">
            <User className="h-3.5 w-3.5 text-slate-400" />
            <div className="font-mono-tech leading-none">
              <span className="block text-[10px] text-slate-200">OPERATOR DEMO</span>
              <span className="mt-0.5 flex items-center gap-1 text-[9px] text-slate-500">
                <ShieldCheck className="h-2.5 w-2.5 text-cyan-400/80" />
                HUMAN REVIEW
              </span>
            </div>
          </div>

          {/* Back to Landing Link on mobile */}
          <button
            type="button"
            onClick={onBackToLanding}
            className="inline-flex cursor-pointer items-center gap-1.5 border border-slate-700 bg-[#080f1e] px-2.5 py-1.5 font-mono-tech text-[10px] tracking-wider text-slate-300 transition hover:border-cyan-400/60 hover:text-cyan-200 lg:hidden"
          >
            <ArrowLeft className="h-3 w-3" />
            <span>HOME</span>
          </button>
        </div>
      </div>
    </header>
  );
}
