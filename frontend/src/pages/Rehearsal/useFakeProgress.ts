// pages/Rehearsal/useFakeProgress.ts — 분석 진행 막대에 넣을 퍼센트 (0~100)
// 서버가 진행률을 알려 주지 않아서, 걸린 시간으로 어림한 값을 씀. 진행률 응답이 생기면 이 훅 대신 그 값을 쓰면 됨
import { useEffect, useState } from 'react';

const EXPECTED_SEC = 240; // 보통 걸리는 시간 (4분)
const MAX_PERCENT = 90; // 진짜로 끝나기 전에는 여기서 멈춤

export function useFakeProgress(): number {
  const [elapsedSec, setElapsedSec] = useState(0);

  // 1초마다 걸린 시간을 올림 (useRecorder의 타이머와 같은 모양)
  useEffect(() => {
    const timer = setInterval(() => setElapsedSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  return Math.min(MAX_PERCENT, Math.round((elapsedSec / EXPECTED_SEC) * 100));
}
