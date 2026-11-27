// pages/Qa/qaLock.ts — 질의응답 연습이 잠겨 있는지 (발표 리허설을 한 번도 안 했으면 잠김)
// 발표 내용이 있어야 그 내용으로 질문을 만들 수 있어서, 발표 0회일 때는 연습을 막고 안내 화면을 보여 줌
import type { ProposalDetailResponse } from '@/types/api';

// proposal: 제안 상세. 아직 받는 중이면 undefined
export function isQaLocked(proposal: ProposalDetailResponse | undefined): boolean {
  if (proposal === undefined) return false;
  return proposal.latestAttemptId === null;
}
