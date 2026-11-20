// pages/Rehearsal/useFakeProgress.ts — 분석 진행 막대에 넣을 퍼센트 (0~100)
// 서버가 진행률을 알려 주지 않아서, 걸린 시간으로 어림한 값을 씀
// 기준(은주 님, 11/20): 분석은 영상 길이의 절반쯤 걸림 (5분 영상 → 약 2분 30초). 남은 시간은 화면에 보여 주지 않음
import { useEffect, useState } from 'react';

const EXPECTED_SEC = 240; // 영상 길이를 모를 때 쓰는 기준 시간 (4분)
const ANALYSIS_RATIO = 0.5; // 분석 시간 ÷ 영상 길이
const MIN_EXPECTED_SEC = 10; // 아주 짧은 영상에서도 막대가 한 번에 차지 않게
const MAX_PERCENT = 90; // 진짜로 끝나기 전에는 여기서 멈춤

// 분석에 걸릴 것으로 어림한 시간(초). videoSec: 분석하는 영상의 길이(초), 모르면 null
export function getExpectedAnalysisSec(videoSec: number | null): number {
  return videoSec === null ? EXPECTED_SEC : Math.max(MIN_EXPECTED_SEC, videoSec * ANALYSIS_RATIO);
}

export function useFakeProgress(videoSec: number | null): number {
  const [elapsedSec, setElapsedSec] = useState(0);

  // 1초마다 걸린 시간을 올림 (useRecorder의 타이머와 같은 모양)
  useEffect(() => {
    const timer = setInterval(() => setElapsedSec((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  const expectedSec = getExpectedAnalysisSec(videoSec);
  return Math.min(MAX_PERCENT, Math.round((elapsedSec / expectedSec) * 100));
}
