import type { ServiceState } from '../services/apiClient';

export type MicPermissionState = 'unknown' | 'granted' | 'denied' | 'unsupported';

export async function probeMicrophoneStatus(): Promise<{
  state: ServiceState;
  permission: MicPermissionState;
  deviceCount: number;
  detail: string;
}> {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    return {
      state: 'NOT_INSTALLED',
      permission: 'unsupported',
      deviceCount: 0,
      detail: 'Browser mediaDevices API unavailable.',
    };
  }

  let permission: MicPermissionState = 'unknown';
  if ('permissions' in navigator && typeof navigator.permissions.query === 'function') {
    try {
      const status = await navigator.permissions.query({
        name: 'microphone' as PermissionName,
      });
      if (status.state === 'granted' || status.state === 'denied') {
        permission = status.state;
      }
    } catch {
      permission = 'unknown';
    }
  }

  let deviceCount = 0;
  try {
    const devices = await navigator.mediaDevices.enumerateDevices();
    deviceCount = devices.filter((d) => d.kind === 'audioinput').length;
  } catch {
    deviceCount = 0;
  }

  if (permission === 'denied') {
    return {
      state: 'PERMISSION_DENIED',
      permission: 'denied',
      deviceCount,
      detail: 'Browser microphone permission denied.',
    };
  }
  if (deviceCount === 0 && permission === 'granted') {
    return {
      state: 'NOT_INSTALLED',
      permission,
      deviceCount: 0,
      detail: 'No audio input microphone detected.',
    };
  }
  if (permission === 'granted') {
    return {
      state: 'READY',
      permission: 'granted',
      deviceCount,
      detail: `Microphone access granted (${deviceCount} audio input device(s)).`,
    };
  }
  return {
    state: 'NOT_TESTED',
    permission: 'unknown',
    deviceCount,
    detail: 'Microphone permission not tested yet (click Push to Talk).',
  };
}

export async function checkMicrophonePermission(): Promise<MicPermissionState> {
  const res = await probeMicrophoneStatus();
  return res.permission;
}

function downsampleTo16k(samples: Float32Array, inputSampleRate: number, targetRate = 16000): Int16Array {
  if (inputSampleRate === targetRate) {
    const out = new Int16Array(samples.length);
    for (let i = 0; i < samples.length; i++) {
      const clamped = Math.max(-1, Math.min(1, samples[i]));
      out[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    }
    return out;
  }

  const ratio = inputSampleRate / targetRate;
  const newLength = Math.max(1, Math.round(samples.length / ratio));
  const result = new Int16Array(newLength);
  let offsetResult = 0;
  let offsetBuffer = 0;

  while (offsetResult < result.length) {
    const nextOffsetBuffer = Math.min(
      samples.length,
      Math.round((offsetResult + 1) * ratio)
    );
    let accum = 0;
    let count = 0;
    for (let i = offsetBuffer; i < nextOffsetBuffer; i++) {
      accum += samples[i];
      count++;
    }
    const avg = count > 0 ? accum / count : 0;
    const clamped = Math.max(-1, Math.min(1, avg));
    result[offsetResult] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    offsetResult++;
    offsetBuffer = nextOffsetBuffer;
  }

  return result;
}

export function encodePcm16Wav(floatChunks: Float32Array[], inputSampleRate: number, targetRate = 16000): Blob {
  const totalLen = floatChunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const merged = new Float32Array(totalLen);
  let offset = 0;
  for (const chunk of floatChunks) {
    merged.set(chunk, offset);
    offset += chunk.length;
  }

  const pcm = downsampleTo16k(merged, inputSampleRate, targetRate);
  const byteLength = pcm.length * 2;
  const buffer = new ArrayBuffer(44 + byteLength);
  const view = new DataView(buffer);

  const writeAscii = (pos: number, str: string) => {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(pos + i, str.charCodeAt(i));
    }
  };

  writeAscii(0, 'RIFF');
  view.setUint32(4, 36 + byteLength, true);
  writeAscii(8, 'WAVE');
  writeAscii(12, 'fmt ');
  view.setUint32(16, 16, true); // PCM subchunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeAscii(36, 'data');
  view.setUint32(40, byteLength, true);

  let dataOffset = 44;
  for (let i = 0; i < pcm.length; i++, dataOffset += 2) {
    view.setInt16(dataOffset, pcm[i], true);
  }

  return new Blob([buffer], { type: 'audio/wav' });
}

export interface MicCaptureSession {
  stopAndGetWav: () => Promise<Blob>;
  cancel: () => void;
}

export async function startMicCaptureSession(): Promise<MicCaptureSession> {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    throw new Error('Browser microphone capture is not supported.');
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  });

  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const audioCtx = new AudioCtx();
  const source = audioCtx.createMediaStreamSource(stream);
  const processor = audioCtx.createScriptProcessor(4096, 1, 1);
  const chunks: Float32Array[] = [];

  processor.onaudioprocess = (event) => {
    const channelData = event.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(channelData));
  };

  source.connect(processor);
  processor.connect(audioCtx.destination);

  const cleanup = async () => {
    processor.disconnect();
    source.disconnect();
    stream.getTracks().forEach((track) => track.stop());
    if (audioCtx.state !== 'closed') {
      await audioCtx.close().catch(() => {});
    }
  };

  return {
    async stopAndGetWav() {
      const rate = audioCtx.sampleRate || 48000;
      await cleanup();
      return encodePcm16Wav(chunks, rate, 16000);
    },
    cancel() {
      void cleanup();
    },
  };
}

