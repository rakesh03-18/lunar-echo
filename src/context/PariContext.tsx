import { createContext, useContext, type ReactNode } from 'react';
import type { ConsoleSectionId } from '../data/consoleData';
import { useOfflineMissionData } from '../hooks/useOfflineMissionData';
import { usePariAssistant } from '../hooks/usePariAssistant';
import { useSystemHealth, type LiveSystemState } from '../hooks/useSystemHealth';

interface PariContextValue {
  systemHealth: LiveSystemState;
  missionData: ReturnType<typeof useOfflineMissionData>;
  pari: ReturnType<typeof usePariAssistant>;
}

const PariContext = createContext<PariContextValue | null>(null);

interface PariProviderProps {
  currentPage: ConsoleSectionId | 'landing';
  onSelectSection: (section: ConsoleSectionId) => void;
  onBackToLanding: () => void;
  onReturnToPreviousPage: () => boolean;
  children: ReactNode;
}

export function PariProvider({
  currentPage,
  onSelectSection,
  onBackToLanding,
  onReturnToPreviousPage,
  children,
}: PariProviderProps) {
  const systemHealth = useSystemHealth(10000, false);
  const missionData = useOfflineMissionData(systemHealth.backendReachable);

  const pari = usePariAssistant({
    currentPage,
    selectedSiteId: missionData.selectedSiteId,
    backendReachable: systemHealth.backendReachable,
    wakewordOperational: false,
    apiState: systemHealth.apiState,
    microphoneState: systemHealth.microphoneState,
    health: systemHealth.health,
    autoStartWakeword: false,
    voicePaused: true,
    onRefreshMicrophone: systemHealth.refreshMicrophone,
    handlers: {
      navigateToSection: onSelectSection,
      navigateToLanding: onBackToLanding,
      returnToPreviousSection: onReturnToPreviousPage,
      selectSite: missionData.selectCandidateSite,
      refreshMissionData: async () => {
        await Promise.all([
          systemHealth.refreshHealth(true),
          systemHealth.refreshMicrophone(),
          missionData.syncFromBackendOrCache(),
        ]);
      },
      repeatAudio: () => {},
    },
  });

  return (
    <PariContext.Provider value={{ systemHealth, missionData, pari }}>
      {children}
    </PariContext.Provider>
  );
}

export function usePariContext(): PariContextValue {
  const ctx = useContext(PariContext);
  if (!ctx) {
    throw new Error('usePariContext must be used inside PariProvider.');
  }
  return ctx;
}
