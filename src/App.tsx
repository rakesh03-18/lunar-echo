import { useCallback, useEffect, useRef, useState } from 'react';
import { LandingPage } from './pages/LandingPage';
import { MissionConsole } from './pages/MissionConsole';
import { PariProvider } from './context/PariContext';
import type { ConsoleSectionId } from './data/consoleData';

type RouteState =
  | { view: 'landing' }
  | { view: 'console'; section: ConsoleSectionId };

const VALID_SECTIONS = new Set<ConsoleSectionId>([
  'mission-control',
  'a1',
  'a2',
  'a3',
  'a4',
  'a5',
  'a6',
  'a7',
  'evidence-centre',
  'settings',
]);

function resolveRouteFromLocation(): RouteState {
  if (typeof window === 'undefined') return { view: 'landing' };

  if (window.location.hash.startsWith('#/mission-console')) {
    const sub = window.location.hash.replace('#/mission-console', '').replace(/^\/+/, '');
    const section = VALID_SECTIONS.has(sub as ConsoleSectionId)
      ? (sub as ConsoleSectionId)
      : 'mission-control';
    return { view: 'console', section };
  }

  const path = window.location.pathname.replace(/\/+$/, '') || '/';
  if (path === '/mission-console') {
    return { view: 'console', section: 'mission-control' };
  }
  if (path.startsWith('/mission-console/')) {
    const sub = path.slice('/mission-console/'.length);
    const section = VALID_SECTIONS.has(sub as ConsoleSectionId)
      ? (sub as ConsoleSectionId)
      : 'mission-control';
    return { view: 'console', section };
  }

  return { view: 'landing' };
}

export function App() {
  const [route, setRoute] = useState<RouteState>(resolveRouteFromLocation);
  const routeHistoryRef = useRef<Array<ConsoleSectionId | 'landing'>>([]);

  const currentPageKey: ConsoleSectionId | 'landing' =
    route.view === 'landing' ? 'landing' : route.section;

  useEffect(() => {
    const sync = () => setRoute(resolveRouteFromLocation());
    window.addEventListener('popstate', sync);
    window.addEventListener('hashchange', sync);
    return () => {
      window.removeEventListener('popstate', sync);
      window.removeEventListener('hashchange', sync);
    };
  }, []);

  const navigateToLanding = useCallback(
    (recordHistory = true) => {
      if (recordHistory && currentPageKey !== 'landing') {
        routeHistoryRef.current = [...routeHistoryRef.current.slice(-15), currentPageKey];
      }
      if (window.location.pathname !== '/') {
        window.history.pushState({}, '', '/');
      }
      setRoute({ view: 'landing' });
      window.scrollTo({ top: 0, behavior: 'auto' });
    },
    [currentPageKey]
  );

  const navigateToConsoleSection = useCallback(
    (section: ConsoleSectionId, recordHistory = true) => {
      if (recordHistory && currentPageKey !== section) {
        routeHistoryRef.current = [...routeHistoryRef.current.slice(-15), currentPageKey];
      }
      const targetPath =
        section === 'mission-control' ? '/mission-console' : `/mission-console/${section}`;
      if (window.location.pathname !== targetPath) {
        window.history.pushState({}, '', targetPath);
      }
      setRoute({ view: 'console', section });
      window.scrollTo({ top: 0, behavior: 'auto' });
    },
    [currentPageKey]
  );

  const returnToPreviousPage = useCallback(() => {
    const hist = routeHistoryRef.current;
    if (hist.length === 0) {
      return false;
    }
    const prev = hist[hist.length - 1];
    routeHistoryRef.current = hist.slice(0, -1);
    if (prev === 'landing') {
      navigateToLanding(false);
    } else {
      navigateToConsoleSection(prev, false);
    }
    return true;
  }, [navigateToConsoleSection, navigateToLanding]);

  const renderActiveRoute = () => {
    if (route.view === 'console') {
      return (
        <MissionConsole
          activeSection={route.section}
          onSelectSection={(sec) => navigateToConsoleSection(sec, true)}
          onBackToPublic={() => navigateToLanding(true)}
        />
      );
    }

    return (
      <LandingPage
        onOpenMissionConsole={() => navigateToConsoleSection('mission-control', true)}
      />
    );
  };

  return (
    <PariProvider
      currentPage={currentPageKey}
      onSelectSection={(sec) => navigateToConsoleSection(sec, true)}
      onBackToLanding={() => navigateToLanding(true)}
      onReturnToPreviousPage={returnToPreviousPage}
    >
      {renderActiveRoute()}
    </PariProvider>
  );
}

export default App;
