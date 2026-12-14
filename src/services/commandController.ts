import type { ConsoleSectionId } from '../data/consoleData';
import type { PariCommandResponse } from './apiClient';

export interface CommandExecutionHandlers {
  navigateToSection: (section: ConsoleSectionId) => void;
  navigateToLanding?: () => void;
  returnToPreviousSection: () => boolean;
  selectSite: (siteId: 'alpha' | 'beta' | 'gamma') => Promise<void> | void;
  refreshMissionData: () => Promise<void> | void;
  repeatAudio: () => void;
  stopAudio?: () => void;
}

const SECTION_COMMANDS: Record<string, ConsoleSectionId> = {
  open_mission_control: 'mission-control',
  open_agent_a1: 'a1',
  open_agent_a2: 'a2',
  open_agent_a3: 'a3',
  open_agent_a4: 'a4',
  open_agent_a5: 'a5',
  open_agent_a6: 'a6',
  open_agent_a7: 'a7',
  open_evidence_centre: 'evidence-centre',
  open_settings: 'settings',
  compare_landing_sites: 'mission-control',
  retrieve_evidence: 'evidence-centre',
};

export interface CommandDispatchResult {
  executed: boolean;
  actionSummary: string | null;
}

export async function dispatchValidatedPariCommand(
  res: PariCommandResponse,
  handlers: CommandExecutionHandlers
): Promise<CommandDispatchResult> {
  if (res.requires_confirmation) {
    return {
      executed: false,
      actionSummary: 'Awaiting human confirmation.',
    };
  }

  const cmd = res.command_id;

  if (cmd in SECTION_COMMANDS) {
    const target = SECTION_COMMANDS[cmd];
    handlers.navigateToSection(target);
    if (cmd === 'retrieve_evidence') {
      await handlers.refreshMissionData();
    }
    return {
      executed: true,
      actionSummary: `Navigated to ${target}.`,
    };
  }

  if (cmd === 'open_public_landing') {
    handlers.navigateToLanding?.();
    return {
      executed: true,
      actionSummary: 'Returned to public landing showcase.',
    };
  }

  if (cmd === 'stop_speaking') {
    handlers.stopAudio?.();
    return {
      executed: true,
      actionSummary: 'Stopped audio playback.',
    };
  }

  if (cmd === 'return_to_previous_page') {
    const wentBack = handlers.returnToPreviousSection();
    return {
      executed: true,
      actionSummary: wentBack ? 'Returned to previous page.' : 'Already at Mission Control.',
    };
  }

  if (cmd === 'select_landing_site') {
    const siteId = res.params?.site_id;
    if (siteId === 'alpha' || siteId === 'beta' || siteId === 'gamma') {
      await handlers.selectSite(siteId);
      handlers.navigateToSection('mission-control');
      return {
        executed: true,
        actionSummary: `Selected Site ${siteId.toUpperCase()}.`,
      };
    }
  }

  if (cmd === 'run_available_analysis') {
    await handlers.refreshMissionData();
    return {
      executed: true,
      actionSummary: 'Executed confirmed Phase 1 health and evidence check.',
    };
  }

  if (cmd === 'repeat_last_explanation') {
    return {
      executed: true,
      actionSummary: 'Repeated last PARI explanation.',
    };
  }

  if (cmd === 'explain_current_page' || cmd === 'explain_current_agent' || cmd === 'none') {
    return {
      executed: false,
      actionSummary: null,
    };
  }

  return {
    executed: false,
    actionSummary: null,
  };
}
