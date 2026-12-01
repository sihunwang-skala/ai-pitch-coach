// pages/Rehearsal/nextAttemptNo.ts — 이번에 만들 회차 번호 (지금까지의 가장 큰 회차 번호 + 1)
// 회차 비교(CompareAttempt)와 회차 목록(AttemptSummary) 둘 다 넣을 수 있게 회차 번호만 봄
export function getNextAttemptNo(attempts: { attemptNo: number }[]): number {
  return attempts.reduce((max, attempt) => Math.max(max, attempt.attemptNo), 0) + 1;
}
