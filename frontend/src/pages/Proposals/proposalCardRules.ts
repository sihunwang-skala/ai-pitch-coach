// pages/Proposals/proposalCardRules.ts — 내 제안 카드의 준비 단계 동그라미 상태 (계산만)
import type { ProposalSummary } from '@/types/api';

export const OPTIONAL_STEP = 2; // 발표 스크립트 — 건너뛰어도 되는 단계
const QA_STEP = 4; // 질의응답 연습 — 마지막 단계

// done = ✓ · passed = 지나왔지만 ✓ 없음 · current = 지금 단계 · todo = 아직
export type CardStepState = 'done' | 'passed' | 'current' | 'todo';

// 단계 하나(stepNo 1~4)의 상태. 지금 단계는 서버가 제안 홈과 같은 규칙으로 정함 (스크립트는 선택이라 2단계에 머물지 않음)
// - 발표 스크립트(②)는 발표 대본을 올렸을 때만 ✓ (제안 홈과 같음). 안 올리고 지나왔으면 ✓ 없이 지나온 단계로
// - 질의응답 연습(④)은 마지막 단계라 지나갈 수 없음 → 연습 리포트가 있으면 ✓ (제안 홈과 같음, 12/4 인서 님)
// - 나머지는 지나온 단계면 ✓
export function cardStepState(
  stepNo: number,
  proposal: Pick<ProposalSummary, 'currentStep' | 'scriptImported' | 'qaPracticed'>,
): CardStepState {
  if (stepNo === OPTIONAL_STEP && proposal.scriptImported) return 'done';
  if (stepNo === QA_STEP && proposal.qaPracticed) return 'done';
  const isPassed = stepNo < proposal.currentStep;
  if (isPassed) return stepNo === OPTIONAL_STEP ? 'passed' : 'done';
  return stepNo === proposal.currentStep ? 'current' : 'todo';
}
