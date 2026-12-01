// src/api/coach.ts — AI 코치 (화면 오른쪽 아래 대화창): 묻기 · 창을 열 때 첫 말
import { mockAskCoach, mockGetCoachOpener } from '@/mocks/coach';
import type { CoachAnswer, CoachOpener, CoachQuestionRequest } from '@/types/api';
import { api } from './client';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

export const MAX_COACH_QUESTION = 500; // 질문 글자 수 한도 — 서버·엔진과 같음 (넘으면 400)

// 질문 하나에 답 하나. 대화는 서버에 저장되지 않음
// attemptId가 있으면 그 회차 리포트와 올린 자료로, null이면(리허설 전) 올린 자료만으로 답함
export function askCoach(
  proposalId: number,
  attemptId: number | null,
  question: string,
): Promise<CoachAnswer> {
  if (USE_MOCK) return mockAskCoach(question);
  const body: CoachQuestionRequest = attemptId === null ? { question } : { question, attemptId };
  return api<CoachAnswer>(`/api/proposals/${proposalId}/coach`, {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// 창을 열 때 코치가 먼저 거는 한 줄. attemptId가 있으면 그 회차까지만 셈. 할 말이 없으면(204) null
export async function getCoachOpener(
  proposalId: number,
  attemptId: number | null,
): Promise<CoachOpener | null> {
  if (USE_MOCK) return mockGetCoachOpener(attemptId);
  const query = attemptId === null ? '' : `?attemptId=${attemptId}`;
  const opener = await api<CoachOpener | undefined>(
    `/api/proposals/${proposalId}/coach/opener${query}`,
  );
  return opener ?? null;
}
