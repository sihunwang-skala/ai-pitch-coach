// pages/DeviceCheck/useDeviceCheck.ts — 카메라·마이크를 켜서 쓸 수 있는지 확인하는 훅
import { useCallback, useEffect, useState } from 'react';
import { keepChosenMic, listMicDevices, type MicDevice } from '@/lib/audio/micDevices';
import { loadRehearsalMic, rehearsalMediaConstraints, saveRehearsalMic } from '@/lib/media';

// checking: 권한을 묻는 중 / ready: 둘 다 켜짐 / denied: 권한이 막힘 / unavailable: 장치가 없거나 다른 문제
export type DeviceStatus = 'checking' | 'ready' | 'denied' | 'unavailable';

interface DeviceCheck {
  status: DeviceStatus;
  stream: MediaStream | null; // 미리 보기에 연결할 영상·소리
  cameraLabel: string | null; // 장치 이름 (예: 'FaceTime HD 카메라')
  micLabel: string | null;
  micLevel: number; // 마이크 소리 크기 0~1
  mics: MicDevice[]; // 고를 수 있는 마이크 (권한을 받은 뒤 채움. 에어팟을 나중에 연결해도 다시 읽음)
  micId: string; // 지금 켜 둔 마이크 (모르면 '')
  chooseMic: (deviceId: string) => void; // 다른 마이크로 바꿔 켬. 고른 것은 실시간 발표 화면도 씀
  inputLost: boolean; // 켜 둔 카메라·마이크가 끊김(장치를 뽑음 등, 트랙 ended). 실시간 발표 화면은 이때 녹화를 끝냄
  release: () => void; // 녹화를 끝내고 이 화면에 남을 때 장치를 끔
  retry: () => void; // 권한을 바꾼 뒤 다시 확인
}

const LEVEL_GAIN = 4; // 말소리가 막대의 절반쯤 차도록 키우는 배수
const LEVEL_INTERVAL_MS = 100; // 소리 막대를 바꾸는 간격 — 매 프레임 바꾸면 화면 전체가 초당 60번 다시 그려짐

// 장치를 꽂거나 뺐을 때 켤 마이크 — 따라가지 않으면(녹화 화면) 그대로, 따라가면 고른 마이크가 빠졌을 때 기본 마이크('')로
export function micAfterDeviceChange(
  chosen: string,
  devices: MicDevice[],
  followDevices: boolean,
): string {
  return followDevices ? keepChosenMic(chosen, devices) : chosen;
}

// 화면에 보일 장치 상태 — 켜 둔 카메라·마이크가 끊겼으면(트랙 ended) 'ready'여도 쓸 수 없음으로 봄
// → 녹화 시작 전·카운트다운 중에 끊기면 시작을 막고 장치를 다시 확인하게 함 (#414 지원 님 리뷰)
export function effectiveDeviceStatus(status: DeviceStatus, inputLost: boolean): DeviceStatus {
  return inputLost && status === 'ready' ? 'unavailable' : status;
}

