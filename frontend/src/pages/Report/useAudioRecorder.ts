// pages/Report/useAudioRecorder.ts — 이 문장 다시 말하기의 음성 녹음 (MediaRecorder, 최대 60초면 자동 정지)
import { useEffect, useRef, useState } from 'react';
import { MAX_RECORD_SEC, pickRecorderMime, shouldAutoStop } from './practiceRules';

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
  const aliveRef = useRef(true); // 창이 닫혔으면 false — 마이크 허용을 기다리던 녹음을 시작하지 않음 (#337 승민 님 2)
  const limitTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [state, setState] = useState<AudioRecorderState>('idle');
  const [elapsedSec, setElapsedSec] = useState(0);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [error, setError] = useState<string | null>(null);

  function releaseStream() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  function clearLimitTimer() {
    if (limitTimerRef.current !== null) clearTimeout(limitTimerRef.current);
    limitTimerRef.current = null;
  }

  function stop() {
    clearLimitTimer();
    const recorder = recorderRef.current;
    if (recorder !== null && recorder.state !== 'inactive') recorder.stop();
  }

  // 녹음 중에만 시간이 흐르고, 60초가 되면 멈춤
  useEffect(() => {
    if (state !== 'recording') return;
    const timer = setInterval(() => setElapsedSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, [state]);

  // 초 세기로도 60초면 멈춤 (보통은 아래 setTimeout이 먼저 멈춤). ref만 써서 이 효과가 함수에 기대지 않게
  useEffect(() => {
    if (state !== 'recording' || !shouldAutoStop(elapsedSec)) return;
    if (limitTimerRef.current !== null) clearTimeout(limitTimerRef.current);
    limitTimerRef.current = null;
    const recorder = recorderRef.current;
    if (recorder !== null && recorder.state !== 'inactive') recorder.stop();
  }, [state, elapsedSec]);

  // 창을 닫으면 녹음과 마이크를 끔
  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
      clearLimitTimer();
      const recorder = recorderRef.current;
      if (recorder !== null) {
        recorder.ondataavailable = null;
        recorder.onstop = null;
        if (recorder.state !== 'inactive') recorder.stop();
      }
      recorderRef.current = null;
      releaseStream();
    };
  }, []);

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
      if (aliveRef.current) setState('idle');
      return;
    }
    // 마이크 허용을 기다리는 동안 창이 닫혔으면 바로 끄고 끝냄
    if (!aliveRef.current) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    streamRef.current = stream;
    try {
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
      // 탭을 바꿔 1초 타이머가 늦어져도 60초에 멈추게 (위의 초 세기는 화면 표시용, #337 승민 님 7)
      limitTimerRef.current = setTimeout(stop, MAX_RECORD_SEC * 1000);
    } catch {
      clearLimitTimer();
      recorderRef.current = null;
      releaseStream();
      setError('브라우저에서 음성 녹음을 시작하지 못했어요.');
      setState('idle');
    }
  }

  // 녹음을 버림 — 녹음 중이면 끝난 녹음을 남기지 않고 마이크만 끔
  function reset() {
    clearLimitTimer();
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
