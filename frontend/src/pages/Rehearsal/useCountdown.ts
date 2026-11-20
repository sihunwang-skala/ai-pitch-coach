// pages/Rehearsal/useCountdown.ts — 녹화 시작 전에 숫자를 거꾸로 세는 훅 (5, 4, 3, 2, 1 → 시작)
import { useEffect, useState } from 'react';

// seconds부터 세기 시작해서 0이 되면 onDone을 부름. isActive가 false인 동안에는 세지 않음
// 돌려주는 값: 남은 초 (화면에 크게 보여 줄 숫자)
export function useCountdown(seconds: number, isActive: boolean, onDone: () => void): number {
  const [left, setLeft] = useState(seconds);

  useEffect(() => {
    if (!isActive) return;
    // 1초마다 남은 초를 1씩 줄임 (0 아래로는 안 내려감)
    const timer = setInterval(() => setLeft((value) => Math.max(0, value - 1)), 1000);
    return () => clearInterval(timer);
  }, [isActive, seconds]);

  // 다 셌으면 알림
  useEffect(() => {
    if (isActive && left === 0) onDone();
  }, [isActive, left, onDone]);

  return left;
}
