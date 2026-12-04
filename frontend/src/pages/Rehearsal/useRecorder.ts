// pages/Rehearsal/useRecorder.ts — 카메라·마이크 영상을 녹화하는 훅 (MediaRecorder)
import { useEffect, useRef, useState } from 'react';

// idle: 시작 전 / recording: 녹화 중 / paused: 일시정지 / stopped: 끝남
export type RecorderState = 'idle' | 'recording' | 'paused' | 'stopped';

interface Recorder {
  state: RecorderState;
  elapsedSec: number; // 녹화한 시간(초). 일시정지 중에는 멈춤
  start: () => void;
  togglePause: () => void; // 녹화 중 ↔ 일시정지
  stop: () => Promise<Blob>; // 녹화를 끝내고 영상 파일을 돌려줌
}

const CHUNK_MS = 1000; // 녹화 조각을 받는 간격

export function useRecorder(stream: MediaStream | null): Recorder {
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]); // 녹화 조각을 모아 두는 곳
  const [state, setState] = useState<RecorderState>('idle');
  const [elapsedSec, setElapsedSec] = useState(0);

  useEffect(
    () => () => {
      const recorder = recorderRef.current;
      if (recorder !== null) {
        recorder.ondataavailable = null;
        if (recorder.state !== 'inactive') recorder.stop();
      }
      recorderRef.current = null;
      chunksRef.current = [];
    },
    [],
  );

  // 녹화 중일 때만 시간이 흐름
  useEffect(() => {
    if (state !== 'recording') return;
    const timer = setInterval(() => {
      setElapsedSec((value) => value + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [state]);

  function start() {
    if (stream === null || recorderRef.current !== null || !canRecord(stream)) return;
    const chunks: Blob[] = [];
    chunksRef.current = chunks;
    setElapsedSec(0);
    const recorder = new MediaRecorder(stream);
    // 녹화 조각이 들어올 때마다 모아 둠
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.start(CHUNK_MS);
    recorderRef.current = recorder;
    setState('recording');
  }

  function togglePause() {
    // 실제 녹화도 같이 멈추고 이어 감
    const recorder = recorderRef.current;
    if (recorder !== null) {
      if (state === 'recording') recorder.pause();
      else recorder.resume();
    }
    setState((prev) => (prev === 'recording' ? 'paused' : 'recording'));
  }

  function stop(): Promise<Blob> {
    setState('stopped');
    const recorder = recorderRef.current;
    // 녹화기를 만든 적이 없으면 빈 영상
    if (recorder === null) return Promise.resolve(new Blob());
    const chunks = chunksRef.current;
    // stop() 이후에도 마지막 dataavailable이 이 녹화의 chunks에 추가된다.
    recorderRef.current = null;
    chunksRef.current = [];
    return finishRecording(recorder, chunks);
  }

  return { state, elapsedSec, start, togglePause, stop };
}

// 녹화기를 멈추고 모은 조각을 영상 하나로 돌려줌 — 녹화기가 완전히 멈춘 뒤(마지막 조각까지 들어온 뒤)에 합침
// 카메라·마이크가 끊겨(트랙 ended) 녹화기가 이미 스스로 멈췄으면(inactive) stop 신호가 다시 오지 않아서 바로 합침 (#414 지원 님 2)
type FinishableRecorder = Pick<
  MediaRecorder,
  'state' | 'mimeType' | 'stop' | 'onstop' | 'ondataavailable'
>;

export function finishRecording(recorder: FinishableRecorder, chunks: Blob[]): Promise<Blob> {
  const toBlob = () => {
    const type = chunks.find((chunk) => chunk.type)?.type || recorder.mimeType;
    recorder.ondataavailable = null;
    recorder.onstop = null;
    return new Blob(chunks, { type });
  };
  if (recorder.state === 'inactive') return Promise.resolve(toBlob());
  return new Promise((resolve) => {
    recorder.onstop = () => resolve(toBlob());
    recorder.stop();
  });
}

// 녹화를 시작할 수 있는 스트림인지 — 끊긴 트랙(ended)이 있으면 MediaRecorder.start()가 오류를 냄 (#414 지원 님 리뷰)
export function canRecord(stream: Pick<MediaStream, 'getTracks'>): boolean {
  const tracks = stream.getTracks();
  return tracks.length > 0 && tracks.every((track) => track.readyState === 'live');
}
