import { useState } from 'react';
import { ConsoleSidebar } from '../components/console/ConsoleSidebar';
import { PariVoiceIndicator } from '../components/console/PariVoiceIndicator';
import type { ConsoleSectionId } from '../data/consoleData';

interface BlankMissionControlPageProps {
  onSelectSection: (section: ConsoleSectionId) => void;
  onBackToPublic: () => void;
}

/**
 * Mission Control layout matching the minimal dark workspace while hosting
 * the compact real-time PARI circular voice indicator subscribed to PariContext.
 */
export function BlankMissionControlPage({
  onSelectSection,
  onBackToPublic,
}: BlankMissionControlPageProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#03060d]">
      <ConsoleSidebar
        activeSection="mission-control"
        onSelectSection={onSelectSection}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={false}
        onCloseMobile={() => {}}
        onBackToLanding={onBackToPublic}
      />

      <main
        aria-label="Mission Control Workspace"
        className={`flex h-screen flex-1 items-center justify-center overflow-hidden bg-[#03060d] transition-[padding] duration-200 ${
          sidebarCollapsed ? 'lg:pl-[72px]' : 'lg:pl-[280px]'
        }`}
      >
        <PariVoiceIndicator />
      </main>
    </div>
  );
}
