// pages/Qa/useMicCheck.ts — 연습을 시작하기 전에 마이크를 쓸 수 있는지 확인하는 훅
// 확인만 하고 바로 끔. 실제로 소리를 보내는 것은 음성 연결(lib/qaTransport)이 맡음
import { useCallback, useEffect, useState } from 'react';

// checking: 권한을 묻는 중 / ready: 쓸 수 있음 / blocked: 권한이 막혔거나 마이크가 없음
export type MicStatus = 'checking' | 'ready' | 'blocked';

// enabled가 false면 아무것도 묻지 않음 — 질의응답을 쓸 수 없는 배포 화면에서 권한 창이 뜨지 않게
// retry = 다시 확인하기 (권한을 거절한 뒤 브라우저 설정에서 허용하고 누름)
export function useMicCheck(enabled: boolean): {
  status: MicStatus;
  label: string | null;
  retry: () => void;
} {
  const [status, setStatus] = useState<MicStatus>('checking');
  const [label, setLabel] = useState<string | null>(null); // 마이크 이름 (예: 'MacBook Pro 마이크')
  const [attempt, setAttempt] = useState(0); // 몇 번째 확인인지 — 바뀌면 다시 확인함

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    async function check() {
      try {
        const media = await navigator.mediaDevices.getUserMedia({ audio: true });
        const name = media.getAudioTracks()[0]?.label ?? null;
        media.getTracks().forEach((track) => track.stop()); // 확인이 끝났으니 끔
        if (cancelled) return;
        setLabel(name === '' ? null : name);
        setStatus('ready');
      } catch {
        if (!cancelled) setStatus('blocked');
      }
    }
    void check();
    return () => {
      cancelled = true;
    };
  }, [enabled, attempt]);

  const retry = useCallback(() => {
    setStatus('checking');
    setAttempt((value) => value + 1);
  }, []);

  return { status, label, retry };
}
