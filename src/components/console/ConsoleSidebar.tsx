import {
  ArrowLeft,
  Box,
  ChevronLeft,
  ChevronRight,
  Database,
  Flame,
  Mic,
  Mountain,
  Navigation,
  Radar,
  Scale,
  Settings,
  ShieldAlert,
  X,
} from 'lucide-react';
import { CONSOLE_NAV_ITEMS, type ConsoleSectionId } from '../../data/consoleData';

interface ConsoleSidebarProps {
  activeSection: ConsoleSectionId;
  onSelectSection: (section: ConsoleSectionId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onBackToLanding: () => void;
}

export function getConsoleNavIcon(id: ConsoleSectionId) {
  switch (id) {
    case 'mission-control':
      return Radar;
    case 'a1':
      return Mountain;
    case 'a2':
      return Box;
    case 'a3':
      return Navigation;
    case 'a4':
      return Flame;
    case 'a5':
      return ShieldAlert;
    case 'a6':
      return Mic;
    case 'a7':
      return Scale;
    case 'evidence-centre':
      return Database;
    case 'settings':
      return Settings;
  }
}

export function ConsoleSidebar({
  activeSection,
  onSelectSection,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onBackToLanding,
}: ConsoleSidebarProps) {
  const handleSelect = (id: ConsoleSectionId) => {
    onSelectSection(id);
    onCloseMobile();
  };

  const renderBrand = (isCompact: boolean) => (
    <div className="flex items-center justify-between border-b border-slate-800/90 px-3.5 py-4">
      <div className="flex min-w-0 items-center gap-3">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center border border-cyan-400/40 bg-cyan-500/10">
          <svg viewBox="0 0 36 36" className="h-5 w-5 text-cyan-400" fill="none" aria-hidden="true">
            <circle cx="18" cy="18" r="7" stroke="currentColor" strokeWidth="1.6" />
            <ellipse
              cx="18"
              cy="18"
              rx="14"
              ry="5.5"
              transform="rotate(-24 18 18)"
              stroke="#8b5cf6"
              strokeWidth="1.25"
              strokeDasharray="3 2.5"
            />
            <circle cx="29" cy="13" r="2" fill="#22d3ee" />
          </svg>
        </span>
        {!isCompact && (
          <div className="min-w-0">
            <p className="font-display truncate text-sm font-bold tracking-[0.2em] text-white">
              LUNAR ECHO
            </p>
            <p className="font-mono-tech truncate text-[9px] tracking-[0.12em] text-cyan-300/85">
              AI-POWERED LUNAR LANDING INTELLIGENCE
            </p>
          </div>
        )}
      </div>

      {/* Desktop collapse button */}
      <button
        type="button"
        onClick={onToggleCollapse}
        aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        className="hidden h-7 w-7 shrink-0 cursor-pointer items-center justify-center border border-slate-800 bg-[#070f1f] text-slate-400 transition hover:border-cyan-400/50 hover:text-cyan-300 lg:inline-flex"
      >
        {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
      </button>

      {/* Mobile close button */}
      <button
        type="button"
        onClick={onCloseMobile}
        aria-label="Close navigation drawer"
        className="inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center border border-slate-800 bg-[#070f1f] text-slate-300 lg:hidden"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );

  const renderNavList = (isCompact: boolean) => (
    <nav aria-label="Mission Console Navigation" className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
      {!isCompact && (
        <div className="font-mono-tech px-2 pb-1.5 text-[10px] tracking-[0.18em] text-slate-500">
          CONSOLE MODULES // {String(CONSOLE_NAV_ITEMS.length).padStart(2, '0')}
        </div>
      )}
      {CONSOLE_NAV_ITEMS.map((item) => {
        const Icon = getConsoleNavIcon(item.id);
        const isActive = activeSection === item.id;

        return (
          <button
            key={item.id}
            type="button"
            onClick={() => handleSelect(item.id)}
            title={item.agentNumber ? `${item.agentNumber} — ${item.label}` : item.label}
            aria-current={isActive ? 'page' : undefined}
            className={`group flex w-full cursor-pointer items-center gap-2.5 rounded-r-lg border-l-2 px-2.5 py-2 text-left transition ${
              isActive
                ? 'border-cyan-400 bg-gradient-to-r from-cyan-500/20 to-cyan-500/5 text-white shadow-[0_0_14px_rgba(34,211,238,0.16)]'
                : 'border-transparent text-slate-400 hover:border-slate-700 hover:bg-slate-900/60 hover:text-slate-100'
            } ${isCompact ? 'justify-center px-0' : ''}`}
          >
            <Icon
              className={`h-4 w-4 shrink-0 ${
                isActive ? 'text-cyan-300' : 'text-slate-500 group-hover:text-cyan-300'
              }`}
            />
            {!isCompact && (
              <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
                <div className="min-w-0">
                  {item.agentNumber ? (
                    <span className="block truncate text-xs font-medium leading-snug">
                      <span
                        className={`font-mono-tech mr-1.5 text-[10px] font-semibold ${
                          isActive ? 'text-cyan-300' : 'text-cyan-400/80'
                        }`}
                      >
                        {item.agentNumber}
                      </span>
                      <span className="text-slate-500">—</span> {item.label}
                    </span>
                  ) : (
                    <span className="block truncate text-xs font-medium leading-snug">
                      {item.label}
                    </span>
                  )}
                </div>
                {isActive && (
                  <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400 shadow-[0_0_6px_#22d3ee]" />
                )}
              </div>
            )}
          </button>
        );
      })}
    </nav>
  );

  const renderFooter = (isCompact: boolean) => (
    <div className="space-y-2 border-t border-slate-800/90 p-2.5">
      {!isCompact && (
        <div className="rounded-lg border border-slate-800 bg-[#060e1f] px-3 py-2 font-mono-tech text-[10px]">
          <div className="flex items-center gap-2 text-emerald-300">
            <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_6px_#34d399]" />
            <span className="font-semibold">System Online</span>
          </div>
          <div className="mt-0.5 pl-4 text-slate-400">
            {activeSection === 'a1' ? 'A1 Analysis Workspace' : 'Mission Console Active'}
          </div>
        </div>
      )}
      <button
        type="button"
        onClick={onBackToLanding}
        title="Return to Public Landing Page"
        className={`flex w-full cursor-pointer items-center gap-2 border border-slate-700/80 bg-[#070f1f] px-3 py-2 font-mono-tech text-[11px] tracking-wider text-cyan-300 transition hover:border-cyan-400/60 hover:bg-cyan-500/10 ${
          isCompact ? 'justify-center px-0' : ''
        }`}
      >
        <ArrowLeft className="h-3.5 w-3.5 shrink-0" />
        {!isCompact && <span className="truncate">PUBLIC SITE (/)</span>}
      </button>
    </div>
  );

  return (
    <>
      {/* Fixed Desktop Collapsible Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 hidden flex-col border-r border-slate-800/90 bg-[#040813] transition-[width] duration-200 lg:flex ${
          collapsed ? 'w-[72px]' : 'w-[280px]'
        }`}
      >
        {renderBrand(collapsed)}
        {renderNavList(collapsed)}
        {renderFooter(collapsed)}
      </aside>

      {/* Mobile Drawer Backdrop + Panel */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/75 backdrop-blur-xs"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-72 max-w-[85vw] flex-col border-r border-slate-800 bg-[#040813] shadow-2xl">
            {renderBrand(false)}
            {renderNavList(false)}
            {renderFooter(false)}
          </aside>
        </div>
      )}
    </>
  );
}
