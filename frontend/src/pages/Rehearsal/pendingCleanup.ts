// pages/Rehearsal/pendingCleanup.ts — 녹화본 업로드가 끊겨 지우지 못한 회차 (제안마다 하나)
// '다시 찍기'로 화면을 새로 그려도 남아 있어야 다음 올리기 때 먼저 지움 (올리는 중 회차가 고아로 남지 않게)
// 메모리에만 들고 있어서 새로고침하면 비워짐
import { RecordingUploadError } from '@/queries/attempts';

const pending = new Map<number, number>(); // 제안 ID → 지울 회차 ID

export function getPendingCleanup(proposalId: number): number | undefined {
  return pending.get(proposalId);
}

export function setPendingCleanup(proposalId: number, attemptId: number | undefined) {
  if (attemptId === undefined) pending.delete(proposalId);
  else pending.set(proposalId, attemptId);
}

// 이 회차를 지웠으면 잊음 (그사이 다른 회차로 바뀌었으면 그대로 둠)
export function forgetPendingCleanup(proposalId: number, attemptId: number) {
  if (pending.get(proposalId) === attemptId) pending.delete(proposalId);
}

// 올리기(또는 분석 다시 시작)가 끝난 뒤 다음에 먼저 지울 회차
// 올리기는 시작하자마자 넘겨준 회차부터 지우고, 못 지웠으면 RecordingUploadError에 그 회차를 실어 던짐
// → 성공했거나 다른 오류면 지울 것이 없고, RecordingUploadError면 거기 실린 회차(없으면 없음)
export function getCleanupAfterSend(error: unknown): number | undefined {
  return error instanceof RecordingUploadError ? error.cleanupAttemptId : undefined;
}