export function playActivationChime(): void {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;

    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.exponentialRampToValueAtTime(0.11, now + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.24);
    gain.connect(ctx.destination);

    const osc1 = ctx.createOscillator();
    osc1.type = 'sine';
    osc1.frequency.setValueAtTime(660, now);
    osc1.frequency.setValueAtTime(990, now + 0.09);
    osc1.connect(gain);
    osc1.start(now);
    osc1.stop(now + 0.25);

    window.setTimeout(() => {
      void ctx.close().catch(() => {});
    }, 320);
  } catch {
    // Non-fatal if AudioContext is blocked prior to user gesture
  }
}

export interface ContinuousVoiceMonitor {
  captureWakeWindowWav: () => Blob | null;
  recordCommandWav: (opts?: {
    maxDurationMs?: number;
    silenceHoldMs?: number;
    minListenMs?: number;
  }) => Promise<Blob>;
  setPaused: (paused: boolean) => void;
  stop: () => Promise<void>;
}

/**
 * Single persistent microphone monitor for hands-free wake-word detection and post-wake command capture.
 */
export async function startContinuousVoiceMonitor(): Promise<ContinuousVoiceMonitor> {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    throw new Error('Browser microphone capture is not supported.');
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  });

  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const audioCtx = new AudioCtx();
  if (audioCtx.state === 'suspended') {
    await audioCtx.resume().catch(() => {});
  }
  const sampleRate = audioCtx.sampleRate || 48000;
  const source = audioCtx.createMediaStreamSource(stream);
  const processor = audioCtx.createScriptProcessor(4096, 1, 1);
  const silentGain = audioCtx.createGain();
  silentGain.gain.value = 0;

  let stopped = false;
  let paused = false;
  let wakeChunks: Float32Array[] = [];
  const maxWakeSamples = Math.round(sampleRate * 2.0);
  let wakeSampleCount = 0;

  let activeCmdRecording: {
    chunks: Float32Array[];
    heardVoice: boolean;
    startedAt: number;
    lastVoiceAt: number;
    maxDurationMs: number;
    silenceHoldMs: number;
    minListenMs: number;
    resolve: (blob: Blob) => void;
  } | null = null;

  const finishActiveCommand = () => {
    const rec = activeCmdRecording;
    if (!rec) return;
    activeCmdRecording = null;
    rec.resolve(encodePcm16Wav(rec.chunks, sampleRate, 16000));
  };

  processor.onaudioprocess = (event) => {
    if (stopped) return;
    const input = event.inputBuffer.getChannelData(0);
    const copy = new Float32Array(input);

    let sumSq = 0;
    for (let i = 0; i < copy.length; i++) {
      sumSq += copy[i] * copy[i];
    }
    const frameRms = Math.sqrt(sumSq / Math.max(1, copy.length));

    if (activeCmdRecording) {
      activeCmdRecording.chunks.push(copy);
      const now = performance.now();
      if (frameRms >= 0.011) {
        activeCmdRecording.heardVoice = true;
        activeCmdRecording.lastVoiceAt = now;
      }
      const elapsed = now - activeCmdRecording.startedAt;
      const silentFor = now - activeCmdRecording.lastVoiceAt;
      if (
        elapsed >= activeCmdRecording.maxDurationMs ||
        (activeCmdRecording.heardVoice &&
          elapsed >= activeCmdRecording.minListenMs &&
          silentFor >= activeCmdRecording.silenceHoldMs)
      ) {
        finishActiveCommand();
      }
      return;
    }

    if (paused) return;

    wakeChunks.push(copy);
    wakeSampleCount += copy.length;
    while (wakeSampleCount > maxWakeSamples && wakeChunks.length > 1) {
      const removed = wakeChunks.shift();
      if (removed) wakeSampleCount -= removed.length;
    }
  };

  source.connect(processor);
  processor.connect(silentGain);
  silentGain.connect(audioCtx.destination);

  return {
    captureWakeWindowWav() {
      if (paused || wakeChunks.length === 0) return null;
      // Only encode & probe backend when recent buffer contains clear voice energy
      let maxChunkRms = 0;
      const recentSlice = wakeChunks.slice(-14);
      for (const ch of recentSlice) {
        let s = 0;
        for (let i = 0; i < ch.length; i++) s += ch[i] * ch[i];
        const r = Math.sqrt(s / Math.max(1, ch.length));
        if (r > maxChunkRms) maxChunkRms = r;
      }
      if (maxChunkRms < 0.0085) return null;
      return encodePcm16Wav(wakeChunks, sampleRate, 16000);
    },
    recordCommandWav(opts) {
      if (activeCmdRecording) {
        finishActiveCommand();
      }
      wakeChunks = [];
      wakeSampleCount = 0;
      return new Promise<Blob>((resolve) => {
        const now = performance.now();
        activeCmdRecording = {
          chunks: [],
          heardVoice: false,
          startedAt: now,
          lastVoiceAt: now,
          maxDurationMs: opts?.maxDurationMs ?? 6800,
          silenceHoldMs: opts?.silenceHoldMs ?? 1100,
          minListenMs: opts?.minListenMs ?? 900,
          resolve,
        };
      });
    },
    setPaused(nextPaused: boolean) {
      paused = nextPaused;
      if (nextPaused) {
        wakeChunks = [];
        wakeSampleCount = 0;
      }
    },
    async stop() {
      stopped = true;
      finishActiveCommand();
      processor.disconnect();
      silentGain.disconnect();
      source.disconnect();
      stream.getTracks().forEach((track) => track.stop());
      if (audioCtx.state !== 'closed') {
        await audioCtx.close().catch(() => {});
      }
    },
  };
}
