// 질의응답 연습 '내가 추가한 질문' 개발용 가짜 데이터 — 백엔드 GET·PUT /api/proposals/{proposalId}/qa-questions와 같은 모양
// 메모리에만 들고 있어서 새로고침하면 처음 값으로 돌아감
import { ApiError } from '@/api/client';
import type { MyQuestion, MyQuestionsUpdateRequest } from '@/types/api';

let byProposal: Record<number, MyQuestion[]> = {
  1: [{ id: 1, text: '전담 PM의 유사 사업 경험은 몇 건인가요?' }],
};
let nextId = 2;

export function mockGetMyQuestions(proposalId: number): Promise<MyQuestion[]> {
  return Promise.resolve(byProposal[proposalId] ?? []);
}

// 서버처럼 목록을 통째로 바꾸고, 줄마다 새 id를 매겨 돌려줌
export function mockUpdateMyQuestions(
  proposalId: number,
  body: MyQuestionsUpdateRequest,
): Promise<MyQuestion[]> {
  const current = byProposal[proposalId] ?? [];
  if (
    current.length !== body.expectedIds.length ||
    current.some((q, i) => q.id !== body.expectedIds[i])
  ) {
    return Promise.reject(
      new ApiError(409, 'QA_QUESTIONS_CHANGED', '최신 목록을 확인한 뒤 다시 저장해 주세요'),
    );
  }
  const saved = body.questions.map((item) => {
    const question = { id: nextId, text: item.text.trim() };
    nextId += 1;
    return question;
  });
  byProposal = { ...byProposal, [proposalId]: saved };
  return new Promise((resolve) => setTimeout(() => resolve(saved), 300));
}
