import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ConsoleSectionId } from '../data/consoleData';
import {
  apiClient,
  type PariCommandResponse,
  type ServiceState,
  type SystemHealthResponse,
} from '../services/apiClient';
import {
  dispatchValidatedPariCommand,
  type CommandExecutionHandlers,
} from '../services/commandController';
import { offlineDb } from '../services/offlineDb';
import {
  checkMicrophonePermission,
  playActivationChime,
  startContinuousVoiceMonitor,
  startMicCaptureSession,
  type ContinuousVoiceMonitor,
  type MicCaptureSession,
  type MicPermissionState,
} from '../utils/wavAudio';

export type ListeningState = 'idle' | 'push_to_talk' | 'wakeword_listening';

export type PariVoiceState =
  | 'standby'
  | 'wake_detected'
  | 'listening'
  | 'processing'
  | 'executing'
  | 'speaking';

export type PariHealthCode =
  | 'READY'
  | 'MUTED'
  | 'WAKE_MODEL_MISSING'
  | 'MICROPHONE_PERMISSION_DENIED'
  | 'MICROPHONE_UNAVAILABLE'
  | 'WAKE_SERVICE_ERROR'
  | 'STT_UNAVAILABLE'
  | 'QWEN_UNAVAILABLE'
  | 'TTS_UNAVAILABLE';

export interface PariMessageItem {
  id: string;
  role: 'user' | 'pari';
  text: string;
  metaTag?: string;
  suggestedSection?: ConsoleSectionId;
  suggestedLabel?: string;
}

interface UsePariAssistantArgs {
  currentPage: ConsoleSectionId | 'landing';
  selectedSiteId: 'alpha' | 'beta' | 'gamma';
  backendReachable: boolean;
  wakewordOperational: boolean;
  apiState?: ServiceState;
  microphoneState?: ServiceState;
  health?: SystemHealthResponse | null;
  autoStartWakeword?: boolean;
  voicePaused?: boolean;
  onRefreshMicrophone?: () => Promise<void>;
  handlers: CommandExecutionHandlers;
}

const VOICE_STATE_LABELS: Record<PariVoiceState, string> = {
  standby: 'Waiting for Hey PARI',
  wake_detected: 'Yes, boss! Tell me...',
  listening: 'Listening to your command...',
  processing: 'Processing command...',
  executing: 'Executing command...',
  speaking: 'Speaking response...',
};

