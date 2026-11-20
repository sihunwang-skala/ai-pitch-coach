// pages/Rehearsal/nextAttemptNo.ts — 이번에 만들 회차 번호 (지금까지의 가장 큰 회차 번호 + 1)
import type { CompareAttempt } from '@/types/api';

export function getNextAttemptNo(attempts: CompareAttempt[]): number {
  return attempts.reduce((max, attempt) => Math.max(max, attempt.attemptNo), 0) + 1;
}
