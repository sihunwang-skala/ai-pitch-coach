// src/api/coach.ts — AI 코치에게 묻기 (발표 리포트 오른쪽 아래 대화창)
import { mockAskCoach } from '@/mocks/coach';
import type { CoachAnswer, CoachQuestionRequest } from '@/types/api';
import { api } from './client';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

export const MAX_COACH_QUESTION = 500; // 질문 글자 수 한도 — 서버·엔진과 같음 (넘으면 400)

// 이 회차 리포트를 근거로 질문 하나에 답 하나. 대화는 서버에 저장되지 않음
export function askCoach(
  proposalId: number,
  attemptId: number,
  question: string,
): Promise<CoachAnswer> {
  if (USE_MOCK) return mockAskCoach(question);
  const body: CoachQuestionRequest = { question };
  return api<CoachAnswer>(`/api/proposals/${proposalId}/attempts/${attemptId}/coach`, {
    method: 'POST',
    body: JSON.stringify(body),
  });
}
