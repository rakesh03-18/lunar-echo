import { useEffect, useState } from 'react';
import { Menu, X, Compass, Layers } from 'lucide-react';

interface NavbarProps {
  onOpenMissionConsole?: () => void;
}

const NAV_LINKS = [
  { label: 'Home', href: '#home', id: 'home' },
  { label: 'The Challenge', href: '#challenge', id: 'challenge' },
  { label: 'Our Intelligence', href: '#intelligence', id: 'intelligence' },
  { label: 'How It Works', href: '#how-it-works', id: 'how-it-works' },
  { label: 'PARI', href: '#pari', id: 'pari' },
  { label: 'Technology', href: '#technology', id: 'technology' },
  { label: 'About', href: '#about', id: 'about' },
];

const SECTION_TO_NAV: Record<string, string> = {
  home: 'home',
  challenge: 'challenge',
  platform: 'intelligence',
  intelligence: 'intelligence',
  'how-it-works': 'how-it-works',
  'digital-twin': 'how-it-works',
  simulations: 'how-it-works',
  'stress-testing': 'how-it-works',
  pari: 'pari',
  architecture: 'technology',
  evidence: 'technology',
  technology: 'technology',
  about: 'about',
};

export function Navbar({ onOpenMissionConsole }: NavbarProps) {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeNavId, setActiveNavId] = useState('home');

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 36);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return;
    const sectionIds = Object.keys(SECTION_TO_NAV);
    const elements = sectionIds
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => el !== null);

    if (elements.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible.length > 0) {
          const mapped = SECTION_TO_NAV[visible[0].target.id];
          if (mapped) setActiveNavId(mapped);
        }
      },
      {
        rootMargin: '-25% 0px -55% 0px',
        threshold: [0.05, 0.2, 0.5],
      }
    );

    elements.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  const scrollToSection = (href: string) => {
    setMobileOpen(false);
    const id = href.replace('#', '');
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      const mapped = SECTION_TO_NAV[id];
      if (mapped) setActiveNavId(mapped);
    }
  };

  return (
    <header
      className={`fixed top-0 right-0 left-0 z-50 transition-all duration-300 ${
        scrolled
          ? 'border-b border-cyan-500/15 bg-[#03060d]/90 shadow-[0_8px_32px_rgba(0,0,0,0.65)] backdrop-blur-md'
          : 'border-b border-transparent bg-gradient-to-b from-[#03060d]/85 to-transparent backdrop-blur-[2px]'
      }`}
    >
      <nav className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
        {/* Brand Logo with minimal lunar orbit symbol */}
        <a
          href="#home"
          onClick={(e) => {
            e.preventDefault();
            scrollToSection('#home');
          }}
          className="group flex items-center gap-3 focus:outline-none"
        >
          <span className="relative flex h-9 w-9 items-center justify-center">
            <svg
              viewBox="0 0 36 36"
              className="h-9 w-9 text-cyan-400 transition-transform duration-500 group-hover:rotate-12"
              fill="none"
              aria-hidden="true"
            >
              <circle cx="18" cy="18" r="7" stroke="currentColor" strokeWidth="1.5" opacity="0.9" />
              <path
                d="M15.5 12.2A6.2 6.2 0 0 0 23.8 20.5"
                stroke="#38bdf8"
                strokeWidth="1.2"
                strokeLinecap="round"
              />
              <ellipse
                cx="18"
                cy="18"
                rx="15"
                ry="6"
                transform="rotate(-24 18 18)"
                stroke="#8b5cf6"
                strokeWidth="1.15"
                strokeDasharray="3 2.5"
              />
              <circle cx="29.5" cy="12.5" r="2" fill="#22d3ee" />
            </svg>
          </span>
          <div className="flex flex-col">
            <span className="font-display text-sm font-semibold tracking-[0.22em] text-white">
              LUNAR ECHO
            </span>
            <span className="font-mono-tech text-[9px] tracking-[0.18em] text-cyan-400/80">
              LANDING INTELLIGENCE
            </span>
          </div>
        </a>

        {/* Desktop Nav Links */}
        <div className="hidden items-center gap-6 lg:flex">
          {NAV_LINKS.map((link) => {
            const isActive = activeNavId === link.id;
            return (
              <a
                key={link.href}
                href={link.href}
                onClick={(e) => {
                  e.preventDefault();
                  scrollToSection(link.href);
                }}
                className={`relative py-1 text-xs font-medium tracking-wider transition-colors ${
                  isActive ? 'text-cyan-300' : 'text-slate-300/90 hover:text-cyan-300'
                }`}
              >
                {link.label}
                {isActive && (
                  <span className="absolute right-0 -bottom-0.5 left-0 h-0.5 rounded-full bg-cyan-400" />
                )}
              </a>
            );
          })}
        </div>

        {/* Right Action Buttons */}
        <div className="hidden items-center gap-2.5 lg:flex">
          <button
            type="button"
            onClick={() => scrollToSection('#architecture')}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-700/80 bg-slate-900/60 px-3.5 py-2 text-xs font-medium tracking-wide text-slate-200 transition hover:border-cyan-400/50 hover:text-cyan-200"
          >
            <Layers className="h-3.5 w-3.5 text-violet-400" />
            View Architecture
          </button>
          <button
            type="button"
            onClick={() => {
              if (onOpenMissionConsole) {
                onOpenMissionConsole();
              } else {
                scrollToSection('#digital-twin');
              }
            }}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-cyan-400/50 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold tracking-wide text-cyan-200 shadow-[0_0_20px_rgba(34,211,238,0.18)] transition hover:bg-cyan-500/25 hover:text-white"
          >
            <Compass className="h-3.5 w-3.5 text-cyan-300" />
            Explore Mission
          </button>
        </div>

        {/* Mobile Toggle */}
        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
          className="inline-flex cursor-pointer items-center justify-center rounded-md border border-slate-800 bg-slate-950/70 p-2 text-slate-200 lg:hidden"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </nav>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="border-t border-slate-800/80 bg-[#040812]/95 px-6 py-5 backdrop-blur-xl lg:hidden">
          <div className="flex flex-col space-y-3.5">
            {NAV_LINKS.map((link) => {
              const isActive = activeNavId === link.id;
              return (
                <a
                  key={link.href}
                  href={link.href}
                  onClick={(e) => {
                    e.preventDefault();
                    scrollToSection(link.href);
                  }}
                  className={`text-sm font-medium tracking-wide ${
                    isActive ? 'text-cyan-300' : 'text-slate-200 hover:text-cyan-300'
                  }`}
                >
                  {link.label}
                </a>
              );
            })}
            <div className="flex flex-col gap-2.5 border-t border-slate-800 pt-3">
              <button
                type="button"
                onClick={() => scrollToSection('#architecture')}
                className="inline-flex items-center justify-center gap-2 rounded-md border border-slate-700 bg-slate-900 px-4 py-2.5 text-xs font-medium text-slate-200"
              >
                <Layers className="h-3.5 w-3.5 text-violet-400" />
                View Architecture
              </button>
              <button
                type="button"
                onClick={() => {
                  setMobileOpen(false);
                  if (onOpenMissionConsole) {
                    onOpenMissionConsole();
                  } else {
                    scrollToSection('#digital-twin');
                  }
                }}
                className="inline-flex items-center justify-center gap-2 rounded-md border border-cyan-400/50 bg-cyan-500/20 px-4 py-2.5 text-xs font-semibold text-cyan-200"
              >
                <Compass className="h-3.5 w-3.5 text-cyan-300" />
                Explore Mission
              </button>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
