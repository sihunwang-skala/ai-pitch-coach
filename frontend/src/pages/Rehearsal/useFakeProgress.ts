// pages/Rehearsal/useFakeProgress.ts — 분석 진행 막대에 넣을 퍼센트 (0~100)
// 서버가 진행률을 알려 주지 않아서, 걸린 시간으로 어림한 값을 씀
// 기준(은주 님, 11/20): 분석은 영상 길이의 절반쯤 걸림 (5분 영상 → 약 2분 30초). 남은 시간은 화면에 보여 주지 않음
import { useEffect, useState } from 'react';

const EXPECTED_SEC = 240; // 보통 걸리는 시간 (4분)
const MAX_PERCENT = 90; // 진짜로 끝나기 전에는 여기서 멈춤

// videoSec: 분석하는 영상의 길이(초). 모르면 null
export function useFakeProgress(videoSec: number | null): number {
  const [elapsedSec, setElapsedSec] = useState(0);

  // 1초마다 걸린 시간을 올림 (useRecorder의 타이머와 같은 모양)
  useEffect(() => {
    const timer = setInterval(() => setElapsedSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  // TODO(16): 기준 시간을 4분 고정에서 '영상 길이의 절반'으로 바꾸기
  //   1) 위에 상수 하나 더: const ANALYSIS_RATIO = 0.5; // 분석 시간 ÷ 영상 길이
  //   2) 기준 시간 구하기: videoSec가 null이면 EXPECTED_SEC, 아니면 videoSec * ANALYSIS_RATIO
  //        const expectedSec = videoSec === null ? EXPECTED_SEC : ...;
  //      아주 짧은 영상에서 0으로 나누지 않게 Math.max(10, ...)로 최소 10초
  //   3) 아래 식의 EXPECTED_SEC를 expectedSec로 바꾸기
  if (videoSec === null)
    return Math.min(MAX_PERCENT, Math.round((elapsedSec / EXPECTED_SEC) * 100));
  return Math.min(MAX_PERCENT, Math.round((elapsedSec / EXPECTED_SEC) * 100));
}
