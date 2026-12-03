// src/api/coachingPlans.ts — 문장별 사전 코칭 조회·선택 API 함수 (작업 명세 C9, 백엔드 W-B8)
import { api } from '@/api/client';
import { mockGetCoachingPlan, mockSaveCoachingPlan } from '@/mocks/coachingPlans';
import type { CoachingPlanUpdateRequest, CoachingPlanView } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

function path(proposalId: number, messageId: string): string {
  return `/api/proposals/${proposalId}/messages/${encodeURIComponent(messageId)}/coaching-plan`;
}

// 그 메시지의 근거·대사·추천 행동·지금 고른 것
export function getCoachingPlan(proposalId: number, messageId: string): Promise<CoachingPlanView> {
  if (USE_MOCK) return mockGetCoachingPlan(proposalId, messageId);
  return api<CoachingPlanView>(path(proposalId, messageId));
}

// 고르기·해제(kind=null). 자료·대본이 바뀌었으면 409 → 화면은 새로 받아서 다시 고르게 함
export function saveCoachingPlan(
  proposalId: number,
  messageId: string,
  body: CoachingPlanUpdateRequest,
): Promise<CoachingPlanView> {
  if (USE_MOCK) return mockSaveCoachingPlan(proposalId, messageId, body);
  return api<CoachingPlanView>(path(proposalId, messageId), {
    method: 'PUT',
    body: JSON.stringify(body),
  });
}
