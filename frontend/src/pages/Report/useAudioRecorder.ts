// pages/Report/useAudioRecorder.ts — 이 문장 다시 말하기의 음성 녹음 (MediaRecorder, 최대 60초면 자동 정지)
import { useEffect, useRef, useState } from 'react';
import { pickRecorderMime, shouldAutoStop } from './practiceRules';

export type AudioRecorderState = 'idle' | 'starting' | 'recording' | 'recorded';

export interface AudioRecorder {
  state: AudioRecorderState;
  elapsedSec: number;
  audio: Blob | null; // 끝난 녹음. 아직 없으면 null
  error: string | null; // 마이크를 못 켰을 때
  start: () => void;
  stop: () => void;
  reset: () => void;
}

export function useAudioRecorder(): AudioRecorder {
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [state, setState] = useState<AudioRecorderState>('idle');
  const [elapsedSec, setElapsedSec] = useState(0);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [error, setError] = useState<string | null>(null);

  function releaseStream() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  function stop() {
    const recorder = recorderRef.current;
    if (recorder !== null && recorder.state !== 'inactive') recorder.stop();
  }

  // 녹음 중에만 시간이 흐르고, 60초가 되면 멈춤
  useEffect(() => {
    if (state !== 'recording') return;
    const timer = setInterval(() => setElapsedSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, [state]);

  useEffect(() => {
    if (state === 'recording' && shouldAutoStop(elapsedSec)) stop();
  }, [state, elapsedSec]);

  // 창을 닫으면 녹음과 마이크를 끔
  useEffect(
    () => () => {
      const recorder = recorderRef.current;
      if (recorder !== null) {
        recorder.ondataavailable = null;
        recorder.onstop = null;
        if (recorder.state !== 'inactive') recorder.stop();
      }
      recorderRef.current = null;
      releaseStream();
    },
    [],
  );

  async function start() {
    if (state === 'starting' || state === 'recording') return;
    setError(null);
    setAudio(null);
    setElapsedSec(0);
    setState('starting');
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError('마이크를 켜지 못했어요. 브라우저에서 마이크 권한을 허용해 주세요');
      setState('idle');
      return;
    }
    streamRef.current = stream;
    const mime = pickRecorderMime((type) => MediaRecorder.isTypeSupported(type));
    const recorder =
      mime === null ? new MediaRecorder(stream) : new MediaRecorder(stream, { mimeType: mime });
    const chunks: Blob[] = [];
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = () => {
      setAudio(new Blob(chunks, { type: recorder.mimeType || mime || 'audio/webm' }));
      setState('recorded');
      recorderRef.current = null;
      releaseStream();
    };
    recorder.start(1000);
    recorderRef.current = recorder;
    setState('recording');
  }

  // 녹음을 버림 — 녹음 중이면 끝난 녹음을 남기지 않고 마이크만 끔
  function reset() {
    const recorder = recorderRef.current;
    if (recorder !== null && recorder.state !== 'inactive') {
      recorder.onstop = () => {
        recorderRef.current = null;
        releaseStream();
      };
      recorder.stop();
    }
    setAudio(null);
    setElapsedSec(0);
    setState('idle');
  }

  return {
    state,
    elapsedSec,
    audio,
    error,
    start: () => void start(),
    stop,
    reset,
  };
}
