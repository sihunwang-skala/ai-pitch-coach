import { describe, expect, it } from 'vitest';
import { mockGetMyQuestions, mockUpdateMyQuestions } from './myQuestions';

describe('내 질문 동시 편집', () => {
  it('처음 조회한 두 편집자 중 늦게 저장한 쪽의 전체 교체를 거절한다', async () => {
    const proposalId = 7001;
    const initial = await mockGetMyQuestions(proposalId);
    const expectedIds = initial.map((q) => q.id);
    const saved = await mockUpdateMyQuestions(proposalId, {
      expectedIds,
      questions: [{ text: '첫 질문' }],
    });
    await expect(
      mockUpdateMyQuestions(proposalId, { expectedIds, questions: [] }),
    ).rejects.toMatchObject({ status: 409, code: 'QA_QUESTIONS_CHANGED' });
    expect(await mockGetMyQuestions(proposalId)).toEqual(saved);
  });
});
