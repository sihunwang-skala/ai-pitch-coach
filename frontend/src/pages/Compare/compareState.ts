// pages/Compare/compareState.ts — 회차 수에 따라 회차 비교 화면이 무엇을 보여 줄지 정하는 규칙
import type { CompareAttempt } from '@/types/api';

// EMPTY = 회차 없음, SINGLE = 1회차뿐(비교할 대상이 없음), READY = 2회차 이상(비교 표를 보여 줌)
export type CompareState = 'EMPTY' | 'SINGLE' | 'READY';

const MIN_COMPARE_ATTEMPTS = 2; // 비교하려면 회차가 2개는 있어야 함

// 비교 표 대신 보여 줄 안내 문구 (READY는 표를 보여주므로 문구가 없음)
export const COMPARE_NOTICE: Record<Exclude<CompareState, 'READY'>, string> = {
  // 왜 비었는지·언제부터 보이는지를 한 줄에 (12/4 인서 님 — 예전엔 탭 줄 오른쪽에 따로 있었음)
  EMPTY: '아직 연습 회차가 없어요. 발표를 2번 분석한 뒤부터 볼 수 있어요',
  SINGLE: '2회차부터 비교할 수 있어요',
};

export function getCompareState(attempts: CompareAttempt[]): CompareState {
  if (attempts.length === 0) return 'EMPTY';
  if (attempts.length < MIN_COMPARE_ATTEMPTS) return 'SINGLE';
  return 'READY';
}
