import { useState } from 'react';
import { ConsoleSidebar } from '../../components/console/ConsoleSidebar';
import { usePariContext } from '../../context/PariContext';
import type { ConsoleSectionId } from '../../data/consoleData';
import { AgentA1Page } from './AgentA1Page';
import { AgentA2Page } from './AgentA2Page';
import { AgentA3Page } from './AgentA3Page';
import { AgentA4Page } from './AgentA4Page';
import { AgentA5Page } from './AgentA5Page';
import { AgentA6Page } from './AgentA6Page';
import { AgentA7Page } from './AgentA7Page';

export type AgentSectionId = 'a1' | 'a2' | 'a3' | 'a4' | 'a5' | 'a6' | 'a7';

export function isAgentSection(section: string): section is AgentSectionId {
  return (
    section === 'a1' ||
    section === 'a2' ||
    section === 'a3' ||
    section === 'a4' ||
    section === 'a5' ||
    section === 'a6' ||
    section === 'a7'
  );
}

interface BlankAgentWorkspaceProps {
  section: AgentSectionId;
  onSelectSection: (section: ConsoleSectionId) => void;
  onBackToPublic: () => void;
}

/**
 * Agent workspace layout pairing the original fixed left ConsoleSidebar
 * with a completely blank, full-height dark navy workspace for A1-A7 routes.
 */
export function BlankAgentWorkspace({
  section,
  onSelectSection,
  onBackToPublic,
}: BlankAgentWorkspaceProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const { missionData } = usePariContext();

  const agentProps = {
    siteId: missionData.selectedSiteId,
    onChangeSite: (s: 'alpha' | 'beta' | 'gamma') => void missionData.selectCandidateSite(s),
    onNavigateSection: onSelectSection,
    onAddEvidence: missionData.addEvidenceEntry,
    onRefreshMissionData: missionData.syncFromBackendOrCache,
  };

  const renderAgent = () => {
    switch (section) {
      case 'a1':
        return <AgentA1Page {...agentProps} />;
      case 'a2':
        return <AgentA2Page {...agentProps} />;
      case 'a3':
        return <AgentA3Page {...agentProps} />;
      case 'a4':
        return <AgentA4Page {...agentProps} />;
      case 'a5':
        return <AgentA5Page {...agentProps} />;
      case 'a6':
        return <AgentA6Page {...agentProps} />;
      case 'a7':
        return <AgentA7Page {...agentProps} />;
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#03060d]">
      <ConsoleSidebar
        activeSection={section}
        onSelectSection={onSelectSection}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={false}
        onCloseMobile={() => {}}
        onBackToLanding={onBackToPublic}
      />

      <main
        className={`h-screen flex-1 overflow-hidden bg-[#03060d] transition-[padding] duration-200 ${
          sidebarCollapsed ? 'lg:pl-[72px]' : 'lg:pl-[280px]'
        }`}
      >
        {renderAgent()}
      </main>
    </div>
  );
}
