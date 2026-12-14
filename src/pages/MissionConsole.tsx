import { useCallback, useState } from 'react';
import { ConsoleSidebar } from '../components/console/ConsoleSidebar';
import { ConsoleHeader } from '../components/console/ConsoleHeader';
import { PariMissionGuidePanel } from '../components/console/PariMissionGuidePanel';
import { AgentPlaceholderView } from '../components/console/AgentPlaceholderView';
import { usePariContext } from '../context/PariContext';
import { CONSOLE_NAV_ITEMS, type ConsoleSectionId } from '../data/consoleData';
import type { A1UnifiedResult } from '../services/a1Api';
import type { A2ReconstructionModel } from '../services/a2Api';
import { LunarLandingAnalysisPage } from './LunarLandingAnalysisPage';
import { AgentA1Page } from './agents/AgentA1Page';
import { AgentA2Page } from './agents/AgentA2Page';
import { AgentA3Page } from './agents/AgentA3Page';
import { AgentA4Page } from './agents/AgentA4Page';
import { AgentA5Page } from './agents/AgentA5Page';
import { AgentA6Page } from './agents/AgentA6Page';
import { AgentA7Page } from './agents/AgentA7Page';

interface MissionConsoleProps {
  activeSection: ConsoleSectionId;
  onSelectSection: (section: ConsoleSectionId) => void;
  onBackToPublic: () => void;
}

export function MissionConsole({
  activeSection,
  onSelectSection,
  onBackToPublic,
}: MissionConsoleProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [latestA1Result, setLatestA1Result] = useState<A1UnifiedResult | null>(null);
  const [latestA2Result, setLatestA2Result] = useState<A2ReconstructionModel | null>(null);
  const { systemHealth, missionData } = usePariContext();

  const navigateToSection = useCallback(
    (nextSection: ConsoleSectionId) => {
      onSelectSection(nextSection);
    },
    [onSelectSection]
  );

  const activeNavItem = CONSOLE_NAV_ITEMS.find((item) => item.id === activeSection);
  const activePageTitle = activeNavItem?.agentNumber
    ? `${activeNavItem.agentNumber} — ${activeNavItem.label}`
    : (activeNavItem?.label ?? 'Mission Control');

  const agentProps = {
    siteId: missionData.selectedSiteId,
    onChangeSite: (s: 'alpha' | 'beta' | 'gamma') => void missionData.selectCandidateSite(s),
    onNavigateSection: navigateToSection,
    onAddEvidence: missionData.addEvidenceEntry,
    onRefreshMissionData: missionData.syncFromBackendOrCache,
  };

  const renderContent = () => {
    switch (activeSection) {
      case 'mission-control':
        return (
          <LunarLandingAnalysisPage
            activeResult={latestA1Result}
            onResultChange={setLatestA1Result}
            onNavigateSection={navigateToSection}
            onRefreshMissionData={missionData.syncFromBackendOrCache}
          />
        );
      case 'a1':
        return (
          <AgentA1Page
            {...agentProps}
            sharedResult={latestA1Result}
            onSharedResultChange={setLatestA1Result}
          />
        );
      case 'a2':
        return (
          <AgentA2Page
            {...agentProps}
            sharedResult={latestA1Result}
            sharedA2Result={latestA2Result}
            onSharedA2ResultChange={setLatestA2Result}
          />
        );
      case 'a3':
        return <AgentA3Page {...agentProps} sharedA2Result={latestA2Result} />;
      case 'a4':
        return <AgentA4Page {...agentProps} />;
      case 'a5':
        return <AgentA5Page {...agentProps} />;
      case 'a6':
        return <AgentA6Page {...agentProps} />;
      case 'a7':
        return <AgentA7Page {...agentProps} />;
      case 'evidence-centre':
      case 'settings':
        return (
          <AgentPlaceholderView
            sectionId={activeSection}
            systemHealth={systemHealth}
            evidenceEntries={missionData.evidenceEntries}
            pendingCount={missionData.pendingCount}
            dataSource={missionData.dataSource}
            onAddEvidence={missionData.addEvidenceEntry}
            onDeleteEvidence={missionData.removeEvidenceEntry}
            onReturnToControl={() => navigateToSection('mission-control')}
          />
        );
    }
  };

  const activeGuideAnalysisId =
    activeSection === 'a1' || activeSection === 'mission-control'
      ? (latestA1Result?.analysis_id ?? null)
      : activeSection === 'a2'
        ? (latestA2Result?.analysis_id ?? null)
        : null;

  return (
    <div className="min-h-screen overflow-x-clip bg-[#03060d] bg-telemetry-grid text-slate-100">
      <ConsoleSidebar
        activeSection={activeSection}
        onSelectSection={navigateToSection}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileDrawerOpen}
        onCloseMobile={() => setMobileDrawerOpen(false)}
        onBackToLanding={onBackToPublic}
      />

      <div
        className={`flex min-h-screen flex-col transition-[padding] duration-200 ${
          sidebarCollapsed ? 'lg:pl-[72px]' : 'lg:pl-[280px]'
        }`}
      >
        <ConsoleHeader
          missionId={missionData.missionId}
          activePageTitle={activePageTitle}
          systemHealth={systemHealth}
          onOpenMobileSidebar={() => setMobileDrawerOpen(true)}
          showPariButton={false}
          onBackToLanding={onBackToPublic}
        />

        <main className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col space-y-6 px-4 py-6 sm:px-6 lg:px-8">
          <PariMissionGuidePanel
            activeSection={activeSection}
            siteId={missionData.selectedSiteId}
            analysisId={activeGuideAnalysisId}
            dataRefreshKey={
              missionData.evidenceEntries.length +
              (latestA1Result ? 1 : 0) +
              (latestA2Result ? 1 : 0)
            }
          />
          {renderContent()}
        </main>
      </div>
    </div>
  );
}
