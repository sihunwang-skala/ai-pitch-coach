// pages/Qa/useMicCheck.ts — 연습을 시작하기 전에 마이크를 확인하는 훅
// 확인 창이 열려 있는 동안(live)만 마이크를 잡아 두고 소리 크기를 잼. 창을 닫거나 마이크를 바꾸면 바로 끔
// 실제로 소리를 보내는 것은 음성 연결(lib/qaVoiceTransport)이 맡음 — 여기서 고른 마이크(chosenId)를 넘겨받아 씀
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  keepChosenMic,
  listMicDevices,
  loadChosenMic,
  type MicDevice,
  openMicProbe,
  saveChosenMic,
} from '@/lib/audio/micDevices';

// checking: 권한을 묻는 중 / ready: 쓸 수 있음 / blocked: 권한이 막혔거나 마이크가 없음
export type MicStatus = 'checking' | 'ready' | 'blocked';

const LEVEL_INTERVAL_MS = 100; // 소리 막대를 바꾸는 간격 — 매 프레임 바꾸면 창 전체가 초당 60번 다시 그려짐
const HEARD_LEVEL = 0.08; // 이보다 크면 '소리가 잡혔다'고 봄 (조용한 방의 잡음보다 큼)

export interface MicCheck {
  status: MicStatus;
  label: string | null; // 지금 잡은 마이크 이름 (예: 'MacBook Pro 마이크')
  devices: MicDevice[]; // 고를 수 있는 마이크 (권한을 받은 뒤에 채움)
  currentId: string; // 고르기 칸에 보일 마이크 — 고른 것, 안 골랐으면 지금 잡은 마이크
  chosenId: string; // 사용자가 고른 마이크 ('' = 브라우저 기본). 연습 녹음에 넘김
  choose: (deviceId: string) => void;
  level: number; // 소리 크기 0~1 (창이 열려 있을 때만)
  heard: boolean; // 지금 마이크로 소리가 한 번이라도 잡혔는지
  retry: () => void;
  retryWithDefault: () => void; // 고른 마이크를 풀고 기본 마이크로 다시 확인 (고른 마이크가 안 열릴 때)
}

// enabled가 false면 아무것도 묻지 않음 — 질의응답을 쓸 수 없는 배포 화면에서 권한 창이 뜨지 않게
// live = 확인 창이 열려 있는지. 닫혀 있으면 이미 확인한 마이크를 다시 열지 않음
// retry = 다시 확인하기 (권한을 거절한 뒤 브라우저 설정에서 허용하고 누름)
export function useMicCheck(enabled: boolean, live: boolean): MicCheck {
  const [status, setStatus] = useState<MicStatus>('checking');
  const [label, setLabel] = useState<string | null>(null);
  const [devices, setDevices] = useState<MicDevice[]>([]);
  const [openedId, setOpenedId] = useState<string | null>(null); // 지금 잡은 마이크
  const [chosenId, setChosenId] = useState(loadChosenMic);
  const [level, setLevel] = useState(0);
  const [heard, setHeard] = useState(false);
  const [attempt, setAttempt] = useState(0); // 몇 번째 확인인지 — 바뀌면 다시 확인함
  const statusRef = useRef(status); // 아래 effect가 지금 상태를 보되, 상태가 바뀔 때마다 다시 돌지는 않게
  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  // 마이크 목록을 새로 받고, 고른 마이크가 빠졌으면 기본으로 돌림
  const refreshDevices = useCallback(async () => {
    try {
      const list = await listMicDevices(navigator.mediaDevices);
      setDevices(list);
      setChosenId((chosen) => {
        const kept = keepChosenMic(chosen, list);
        if (kept !== chosen) saveChosenMic(kept);
        return kept;
      });
    } catch {
      // 목록을 못 받으면 고르기 칸 없이 지금 마이크로 진행
    }
  }, []);

  // 1) 마이크를 열어 확인. 창이 열려 있으면 닫힐 때까지 잡아 두고 소리 크기를 잼
  useEffect(() => {
    if (!enabled) return;
    if (!live && statusRef.current === 'ready') return; // 창을 닫았으면 이미 확인한 마이크를 다시 열지 않음
    let cancelled = false;
    let close: (() => void) | null = null;
    let timer: ReturnType<typeof setInterval> | undefined;
    let context: AudioContext | null = null;

    async function check() {
      try {
        // Safari는 사용자가 누르기 전에 만든 AudioContext를 멈춰 둠 → 아래 pointerdown에서 깨움
        context = live ? new AudioContext() : null;
        const probe = await openMicProbe(navigator.mediaDevices, chosenId, context);
        if (cancelled) {
          probe.close();
          return;
        }
        close = probe.close;
        setLabel(probe.label);
        setOpenedId(probe.deviceId);
        setStatus('ready');
        void refreshDevices(); // 권한을 받은 뒤라 이름까지 나옴
        if (!live) {
          probe.close(); // 확인만 하고 끔
          return;
        }
        timer = setInterval(() => {
          const next = probe.readLevel();
          setLevel(next);
          if (next >= HEARD_LEVEL) setHeard(true);
        }, LEVEL_INTERVAL_MS);
      } catch {
        if (!cancelled) setStatus('blocked');
      }
    }
    void check();

    function resume() {
      if (context?.state === 'suspended') void context.resume();
    }
    document.addEventListener('pointerdown', resume);

    return () => {
      cancelled = true;
      clearInterval(timer);
      document.removeEventListener('pointerdown', resume);
      // 마이크·AudioContext 정리 — 연습 녹음이 마이크를 잡기 전에. 아직 열고 있는 중이면 열린 뒤 위에서 끔
      close?.();
      setLevel(0);
    };
  }, [enabled, live, chosenId, attempt, refreshDevices]);

  // 2) 마이크를 꽂거나 뽑으면 목록을 새로 받음
  useEffect(() => {
    if (!enabled || status !== 'ready') return;
    const media = navigator.mediaDevices;
    const handleChange = () => void refreshDevices();
    media.addEventListener('devicechange', handleChange);
    return () => media.removeEventListener('devicechange', handleChange);
  }, [enabled, status, refreshDevices]);

  const choose = useCallback((deviceId: string) => {
    saveChosenMic(deviceId);
    setChosenId(deviceId);
    setHeard(false); // 바꾼 마이크로 다시 확인
  }, []);

  const retry = useCallback(() => {
    setStatus('checking');
    setAttempt((value) => value + 1);
  }, []);

  // 고른(기억해 둔) 마이크가 안 열려 막혔을 때: 기억을 지우고 기본 마이크로 다시 확인 (#208 지원 님)
  // chosenId가 바뀌면 위 1) effect가 다시 돌지만, 이미 ''였을 때도 다시 확인하도록 attempt도 올림
  const retryWithDefault = useCallback(() => {
    saveChosenMic('');
    setChosenId('');
    setHeard(false);
    setStatus('checking');
    setAttempt((value) => value + 1);
  }, []);

  return {
    status,
    label,
    devices,
    currentId: chosenId !== '' ? chosenId : (openedId ?? ''),
    chosenId,
    choose,
    level,
    heard,
    retry,
    retryWithDefault,
  };
}
