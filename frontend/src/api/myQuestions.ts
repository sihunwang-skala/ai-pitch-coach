// src/api/myQuestions.ts — 질의응답 연습 '내가 추가한 질문' 불러오기·저장 API 함수 (백엔드 PR 88)
import { api } from '@/api/client';
import { mockGetMyQuestions, mockUpdateMyQuestions } from '@/mocks/myQuestions';
import type { MyQuestion, MyQuestionsUpdateRequest } from '@/types/api';

// 개발 서버에서 .env에 VITE_USE_MOCK=true를 넣었을 때만 가짜 데이터 사용 (빌드 결과에는 들어가지 않음)
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK === 'true';

// 추가한 질문 목록 — 추가한 순서. 없으면 []
export function getMyQuestions(proposalId: number): Promise<MyQuestion[]> {
  if (USE_MOCK) return mockGetMyQuestions(proposalId);
  return api<MyQuestion[]>(`/api/proposals/${proposalId}/qa-questions`);
}

// 목록 전체를 questions로 바꾸고, 저장된 목록을 돌려받음 (빈 배열을 보내면 모두 지움)
export function updateMyQuestions(
  proposalId: number,
  questions: { text: string }[],
): Promise<MyQuestion[]> {
  const body: MyQuestionsUpdateRequest = { questions };
  if (USE_MOCK) return mockUpdateMyQuestions(proposalId, body);
  return api<MyQuestion[]>(`/api/proposals/${proposalId}/qa-questions`, {
    method: 'PUT',
    body: JSON.stringify(body),
  });
}