// followDevices: 장치를 꽂거나 뺄 때 목록을 다시 읽고 고른 마이크가 빠지면 기본 마이크로 다시 켬 (장치 확인 화면)
// 실시간 발표 화면은 false — 녹화 중에 켜 둔 장치를 바꿔 켜면 녹화 중인 트랙이 모두 꺼짐 (#414 지원 님 2)
export function useDeviceCheck({
  followDevices = true,
}: { followDevices?: boolean } = {}): DeviceCheck {
  const [status, setStatus] = useState<DeviceStatus>('checking');
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [micLevel, setMicLevel] = useState(0);
  const [retryCount, setRetryCount] = useState(0); // 값이 바뀌면 아래 effect가 다시 돎
  const [chosenMic, setChosenMic] = useState(loadRehearsalMic); // 고른 마이크 ('' = 브라우저 기본)
  const [mics, setMics] = useState<MicDevice[]>([]);
  const [lostStream, setLostStream] = useState<MediaStream | null>(null); // 트랙이 끊긴 스트림

  // 1) 카메라·마이크 켜기. 화면을 떠나거나 다시 확인할 때는 반드시 끔
  useEffect(() => {
    let cancelled = false;
    let opened: MediaStream | null = null;

    async function open() {
      try {
        // 실제 녹화와 같은 설정으로 켜야 소리 막대가 녹화될 소리와 같음
        const media = await openMedia(chosenMic);
        if (cancelled) {
          media.getTracks().forEach((track) => track.stop());
          return;
        }
        opened = media;
        setStream(media);
        setStatus('ready');
      } catch (error) {
        if (cancelled) return;
        // NotAllowedError = 사용자가 거절했거나 브라우저에서 막아 둠
        const denied = error instanceof DOMException && error.name === 'NotAllowedError';
        setStream(null);
        setStatus(denied ? 'denied' : 'unavailable');
      }
    }
    open();

    return () => {
      cancelled = true;
      opened?.getTracks().forEach((track) => track.stop());
    };
  }, [retryCount, chosenMic]);

  // 1-1) 마이크 목록 — 권한을 받은 뒤에 이름이 보임. 장치를 꽂거나 뺄 때(에어팟 연결 등) 다시 읽음
  //      고른 마이크가 빠지면 브라우저 기본 마이크로 돌아감
  useEffect(() => {
    if (status !== 'ready' || !followDevices) return;
    let cancelled = false;
    async function refresh() {
      const devices = await listMicDevices(navigator.mediaDevices).catch(() => []);
      if (cancelled) return;
      setMics(devices);
      setChosenMic((prev) => micAfterDeviceChange(prev, devices, followDevices));
    }
    void refresh();
    navigator.mediaDevices.addEventListener('devicechange', refresh);
    return () => {
      cancelled = true;
      navigator.mediaDevices.removeEventListener('devicechange', refresh);
    };
  }, [status, followDevices]);

  // 1-2) 켜 둔 카메라·마이크가 끊겼는지 (뽑힘 등). 이 화면이 끈 것(release·다시 켜기)은 ended가 오지 않음
  useEffect(() => {
    if (stream === null) return;
    const tracks = stream.getTracks();
    const handleEnded = () => setLostStream(stream);
    tracks.forEach((track) => track.addEventListener('ended', handleEnded));
    return () => tracks.forEach((track) => track.removeEventListener('ended', handleEnded));
  }, [stream]);

  // 2) 마이크 소리 크기 재기 (0.1초에 한 번)
  useEffect(() => {
    if (stream === null) return;
    const audio = new AudioContext();
    const analyser = audio.createAnalyser();
    audio.createMediaStreamSource(stream).connect(analyser);
    const samples = new Uint8Array(analyser.fftSize);

    function measure() {
      analyser.getByteTimeDomainData(samples);
      // 가운데 값(128)에서 얼마나 벗어났는지의 평균 = 소리 크기
      let sum = 0;
      for (const sample of samples) sum += Math.abs(sample - 128);
      setMicLevel(Math.min(1, (sum / samples.length / 128) * LEVEL_GAIN));
    }
    const timer = setInterval(measure, LEVEL_INTERVAL_MS);

    // Safari는 사용자가 누르기 전에 만든 AudioContext를 멈춰 둠(소리 막대가 0) → 화면을 처음 누를 때 깨움
    function resume() {
      if (audio.state === 'suspended') void audio.resume();
    }
    document.addEventListener('pointerdown', resume);

    return () => {
      clearInterval(timer);
      document.removeEventListener('pointerdown', resume);
      void audio.close();
    };
  }, [stream]);

  function release() {
    stream?.getTracks().forEach((track) => track.stop());
    setStream(null);
  }

  const chooseMic = useCallback((deviceId: string) => {
    saveRehearsalMic(deviceId);
    setChosenMic(deviceId);
  }, []);

  const retry = useCallback(() => {
    setStatus('checking');
    setRetryCount((value) => value + 1);
  }, []);

  // TODO: 확인 중에 장치를 뽑았을 때 다시 확인 (track의 ended 이벤트)

  const inputLost = stream !== null && lostStream === stream;
  return {
    status: effectiveDeviceStatus(status, inputLost),
    stream,
    cameraLabel: stream?.getVideoTracks()[0]?.label ?? null,
    micLabel: stream?.getAudioTracks()[0]?.label ?? null,
    micLevel: stream === null ? 0 : micLevel,
    mics,
    micId: stream?.getAudioTracks()[0]?.getSettings().deviceId ?? chosenMic,
    chooseMic,
    inputLost,
    release,
    retry,
  };
}

// 고른 마이크로 켬. 고른 마이크가 빠져서 못 켜면 기본 마이크로 다시 켬 (질의응답 마이크와 같은 규칙)
async function openMedia(micDeviceId: string): Promise<MediaStream> {
  try {
    return await navigator.mediaDevices.getUserMedia(rehearsalMediaConstraints(micDeviceId));
  } catch (error) {
    const name = error instanceof Object && 'name' in error ? error.name : '';
    const missing = name === 'OverconstrainedError' || name === 'NotFoundError';
    if (micDeviceId === '' || !missing) throw error;
    return navigator.mediaDevices.getUserMedia(rehearsalMediaConstraints());
  }
}