export function usePariAssistant({
  currentPage,
  selectedSiteId,
  backendReachable,
  wakewordOperational,
  apiState = backendReachable ? 'CONNECTED' : 'DISCONNECTED',
  microphoneState = 'NOT_TESTED',
  health = null,
  autoStartWakeword = false,
  voicePaused = true,
  onRefreshMicrophone,
  handlers,
}: UsePariAssistantArgs) {
  const [listeningState, setListeningState] = useState<ListeningState>('idle');
  const [voiceState, setVoiceState] = useState<PariVoiceState>('standby');
  const [processing, setProcessing] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [muted, setMuted] = useState(voicePaused);
  const [micPermission, setMicPermission] = useState<MicPermissionState>('unknown');
  const [wakeServiceError, setWakeServiceError] = useState<string | null>(null);
  const [recognizedCommand, setRecognizedCommand] = useState('');
  const [responseText, setResponseText] = useState(
    voicePaused ? 'PARI text explainability active (voice paused).' : 'Waiting for Hey PARI'
  );
  const [lastEngines, setLastEngines] = useState({
    ai: 'qwen3:4b standby',
    stt: voicePaused ? 'paused' : 'whisper.cpp / offline STT',
    tts: voicePaused ? 'paused' : 'piper / offline TTS',
  });
  const [pendingConfirmation, setPendingConfirmation] = useState<{
    commandText: string;
    prompt: string;
  } | null>(null);
  const [messages, setMessages] = useState<PariMessageItem[]>([
    {
      id: 'init-pari',
      role: 'pari',
      text: voicePaused
        ? 'PARI text-only explainability operator ready (voice temporarily paused). Ask about any agent or mission site.'
        : 'PARI offline voice & command operator ready. Say "Hey PARI" hands-free or enter a command.',
      metaTag: 'OFFLINE LOCALHOST',
    },
  ]);

  const micSessionRef = useRef<MicCaptureSession | null>(null);
  const voiceMonitorRef = useRef<ContinuousVoiceMonitor | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const wakeActiveRef = useRef(false);
  const busyRef = useRef(false);
  const unmountedRef = useRef(false);
  const autoStartAttemptedRef = useRef(false);

  const currentPageRef = useRef(currentPage);
  const selectedSiteIdRef = useRef(selectedSiteId);
  const handlersRef = useRef(handlers);
  const mutedRef = useRef(muted);

  useEffect(() => {
    currentPageRef.current = currentPage;
  }, [currentPage]);

  useEffect(() => {
    selectedSiteIdRef.current = selectedSiteId;
  }, [selectedSiteId]);

  useEffect(() => {
    handlersRef.current = handlers;
  }, [handlers]);

  useEffect(() => {
    mutedRef.current = muted;
  }, [muted]);

  useEffect(() => {
    if (voicePaused) return;
    checkMicrophonePermission().then(setMicPermission);
  }, [voicePaused]);

  // Load recent SQLite / IndexedDB history on mount or backend reconnect
  useEffect(() => {
    let active = true;
    const loadHistory = async () => {
      try {
        const logs = await apiClient.listPariLogs();
        if (!active || logs.length === 0) return;
        await offlineDb.savePariHistory(logs).catch(() => {});
        const hydrated: PariMessageItem[] = logs
          .slice(0, 4)
          .reverse()
          .flatMap((entry) => [
            { id: `hist-u-${entry.id}`, role: 'user' as const, text: entry.command_text },
            {
              id: `hist-p-${entry.id}`,
              role: 'pari' as const,
              text: entry.response_text,
              metaTag: 'SQLITE LOGGED',
              suggestedSection: (entry.suggested_section as ConsoleSectionId | null) ?? undefined,
              suggestedLabel: entry.suggested_label ?? undefined,
            },
          ]);
        setMessages(hydrated);
        setRecognizedCommand(logs[0].command_text);
      } catch {
        const cached = await offlineDb.loadPariHistory().catch(() => []);
        if (!active || cached.length === 0) return;
        const hydrated: PariMessageItem[] = cached
          .slice(0, 4)
          .reverse()
          .flatMap((entry) => [
            { id: `cache-u-${entry.id}`, role: 'user' as const, text: entry.command_text },
            {
              id: `cache-p-${entry.id}`,
              role: 'pari' as const,
              text: entry.response_text,
              metaTag: 'INDEXEDDB CACHE',
              suggestedSection: (entry.suggested_section as ConsoleSectionId | null) ?? undefined,
              suggestedLabel: entry.suggested_label ?? undefined,
            },
          ]);
        setMessages(hydrated);
      }
    };
    loadHistory();
    return () => {
      active = false;
    };
  }, [backendReachable]);

  const stopSpeaking = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    setSpeaking(false);
  }, []);

  /**
   * Synthesize speech via FastAPI offline TTS and resolve AFTER audio playback finishes
   * so the microphone never picks up PARI's own speaker output.
   */
  const speakText = useCallback(
    async (text: string, targetState: PariVoiceState = 'speaking'): Promise<void> => {
      if (voicePaused || mutedRef.current || !text.trim()) return;
      stopSpeaking();
      voiceMonitorRef.current?.setPaused(true);

      try {
        setSpeaking(true);
        setVoiceState(targetState);
        const { blob, engine } = await apiClient.speakTextWav(text);
        if (unmountedRef.current || blob.size < 64) {
          stopSpeaking();
          return;
        }
        setLastEngines((prev) => ({ ...prev, tts: engine }));
        const url = URL.createObjectURL(blob);
        audioUrlRef.current = url;
        const audio = new Audio(url);
        audioRef.current = audio;

        await new Promise<void>((resolve) => {
          let settled = false;
          const finish = () => {
            if (settled) return;
            settled = true;
            stopSpeaking();
            resolve();
          };
          audio.onended = finish;
          audio.onerror = finish;
          audio.play().catch(finish);
          window.setTimeout(finish, 25000);
        });
      } catch {
        stopSpeaking();
      }
    },
    [stopSpeaking, voicePaused]
  );

  const toggleMute = useCallback(() => {
    setMuted((prev) => {
      const next = !prev;
      if (next) stopSpeaking();
      return next;
    });
  }, [stopSpeaking]);

  const executeCommandText = useCallback(
    async (rawText: string, confirmed = false) => {
      const trimmed = rawText.trim();
      if (!trimmed) return;

      const stamp = `${Date.now()}-${Math.random().toString(16).slice(2, 6)}`;
      setRecognizedCommand(trimmed);
      setProcessing(true);
      setVoiceState('processing');
      if (confirmed) setPendingConfirmation(null);

      try {
        const res: PariCommandResponse = await apiClient.sendPariCommand({
          command_text: trimmed,
          current_page: currentPageRef.current,
          selected_site_id: selectedSiteIdRef.current,
          confirmed,
        });

        setLastEngines((prev) => ({ ...prev, ai: res.ai_engine }));
        setResponseText(res.response_text);

        if (res.command_id === 'stop_speaking') {
          stopSpeaking();
        }

        if (res.requires_confirmation) {
          setPendingConfirmation({
            commandText: trimmed,
            prompt: res.response_text,
          });
        } else {
          if (
            res.command_id !== 'none' &&
            res.command_id !== 'explain_current_page' &&
            res.command_id !== 'explain_current_agent'
          ) {
            setVoiceState('executing');
          }
          await dispatchValidatedPariCommand(res, {
            ...handlersRef.current,
            stopAudio: stopSpeaking,
          });
        }

        const engineLabel =
          res.ai_engine === 'ollama_qwen3_4b'
            ? `QWEN3:4B (${res.ollama_eval_count} tok, ${res.ollama_duration_ms}ms)`
            : res.ai_engine.toUpperCase();

        setMessages((prev) => [
          ...prev.slice(-8),
          { id: `u-${stamp}`, role: 'user', text: trimmed },
          {
            id: `p-${stamp}`,
            role: 'pari',
            text: res.response_text,
            metaTag: `${engineLabel} · ${res.command_id}`,
            suggestedSection: (res.target_section as ConsoleSectionId | null) ?? undefined,
            suggestedLabel: res.command_label ?? undefined,
          },
        ]);

        setProcessing(false);
        if (res.command_id !== 'stop_speaking') {
          await speakText(res.response_text, 'speaking');
        }
      } catch {
        const offlineReply =
          'Local FastAPI PARI controller is unreachable. Start FastAPI and Ollama on localhost.';
        setResponseText(offlineReply);
        setMessages((prev) => [
          ...prev.slice(-8),
          { id: `u-${stamp}`, role: 'user', text: trimmed },
          {
            id: `p-${stamp}`,
            role: 'pari',
            text: offlineReply,
            metaTag: 'BACKEND OFFLINE',
          },
        ]);
        setProcessing(false);
      } finally {
        setVoiceState('standby');
      }
    },
    [speakText, stopSpeaking]
  );

  const stopWakewordMode = useCallback(() => {
    wakeActiveRef.current = false;
    busyRef.current = false;
    const monitor = voiceMonitorRef.current;
    voiceMonitorRef.current = null;
    if (monitor) {
      void monitor.stop();
    }
    if (micSessionRef.current) {
      micSessionRef.current.cancel();
      micSessionRef.current = null;
    }
    setListeningState('idle');
    setVoiceState('standby');
  }, []);

  const beginHandsFreeMonitor = useCallback(async () => {
    if (voicePaused || wakeActiveRef.current || unmountedRef.current) return;

    let monitor: ContinuousVoiceMonitor;
    try {
      monitor = await startContinuousVoiceMonitor();
      setMicPermission('granted');
      setWakeServiceError(null);
      if (onRefreshMicrophone) void onRefreshMicrophone();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Microphone unavailable';
      if (msg.toLowerCase().includes('not found') || msg.toLowerCase().includes('requested device')) {
        setMicPermission('unsupported');
      } else {
        setMicPermission('denied');
      }
      if (onRefreshMicrophone) void onRefreshMicrophone();
      return;
    }

    if (unmountedRef.current) {
      void monitor.stop();
      return;
    }

    voiceMonitorRef.current = monitor;
    wakeActiveRef.current = true;
    setListeningState('wakeword_listening');
    setVoiceState('standby');

    let consecutiveWakeErrors = 0;

    const loop = async () => {
      while (wakeActiveRef.current && !unmountedRef.current) {
        if (busyRef.current) {
          await new Promise((r) => window.setTimeout(r, 300));
          continue;
        }

        const wav = monitor.captureWakeWindowWav();
        if (!wav) {
          await new Promise((r) => window.setTimeout(r, 650));
          continue;
        }

        try {
          const wake = await apiClient.checkWakewordWav(wav);
          consecutiveWakeErrors = 0;
          setWakeServiceError(null);
          if (!wakeActiveRef.current || unmountedRef.current) break;

          if (!wake.wakeword_triggered) {
            await new Promise((r) => window.setTimeout(r, 700));
            continue;
          }

          // Wake word detected locally -> pause wake loop immediately to avoid re-triggers
          busyRef.current = true;
          monitor.setPaused(true);
          stopSpeaking();

          const inlineCmd = (wake.inline_command || '').trim();
          const inlineWordCount = inlineCmd.split(/\s+/).filter(Boolean).length;

          setRecognizedCommand(wake.recognized_phrase || 'Hey PARI');
          setVoiceState('wake_detected');
          playActivationChime();

          if (inlineWordCount >= 2) {
            setResponseText('Yes, boss.');
            await speakText('Yes, boss.', 'wake_detected');
            if (!wakeActiveRef.current || unmountedRef.current) break;
            await executeCommandText(inlineCmd);
          } else {
            setResponseText('Yes, boss! Tell me...');
            await speakText('Yes, boss! Tell me...', 'wake_detected');
            if (!wakeActiveRef.current || unmountedRef.current) break;

            // Acoustic tail decay before opening active command capture
            await new Promise((r) => window.setTimeout(r, 220));
            if (!wakeActiveRef.current || unmountedRef.current) break;

            setListeningState('push_to_talk');
            setVoiceState('listening');
            const cmdWav = await monitor.recordCommandWav({
              maxDurationMs: 6800,
              silenceHoldMs: 1100,
              minListenMs: 950,
            });
            if (!wakeActiveRef.current || unmountedRef.current) break;

            setListeningState('wakeword_listening');
            setProcessing(true);
            setVoiceState('processing');

            const stt = await apiClient.transcribeAudioWav(cmdWav);
            setLastEngines((prev) => ({ ...prev, stt: stt.engine }));

            const cleanedUtterance = stt.text
              .replace(/^\s*(?:hey[\s,]+)?(?:pari|parry|party|perry|barry)[\s,:;.-]*/i, '')
              .trim();

            if (stt.unclear || cleanedUtterance.length < 2) {
              const retryText = "I didn't catch that. Please try again.";
              setProcessing(false);
              setResponseText(retryText);
              await speakText(retryText, 'speaking');
            } else {
              await executeCommandText(cleanedUtterance);
            }
          }

          await new Promise((r) => window.setTimeout(r, 450));
          monitor.setPaused(false);
          setListeningState(wakeActiveRef.current ? 'wakeword_listening' : 'idle');
          setVoiceState('standby');
          busyRef.current = false;
        } catch (err) {
          consecutiveWakeErrors += 1;
          if (consecutiveWakeErrors >= 2) {
            setWakeServiceError(err instanceof Error ? err.message : 'Wake-word endpoint error');
          }
          monitor.setPaused(false);
          busyRef.current = false;
          setProcessing(false);
          setListeningState(wakeActiveRef.current ? 'wakeword_listening' : 'idle');
          setVoiceState('standby');
          await new Promise((r) => window.setTimeout(r, 900));
        }
      }
    };

    void loop();
  }, [executeCommandText, onRefreshMicrophone, speakText, stopSpeaking, voicePaused]);

  // Automatic zero-click startup whenever backend + wake-word runtime are ready
  useEffect(() => {
    if (voicePaused || !autoStartWakeword || !backendReachable || !wakewordOperational) return;
    if (wakeActiveRef.current || autoStartAttemptedRef.current) return;
    autoStartAttemptedRef.current = true;

    void beginHandsFreeMonitor();

    const resumeOnGesture = () => {
      if (!wakeActiveRef.current && !unmountedRef.current) {
        void beginHandsFreeMonitor();
      }
    };
    window.addEventListener('pointerdown', resumeOnGesture, { once: true, passive: true });
    window.addEventListener('keydown', resumeOnGesture, { once: true, passive: true });
    return () => {
      window.removeEventListener('pointerdown', resumeOnGesture);
      window.removeEventListener('keydown', resumeOnGesture);
    };
  }, [autoStartWakeword, backendReachable, beginHandsFreeMonitor, voicePaused, wakewordOperational]);

  const startWakewordMode = useCallback(async () => {
    if (voicePaused) {
      setResponseText('PARI voice assistant is temporarily paused. Use text mode.');
      return;
    }
    if (wakeActiveRef.current) {
      stopWakewordMode();
      return;
    }
    if (!wakewordOperational) {
      setResponseText(
        'Wake-word runtime is not operational yet. Verify FastAPI and wake-word ONNX files.'
      );
      return;
    }
    await beginHandsFreeMonitor();
  }, [beginHandsFreeMonitor, stopWakewordMode, voicePaused, wakewordOperational]);

  const startPushToTalk = useCallback(async () => {
    if (voicePaused) {
      setResponseText('PARI voice assistant is temporarily paused. Use text mode.');
      return;
    }
    if (processing) return;
    if (wakeActiveRef.current) {
      stopWakewordMode();
    }
    stopSpeaking();
    try {
      const session = await startMicCaptureSession();
      micSessionRef.current = session;
      setMicPermission('granted');
      if (onRefreshMicrophone) void onRefreshMicrophone();
      setListeningState('push_to_talk');
      setVoiceState('listening');
    } catch {
      setMicPermission('denied');
      if (onRefreshMicrophone) void onRefreshMicrophone();
      setResponseText('Microphone permission denied or unavailable.');
    }
  }, [onRefreshMicrophone, processing, stopSpeaking, stopWakewordMode, voicePaused]);

  const stopPushToTalkAndRun = useCallback(async () => {
    if (listeningState !== 'push_to_talk' || !micSessionRef.current) return;
    const session = micSessionRef.current;
    micSessionRef.current = null;
    setListeningState('idle');
    setProcessing(true);
    setVoiceState('processing');

    try {
      const wavBlob = await session.stopAndGetWav();
      const stt = await apiClient.transcribeAudioWav(wavBlob);
      setLastEngines((prev) => ({ ...prev, stt: stt.engine }));

      if (stt.unclear || !stt.text.trim()) {
        const repeatMsg =
          stt.detail || 'Speech was unclear or silent. Please repeat your command clearly.';
        setResponseText(repeatMsg);
        setProcessing(false);
        await speakText(repeatMsg, 'speaking');
        setVoiceState('standby');
        return;
      }

      await executeCommandText(stt.text);
    } catch {
      setResponseText('Local speech transcription failed. Verify FastAPI is running on port 8000.');
      setProcessing(false);
      setVoiceState('standby');
    }
  }, [executeCommandText, listeningState, speakText]);

  useEffect(() => {
    unmountedRef.current = false;
    return () => {
      unmountedRef.current = true;
      wakeActiveRef.current = false;
      const monitor = voiceMonitorRef.current;
      voiceMonitorRef.current = null;
      if (monitor) {
        void monitor.stop();
      }
      micSessionRef.current?.cancel();
      stopSpeaking();
    };
  }, [stopSpeaking]);

  const repeatLastResponse = useCallback(async () => {
    await executeCommandText('Repeat your last response');
  }, [executeCommandText]);

  const confirmPendingAction = useCallback(async () => {
    if (!pendingConfirmation) return;
    await executeCommandText(pendingConfirmation.commandText, true);
  }, [executeCommandText, pendingConfirmation]);

  const cancelPendingAction = useCallback(() => {
    setPendingConfirmation(null);
    setResponseText('Action cancelled by human operator.');
  }, []);

  const healthStatus = useMemo<{ code: PariHealthCode; detail: string }>(() => {
    if (
      !backendReachable ||
      apiState === 'DISCONNECTED' ||
      apiState === 'ERROR' ||
      health?.speech_runtime.wakeword_runtime_state === 'ERROR' ||
      health?.speech_runtime.wakeword_runtime_state === 'NOT_INSTALLED' ||
      wakeServiceError
    ) {
      return {
        code: 'WAKE_SERVICE_ERROR',
        detail: wakeServiceError || health?.speech_runtime.detail || 'Local FastAPI wake-word service unreachable.',
      };
    }

    if (micPermission === 'denied' || microphoneState === 'PERMISSION_DENIED') {
      return {
        code: 'MICROPHONE_PERMISSION_DENIED',
        detail: 'Browser microphone permission denied.',
      };
    }

    if (micPermission === 'unsupported' || microphoneState === 'NOT_INSTALLED') {
      return {
        code: 'MICROPHONE_UNAVAILABLE',
        detail: 'No local microphone input device available.',
      };
    }

    if (!health?.speech_runtime.wakeword_custom_pari_present) {
      return {
        code: 'WAKE_MODEL_MISSING',
        detail: 'Custom hey_pari.onnx missing; local Silero VAD + offline phrase gate active.',
      };
    }

    if (health?.speech_runtime.stt_active_engine === 'unavailable') {
      return {
        code: 'STT_UNAVAILABLE',
        detail: 'No offline speech-to-text engine available.',
      };
    }

    if (
      health?.ai_runtime.status !== 'CONNECTED' ||
      !health?.ai_runtime.required_model_available
    ) {
      return {
        code: 'QWEN_UNAVAILABLE',
        detail: health?.ai_runtime.detail || 'Ollama qwen3:4b is not available.',
      };
    }

    if (health?.speech_runtime.tts_active_engine === 'unavailable') {
      return {
        code: 'TTS_UNAVAILABLE',
        detail: 'No offline speech synthesis engine available.',
      };
    }

    if (muted) {
      return {
        code: 'MUTED',
        detail: 'PARI voice output muted.',
      };
    }

    return {
      code: 'READY',
      detail: 'All offline PARI voice subsystems operational.',
    };
  }, [
    apiState,
    backendReachable,
    health,
    micPermission,
    microphoneState,
    muted,
    wakeServiceError,
  ]);

  return {
    voicePaused,
    listeningState,
    voiceState,
    voiceStatusLabel: VOICE_STATE_LABELS[voiceState],
    healthCode: healthStatus.code,
    healthDetail: healthStatus.detail,
    processing,
    speaking,
    muted,
    micPermission,
    recognizedCommand,
    responseText,
    lastEngines,
    pendingConfirmation,
    messages,
    startPushToTalk,
    stopPushToTalkAndRun,
    toggleWakewordMode: startWakewordMode,
    stopWakewordMode,
    executeCommandText,
    stopSpeaking,
    toggleMute,
    repeatLastResponse,
    confirmPendingAction,
    cancelPendingAction,
  };
}
