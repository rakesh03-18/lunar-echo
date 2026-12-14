import { useCallback, useEffect, useRef, useState } from 'react';
import {
  apiClient,
  type ServiceState,
  type SystemHealthResponse,
} from '../services/apiClient';
import { offlineDb } from '../services/offlineDb';
import { probeMicrophoneStatus } from '../utils/wavAudio';

export interface LiveSystemState {
  browserOnline: boolean;
  apiState: ServiceState;
  backendReachable: boolean;
  checking: boolean;
  lastCheckedAt: string | null;
  swActive: boolean;
  indexedDbReady: boolean;
  microphoneState: ServiceState;
  microphoneDetail: string;
  wakewordOperational: boolean;
  health: SystemHealthResponse | null;
  backendError: string | null;
  refreshHealth: (force?: boolean) => Promise<void>;
  refreshMicrophone: () => Promise<void>;
}

export function useSystemHealth(pollIntervalMs = 10000, enableMicProbe = false): LiveSystemState {
  const [browserOnline, setBrowserOnline] = useState<boolean>(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [apiState, setApiState] = useState<ServiceState>('NOT_TESTED');
  const [checking, setChecking] = useState<boolean>(true);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [swActive, setSwActive] = useState<boolean>(false);
  const [indexedDbReady, setIndexedDbReady] = useState<boolean>(false);
  const [microphoneState, setMicrophoneState] = useState<ServiceState>('NOT_TESTED');
  const [microphoneDetail, setMicrophoneDetail] = useState<string>(
    enableMicProbe ? 'Microphone not tested yet.' : 'Voice & microphone access temporarily paused.'
  );

  const consecutiveFailuresRef = useRef(0);
  const hasConnectedOnceRef = useRef(false);

  const refreshMicrophone = useCallback(async () => {
    if (!enableMicProbe) {
      setMicrophoneState('NOT_TESTED');
      setMicrophoneDetail('Voice & microphone access temporarily paused.');
      return;
    }
    const mic = await probeMicrophoneStatus();
    setMicrophoneState(mic.state);
    setMicrophoneDetail(mic.detail);
  }, [enableMicProbe]);

  const refreshHealth = useCallback(async (force = false) => {
    setChecking(true);
    try {
      const report = await apiClient.getHealth();
      consecutiveFailuresRef.current = 0;
      hasConnectedOnceRef.current = true;
      setHealth(report);
      setApiState('CONNECTED');
      setBackendError(null);
    } catch (err) {
      consecutiveFailuresRef.current += 1;
      const isAbort = err instanceof DOMException && err.name === 'AbortError';
      const msg = err instanceof Error ? err.message : 'Local API unreachable';
      setBackendError(msg);

      // Avoid flapping to DISCONNECTED on a single transient timeout while navigating or running Qwen3
      if (force || !hasConnectedOnceRef.current || (!isAbort && consecutiveFailuresRef.current >= 2) || consecutiveFailuresRef.current >= 3) {
        setApiState('DISCONNECTED');
        if (force || consecutiveFailuresRef.current >= 2) {
          setHealth(null);
        }
      }
    } finally {
      setLastCheckedAt(
        new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: false,
        })
      );
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    const onOnline = () => setBrowserOnline(true);
    const onOffline = () => setBrowserOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);

    offlineDb.isAvailable().then(setIndexedDbReady);
    if (enableMicProbe) {
      void refreshMicrophone();
    }

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.ready
        .then(() => setSwActive(true))
        .catch(() => setSwActive(false));
    }

    void refreshHealth(true);
    const interval = window.setInterval(() => void refreshHealth(false), pollIntervalMs);

    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
      window.clearInterval(interval);
    };
  }, [enableMicProbe, pollIntervalMs, refreshHealth, refreshMicrophone]);

  const backendReachable = apiState === 'CONNECTED';
  const wakewordOperational = Boolean(
    backendReachable && health?.speech_runtime.wakeword_runtime_state === 'READY'
  );

  return {
    browserOnline,
    apiState,
    backendReachable,
    checking,
    lastCheckedAt,
    swActive,
    indexedDbReady,
    microphoneState,
    microphoneDetail,
    wakewordOperational,
    health,
    backendError,
    refreshHealth,
    refreshMicrophone,
  };
}
