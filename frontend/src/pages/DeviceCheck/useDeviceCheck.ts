// pages/DeviceCheck/useDeviceCheck.ts — 카메라·마이크를 켜서 쓸 수 있는지 확인하는 훅
import { useCallback, useEffect, useState } from 'react';

// checking: 권한을 묻는 중 / ready: 둘 다 켜짐 / denied: 권한이 막힘 / unavailable: 장치가 없거나 다른 문제
export type DeviceStatus = 'checking' | 'ready' | 'denied' | 'unavailable';

interface DeviceCheck {
  status: DeviceStatus;
  stream: MediaStream | null; // 미리 보기에 연결할 영상·소리
  cameraLabel: string | null; // 장치 이름 (예: 'FaceTime HD 카메라')
  micLabel: string | null;
  micLevel: number; // 마이크 소리 크기 0~1
  retry: () => void; // 권한을 바꾼 뒤 다시 확인
}

const LEVEL_GAIN = 4; // 말소리가 막대의 절반쯤 차도록 키우는 배수

export function useDeviceCheck(): DeviceCheck {
  const [status, setStatus] = useState<DeviceStatus>('checking');
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [micLevel, setMicLevel] = useState(0);
  const [attempt, setAttempt] = useState(0); // 값이 바뀌면 아래 effect가 다시 돎

  // 1) 카메라·마이크 켜기. 화면을 떠나거나 다시 확인할 때는 반드시 끔
  useEffect(() => {
    let cancelled = false;
    let opened: MediaStream | null = null;

    async function open() {
      try {
        const media = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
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
  }, [attempt]);

  // 2) 마이크 소리 크기 재기 (화면이 그려질 때마다 한 번씩)
  useEffect(() => {
    if (stream === null) return;
    const audio = new AudioContext();
    const analyser = audio.createAnalyser();
    audio.createMediaStreamSource(stream).connect(analyser);
    const samples = new Uint8Array(analyser.fftSize);
    let frame = 0;

    function measure() {
      analyser.getByteTimeDomainData(samples);
      // 가운데 값(128)에서 얼마나 벗어났는지의 평균 = 소리 크기
      let sum = 0;
      for (const sample of samples) sum += Math.abs(sample - 128);
      setMicLevel(Math.min(1, (sum / samples.length / 128) * LEVEL_GAIN));
      frame = requestAnimationFrame(measure);
    }
    frame = requestAnimationFrame(measure);

    return () => {
      cancelAnimationFrame(frame);
      audio.close();
    };
  }, [stream]);

  const retry = useCallback(() => {
    setStatus('checking');
    setAttempt((value) => value + 1);
  }, []);

  // TODO: 장치가 여러 개일 때 고르는 칸 (enumerateDevices)
  // TODO: 확인 중에 장치를 뽑았을 때 다시 확인 (track의 ended 이벤트)

  return {
    status,
    stream,
    cameraLabel: stream?.getVideoTracks()[0]?.label ?? null,
    micLabel: stream?.getAudioTracks()[0]?.label ?? null,
    micLevel: stream === null ? 0 : micLevel,
    retry,
  };
}
